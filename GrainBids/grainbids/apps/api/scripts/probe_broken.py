"""Temporary final probe: run the 20 broken adapters, print row counts."""
from __future__ import annotations

import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from app.services.source_registry import fetch_with_adapter, get_adapter

KEYS = [
    "ag_valley", "bartlett_grain", "brubaker_grain", "central_united",
    "frontier_coop", "fvc", "gateway_fs", "gold_eagle",
    "heart_of_missouri_mfa", "hoffman_ag", "kokomo_grain", "new_coop",
    "new_vision", "pdq", "pilgrims", "ray_carroll", "ritzville",
    "whiteleather", "wilton_farmers_union_elevator", "zeeland",
]


def main() -> None:
    for key in KEYS:
        try:
            df = fetch_with_adapter(get_adapter(key))
            sample = ""
            if len(df):
                cols = [c for c in ("Location", "location", "Name", "commodity",
                                    "Delivery", "delivery_label", "Bushel Cash Price",
                                    "cash_price_bu", "Basis", "basis") if c in df.columns]
                sample = str(df[cols].head(2).to_dict("records"))[:400]
            print(f"RESULT {key} rows={len(df)} {sample}", flush=True)
        except Exception as exc:  # noqa: BLE001
            print(f"RESULT {key} ERR {type(exc).__name__}: {exc}", flush=True)


if __name__ == "__main__":
    main()
