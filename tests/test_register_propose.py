"""The propose command: reads a register, writes proposed EOL dates to a
new folder, never changes the register. Made-up data only."""
from __future__ import annotations

import contextlib
import csv
import hashlib
import io
import shutil
import socket
import sys
import tempfile
import unittest
from datetime import date
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import swlc_register_propose as propose  # noqa: E402
from test_register_own import register  # noqa: E402

DATA = str(ROOT / "tests" / "fixtures" / "data")
TODAY = date(2026, 10, 24)
HEADER = ("version_id,product,version,publisher,support_ends,eol_date,"
          "extended_support_ends,vendor_notice")
SQL = "Example SQL"
PUB = "Sample Systems Inc"
VERSIONS = [
    HEADER,
    # blank dates: both fields are proposed
    "VER-1,%s,15,%s,,,," % (SQL, PUB),
    # a typed end-of-life date that differs from the catalog
    "VER-2,%s,15,%s,,2026-06-30,," % (SQL, PUB),
    # catalog says ended, no date: review list
    "VER-3,%s,14,%s,,,," % (SQL, PUB),
    # catalog says none announced: nothing to propose
    "VER-4,%s,16,%s,,,," % (SQL, PUB),
    # no such product
    "VER-5,Not A Real Product,1.0,Nobody Ltd,,,,",
    # an undated vendor notice: kept as a notice, no proposal
    "VER-6,%s,15,%s,,,,https://example.com/notice" % (SQL, PUB),
    # typed dates equal to the catalog: nothing to do
    "VER-7,%s,15,%s,2024-12-31,2026-12-31,," % (SQL, PUB),
    # a list of versions in one cell: never guessed
    "VER-8,%s,\"15, 16\",%s,,,," % (SQL, PUB),
    # a release cycle that does not exist
    "VER-9,%s,99,%s,,,," % (SQL, PUB),
    # a typed date, but the catalog says none announced
    "VER-10,%s,16,%s,,2025-06-30,," % (SQL, PUB),
]


def digest(folder: Path) -> dict:
    return {p.name: hashlib.sha256(p.read_bytes()).hexdigest()
            for p in sorted(folder.glob("*.csv"))}


def read_csv(path: Path) -> list:
    with open(path, encoding="utf-8", newline="") as fh:
        return list(csv.DictReader(fh))


class ProposeCase(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.tmp = Path(tmp.name)
        self.folder = register(self.tmp / "reg", software_versions=VERSIONS)
        self.out = self.tmp / "out"

    def build(self):
        return propose.build(self.folder, DATA, TODAY)

    def rows(self, result, version_id):
        return [r for r in result["proposals"]
                if r["version_id"] == version_id]

    def review(self, result, version_id):
        return [r for r in result["review"]
                if r["version_id"] == version_id]

    def run_main(self, *args):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), \
                contextlib.redirect_stderr(err):
            code = propose.main(list(args))
        return code, out.getvalue(), err.getvalue()


class ProposalTests(ProposeCase):
    def test_blank_dates_get_proposals_with_source_facts(self):
        rows = {r["field"]: r for r in self.rows(self.build(), "VER-1")}
        self.assertEqual(rows["eol_date"]["proposed_value"], "2026-12-31")
        self.assertEqual(rows["support_ends"]["proposed_value"],
                         "2024-12-31")
        row = rows["eol_date"]
        self.assertEqual(row["proposal_code"], "new")
        self.assertEqual(row["current_value"], "")
        self.assertEqual(row["matched_product"], "examplesql")
        self.assertEqual(row["matched_cycle"], "15")
        self.assertEqual(row["snapshot_date"], "2026-10-20")
        self.assertEqual(row["match_basis"], "curated")
        self.assertEqual(row["decision"], "")
        self.assertIn("not a vendor statement", row["source"])

    def test_extended_support_is_information_only(self):
        rows = self.rows(self.build(), "VER-1")
        self.assertNotIn("extended_support_ends",
                         [r["field"] for r in rows])
        self.assertTrue(any("2028-12-31" in r["note"] for r in rows))

    def test_typed_date_is_never_overwritten(self):
        rows = {r["field"]: r for r in self.rows(self.build(), "VER-2")}
        row = rows["eol_date"]
        self.assertEqual(row["proposal_code"], "differs")
        self.assertEqual(row["current_value"], "2026-06-30")
        self.assertEqual(row["proposed_value"], "2026-12-31")
        self.assertEqual(rows["support_ends"]["proposal_code"], "new")

    def test_equal_dates_give_no_row(self):
        result = self.build()
        self.assertEqual(self.rows(result, "VER-7"), [])
        self.assertEqual(self.review(result, "VER-7"), [])

    def test_ended_without_date_goes_to_review_not_a_date(self):
        result = self.build()
        self.assertEqual(self.rows(result, "VER-3"), [])
        self.assertEqual(self.review(result, "VER-3")[0]["reason_code"],
                         "ENDED_NO_DATE")

    def test_none_announced_proposes_nothing(self):
        result = self.build()
        self.assertEqual(self.rows(result, "VER-4"), [])
        self.assertEqual(self.review(result, "VER-4"), [])

    def test_unmatched_product_is_listed_not_guessed(self):
        result = self.build()
        self.assertEqual(self.rows(result, "VER-5"), [])
        self.assertEqual(self.review(result, "VER-5")[0]["reason_code"],
                         "NO_MATCH")

    def test_vendor_notice_stays_a_notice(self):
        result = self.build()
        self.assertEqual(self.rows(result, "VER-6"), [])
        self.assertEqual(self.review(result, "VER-6")[0]["reason_code"],
                         "VENDOR_NOTICE")

    def test_list_of_versions_is_never_guessed(self):
        result = self.build()
        self.assertEqual(self.rows(result, "VER-8"), [])
        self.assertEqual(
            [r["reason_code"] for r in self.review(result, "VER-8")],
            ["SEVERAL_VERSIONS"])

    def test_missing_cycle_is_listed_with_its_reason(self):
        result = self.build()
        self.assertEqual(self.rows(result, "VER-9"), [])
        self.assertEqual(self.review(result, "VER-9")[0]["reason_code"],
                         "NO_CYCLE")

    def test_typed_date_against_no_catalog_date_is_listed(self):
        result = self.build()
        self.assertEqual(self.rows(result, "VER-10"), [])
        self.assertEqual(self.review(result, "VER-10")[0]["reason_code"],
                         "CATALOG_NO_DATE")

    def test_noted_review_code_beats_a_plain_no_match(self):
        match = mock.Mock(cycle=None, reason="NO_ALIAS", product=None)
        with mock.patch.object(propose, "match_noted",
                               return_value=(match, "shared_support_lines")):
            result = self.build()
        self.assertEqual(self.review(result, "VER-1")[0]["reason_code"],
                         "SHARED_SUPPORT_LINES")

    def test_every_proposal_is_a_real_calendar_date(self):
        for row in self.build()["proposals"]:
            date.fromisoformat(row["proposed_value"])


