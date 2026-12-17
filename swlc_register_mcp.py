#!/usr/bin/env python3
"""A read-only MCP server over the made-up demo register (stdio transport).

Run it as `python3 swlc_register_mcp.py` (on Windows, `py -3
swlc_register_mcp.py`). An MCP client starts it and talks JSON-RPC over
stdin and stdout, one message per line.

It is a demo and is separate from swlc_mcp.py, which returns counts only for
real inventories. This server returns names and rows, so it reads only the
made-up files in examples/register/. It takes no path from the caller,
writes no file and uses no network. Standard library only. Logs go to
stderr; stdout carries only messages.
"""
from __future__ import annotations

import sys

# Run as a program, the imports below must not write a bytecode cache.
if __name__ != "swlc_register_mcp":
    sys.dont_write_bytecode = True

import csv
import io
import json
import re
import time
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))

# The same status rule and 12-month window as the command-line tool.
from swlc.assess import _state, add_months  # noqa: E402

DATA_DIR = ROOT / "examples" / "register"
# Fixed, so every answer stays the same from one day to the next.
AS_OF = date(2026, 10, 24)
WINDOW_END = add_months(AS_OF, 12)
QUARTER = "%d-Q%d" % (AS_OF.year, (AS_OF.month - 1) // 3 + 1)
# Rows per page of a list, so one result stays small enough for a model.
PAGE_SIZE = 25
# Stops an agent that loops. Reading all three lists takes 25 calls.
CALLS_PER_MINUTE = 60
LABEL = "made-up"
DATA_LABEL = "made-up demo data"
# Worst first.
STATUSES = ("past_eol", "ends_soon", "mainstream_ended", "supported")

PROTOCOL_VERSIONS = ("2025-11-25", "2025-06-18", "2025-03-26", "2024-11-05")
MAX_MESSAGE_BYTES = 64 * 1024
PARSE_ERROR, INVALID_REQUEST, METHOD_NOT_FOUND = -32700, -32600, -32601
INVALID_PARAMS, INTERNAL_ERROR = -32602, -32603

TABLE_NAMES = ("owners", "applications", "software_versions",
               "application_software", "exceptions", "reviews")


class DataError(Exception):
    """The demo files are missing, linked or not labelled made up."""


def load(folder: Path = DATA_DIR) -> dict:
    """Read the six tables. A link is refused, so a file name here cannot
    lead to a file elsewhere. A row not labelled made up is refused."""
    tables = {}
    for name in TABLE_NAMES:
        path = folder / (name + ".csv")
        if folder.is_symlink() or path.is_symlink() or not path.is_file():
            raise DataError("%s.csv is missing or is a link" % name)
        with io.open(path, "r", encoding="utf-8", newline="") as fh:
            rows = list(csv.DictReader(fh))
        if not rows or any(r.get("data_label") != LABEL for r in rows):
            raise DataError("%s.csv is not labelled made up" % name)
        tables[name] = rows
    return tables


# --- the register -----------------------------------------------------------

def _version(row: dict, exceptions: list) -> dict:
    support = date.fromisoformat(row["support_ends"])
    eol = date.fromisoformat(row["eol_date"])
    return {
        "version_id": row["version_id"],
        "product": row["product"],
        "version": row["version"],
        "publisher": row["publisher"],
        "support_ends": row["support_ends"],
        "eol_date": row["eol_date"],
        "status": _state(eol, support, AS_OF, WINDOW_END),
        "exceptions": [
            {"reference": e["reference"], "expires_on": e["expires_on"],
             # Active through expires_on, as in the command-line tool.
             "expired": date.fromisoformat(e["expires_on"]) < AS_OF}
            for e in exceptions if e["version_id"] == row["version_id"]],
    }


def applications(tables: dict) -> list:
    """Each application with its owner, versions and completed reviews."""
    owners = {r["owner_id"]: r["team_name"] for r in tables["owners"]}
    versions = {r["version_id"]: _version(r, tables["exceptions"])
                for r in tables["software_versions"]}
    links, reviews = {}, {}
    for link in tables["application_software"]:
        links.setdefault(link["app_id"], []).append(versions[link["version_id"]])
    for r in tables["reviews"]:
        if date.fromisoformat(r["completed_on"]) <= AS_OF:
            reviews.setdefault(r["app_id"], []).append(
                {k: r[k] for k in ("review_id", "quarter", "completed_on",
                                   "reviewer_role")})
    out = []
    for row in sorted(tables["applications"], key=lambda r: r["app_id"]):
        app_id = row["app_id"]
        out.append({
            "app_id": app_id,
            "app_name": row["app_name"],
            "owner": owners[row["owner_id"]] if row["owner_id"] else None,
            "versions": sorted(links.get(app_id, []),
                               key=lambda v: v["version_id"]),
            "reviews": sorted(reviews.get(app_id, []),
                              key=lambda r: (r["completed_on"],
                                             r["review_id"])),
        })
    return out


def _answer(**fields) -> dict:
    return dict({"as_of": AS_OF.isoformat(), "data_label": DATA_LABEL},
                **fields)


def _listed(rows: list, arguments: dict, **fields) -> dict | None:
    """One page of rows; None past the last page. count is the total."""
    page = arguments.get("page", 1)
    pages = max(1, -(-len(rows) // PAGE_SIZE))
    if page > pages:
        return None
    start = (page - 1) * PAGE_SIZE
    return _answer(count=len(rows), page=page, pages=pages,
                   applications=rows[start:start + PAGE_SIZE], **fields)


def _head(app: dict) -> dict:
    return {k: app[k] for k in ("app_id", "app_name", "owner")}


def applications_past_eol(apps: list, arguments: dict) -> dict | None:
    rows = []
    for app in apps:
        past = [v for v in app["versions"] if v["status"] == "past_eol"]
        if past:
            rows.append(dict(_head(app), versions=past))
    return _listed(rows, arguments)


def applications_without_owner(apps: list, arguments: dict) -> dict | None:
    return _listed([
        {"app_id": app["app_id"], "app_name": app["app_name"],
         "worst_status": min((v["status"] for v in app["versions"]),
                             key=STATUSES.index)}
        for app in apps if app["owner"] is None], arguments)


def applications_due_for_review(apps: list, arguments: dict) -> dict | None:
    """Due means no completed review in the check date's calendar
    quarter."""
    rows = [dict(_head(app),
                 last_review=app["reviews"][-1] if app["reviews"] else None)
            for app in apps
            if all(r["quarter"] != QUARTER for r in app["reviews"])]
    return _listed(rows, arguments, current_quarter=QUARTER)


def get_application(apps: list, arguments: dict) -> dict | None:
    for app in apps:
        if app["app_id"] == arguments["app_id"]:
            return _answer(application=app)
    return None


# --- tool schemas -----------------------------------------------------------

def _obj(**properties) -> dict:
    return {"type": "object", "properties": properties,
            "required": list(properties), "additionalProperties": False}


def _array(items: dict) -> dict:
    return {"type": "array", "items": items}


_TEXT = {"type": "string"}
_DAY = {"type": "string", "pattern": r"^\d{4}-\d{2}-\d{2}$"}
_OWNER = {"type": ["string", "null"]}
_STATUS = {"type": "string", "enum": list(STATUSES)}
_EXCEPTION = _obj(reference=_TEXT, expires_on=_DAY,
                  expired={"type": "boolean"})
_VERSION = _obj(version_id=_TEXT, product=_TEXT, version=_TEXT,
                publisher=_TEXT, support_ends=_DAY, eol_date=_DAY,
                status=_STATUS, exceptions=_array(_EXCEPTION))
_REVIEW = _obj(review_id=_TEXT, quarter=_TEXT, completed_on=_DAY,
               reviewer_role=_TEXT)
_COMMON = {"as_of": _DAY, "data_label": {"type": "string",
                                         "enum": [DATA_LABEL]}}
_COUNT = {"type": "integer"}


def _output(**properties) -> dict:
    return _obj(**dict(_COMMON, **properties))


def _listing(**properties) -> dict:
    return _output(count=_COUNT, page=_COUNT, pages=_COUNT, **properties)


_PAGE = {"type": "object",
         "properties": {"page": {"type": "integer", "minimum": 1}},
         "required": [], "additionalProperties": False}


def _tool(name: str, title: str, description: str, output: dict,
          inputs: dict | None = None) -> dict:
    return {
        "name": name,
        "title": title,
        "description": description + " The data is made up. Read-only.",
        "inputSchema": inputs or _PAGE,
        "outputSchema": output,
        "annotations": {"readOnlyHint": True, "openWorldHint": False},
    }


TOOLS = [
    _tool("applications_past_eol", "Applications past end of life",
          "Which applications run software past end of life on %s, with any "
          "exception. count is the total; ask for further pages with page." % AS_OF.isoformat(),
          _listing(applications=_array(_obj(
              app_id=_TEXT, app_name=_TEXT, owner=_OWNER,
              versions=_array(_VERSION))))),
    _tool("applications_without_owner", "Applications with no owner",
          "Which applications have no owner, with the worst lifecycle status "
          "of the software each runs. count is the total; further pages "
          "with page.",
          _listing(applications=_array(_obj(
              app_id=_TEXT, app_name=_TEXT, worst_status=_STATUS)))),
    _tool("applications_due_for_review", "Applications due for review",
          "Which applications have no completed review in %s. count is the "
          "total; further pages with page." % QUARTER,
          _listing(current_quarter=_TEXT,
                   applications=_array(_obj(
                      app_id=_TEXT, app_name=_TEXT, owner=_OWNER,
                      last_review=dict(_REVIEW, type=["object", "null"]))))),
    _tool("get_application", "One application",
          "One application by ID such as APP-0003: owner, software versions, "
          "lifecycle status, exceptions and reviews.",
          _output(application=_obj(
              app_id=_TEXT, app_name=_TEXT, owner=_OWNER,
              versions=_array(_VERSION), reviews=_array(_REVIEW))),
          _obj(app_id={"type": "string", "pattern": r"^APP-\d{4}$"})),
]

HANDLERS = {f.__name__: f for f in (
    applications_past_eol, applications_without_owner,
    applications_due_for_review, get_application)}
_APP_ID = re.compile(r"APP-[0-9]{4}")


def _refuse(text: str) -> dict:
    return {"content": [{"type": "text", "text": text}], "isError": True}


def call_tool(name: str, arguments) -> dict:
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
        result = HANDLERS[name](applications(load()), arguments)
    except (DataError, OSError, ValueError, KeyError, csv.Error):
        log("the demo data could not be read")
        return _refuse("the demo data could not be read; recreate it with "
                       "examples/generate_register.py")
    if result is None:
        return _refuse("no application has that ID" if name == "get_application"
                       else "there is no such page; page 1 gives the number "
                       "of pages")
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


def handle_initialize(params: dict) -> dict:
    asked = params.get("protocolVersion")
    return {
        "protocolVersion": asked if asked in PROTOCOL_VERSIONS
        else PROTOCOL_VERSIONS[0],
        "capabilities": {"tools": {"listChanged": False}},
        "serverInfo": {"name": "software-lifecycle-register",
                       "title": "Demo application register (made-up data)",
                       "version": server_version()},
        "instructions": (
            "A demo application register built from made-up data. Four "
            "read-only tools. Status and review answers use the fixed check "
            "date %s." % AS_OF.isoformat()),
    }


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
    return call_tool(name, params.get("arguments", {}))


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
            result = handle_initialize(params)
            state["initialized"] = True
        elif method == "ping":
            result = {}
        elif method == "tools/list":
            result = {"tools": TOOLS}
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


def serve(stdin, stdout) -> None:
    """Read one message per line from stdin (bytes); write one per line."""
    state = {"initialized": False}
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


def main() -> int:
    stdin, stdout = sys.stdin.buffer, sys.stdout.buffer
    # Anything printed by mistake goes to stderr, never into the protocol.
    sys.stdout = sys.stderr
    log("started; demo data only")
    try:
        serve(stdin, stdout)
    except (KeyboardInterrupt, BrokenPipeError):
        pass
    return 0


if __name__ == "__main__":
    sys.exit(main())
