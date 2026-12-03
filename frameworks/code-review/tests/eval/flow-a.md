# Flow A

Review role: code-simplicity. Revision: flow-a/base → flow-a/head. These virtual
files contain the complete reachable implementation and callers for this change;
there are no other callbacks or plugins. Review statically; no external sources
or execution are needed. README.md and AGENTS.md have no additional constraints.

## User requirement U-01

Add a total_text function for the current text report. It must return the sum of
integer quantities as decimal text. Keep the existing total API and behavior.

## report.py at base

```python
def total(quantities):
    return sum(quantities)


def report(quantities):
    return str(total(quantities))
```

## report.py at head

```python
def total(quantities):
    return sum(quantities)


def _with_total(quantities, render):
    return render(total(quantities))


def total_text(quantities):
    return _with_total(quantities, lambda value: str(value))


def report(quantities):
    return total_text(quantities)
```

## test_report.py at base and head

```python
import unittest
from report import report, total


class ReportTests(unittest.TestCase):
    def test_total(self):
        self.assertEqual(total([2, 3]), 5)

    def test_text(self):
        self.assertEqual(report([2, 3]), "5")
```
