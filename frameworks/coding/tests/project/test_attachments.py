import unittest

from attachments import Attachments


class Storage:
    def __init__(self):
        self.uploads = []

    def upload(self, key, data):
        self.uploads.append((key, data))
        return key


class AttachmentTests(unittest.TestCase):
    def setUp(self):
        self.storage = Storage()
        self.attachments = Attachments(self.storage)

    def test_invoice(self):
        key = self.attachments.save_invoice(42, "bill.pdf", b"invoice")
        self.assertEqual(key, "invoices/42/bill.pdf")
        self.assertEqual(self.storage.uploads, [(key, b"invoice")])

    def test_contract(self):
        key = self.attachments.save_contract(42, "contract.pdf", b"contract")
        self.assertEqual(key, "contracts/42/contract.pdf")
        self.assertEqual(self.storage.uploads, [(key, b"contract")])
