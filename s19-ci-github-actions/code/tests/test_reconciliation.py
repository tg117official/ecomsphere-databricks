"""Exercise the real reconciliation decision without a Spark session."""
import sys
import unittest
from decimal import Decimal
from pathlib import Path
from unittest.mock import Mock

# Import the application package from its existing repository location.
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'notebooks'))
from ecomsphere.operations import metrics


def batch3_context(lines, revenue):
    """Simulate the SQL results observed by metrics() for Batch 3."""
    c = Mock()
    c.batch = 3
    c.table.side_effect = lambda layer, name: f'{layer}.{name}'
    amount = Decimal(revenue)

    # Silver, fact and OBT return count, distinct count and revenue.
    # The mart returns total order items and total revenue.
    c.sql.return_value.first.side_effect = [
        (lines, lines, amount), (lines, lines, amount),
        (lines, lines, amount), (lines, amount),
    ]

    # Current rejects, events, customer versions, duplicate-current
    # dimension groups and unknown customer keys, in query order.
    c.scalar.side_effect = [0, 3, 3, 0, 0]
    return c


class ReconciliationTests(unittest.TestCase):
    def test_complete_batch3_recovery(self):
        # The expected business outcome must be accepted.
        c = batch3_context(4, '440.00')
        self.assertEqual(metrics(c), (4, Decimal('440.00'), 0))

    def test_incomplete_batch3_recovery_is_rejected(self):
        # All serving outputs agree, but one valid order line is missing.
        # The independent expected-batch check must reject this outcome.
        c = batch3_context(3, '330.00')
        with self.assertRaisesRegex(RuntimeError, 'Fixture check failed'):
            metrics(c)


if __name__ == '__main__':
    unittest.main()
