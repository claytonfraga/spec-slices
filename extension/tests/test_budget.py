"""Offline regression tests for per-slot budgets."""
from io import BytesIO
import json
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from scripts import budget, slices


def resolve(window, options=None, client=None, used=0, floor=0, limit=None):
    return budget.resolve(SimpleNamespace(policy=budget.configure(options or {}, limit),
        used=used, window=client, harness_floor=floor, reserve=None), window)


class Budget(unittest.TestCase):
    def test_bounds(self):
        for window, cap, reserve in [(4096,600,1024), (16384,600,2457),
                                     (32768,983,4096), (131072,2400,4096)]:
            result = resolve(window)
            self.assertEqual((result["slice_budget"], result["reserve_budget"]), (cap,reserve))
        self.assertEqual(resolve(16384, {"budget":{"slice_ratio":0.10}})["slice_budget"],1638)

    def test_slots(self):
        with patch.object(slices, "build_opener") as client:
            client.return_value.open.side_effect = [
                BytesIO(b'{"data":[{"id":"fixture","n_ctx_train":131072}]}'),
                BytesIO(b'{"total_slots":4,"default_generation_settings":{"n_ctx":32768}}')]
            _, window, _ = slices.endpoint("http://localhost:8080")
        self.assertEqual(window,32768)
        self.assertEqual(resolve(window,client=16384)["effective_ctx"],16384)

    def test_legacy(self):
        self.assertEqual(resolve(32768,{"limit":1800})["slice_budget"],1800)
        self.assertEqual(resolve(32768,{"limit":1800,"budget":{"mode":"percent"}})["slice_budget"],983)
        self.assertEqual(resolve(32768,limit=100)["mode"],"fixed")

    def test_invalid(self):
        for item in [None, {"mode":"other"}, {"slice_ratio":True}, {"slice_ratio":0},
                     {"reserve_ratio":1}, {"slice_ratio":0.85}, {"min_slice_tokens":2500},
                     {"max_reserve_tokens":False}, {"other":1}]:
            with self.assertRaises(ValueError):
                budget.configure({"budget":item},None)

    def test_gap(self):
        self.assertEqual(resolve(4096, used=2471)["slice_budget"],600)
        with self.assertRaisesRegex(ValueError,"used_tokens=2472.*available=599.*minimum=600"):
            resolve(4096, used=2472)
        self.assertEqual(resolve(98304, floor=34816, used=62487)["slice_budget"],1000)
