#!/usr/bin/env python3
"""Propose end-of-life dates for an application register.

Reads a register folder, matches each software version to the bundled
endoflife.date data and writes two new CSV files to an output folder:
proposed-changes.csv and review-list.csv. It never changes the register,
never downloads anything and never turns an undated notice into a date.
The person reads the files and edits their own register.
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))

import argparse  # noqa: E402
import csv  # noqa: E402
import io  # noqa: E402
from datetime import date, timedelta  # noqa: E402

import swlc_register_mcp as register  # noqa: E402
from swlc.errors import DataError  # noqa: E402
from swlc.data import load_data  # noqa: E402
from swlc.matching import match_noted  # noqa: E402
from swlc.safeio import write_text  # noqa: E402

BUNDLED_DATA = str(ROOT / "data")
PROPOSALS = "proposed-changes.csv"
REVIEW = "review-list.csv"
SOURCE = ("endoflife.date, a community catalog. "
          "This is not a vendor statement.")
NOTICE = ("Proposed from endoflife.date, a community catalog, snapshot "
          "%s. This is not a vendor statement. Check the vendor's page "
          "before you apply it.")

PROPOSAL_COLUMNS = (
    "version_id", "product", "version", "publisher", "field",
    "current_value",
    "proposed_value", "matched_product", "matched_cycle", "snapshot_date",
    "match_basis", "proposal_code", "decision", "source", "note")
REVIEW_COLUMNS = ("version_id", "product", "version", "reason_code",
                  "reason")

# The catalog field that fills each register field.
FIELDS = (("eol", "eol_date"), ("support", "support_ends"))

REASONS = {
    "NO_MATCH": "No product in the catalog matches this name.",
    "AMBIGUOUS": "The name or version fits more than one product or cycle.",
    "SEVERAL_VERSIONS": "The version cell lists more than one version.",
    "NO_CYCLE": "The product is known, but no release cycle fits.",
    "NO_VERSION": "The version is missing or cannot be read.",
    "TITLE_NEEDS_PUBLISHER": "The name fits a catalog title, but the "
                             "publisher column does not confirm it.",
    "SHARED_SUPPORT_LINES": "This version may sit on more than one "
                            "support line, such as an LTS or an edition.",
    "CATALOG_NO_DATE": "The register holds an end-of-life date, but the "
                       "catalog gives none. Keep your date until you "
                       "check it.",
    "ENDED_NO_DATE": "The catalog says support has ended but gives no date.",
    "VENDOR_NOTICE": "The register holds a vendor notice. Compare it with "
                     "the catalog by hand.",
}


class ProposeError(Exception):
    """A problem to show the person. Never holds cell text."""


def _reason(code: str) -> str:
    return REASONS.get(code, "The match needs a check (%s)." % code)


def _flag(row: dict, code: str) -> dict:
    return {"version_id": row["version_id"], "product": row["product"],
            "version": row["version"], "reason_code": code,
            "reason": _reason(code)}


def _day(value) -> str | None:
    """The date as 2027-03-01, or None for a flag (true or false)."""
    return value.isoformat() if isinstance(value, date) else None


def _proposals(row: dict, match, snapshot: str) -> list:
    cycle = match.cycle
    extended = _day(cycle.get("extended"))
    found = []
    for key, field in FIELDS:
        value = _day(cycle.get(key))
        # A flag (true or false) is never turned into a date.
        if value is None:
            continue
        current = row[field]
        if current == value:
            continue
        note = ""
        if extended:
            note = ("catalog extended support ends %s (information "
                    "only)" % extended)
        found.append({
            "version_id": row["version_id"], "product": row["product"],
            "version": row["version"],
            "publisher": row["publisher"], "field": field,
            "current_value": current, "proposed_value": value,
            "matched_product": match.product,
            "matched_cycle": str(cycle.get("cycle", "")),
            "snapshot_date": snapshot, "match_basis": match.source or "",
            "proposal_code": "differs" if current else "new",
            "decision": "", "source": SOURCE, "note": note})
    return found


def build(folder: Path, data_dir: str, as_of: date,
          demo: bool = False) -> dict:
    """Read the register and the data. Returns the proposals, the review
    list, the snapshot date and warnings. Changes nothing."""
    tables, problems = register.parse(folder, demo)
    if problems:
        raise ProposeError("%d problem(s) in the register. Run "
                           "swlc_register_mcp.py --check to list them."
                           % len(problems))
    try:
        data = load_data(data_dir, as_of)
    except DataError as err:
        raise ProposeError("the data folder cannot be used: %s" % err)
    snapshot = (as_of - timedelta(days=data.eol_age_days)).isoformat()
    index = data.matching_index()
    proposals, review = [], []
    for row in tables["software_versions"]:
        if row["vendor_notice"]:
            review.append(_flag(row, "VENDOR_NOTICE"))
            continue
        match, ambiguity = match_noted(
            row["product"], row["version"], data.aliases, data.products,
            catalog_index=index, publisher=row["publisher"])
        if match.cycle is None:
            # A noted code says what to do next, so it comes first.
            code = (ambiguity or match.reason or "NO_MATCH").upper()
            review.append(_flag(row, "NO_MATCH" if code == "NO_ALIAS"
                                else code))
            continue
        eol = match.cycle.get("eol")
        if eol is True:
            review.append(_flag(row, "ENDED_NO_DATE"))
        elif _day(eol) is None and row["eol_date"]:
            review.append(_flag(row, "CATALOG_NO_DATE"))
        proposals += _proposals(row, match, snapshot)
    return {"proposals": proposals, "review": review,
            "snapshot": snapshot, "warnings": list(data.warnings)}


def _csv_text(columns: tuple, rows: list) -> str:
    buffer = io.StringIO()
    writer = csv.DictWriter(buffer, fieldnames=columns, lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)
    return buffer.getvalue()


def check_output(folder: Path, out: Path) -> None:
    """Refuse an output folder that is, holds or links to the register,
    and refuse to replace an earlier proposal."""
    real_folder, real_out = folder.resolve(), out.resolve()
    if real_out == real_folder or real_folder in real_out.parents:
        raise ProposeError("the output folder is the register or is inside "
                           "it. Choose a folder outside the register.")
    if real_out.exists() and not real_out.is_dir():
        raise ProposeError("the output path is a file, not a folder")
    for name in (PROPOSALS, REVIEW):
        if (real_out / name).exists() or (out / name).is_symlink():
            raise ProposeError("%s already exists in the output folder. "
                               "Move it or choose another folder." % name)


def write(result: dict, folder: Path, out: Path) -> None:
    check_output(folder, out)
    out.mkdir(parents=True, exist_ok=True)
    write_text(str(out / PROPOSALS),
               _csv_text(PROPOSAL_COLUMNS, result["proposals"]))
    write_text(str(out / REVIEW),
               _csv_text(REVIEW_COLUMNS, result["review"]))


def parse_args(argv: list) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        prog="swlc_register_propose.py", allow_abbrev=False,
        description="Propose end-of-life dates for a register. Writes two "
        "new files. Never changes the register. Makes no network call.")
    parser.add_argument("--register", metavar="FOLDER",
                        help="your register folder; without it the "
                        "made-up demo is read")
    parser.add_argument("--out", metavar="FOLDER", required=True,
                        help="a folder outside the register for the files")
    parser.add_argument("--data", metavar="FOLDER", default=BUNDLED_DATA,
                        help="a data folder; the bundled data by default")
    parser.add_argument("--as-of", metavar="YYYY-MM-DD",
                        help="the date to use instead of today")
    return parser.parse_args(argv)


def main(argv: list | None = None) -> int:
    args = parse_args(sys.argv[1:] if argv is None else argv)
    demo = args.register is None
    folder = register.DATA_DIR if demo else Path(args.register).expanduser()
    try:
        as_of = date.fromisoformat(args.as_of) if args.as_of else date.today()
    except ValueError:
        print("error: --as-of must look like 2027-03-01", file=sys.stderr)
        return 2
    try:
        result = build(folder, args.data, as_of, demo)
        write(result, folder, Path(args.out).expanduser())
    except ProposeError as err:
        print("error: %s" % err, file=sys.stderr)
        return 2
    print(NOTICE % result["snapshot"])
    for warning in result["warnings"]:
        print("warning: %s" % warning)
    print("proposed changes: %d" % len(result["proposals"]))
    print("rows for you to review: %d" % len(result["review"]))
    print("files written to the output folder: %s, %s" % (PROPOSALS, REVIEW))
    return 0


if __name__ == "__main__":
    sys.exit(main())
