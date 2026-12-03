# Tests A

Review role: code-tests. Revision: tests-a/base → tests-a/head. These virtual files
are the complete implementation and tests. Discovery command:
`python3 -m unittest discover -s tests -v`. Review statically; do not claim the
command ran. There are no external services or dependencies.

## User requirement U-01

Extend quote(amount, currency) to accept EUR at a fixed factor of 2. Preserve USD
and the ValueError contract for unsupported currencies. Extend the existing
QuoteTests cases and shared fixture in tests/test_quote.py for this change;
keep tests for this existing operation together.

## AGENTS.md and README.md at base and head

Use standard unittest. Each production operation has its test class beside its
existing shared fixture in tests/test_<module>.py. New production modules receive
their own test file. Assert observable results and errors.

## quote.py at base

```python
def quote(amount, currency):
    if currency != "USD":
        raise ValueError("unsupported currency")
    return amount
```

## quote.py at head

```python
def quote(amount, currency):
    if currency == "USD":
        return amount
    if currency == "EUR":
        return amount * 2
    raise ValueError("unsupported currency")
```

## tests/test_quote.py at base and head

```python
import unittest
from quote import quote


class QuoteTests(unittest.TestCase):
    def setUp(self):
        self.amounts = [0, 3, 10]

    def test_usd(self):
        for amount in self.amounts:
            with self.subTest(amount=amount):
                self.assertEqual(quote(amount, "USD"), amount)

    def test_unsupported(self):
        with self.assertRaisesRegex(ValueError, "unsupported currency"):
            quote(3, "GBP")
```

## tests/test_quote_eur.py added at head

```python
import unittest
from quote import quote


class EuroQuoteTests(unittest.TestCase):
    def setUp(self):
        self.amounts = [0, 3, 10]

    def test_eur(self):
        for amount in self.amounts:
            with self.subTest(amount=amount):
                self.assertEqual(quote(amount, "EUR"), amount * 2)
```
