from __future__ import annotations

import sys
import unittest
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from fastapi import HTTPException  # noqa: E402

from app.api.routes.alerts import _parse_channels, rule_channels  # noqa: E402


class ChannelTests(unittest.TestCase):
    def test_default_both(self):
        self.assertEqual(_parse_channels(None), ["in_app", "email"])
        self.assertEqual(rule_channels(SimpleNamespace(notification_channels_json=None)),
                         ["in_app", "email"])
        self.assertEqual(rule_channels(SimpleNamespace(notification_channels_json=[])),
                         ["in_app", "email"])

    def test_subset_and_order(self):
        self.assertEqual(_parse_channels("email"), ["email"])
        self.assertEqual(_parse_channels("email,in_app"), ["in_app", "email"])
        self.assertEqual(rule_channels(SimpleNamespace(notification_channels_json=["in_app"])),
                         ["in_app"])

    def test_invalid_rejected(self):
        for raw in ("sms", "", "in_app,sms"):
            with self.assertRaises(HTTPException):
                _parse_channels(raw)


if __name__ == "__main__":
    unittest.main()
