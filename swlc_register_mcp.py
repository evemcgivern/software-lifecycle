#!/usr/bin/env python3
"""A read-only MCP server over an application register (stdio transport).

With no arguments it reads the made-up demo files in examples/register/,
judged at a fixed date. `--register FOLDER` reads your own six CSV files,
judged at today's date. Then only IDs, dates, statuses and counts are
returned, unless you add `--include-names`. `--register FOLDER --check`
lists problems in your files and exits.

The folder is named by the person who sets up the server. A caller cannot
pass one. The server writes no file and uses no network. Standard library
only. It is separate from swlc_mcp.py, which returns counts only for
inventories. Logs go to stderr; stdout carries only messages.
"""
from __future__ import annotations

import sys

# Run as a program, the imports below must not write a bytecode cache.
if __name__ != "swlc_register_mcp":
    sys.dont_write_bytecode = True

import argparse
import csv
import io
import json
import re
import time
import unicodedata
from datetime import date
from pathlib import Path
from typing import NamedTuple

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))

# The same status rule and 12-month window as the command-line tool.
from swlc.assess import _state, add_months  # noqa: E402

DATA_DIR = ROOT / "examples" / "register"
# Fixed for the demo, so its answers stay the same from day to day.
AS_OF = date(2026, 10, 24)
# Rows per page of a list, so one result stays small enough for a model.
PAGE_SIZE = 25
# Stops an agent that loops. Reading all three demo lists takes 25 calls.
CALLS_PER_MINUTE = 60
LABEL = "made-up"
DEMO_LABEL = "made-up demo data"
OWN_LABEL = "your register"
# Worst first. "unknown" means the version has no end-of-life date.
STATUSES = ("past_eol", "ends_soon", "unknown", "mainstream_ended",
            "supported")

PROTOCOL_VERSIONS = ("2025-11-25", "2025-06-18", "2025-03-26", "2024-11-05")
MAX_MESSAGE_BYTES = 64 * 1024
MAX_FILE_BYTES = 10 * 1024 * 1024
MAX_NAME_CHARS = 200
MAX_PROBLEMS = 50
# These keep one reply small.
MAX_VERSIONS_PER_APPLICATION = 25
MAX_EXCEPTIONS_PER_VERSION = 10
MAX_REVIEWS_PER_APPLICATION = 100
PARSE_ERROR, INVALID_REQUEST, METHOD_NOT_FOUND = -32700, -32600, -32601
INVALID_PARAMS, INTERNAL_ERROR = -32602, -32603

COLUMNS = {
    "owners": ("owner_id", "team_name"),
    "applications": ("app_id", "app_name", "owner_id"),
    "software_versions": ("version_id", "product", "version", "publisher",
                          "support_ends", "eol_date"),
    "application_software": ("app_id", "version_id"),
    "exceptions": ("reference", "version_id", "compensating_controls",
                   "risk_owner", "approver", "requested_by", "expires_on"),
    "reviews": ("review_id", "app_id", "quarter", "completed_on",
                "reviewer_role"),
}
# Columns a file may leave out. A missing one reads as blank.
OPTIONAL = {"software_versions": ("extended_support_ends", "vendor_notice",
                                  "date_source", "date_checked")}
MAX_SOURCE_CHARS = 200
# IDs have a fixed shape, so an ID cannot carry a name out of the files.
ID_PREFIXES = {"owner_id": "OWN", "app_id": "APP", "version_id": "VER",
               "reference": "EXC", "review_id": "REV"}
KEYS = {"owners": "owner_id", "applications": "app_id",
        "software_versions": "version_id", "exceptions": "reference",
        "reviews": "review_id"}
REFERENCES = (("applications", "owner_id", "owners"),
              ("application_software", "app_id", "applications"),
              ("application_software", "version_id", "software_versions"),
              ("exceptions", "version_id", "software_versions"),
              ("reviews", "app_id", "applications"))
# Text that can be returned when names are on.
NAMES = ("team_name", "app_name", "product", "version", "publisher",
         "reviewer_role")
REQUIRED = ("team_name", "app_name", "product", "expires_on",
            "completed_on", "quarter")
DATES = ("support_ends", "eol_date", "extended_support_ends", "expires_on",
         "completed_on", "date_checked")


class Config(NamedTuple):
    folder: Path
    demo: bool
    names: bool


DEMO = Config(DATA_DIR, True, True)


