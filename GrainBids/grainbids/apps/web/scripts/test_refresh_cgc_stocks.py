"""CGC stocks refresh part 1 (2026-12-22): parser fixture from real
published CGC rows, validation rejects, idempotent rerun, last-good
fallback. Run: python3 -m unittest test_refresh_cgc_stocks"""
import copy
import datetime
import importlib.util
import json
import os
import pathlib
import tempfile
import unittest

HERE = pathlib.Path(__file__).parent
spec = importlib.util.spec_from_file_location(
    "refresh_cgc", HERE / "refresh-cgc-stocks.py")
refresh_cgc = importlib.util.module_from_spec(spec)
spec.loader.exec_module(refresh_cgc)

FIXTURE = HERE / "fixtures" / "cgc-gsw-2026-27-weeks17-18.csv"
DATA = HERE / ".." / "public" / "data" / "cgc-stocks.json"


def load_dataset():
    return json.loads(DATA.read_text())


class TestParseRealFixture(unittest.TestCase):
    def test_parses_real_published_weeks(self):
        parsed = refresh_cgc.parse_cgc_csv(FIXTURE.read_text(encoding="utf-8-sig"))
        self.assertEqual([w.isoformat() for w in parsed["weeks"]],
                         ["2026-11-29", "2026-12-06"])
        # Fixture values must agree with the shipped archive extract
        dataset = load_dataset()
        wi = dataset["weeks"].index("2026-12-06")
        for region in dataset["regions"]:
            for grain in dataset["grains"]:
                archive = dataset["data"]["stocks"][region][grain][wi]
                parsed_kt = parsed["values"].get(
                    ("2026-12-06", region, grain, "stocks"))
                if archive is not None and parsed_kt is not None:
                    self.assertAlmostEqual(archive, parsed_kt, places=1)

    def test_crop_year_url(self):
        self.assertIn("2026-27/gsw-shg-en.csv",
                      refresh_cgc.default_csv_url(datetime.date(2026, 12, 22)))
        self.assertIn("2025-26/gsw-shg-en.csv",
                      refresh_cgc.default_csv_url(datetime.date(2026, 7, 31)))


class TestValidationRejects(unittest.TestCase):
    def setUp(self):
        self.dataset = load_dataset()
        self.text = FIXTURE.read_text(encoding="utf-8-sig")

    def test_unit_change_rejected(self):
        # Simulate ktonnes silently becoming tonnes (1000x)
        lines = self.text.splitlines()
        out = [lines[0]]
        for line in lines[1:]:
            head, _, tail = line.rpartition(",")
            try:
                out.append(f"{head},{float(tail) * 1000}")
            except ValueError:
                out.append(line)
        with self.assertRaises(refresh_cgc.RefreshError):
            refresh_cgc.parse_cgc_csv("\n".join(out))

    def test_header_change_rejected(self):
        bad = self.text.replace("ktonnes", "tonnes", 1)
        with self.assertRaises(refresh_cgc.RefreshError):
            refresh_cgc.parse_cgc_csv(bad)

    def test_week_gap_rejected(self):
        parsed = refresh_cgc.parse_cgc_csv(self.text)
        # Pretend the CSV jumps three weeks past the archive
        parsed["weeks"] = [datetime.date(2026, 12, 27)]
        parsed["values"] = {
            (("2026-12-27",) + key[1:]): value
            for key, value in parsed["values"].items()
            if key[0] == "2026-12-06"
        }
        with self.assertRaises(refresh_cgc.RefreshError):
            refresh_cgc.validate_against_archive(parsed, self.dataset)


