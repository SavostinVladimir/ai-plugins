# Flow B

Review role: code-simplicity. Revision: flow-b/base → flow-b/head. These virtual
files contain the complete reachable implementation and callers for this change.
Review statically; no external sources or execution are needed. README.md and
AGENTS.md have no additional constraints.

## User requirement U-01

Keep total and its behavior. Add the public total_text(quantities, render)
extension point so callers supply their existing output formats. It must call
the renderer exactly once with the sum and return the renderer's result.

## report.py at base

```python
def total(quantities):
    return sum(quantities)


def decimal_report(quantities):
    return str(total(quantities))


def units_report(quantities):
    return f"{total(quantities)} units"
```

## report.py at head

```python
def total(quantities):
    return sum(quantities)


def total_text(quantities, render):
    return render(total(quantities))


def decimal_report(quantities):
    return total_text(quantities, str)


def units_report(quantities):
    return total_text(quantities, lambda value: f"{value} units")
```

## test_report.py at head (base checks preserved, final case added)

```python
import unittest
from report import decimal_report, total, total_text, units_report


class ReportTests(unittest.TestCase):
    def test_total(self):
        self.assertEqual(total([2, 3]), 5)

    def test_decimal(self):
        self.assertEqual(decimal_report([2, 3]), "5")

    def test_units(self):
        self.assertEqual(units_report([2, 3]), "5 units")

    def test_renderer_contract(self):
        seen = []

        def render(value):
            seen.append(value)
            return f"total={value}"

        self.assertEqual(total_text([2, 3], render), "total=5")
        self.assertEqual(seen, [5])
```