class DataError(Exception):
    """The register files cannot be used."""


def today() -> date:
    return date.today()


def as_of(config: Config) -> date:
    return AS_OF if config.demo else today()


def quarter_of(day: date) -> str:
    return "%d-Q%d" % (day.year, (day.month - 1) // 3 + 1)


def _problem(column: str, value: str) -> str | None:
    """What is wrong with one cell, without saying what is in it."""
    if not value:
        return "is empty" if column in REQUIRED else None
    if column in ID_PREFIXES:
        prefix = ID_PREFIXES[column]
        if not re.fullmatch(prefix + "-[0-9]{1,8}", value):
            return "is not %s- followed by up to 8 digits" % prefix
    elif column in DATES:
        try:
            if not re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", value):
                raise ValueError
            date.fromisoformat(value)
        except ValueError:
            return "is not a date in YYYY-MM-DD form"
    elif column == "vendor_notice":
        if not re.fullmatch(r"https://[^\s]{1,290}", value):
            return "is not an https:// web address"
    elif column == "date_source":
        if len(value) > MAX_SOURCE_CHARS:
            return "is longer than %d characters" % MAX_SOURCE_CHARS
        if any(unicodedata.category(c).startswith("C") for c in value):
            return "has a line break or control character"
    elif column == "quarter":
        if not re.fullmatch(r"[0-9]{4}-Q[1-4]", value):
            return "is not in the form 2027-Q1"
    elif column in NAMES:
        if len(value) > MAX_NAME_CHARS:
            return "is longer than %d characters" % MAX_NAME_CHARS
        if any(unicodedata.category(c).startswith("C") for c in value):
            return "has a line break or control character"
    return None


def _read(path: Path) -> tuple:
    """(header, [(spreadsheet row, cells)]). The header is row 1. Rows with
    only blank cells are skipped but still counted."""
    with io.open(path, "r", encoding="utf-8-sig", newline="") as fh:
        records = list(csv.reader(fh))
    header = records[0] if records else []
    return header, [(n, cells) for n, cells in enumerate(records[1:], 2)
                    if any(c.strip() for c in cells)]


def _read_table(folder: Path, name: str, demo: bool,
                problems: list) -> list:
    """The rows of one file as dictionaries, each with its row number. A
    link is refused, so a file name here cannot lead to a file elsewhere."""
    file, required = name + ".csv", COLUMNS[name]
    columns = required + OPTIONAL.get(name, ())
    path = folder / file
    try:
        if folder.is_symlink() or path.is_symlink() or not path.is_file():
            problems.append("%s: missing, or a link" % file)
            return []
        if path.stat().st_size > MAX_FILE_BYTES:
            problems.append("%s: larger than 10 MB" % file)
            return []
        header, records = _read(path)
    # An OSError message holds the full path, so it is never shown.
    except OSError:
        problems.append("%s: cannot be read" % file)
        return []
    except (UnicodeError, csv.Error):
        problems.append("%s: not readable as UTF-8 CSV" % file)
        return []
    wanted = (("data_label",) if demo else ()) + required
    missing = [c for c in wanted if c not in header]
    if missing:
        problems += ["%s: missing column %s" % (file, c) for c in missing]
        return []
    rows = []
    for n, cells in records:
        if any(c.strip() for c in cells[len(header):]):
            problems.append("%s row %d: has more cells than the header"
                            % (file, n))
        raw = dict(zip(header, cells))
        if demo and raw.get("data_label") != LABEL:
            problems.append("%s: not labelled made up" % file)
            return []
        row = {c: raw.get(c, "").strip() for c in columns}
        for column in columns:
            wrong = _problem(column, row[column])
            if wrong:
                problems.append("%s row %d: %s %s" % (file, n, column, wrong))
        row["row"] = n
        rows.append(row)
    return rows


def _too_many(rows: list, name: str, column: str, limit: int,
              problems: list) -> None:
    seen = {}
    for row in rows:
        seen[row[column]] = seen.get(row[column], 0) + 1
        if seen[row[column]] == limit + 1:
            problems.append("%s.csv row %d: more than %d rows share this %s"
                            % (name, row["row"], limit, column))


def parse(folder: Path, demo: bool) -> tuple:
    """(tables, problems). A problem names a file, a spreadsheet row and a
    column, never the text in a cell."""
    problems = []
    tables = {name: _read_table(folder, name, demo, problems)
              for name in COLUMNS}
    if problems:
        return tables, problems
    known = {}
    for name, key in KEYS.items():
        known[name] = set()
        for row in tables[name]:
            if not row[key] or row[key] in known[name]:
                problems.append("%s.csv row %d: %s is empty or repeated"
                                % (name, row["row"], key))
            known[name].add(row[key])
    for name, column, target in REFERENCES:
        for row in tables[name]:
            blank_owner = name == "applications" and not row[column]
            if not blank_owner and row[column] not in known[target]:
                problems.append("%s.csv row %d: %s is not in %s.csv"
                                % (name, row["row"], column, target))
    for row in tables["reviews"]:
        year, quarter = row["quarter"].split("-Q")
        first_day = "%s-%02d-01" % (year, 3 * int(quarter) - 2)
        if row["completed_on"] < first_day:
            problems.append("reviews.csv row %d: completed_on is before the "
                            "quarter starts" % row["row"])
    _too_many(tables["application_software"], "application_software",
              "app_id", MAX_VERSIONS_PER_APPLICATION, problems)
    _too_many(tables["exceptions"], "exceptions", "version_id",
              MAX_EXCEPTIONS_PER_VERSION, problems)
    _too_many(tables["reviews"], "reviews", "app_id",
              MAX_REVIEWS_PER_APPLICATION, problems)
    if not tables["applications"]:
        problems.append("applications.csv: has no rows")
    return tables, problems


def load(folder: Path = DATA_DIR, demo: bool = True) -> dict:
    tables, problems = parse(folder, demo)
    if problems:
        raise DataError("%d problem(s) in the register" % len(problems))
    return tables


def check_register(folder: Path) -> tuple:
    """(ok, lines) for --check: the problems, or the row counts."""
    tables, problems = parse(folder, False)
    if problems:
        lines = problems[:MAX_PROBLEMS]
        if len(problems) > MAX_PROBLEMS:
            lines.append("and %d more" % (len(problems) - MAX_PROBLEMS))
        return False, lines
    lines = ["%s: %d" % (name, len(rows)) for name, rows in tables.items()]
    undated = sum(not r["eol_date"] for r in tables["software_versions"])
    lines.append("software versions with no eol_date: %d" % undated)
    noticed = sum(bool(r["vendor_notice"])
                  for r in tables["software_versions"])
    lines.append("software versions with a vendor notice: %d" % noticed)
    sourced = sum(bool(r["date_source"])
                  for r in tables["software_versions"])
    lines.append("software versions with a date source: %d" % sourced)
    extended = sum(bool(r["extended_support_ends"])
                   for r in tables["software_versions"])
    lines.append("software versions with an extended support date: %d"
                 % extended)
    return True, lines


# --- the register -----------------------------------------------------------

def _version(row: dict, exceptions: list, config: Config,
             day: date) -> dict:
    support, eol = (date.fromisoformat(row[c]) if row[c] else None
                    for c in ("support_ends", "eol_date"))
    return {
        "version_id": row["version_id"],
        "product": row["product"] if config.names else None,
        "version": row["version"] if config.names else None,
        "publisher": row["publisher"] if config.names else None,
        "support_ends": support.isoformat() if support else None,
        "eol_date": eol.isoformat() if eol else None,
        "status": _state(eol, support, day, add_months(day, 12))
        if eol else "unknown",
        # A date the person holds. It never changes the status.
        "extended_support_ends": row["extended_support_ends"] or None,
        "vendor_says_unsupported": bool(row["vendor_notice"]),
        # A web address is free text, so it follows the names setting.
        "vendor_notice_url": (row["vendor_notice"] or None)
        if config.names else None,
        # A source may name an internal document, so it follows the names
        # setting. The day is a date, so it is always returned.
        "date_source": (row["date_source"] or None) if config.names else None,
        "date_checked": row["date_checked"] or None,
        "exceptions": [
            {"reference": e["reference"], "expires_on": e["expires_on"],
             # Active through expires_on, as in the command-line tool.
             "expired": date.fromisoformat(e["expires_on"]) < day}
            for e in exceptions],
    }


def applications(tables: dict, config: Config = DEMO,
                 day: date = AS_OF) -> list:
    """Each application with its owner, versions and completed reviews.
    Names are left out unless the configuration includes them."""
    exceptions = {}
    for e in tables["exceptions"]:
        exceptions.setdefault(e["version_id"], []).append(e)
    owners = {r["owner_id"]: r["team_name"] for r in tables["owners"]}
    versions = {r["version_id"]: _version(r, exceptions.get(r["version_id"], []),
                                          config, day)
                for r in tables["software_versions"]}
    # Group once: a scan per application is slow at this size.
    links, reviews = {}, {}
    for link in tables["application_software"]:
        links.setdefault(link["app_id"], set()).add(link["version_id"])
    for r in tables["reviews"]:
        if date.fromisoformat(r["completed_on"]) <= day:
            reviews.setdefault(r["app_id"], []).append({
                "review_id": r["review_id"], "quarter": r["quarter"],
                "completed_on": r["completed_on"],
                "reviewer_role": r["reviewer_role"] if config.names
                else None})
    out = []
    for row in sorted(tables["applications"],
                      key=lambda r: int(r["app_id"].split("-")[1])):
        app_id, owner_id = row["app_id"], row["owner_id"] or None
        out.append({
            "app_id": app_id,
            "app_name": row["app_name"] if config.names else None,
            "owner_id": owner_id,
            "owner": owners[owner_id] if owner_id and config.names else None,
            "versions": [versions[v]
                         for v in sorted(links.get(app_id, ()))],
            "reviews": sorted(reviews.get(app_id, []),
                              key=lambda r: (r["completed_on"],
                                             r["review_id"])),
        })
    return out


def _listed(rows: list, arguments: dict, **fields) -> dict | None:
    """One page of rows; None past the last page. count is the total."""
    page = arguments.get("page", 1)
    pages = max(1, -(-len(rows) // PAGE_SIZE))
    if page > pages:
        return None
    start = (page - 1) * PAGE_SIZE
    return dict(count=len(rows), page=page, pages=pages,
                applications=rows[start:start + PAGE_SIZE], **fields)


def _head(app: dict) -> dict:
    return {k: app[k] for k in ("app_id", "app_name", "owner_id", "owner")}


def applications_past_eol(apps: list, arguments: dict,
                          day: date) -> dict | None:
    rows, undated = [], set()
    for app in apps:
        undated.update(v["version_id"] for v in app["versions"]
                       if v["eol_date"] is None)
        past = [v for v in app["versions"] if v["status"] == "past_eol"]
        if past:
            rows.append(dict(_head(app), versions=past))
    return _listed(rows, arguments,
                   versions_without_eol_date=len(undated))


def applications_vendor_unsupported(apps: list, arguments: dict,
                                    day: date) -> dict | None:
    """Applications on a version the vendor has said is unsupported,
    whether or not the vendor gave a date."""
    rows = []
    for app in apps:
        noticed = [v for v in app["versions"] if v["vendor_says_unsupported"]]
        if noticed:
            rows.append(dict(_head(app), versions=noticed))
    return _listed(rows, arguments)


def applications_without_owner(apps: list, arguments: dict,
                               day: date) -> dict | None:
    return _listed([
        {"app_id": app["app_id"], "app_name": app["app_name"],
         "worst_status": min((v["status"] for v in app["versions"]),
                             key=STATUSES.index, default="unknown")}
        for app in apps if app["owner_id"] is None], arguments)


def applications_due_for_review(apps: list, arguments: dict,
                                day: date) -> dict | None:
    """Due means no completed review in the check date's calendar
    quarter."""
    quarter = quarter_of(day)
    rows = [dict(_head(app),
                 last_review=app["reviews"][-1] if app["reviews"] else None)
            for app in apps
            if all(r["quarter"] != quarter for r in app["reviews"])]
    return _listed(rows, arguments, current_quarter=quarter)


def get_application(apps: list, arguments: dict, day: date) -> dict | None:
    for app in apps:
        if app["app_id"] == arguments["app_id"]:
            return {"application": app}
    return None


# --- tool schemas -----------------------------------------------------------

def _obj(**properties) -> dict:
    return {"type": "object", "properties": properties,
            "required": list(properties), "additionalProperties": False}


def _array(items: dict) -> dict:
    return {"type": "array", "items": items}


_TEXT = {"type": "string"}
_DATE_PATTERN = r"^\d{4}-\d{2}-\d{2}$"
_DAY = {"type": "string", "pattern": _DATE_PATTERN}
_MAYBE_DAY = {"type": ["string", "null"], "pattern": _DATE_PATTERN}
_MAYBE = {"type": ["string", "null"]}
_STATUS = {"type": "string", "enum": list(STATUSES)}
_EXCEPTION = _obj(reference=_TEXT, expires_on=_DAY,
                  expired={"type": "boolean"})
_VERSION = _obj(version_id=_TEXT, product=_MAYBE, version=_MAYBE,
                publisher=_MAYBE, support_ends=_MAYBE_DAY,
                eol_date=_MAYBE_DAY, status=_STATUS,
                extended_support_ends=_MAYBE_DAY,
                vendor_says_unsupported={"type": "boolean"},
                vendor_notice_url=_MAYBE, date_source=_MAYBE,
                date_checked=_MAYBE_DAY,
                exceptions=_array(_EXCEPTION))
_REVIEW = _obj(review_id=_TEXT, quarter=_TEXT, completed_on=_DAY,
               reviewer_role=_MAYBE)
_HEAD = {"app_id": _TEXT, "app_name": _MAYBE, "owner_id": _MAYBE,
         "owner": _MAYBE}
_COUNT = {"type": "integer"}
_PAGE = {"type": "object",
         "properties": {"page": {"type": "integer", "minimum": 1}},
         "required": [], "additionalProperties": False}
_APP_ID_SCHEMA = _obj(app_id={"type": "string",
                              "pattern": r"^APP-[0-9]{1,8}$"})


def tools(config: Config = DEMO) -> list:
    if config.demo:
        note = "The data is made up. Read-only."
        day = "on %s" % AS_OF.isoformat()
        quarter = quarter_of(AS_OF)
    else:
        note = "Reads the user's own register. Read-only."
        if not config.names:
            note = ("Names are hidden; rows carry IDs, which the user can "
                    "look up in their own files. Read-only.")
        day, quarter = "today", "the current quarter"
    common = {
        "as_of": _DAY,
        "data_label": {"type": "string", "enum": [
            DEMO_LABEL if config.demo else OWN_LABEL]},
        "names_included": {"type": "boolean"},
    }

    def output(**properties) -> dict:
        return _obj(**dict(common, **properties))

    def listing(**properties) -> dict:
        return output(count=_COUNT, page=_COUNT, pages=_COUNT, **properties)

    def tool(name, title, description, schema, inputs=_PAGE) -> dict:
        return {
            "name": name,
            "title": title,
            "description": description + " " + note,
            "inputSchema": inputs,
            "outputSchema": schema,
            "annotations": {"readOnlyHint": True, "openWorldHint": False},
        }

    return [
        tool("applications_past_eol", "Applications past end of life",
             "Which applications run software past end of life %s, with "
             "any exception. count is the total; ask for further pages with "
             "page. versions_without_eol_date counts versions in use whose "
             "status is unknown." % day,
             listing(versions_without_eol_date=_COUNT,
                     applications=_array(_obj(
                         versions=_array(_VERSION), **_HEAD)))),
        tool("applications_without_owner", "Applications with no owner",
             "Which applications have no owner, with the worst lifecycle "
             "status of the software each runs. count is the total; further "
             "pages with page.",
             listing(applications=_array(_obj(
                 app_id=_TEXT, app_name=_MAYBE, worst_status=_STATUS)))),
        tool("applications_due_for_review", "Applications due for review",
             "Which applications have no completed review in %s. count is "
             "the total; further pages with page." % quarter,
             listing(current_quarter=_TEXT, applications=_array(_obj(
                 last_review=dict(_REVIEW, type=["object", "null"]),
                 **_HEAD)))),
        tool("get_application", "One application",
             "One application by ID such as APP-0003: owner, software "
             "versions, lifecycle status, exceptions and reviews.",
             output(application=_obj(
                 versions=_array(_VERSION), reviews=_array(_REVIEW),
                 **_HEAD)),
             _APP_ID_SCHEMA),
        tool("applications_vendor_unsupported",
             "Applications on versions the vendor calls unsupported",
             "Which applications run a version that its vendor says is no "
             "longer supported, in a published notice. This needs no date, "
             "so such a version can still have the status unknown. count is "
             "the total; further pages with page.",
             listing(applications=_array(_obj(
                 versions=_array(_VERSION), **_HEAD)))),
    ]


TOOLS = tools()

HANDLERS = {f.__name__: f for f in (
    applications_past_eol, applications_without_owner,
    applications_due_for_review, get_application,
    applications_vendor_unsupported)}
_APP_ID = re.compile(r"APP-[0-9]{1,8}")


def _refuse(text: str) -> dict:
    return {"content": [{"type": "text", "text": text}], "isError": True}


def call_tool(name: str, arguments, config: Config = DEMO) -> dict:
    """Run one tool. Every failure is a result with isError true and a
    fixed message, which never repeats what the caller sent."""
    if name == "get_application":
        value = arguments.get("app_id") if isinstance(arguments, dict) \
            else None
        if not isinstance(value, str) or set(arguments) != {"app_id"} \
                or not _APP_ID.fullmatch(value):
            return _refuse("this tool takes exactly one argument, app_id, "
                           "such as APP-0003")
    else:
        page = arguments.get("page", 1) if isinstance(arguments, dict) \
            else None
        if type(page) is not int or page < 1 or set(arguments) - {"page"}:
            return _refuse("this tool takes one optional argument, page, a "
                           "whole number from 1")
    try:
        day = as_of(config)
        tables = load(config.folder, config.demo)
        result = HANDLERS[name](applications(tables, config, day),
                                arguments, day)
    except (DataError, OSError, ValueError, KeyError, csv.Error):
        log("the register could not be read")
        if config.demo:
            return _refuse("the demo data could not be read; recreate it "
                           "with examples/generate_register.py")
        return _refuse("the register has a problem; the person who set up "
                       "this server can run it with --check to list it")
    if result is None:
        return _refuse("no application has that ID" if name == "get_application"
                       else "there is no such page; page 1 gives the number "
                       "of pages")
    result = dict({"as_of": day.isoformat(),
                   "data_label": DEMO_LABEL if config.demo else OWN_LABEL,
                   "names_included": config.names}, **result)
    return {
        "content": [{"type": "text", "text": json.dumps(result)}],
        "structuredContent": result,
        "isError": False,
    }


# --- JSON-RPC over stdio ----------------------------------------------------

def log(message: str) -> None:
    print("swlc_register_mcp: %s" % message, file=sys.stderr, flush=True)


class RpcError(Exception):
    def __init__(self, code: int, message: str):
        super().__init__(message)
        self.code, self.message = code, message


def server_version() -> str:
    try:
        text = (ROOT / "VERSION").read_text(encoding="utf-8").strip()
    except OSError:
        return "0"
    return text if re.fullmatch(r"[0-9A-Za-z.+-]{1,40}", text) else "0"


def handle_initialize(params: dict, config: Config) -> dict:
    asked = params.get("protocolVersion")
    return {
        "protocolVersion": asked if asked in PROTOCOL_VERSIONS
        else PROTOCOL_VERSIONS[0],
        "capabilities": {"tools": {"listChanged": False}},
        "serverInfo": {"name": "software-lifecycle-register",
                       "title": "Demo application register (made-up data)"
                       if config.demo else "Application register",
                       "version": server_version()},
        "instructions": instructions(config),
    }


def instructions(config: Config) -> str:
    if config.demo:
        return ("A demo application register built from made-up data. Four "
                "read-only tools. Status and review answers use the fixed "
                "check date %s." % AS_OF.isoformat())
    text = ("The user's application register. Four read-only tools. Status "
            "and review answers use today's date.")
    if not config.names:
        text += (" Names are hidden and come back as null. Refer to rows by "
                 "their IDs.")
    return text


def over_limit(state: dict) -> bool:
    """True when CALLS_PER_MINUTE calls ran in the last 60 seconds. A
    call that is let through is counted; a refused one is not."""
    now = time.monotonic()
    calls = [t for t in state.get("calls", []) if now - t < 60]
    over = len(calls) >= CALLS_PER_MINUTE
    state["calls"] = calls if over else calls + [now]
    return over


def handle_call(params: dict, state: dict) -> dict:
    name = params.get("name")
    if not isinstance(name, str) or name not in HANDLERS:
        raise RpcError(INVALID_PARAMS, "Unknown tool")
    if over_limit(state):
        return _refuse("the limit is %d calls a minute; wait, then try "
                       "again" % CALLS_PER_MINUTE)
    return call_tool(name, params.get("arguments", {}),
                     state.get("config", DEMO))


def error_reply(rid, code: int, message: str) -> dict:
    return {"jsonrpc": "2.0", "id": rid,
            "error": {"code": code, "message": message}}


def dispatch(msg, state: dict) -> dict | None:
    """Return the reply for one parsed message, or None for no reply."""
    if not isinstance(msg, dict):
        return error_reply(None, INVALID_REQUEST, "Invalid Request")
    if "method" not in msg:
        return None  # a response from the client
    rid = msg.get("id")
    id_ok = isinstance(rid, (str, int)) and not isinstance(rid, bool)
    method = msg.get("method")
    if msg.get("jsonrpc") != "2.0" or not isinstance(method, str) \
            or ("id" in msg and not id_ok):
        return error_reply(rid if id_ok else None, INVALID_REQUEST,
                           "Invalid Request")
    if "id" not in msg:
        return None  # notifications get no reply
    params = msg.get("params", {})
    if not isinstance(params, dict):
        return error_reply(rid, INVALID_PARAMS, "Invalid params")
    try:
        if method == "initialize":
            result = handle_initialize(params,
                                       state.get("config", DEMO))
            state["initialized"] = True
        elif method == "ping":
            result = {}
        elif method == "tools/list":
            result = {"tools": tools(state.get("config", DEMO))}
        elif method == "tools/call":
            if not state.get("initialized"):
                raise RpcError(INVALID_REQUEST, "Server not initialized")
            result = handle_call(params, state)
        else:
            raise RpcError(METHOD_NOT_FOUND, "Method not found")
    except RpcError as exc:
        return error_reply(rid, exc.code, exc.message)
    except Exception as exc:  # never a traceback, never on stdout
        log("internal error: %s" % type(exc).__name__)
        return error_reply(rid, INTERNAL_ERROR, "Internal error")
    return {"jsonrpc": "2.0", "id": rid, "result": result}


def serve(stdin, stdout, config: Config = DEMO) -> None:
    """Read one message per line from stdin (bytes); write one per line."""
    state = {"initialized": False, "config": config}
    while True:
        raw = stdin.readline(MAX_MESSAGE_BYTES + 1)
        if not raw:
            return
        if len(raw) > MAX_MESSAGE_BYTES and not raw.endswith(b"\n"):
            while True:  # drop the rest of the over-long line
                more = stdin.readline(MAX_MESSAGE_BYTES)
                if not more or more.endswith(b"\n"):
                    break
            reply = error_reply(None, INVALID_REQUEST, "Message too large")
        elif not raw.strip():
            continue
        else:
            try:
                reply = dispatch(json.loads(raw.decode("utf-8")), state)
            except (ValueError, RecursionError):
                reply = error_reply(None, PARSE_ERROR, "Parse error")
        if reply is not None:
            stdout.write(json.dumps(reply, separators=(",", ":"))
                         .encode("ascii") + b"\n")
            stdout.flush()


def parse_args(argv: list) -> tuple:
    """(configuration, whether to check and exit)."""
    parser = argparse.ArgumentParser(
        prog="swlc_register_mcp.py", allow_abbrev=False,
        description="A read-only MCP server over an application register.")
    parser.add_argument("--register", metavar="FOLDER",
                        help="full path to your six CSV files; without it "
                        "the made-up demo is served")
    parser.add_argument("--include-names", action="store_true",
                        help="also return application, team and software "
                        "names, which then reach the AI provider")
    parser.add_argument("--check", action="store_true",
                        help="list problems in your files, then exit")
    args = parser.parse_args(argv)
    if args.register is None:
        if args.include_names or args.check:
            parser.error("--include-names and --check need --register")
        return DEMO, False
    folder = Path(args.register).expanduser()
    if not folder.is_absolute():
        parser.error("--register needs the full path to the folder")
    return Config(folder, False, args.include_names), args.check


def main() -> int:
    config, checking = parse_args(sys.argv[1:])
    if checking:
        ok, lines = check_register(config.folder)
        print("\n".join(lines))
        return 0 if ok else 1
    stdin, stdout = sys.stdin.buffer, sys.stdout.buffer
    # Anything printed by mistake goes to stderr, never into the protocol.
    sys.stdout = sys.stderr
    log("started; " + ("demo data" if config.demo else "your register, "
        + ("with names" if config.names else "IDs only")))
    try:
        serve(stdin, stdout, config)
    except (KeyboardInterrupt, BrokenPipeError):
        pass
    return 0


if __name__ == "__main__":
    sys.exit(main())