class TestMergeAndFallback(unittest.TestCase):
    def test_idempotent_rerun_same_week(self):
        with tempfile.TemporaryDirectory() as tmp:
            data_path = os.path.join(tmp, "cgc-stocks.json")
            pathlib.Path(data_path).write_bytes(DATA.read_bytes())
            before = pathlib.Path(data_path).read_bytes()
            result = refresh_cgc.refresh(source=str(FIXTURE), data_path=data_path)
            self.assertIn("already current", result)
            self.assertEqual(pathlib.Path(data_path).read_bytes(), before)

    def test_append_new_week_then_idempotent(self):
        # Shift the real week-18 rows one week later to simulate the
        # next publish (values are the fixture's, labelled as such --
        # this tests mechanics, it is not shipped data).
        text = FIXTURE.read_text(encoding="utf-8-sig").replace(
            "06/12/2026", "13/12/2026")
        with tempfile.TemporaryDirectory() as tmp:
            csv_path = os.path.join(tmp, "next.csv")
            pathlib.Path(csv_path).write_text(text)
            data_path = os.path.join(tmp, "cgc-stocks.json")
            pathlib.Path(data_path).write_bytes(DATA.read_bytes())
            result = refresh_cgc.refresh(source=csv_path, data_path=data_path)
            self.assertIn("2026-12-13", result)
            merged = json.loads(pathlib.Path(data_path).read_text())
            self.assertEqual(merged["latest"], "2026-12-13")
            self.assertEqual(len(merged["weeks"]), len(load_dataset()["weeks"]) + 1)
            again = refresh_cgc.refresh(source=csv_path, data_path=data_path)
            self.assertIn("already current", again)

    def test_last_good_untouched_on_failure(self):
        with tempfile.TemporaryDirectory() as tmp:
            data_path = os.path.join(tmp, "cgc-stocks.json")
            pathlib.Path(data_path).write_bytes(DATA.read_bytes())
            before = pathlib.Path(data_path).read_bytes()
            with self.assertRaises(refresh_cgc.RefreshError):
                refresh_cgc.refresh(
                    source=os.path.join(tmp, "missing.csv"), data_path=data_path)
            self.assertEqual(pathlib.Path(data_path).read_bytes(), before)


if __name__ == "__main__":
    unittest.main()


class TestFetchRetryAndSummary(unittest.TestCase):
    def test_fetch_retries_transient_drops_then_succeeds(self):
        calls = []

        class Resp:
            def __enter__(self):
                return self

            def __exit__(self, *a):
                return False

            def read(self):
                return b"a,b\n1,2\n"

        def flaky(request, timeout=0):
            calls.append(1)
            if len(calls) < 3:
                raise ConnectionResetError("Remote end closed connection")
            return Resp()

        orig = refresh_cgc.urllib.request.urlopen
        refresh_cgc.urllib.request.urlopen = flaky
        try:
            text = refresh_cgc.fetch_csv(
                "https://example.invalid/x.csv", sleep=lambda s: None)
        finally:
            refresh_cgc.urllib.request.urlopen = orig
        self.assertEqual(text, "a,b\n1,2\n")
        self.assertEqual(len(calls), 3)

    def test_fetch_exhausts_retries_fail_closed(self):
        def always_down(request, timeout=0):
            raise ConnectionResetError("down")

        orig = refresh_cgc.urllib.request.urlopen
        refresh_cgc.urllib.request.urlopen = always_down
        try:
            with self.assertRaises(refresh_cgc.RefreshError):
                refresh_cgc.fetch_csv(
                    "https://example.invalid/x.csv", sleep=lambda s: None)
        finally:
            refresh_cgc.urllib.request.urlopen = orig

    def test_week_summary_matches_dataset_totals(self):
        dataset = load_dataset()
        summary = refresh_cgc.week_summary(dataset, dataset["latest"])
        wi = dataset["weeks"].index(dataset["latest"])
        stocks = sum(
            dataset["data"]["stocks"][r][g][wi] or 0
            for r in dataset["regions"] for g in dataset["grains"])
        self.assertIn(f"week ending {dataset['latest']}", summary)
        self.assertIn(f"stocks {stocks:,.1f} kt", summary)
