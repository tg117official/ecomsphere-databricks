"""Protect source routing and the optional read-only failure switch."""
import sys
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'notebooks'))
from ecomsphere.ingestion import ingest
from ecomsphere.operations import reconcile


class OrchestrationTests(unittest.TestCase):
    def test_parallel_routes_are_disjoint(self):
        # Reuse one metadata set; each branch must call only its own adapter.
        c = Mock()
        c.sql.return_value.collect.return_value = [
            SimpleNamespace(source_type='DELTA', source_object='customer'),
            SimpleNamespace(source_type='JSON', source_object='order_event_log'),
        ]
        with patch('ecomsphere.ingestion.ingest_relational') as relational, patch('ecomsphere.ingestion.ingest_events') as files:
            ingest(c, 'DELTA')
            relational.assert_called_once()
            files.assert_not_called()
            relational.reset_mock()
            ingest(c, 'JSON')
            relational.assert_not_called()
            files.assert_called_once_with(c)

    def test_failure_switch_does_not_run_metrics(self):
        # A configured failure must stop before reconciliation reads any tables.
        c = Mock()
        with patch('ecomsphere.operations.metrics', return_value=(3, 330, 2)) as metrics:
            with self.assertRaisesRegex(RuntimeError, 'SESSION20_DEMO_FAILURE'):
                reconcile(c, 'YES')
            metrics.assert_not_called()
            reconcile(c, 'NO')
            metrics.assert_called_once_with(c)
