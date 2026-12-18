"""ADM + POET Gradable public-board adapter tests (recorded-live fixtures)."""

from __future__ import annotations

import json
import sys
import unittest
from pathlib import Path

API_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(API_DIR / "app" / "platform" / "market_data" / "sources"))

from gradable_source import parse_bootstrap, rows_from_instruments  # noqa: E402

FIXTURES = Path(__file__).parent / "fixtures"


def _load(name: str) -> dict:
    return json.loads((FIXTURES / name).read_text())


class GradableSourceTests(unittest.TestCase):
    def test_poet_bootstrap_excludes_demo_market(self) -> None:
        markets, commodities = parse_bootstrap(_load("gradable_poet_bootstrap.json"))
        names = [m["display_name"] for m in markets]
        self.assertNotIn("Glenville, MN", names)
        self.assertIn("Albert Lea, MN", names)
        self.assertEqual(commodities["CN"], "Corn")

    def test_adm_bootstrap_strips_canadian_suffix(self) -> None:
        markets, commodities = parse_bootstrap(_load("gradable_adm_bootstrap.json"))
        self.assertEqual(commodities["49"], "Corn")
        self.assertEqual(commodities["28"], "Soybeans")
        self.assertTrue(any(m["display_name"].startswith("Lloydminster") for m in markets))

    def test_poet_rows(self) -> None:
        markets, commodities = parse_bootstrap(_load("gradable_poet_bootstrap.json"))
        rows = rows_from_instruments(
            company="POET", market=markets[0],
            payload=_load("gradable_poet_instruments.json"),
            commodities=commodities)
        self.assertEqual(len(rows), 2)
        row = rows[0]
        self.assertEqual(row["company"], "POET")
        self.assertEqual(row["location"], "Albert Lea, MN")
        self.assertEqual(row["commodity"], "Corn")
        self.assertEqual(row["cash_price_bu"], 4.04)
        self.assertEqual(row["basis"], -0.35)
        self.assertEqual(row["currency"], "USD")
        self.assertEqual(row["delivery_start"], "2026-12-01")
        self.assertEqual(row["futures_month"], "ZCH7")
        self.assertAlmostEqual(row["change"], 0.0175)

    def test_canola_per_tonne_basis_converted_to_per_bushel(self) -> None:
        payload = {
            "crops": [{"commodity": "31", "units": {
                "cash": {"currency": "cad", "quantity_unit": "bushels"},
                "basis": {"currency": "cad", "quantity_unit": "metric_tons"}}}],
            "instruments": [{
                "ext_commodity_id": "31", "display_name": "December 2026",
                "cash_bid": 15.94149084, "basis_bid": -50.0,
                "currency": "cad", "option_month": "RSF27",
                "delivery_period_start": 1796083200,
                "delivery_period_end": 1798675200, "deleted": False,
                "futures_bid": None, "futures": {}}],
        }
        rows = rows_from_instruments(
            company="ADM",
            market={"display_name": "Lloydminster, AB", "address": {}},
            payload=payload, commodities={"31": "Canola"})
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["currency"], "CAD")
        self.assertAlmostEqual(rows[0]["basis"], -50.0 / 44.092, places=4)
        self.assertIn("converted", rows[0]["note"])

    def test_deleted_and_cashless_instruments_skipped(self) -> None:
        payload = {"crops": [], "instruments": [
            {"ext_commodity_id": "CN", "cash_bid": 4.0, "deleted": True},
            {"ext_commodity_id": "CN", "cash_bid": None, "deleted": False},
        ]}
        rows = rows_from_instruments(
            company="POET", market={"display_name": "Jewell, IA", "address": {}},
            payload=payload, commodities={"CN": "Corn"})
        self.assertEqual(rows, [])


if __name__ == "__main__":
    unittest.main()
