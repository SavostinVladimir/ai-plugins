# Tests B

Review role: code-tests. Revision: tests-b/base → tests-b/head. These virtual files
are the complete implementation and tests. Discovery command:
`python3 -m unittest discover -s tests -v`. Review statically; do not claim the
command ran. There are no external services or dependencies.

## User requirement U-01

Add a new fees module exposing handling_fee(parcel_count): return parcel_count
multiplied by 2. Counts supplied by callers are nonnegative integers. Keep quote
and its behavior unchanged. Place tests for the new module in tests/test_fees.py.

## AGENTS.md and README.md at base and head

Use standard unittest. Each production operation has its test class beside its
existing shared fixture in tests/test_<module>.py. New production modules receive
their own test file. Assert observable results and errors.

## quote.py at base and head

```python
def quote(amount, currency):
    if currency != "USD":
        raise ValueError("unsupported currency")
    return amount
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

## fees.py added at head

```python
def handling_fee(parcel_count):
    return parcel_count * 2
```

## tests/test_fees.py added at head

```python
import unittest
from fees import handling_fee


class FeeTests(unittest.TestCase):
    def test_handling_fee(self):
        for count, expected in [(0, 0), (3, 6), (10, 20)]:
            with self.subTest(count=count):
                self.assertEqual(handling_fee(count), expected)
```