class SafetyTests(ProposeCase):
    def test_register_files_do_not_change(self):
        before = digest(self.folder)
        self.run_main("--register", str(self.folder), "--data", DATA,
                      "--as-of", "2026-10-24", "--out", str(self.out))
        self.assertEqual(digest(self.folder), before)

    def test_makes_no_network_call(self):
        with mock.patch.object(socket, "socket",
                               side_effect=AssertionError("network")):
            code, _, _ = self.run_main(
                "--register", str(self.folder), "--data", DATA,
                "--as-of", "2026-10-24", "--out", str(self.out))
        self.assertEqual(code, 0)

    def test_module_imports_no_network_library(self):
        text = (ROOT / "swlc_register_propose.py").read_text("utf-8")
        for word in ("urllib", "http.client", "import socket", "requests"):
            self.assertNotIn(word, text)

    def test_refuses_output_folder_that_is_the_register(self):
        before = digest(self.folder)
        code, _, err = self.run_main(
            "--register", str(self.folder), "--data", DATA,
            "--as-of", "2026-10-24", "--out", str(self.folder))
        self.assertEqual(code, 2)
        self.assertIn("register", err)
        self.assertEqual(digest(self.folder), before)

    def test_refuses_output_folder_inside_the_register(self):
        code, _, _ = self.run_main(
            "--register", str(self.folder), "--data", DATA,
            "--as-of", "2026-10-24", "--out", str(self.folder / "sub"))
        self.assertEqual(code, 2)
        self.assertFalse((self.folder / "sub").exists())

    def test_refuses_output_path_that_points_at_a_register_file(self):
        link = self.tmp / "link"
        link.symlink_to(self.folder)
        before = digest(self.folder)
        code, _, _ = self.run_main(
            "--register", str(self.folder), "--data", DATA,
            "--as-of", "2026-10-24", "--out", str(link))
        self.assertEqual(code, 2)
        self.assertEqual(digest(self.folder), before)

    def test_refuses_to_overwrite_an_existing_proposal(self):
        self.out.mkdir()
        (self.out / "proposed-changes.csv").write_text("keep\n")
        code, _, _ = self.run_main(
            "--register", str(self.folder), "--data", DATA,
            "--as-of", "2026-10-24", "--out", str(self.out))
        self.assertEqual(code, 2)
        self.assertEqual(
            (self.out / "proposed-changes.csv").read_text(), "keep\n")

    def test_bad_register_names_problems_not_cell_text(self):
        bad = register(self.tmp / "bad", software_versions=[
            HEADER, "VER-1,SECRET db,1,SECRET v,not-a-date,,,"])
        code, out, err = self.run_main(
            "--register", str(bad), "--data", DATA,
            "--as-of", "2026-10-24", "--out", str(self.out))
        self.assertEqual(code, 2)
        self.assertNotIn("SECRET", out + err)
        self.assertFalse(self.out.exists())


class OutputTests(ProposeCase):
    def test_writes_two_files_keyed_by_version_id(self):
        code, out, _ = self.run_main(
            "--register", str(self.folder), "--data", DATA,
            "--as-of", "2026-10-24", "--out", str(self.out))
        self.assertEqual(code, 0)
        rows = read_csv(self.out / "proposed-changes.csv")
        self.assertEqual(
            list(rows[0]),
            ["version_id", "product", "version", "publisher", "field",
             "current_value", "proposed_value", "matched_product", "matched_cycle",
             "snapshot_date", "match_basis", "proposal_code", "decision",
             "source", "note"])
        review = read_csv(self.out / "review-list.csv")
        self.assertEqual(
            list(review[0]),
            ["version_id", "product", "version", "reason_code", "reason"])
        self.assertIn("not a vendor statement", out)

    def test_old_data_prints_a_warning(self):
        _, out, err = self.run_main(
            "--register", str(self.folder), "--data", DATA,
            "--as-of", "2027-06-01", "--out", str(self.out))
        self.assertIn("old", out + err)


class DemoRegisterTests(unittest.TestCase):
    def test_demo_register_runs_on_fixture_data(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "out"
            buf = io.StringIO()
            with contextlib.redirect_stdout(buf):
                code = propose.main(["--data", DATA, "--as-of",
                                     "2026-10-24", "--out", str(out)])
            self.assertEqual(code, 0)
            rows = read_csv(out / "proposed-changes.csv")
            self.assertTrue(rows)
            shutil.rmtree(out)


if __name__ == "__main__":
    unittest.main()
