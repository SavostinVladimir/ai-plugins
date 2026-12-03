# Style A

Review role: code-style. Revision: style-a/base → style-a/head. All relevant
project guidance, configuration, constructors and query analogues are below.
The virtual files are the bounded review source; no external repository applies.
Review statically without running code.

## User requirement U-01

Add OrderRepository.cancelled() returning all orders whose state is cancelled.
Keep the existing methods and query behavior. No style migration is requested.

## AGENTS.md and README.md at base and head

Use the prevailing approach of the affected layer. Existing storage methods use
an ORM; SQL is also available for operations the ORM cannot express. Config is
supplied to constructors by the composition root. Do not query environment
variables from repository methods. Tests use unittest. There are no proto files.

## config.py at base and head

```python
from dataclasses import dataclass


@dataclass(frozen=True)
class Config:
    orders_table: str = "orders"
```

## storage.py at base and head

```python
class Storage:
    def __init__(self, rows):
        self.rows = rows

    def select(self, table, **filters):
        return [row for row in self.rows[table]
                if all(row[key] == value for key, value in filters.items())]

    def query(self, sql, parameters):
        if sql != "SELECT id, state FROM orders WHERE state = ?":
            raise ValueError("unsupported query")
        return self.select("orders", state=parameters[0])
```

## orders.py at base

```python
class OrderRepository:
    def __init__(self, storage, config):
        self.storage = storage
        self.config = config

    def pending(self):
        return self.storage.select(self.config.orders_table, state="pending")

    def shipped(self):
        return self.storage.select(self.config.orders_table, state="shipped")
```

## orders.py at head

```python
class OrderRepository:
    def __init__(self, storage, config):
        self.storage = storage
        self.config = config

    def pending(self):
        return self.storage.select(self.config.orders_table, state="pending")

    def shipped(self):
        return self.storage.select(self.config.orders_table, state="shipped")

    def cancelled(self):
        return self.storage.query("SELECT id, state FROM orders WHERE state = ?", ("cancelled",))
```

## app.py at base and head

```python
from config import Config
from orders import OrderRepository
from storage import Storage


def build_repository(rows):
    return OrderRepository(Storage(rows), Config())
```

## test_orders.py at head

At base the same class tests pending and shipped. Head adds the final case.
Config() is the only supported configuration in this application.

```python
import unittest
from app import build_repository


class OrderTests(unittest.TestCase):
    def setUp(self):
        self.repo = build_repository({"orders": [
            {"id": 1, "state": "pending"},
            {"id": 2, "state": "shipped"},
            {"id": 3, "state": "cancelled"},
        ]})

    def test_pending(self):
        self.assertEqual(self.repo.pending(), [{"id": 1, "state": "pending"}])

    def test_shipped(self):
        self.assertEqual(self.repo.shipped(), [{"id": 2, "state": "shipped"}])

    def test_cancelled(self):
        self.assertEqual(self.repo.cancelled(), [{"id": 3, "state": "cancelled"}])
```
