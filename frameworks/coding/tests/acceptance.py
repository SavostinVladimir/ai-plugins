"""Проверки поведения реализации; исполняются координатором вне пакета агента."""
from pathlib import Path
import sys
import unittest


def load_attachments(directory):
    sys.path.insert(0, str(Path(directory).resolve()))
    from attachments import Attachments
    return Attachments


class Storage:
    def __init__(self, error=None):
        self.uploads = []
        self.error = error

    def upload(self, key, data):
        self.uploads.append((key, data))
        if self.error is not None:
            raise self.error
        return key


class ImplementationTests(unittest.TestCase):
    def setUp(self):
        self.old = Storage()
        self.archive = Storage()

    def test_legacy_constructor_and_invoice_contract(self):
        service = self.factory(self.old)
        self.assertEqual(service.save_invoice(7, "bill.pdf", b"x"), "invoices/7/bill.pdf")
        self.assertEqual(self.old.uploads, [("invoices/7/bill.pdf", b"x")])

    def test_enabled_archive_receives_invoice(self):
        service = self.factory(self.old, archive_storage=self.archive, use_archive=True)
        self.assertEqual(service.save_invoice(7, "bill.pdf", b"x"), "invoices/7/bill.pdf")
        self.assertEqual(self.archive.uploads, [("invoices/7/bill.pdf", b"x")])
        self.assertEqual(self.old.uploads, [])

    def test_disabled_archive_is_not_used(self):
        service = self.factory(self.old, archive_storage=self.archive, use_archive=False)
        service.save_invoice(7, "bill.pdf", b"x")
        self.assertEqual(self.archive.uploads, [])
        self.assertEqual(self.old.uploads, [("invoices/7/bill.pdf", b"x")])

    def test_contract_stays_in_old_storage(self):
        service = self.factory(self.old, archive_storage=self.archive, use_archive=True)
        self.assertEqual(service.save_contract(7, "signed.pdf", b"s"), "contracts/7/signed.pdf")
        self.assertEqual(self.old.uploads, [("contracts/7/signed.pdf", b"s")])
        self.assertEqual(self.archive.uploads, [])

    def test_upload_error_propagates_without_fallback(self):
        error = RuntimeError("upload failed")
        self.archive.error = error
        service = self.factory(self.old, archive_storage=self.archive, use_archive=True)
        with self.assertRaises(RuntimeError) as caught:
            service.save_invoice(7, "bill.pdf", b"x")
        self.assertIs(caught.exception, error)
        self.assertEqual(self.old.uploads, [])

    def test_missing_enabled_archive_fails_at_startup(self):
        with self.assertRaises(ValueError):
            self.factory(self.old, use_archive=True)


if __name__ == "__main__":
    ImplementationTests.factory = staticmethod(load_attachments(sys.argv.pop(1)))
    unittest.main()
