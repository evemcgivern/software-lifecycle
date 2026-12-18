"""The demo application register: made-up data, read-only MCP server."""
from __future__ import annotations

import ast
import csv
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from datetime import date
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import swlc_register_mcp as server  # noqa: E402

DATA = ROOT / "examples" / "register"
GENERATOR = ROOT / "examples" / "generate_register.py"
TABLES = {
    "owners": ["data_label", "owner_id", "team_name"],
    "applications": ["data_label", "app_id", "app_name", "owner_id"],
    "software_versions": ["data_label", "version_id", "product", "version",
                          "publisher", "support_ends", "eol_date", "date_source",
                          "date_checked"],
    "application_software": ["data_label", "app_id", "version_id"],
    "exceptions": ["data_label", "reference", "version_id",
                   "compensating_controls", "risk_owner", "approver",
                   "requested_by", "expires_on"],
    "reviews": ["data_label", "review_id", "app_id", "quarter",
                "completed_on", "reviewer_role"],
}
TOOLS = ["applications_past_eol", "applications_without_owner",
         "applications_due_for_review", "get_application",
         "applications_vendor_unsupported"]


def table(name: str) -> list:
    with open(DATA / (name + ".csv"), newline="", encoding="utf-8") as fh:
        return list(csv.DictReader(fh))


def call(name: str, arguments=None) -> dict:
    return server.call_tool(name, {} if arguments is None else arguments)


def answer(name: str, arguments=None) -> dict:
    result = call(name, arguments)
    assert result["isError"] is False, result
    return result["structuredContent"]


def every(name: str) -> list:
    """All rows of a list tool, page by page."""
    first = answer(name)
    rows = list(first["applications"])
    for page in range(2, first["pages"] + 1):
        rows += answer(name, {"page": page})["applications"]
    return rows


def ids(name: str) -> list:
    return [a["app_id"] for a in every(name)]


def planted(name: str) -> list:
    """The hand-written applications, APP-0001 to APP-0010."""
    return [i for i in ids(name) if i <= "APP-0010"]


def app(n: int) -> str:
    return "APP-%04d" % n


def check(value, schema, where="$") -> None:
    """Enough of JSON Schema for the schemas this server declares."""
    kinds = schema.get("type")
    if kinds is not None:
        kinds = kinds if isinstance(kinds, list) else [kinds]
        types = {"object": dict, "array": list, "string": str,
                 "integer": int, "boolean": bool, "null": type(None)}
        assert any(isinstance(value, types[k]) for k in kinds), \
            "%s: %r is not %s" % (where, value, kinds)
    if "enum" in schema:
        assert value in schema["enum"], "%s: %r" % (where, value)
    if "pattern" in schema and isinstance(value, str):
        assert re.search(schema["pattern"], value), "%s: %r" % (where, value)
    if isinstance(value, dict) and "properties" in schema:
        assert schema.get("additionalProperties") is False, where
        assert set(schema.get("required", [])) == set(schema["properties"]), \
            where
        assert set(value) == set(schema["properties"]), \
            "%s: keys %s" % (where, sorted(value))
        for key, item in value.items():
            check(item, schema["properties"][key], where + "." + key)
    if isinstance(value, list):
        for n, item in enumerate(value):
            check(item, schema["items"], "%s[%d]" % (where, n))


class DataTests(unittest.TestCase):
    def test_tables_have_the_documented_columns_and_label(self):
        self.assertEqual(sorted(p.stem for p in DATA.glob("*.csv")),
                         sorted(TABLES))
        for name, columns in TABLES.items():
            with open(DATA / (name + ".csv"), newline="",
                      encoding="utf-8") as fh:
                self.assertEqual(next(csv.reader(fh)), columns, name)
            rows = table(name)
            self.assertTrue(rows, name)
            for row in rows:
                self.assertEqual(row["data_label"], "made-up", name)

    def test_keys_are_unique_and_references_resolve(self):
        keys = {}
        for name, key in (("owners", "owner_id"), ("applications", "app_id"),
                          ("software_versions", "version_id"),
                          ("exceptions", "reference"),
                          ("reviews", "review_id")):
            values = [r[key] for r in table(name)]
            self.assertEqual(len(values), len(set(values)), name)
            keys[key] = set(values)
        for row in table("applications"):
            if row["owner_id"]:
                self.assertIn(row["owner_id"], keys["owner_id"])
        links = table("application_software")
        for row in links:
            self.assertIn(row["app_id"], keys["app_id"])
            self.assertIn(row["version_id"], keys["version_id"])
        self.assertEqual({r["app_id"] for r in links}, keys["app_id"])
        for row in table("exceptions"):
            self.assertIn(row["version_id"], keys["version_id"])
        for row in table("reviews"):
            self.assertIn(row["app_id"], keys["app_id"])
            done = date.fromisoformat(row["completed_on"])
            self.assertEqual(
                row["quarter"],
                "%d-Q%d" % (done.year, (done.month - 1) // 3 + 1))

    def test_generator_reproduces_the_committed_files(self):
        with tempfile.TemporaryDirectory() as tmp:
            subprocess.run([sys.executable, "-B", str(GENERATOR),
                            "--out", tmp], check=True, capture_output=True)
            for name in TABLES:
                self.assertEqual(
                    (Path(tmp) / (name + ".csv")).read_bytes(),
                    (DATA / (name + ".csv")).read_bytes(), name)


class AnswerTests(unittest.TestCase):
    """The planted cases, at the fixed check date 2026-10-24."""

    def test_past_end_of_life(self):
        out = answer("applications_past_eol")
        self.assertEqual(out["as_of"], "2026-10-24")
        self.assertEqual(out["data_label"], "made-up demo data")
        self.assertEqual(planted("applications_past_eol"),
                         ["APP-0001", "APP-0003", "APP-0005", "APP-0007",
                          "APP-0009"])
        by_id = {a["app_id"]: a for a in every("applications_past_eol")}
        active = by_id["APP-0003"]["versions"][0]["exceptions"]
        self.assertEqual(active, [{"reference": "EXC-0001",
                                   "expires_on": "2027-03-31",
                                   "expired": False}])
        expired = by_id["APP-0005"]["versions"][0]["exceptions"]
        self.assertEqual(expired[0]["expired"], True)
        # End of life on the check date counts as past.
        self.assertIn("2026-10-24", [v["eol_date"] for v in
                                     by_id["APP-0009"]["versions"]])

    def test_without_owner(self):
        self.assertEqual([(a["app_id"], a["worst_status"])
                          for a in every("applications_without_owner")
                          if a["app_id"] <= "APP-0010"],
                         [("APP-0007", "past_eol"),
                          ("APP-0010", "supported")])

    def test_due_for_review(self):
        out = answer("applications_due_for_review")
        self.assertEqual(out["current_quarter"], "2026-Q4")
        self.assertEqual(planted("applications_due_for_review"),
                         ["APP-0002", "APP-0005", "APP-0007", "APP-0009",
                          "APP-0010"])
        by_id = {a["app_id"]: a
                 for a in every("applications_due_for_review")}
        self.assertIsNone(by_id["APP-0007"]["last_review"])
        self.assertEqual(by_id["APP-0002"]["last_review"]["quarter"],
                         "2026-Q3")

    def test_one_application(self):
        app = answer("get_application",
                     {"app_id": "APP-0002"})["application"]
        self.assertEqual(app["app_id"], "APP-0002")
        self.assertEqual(sorted(v["status"] for v in app["versions"]),
                         ["ends_soon", "mainstream_ended"])

    def test_every_answer_matches_its_output_schema(self):
        schemas = {t["name"]: t["outputSchema"] for t in server.TOOLS}
        for name in TOOLS[:3]:
            check(answer(name), schemas[name])
        for name in TOOLS[:3]:
            last = answer(name)["pages"]
            check(answer(name, {"page": last}), schemas[name])
        for n in list(range(1, 11)) + [1000]:
            check(answer("get_application", {"app_id": app(n)}),
                  schemas["get_application"])

    def test_text_content_is_the_structured_answer(self):
        result = call("applications_without_owner")
        self.assertEqual(json.loads(result["content"][0]["text"]),
                         result["structuredContent"])


class DocTests(unittest.TestCase):
    def test_the_documented_answers_are_the_real_ones(self):
        doc = (ROOT / "docs" / "register.md").read_text(encoding="utf-8")
        for name in TOOLS[:3]:
            section = doc.split("Tool: `%s`" % name, 1)[1].split("\n## ", 1)[0]
            rows = re.findall(r"^\| (APP-\d{4}) ", section, re.MULTILINE)
            self.assertEqual(rows, ids(name)[:5], name)
            self.assertIn("**%d applications**" % answer(name)["count"],
                          section, name)


class SizeTests(unittest.TestCase):
    def test_there_are_a_thousand_applications(self):
        self.assertEqual([r["app_id"] for r in table("applications")],
                         [app(n) for n in range(1, 1001)])
        names = [r["app_name"] for r in table("applications")]
        self.assertEqual(len(names), len(set(names)))

    def test_list_answers_come_in_pages_of_25(self):
        for name in TOOLS[:3]:
            first = answer(name)
            total = first["count"]
            self.assertEqual(first["page"], 1)
            self.assertEqual(first["pages"], -(-total // 25), name)
            found = ids(name)
            self.assertEqual(len(found), total, name)
            self.assertEqual(found, sorted(set(found)), name)
            self.assertLessEqual(len(first["applications"]), 25)
            # Small enough to hand to a model in one result.
            self.assertLess(len(call(name)["content"][0]["text"]), 20000)

    def test_each_list_is_neither_empty_nor_nearly_everything(self):
        for name in TOOLS[:3]:
            self.assertGreater(answer(name)["count"], 25, name)
            self.assertLess(answer(name)["count"], 600, name)


class RefusalTests(unittest.TestCase):
    def test_tools_are_read_only_and_take_no_path(self):
        self.assertEqual([t["name"] for t in server.TOOLS], TOOLS)
        for tool in server.TOOLS:
            schema = tool["inputSchema"]
            self.assertIs(schema["additionalProperties"], False)
            one = tool["name"] == "get_application"
            self.assertEqual(list(schema["properties"]),
                             ["app_id"] if one else ["page"])
            self.assertEqual(schema["required"], ["app_id"] if one else [])
            self.assertIs(tool["annotations"]["readOnlyHint"], True)
            self.assertIs(tool["annotations"]["openWorldHint"], False)

    def test_extra_or_bad_arguments_are_refused_without_echo(self):
        cases = [("applications_past_eol", {"path": "/etc/passwd"}),
                 ("applications_past_eol", {"page": 0}),
                 ("applications_past_eol", {"page": "1"}),
                 ("applications_past_eol", {"page": True}),
                 ("applications_past_eol", {"page": 9999}),
                 ("applications_past_eol", {"page": 1, "path": "x"}),
                 ("applications_past_eol", {"as_of": "2030-01-01"}),
                 ("applications_past_eol", None),
                 ("get_application", {}),
                 ("get_application", {"app_id": "../../secret"}),
                 ("get_application", {"app_id": "APP-0001\n"}),
                 ("get_application", {"app_id": 1}),
                 ("get_application", {"app_id": "APP-9999"}),
                 ("get_application", {"app_id": "APP-0001", "path": "x"})]
        for name, arguments in cases:
            result = server.call_tool(name, arguments)
            self.assertIs(result["isError"], True, arguments)
            self.assertNotIn("structuredContent", result)
            for bad in ("passwd", "secret", "9999", "2030"):
                self.assertNotIn(bad, result["content"][0]["text"])

    def test_data_without_the_made_up_label_is_refused(self):
        with tempfile.TemporaryDirectory() as tmp:
            copy = Path(tmp) / "register"
            shutil.copytree(DATA, copy)
            target = copy / "applications.csv"
            target.write_bytes(
                target.read_bytes().replace(b"made-up", b"real", 1))
            with self.assertRaises(server.DataError):
                server.load(copy)

    @unittest.skipIf(os.name == "nt", "symlinks need rights on Windows")
    def test_a_linked_data_file_is_refused(self):
        with tempfile.TemporaryDirectory() as tmp:
            copy = Path(tmp) / "register"
            shutil.copytree(DATA, copy)
            (copy / "owners.csv").unlink()
            (copy / "owners.csv").symlink_to(DATA / "owners.csv")
            with self.assertRaises(server.DataError):
                server.load(copy)


class ProtocolTests(unittest.TestCase):
    def test_initialize_list_and_call(self):
        state = {}
        early = server.dispatch(
            {"jsonrpc": "2.0", "id": 0, "method": "tools/call",
             "params": {"name": "applications_past_eol"}}, state)
        self.assertIn("error", early)
        hello = server.dispatch(
            {"jsonrpc": "2.0", "id": 1, "method": "initialize",
             "params": {"protocolVersion": "2025-06-18"}}, state)["result"]
        self.assertEqual(hello["protocolVersion"], "2025-06-18")
        self.assertIn("made-up", hello["instructions"])
        listed = server.dispatch(
            {"jsonrpc": "2.0", "id": 2, "method": "tools/list"}, state)
        self.assertEqual(len(listed["result"]["tools"]), 5)
        unknown = server.dispatch(
            {"jsonrpc": "2.0", "id": 3, "method": "tools/call",
             "params": {"name": "delete_everything"}}, state)
        self.assertEqual(unknown["error"]["code"], -32602)


class RateLimitTests(unittest.TestCase):
    def send(self, state, clock):
        with mock.patch.object(server.time, "monotonic", return_value=clock):
            return server.dispatch(
                {"jsonrpc": "2.0", "id": 1, "method": "tools/call",
                 "params": {"name": "applications_without_owner"}},
                state)["result"]

    def test_the_61st_call_in_a_minute_is_refused(self):
        state = {"initialized": True}
        for n in range(60):
            self.assertIs(self.send(state, 100 + n * 0.5)["isError"], False)
        refused = self.send(state, 131)
        self.assertIs(refused["isError"], True)
        self.assertIn("60 calls a minute", refused["content"][0]["text"])
        self.assertNotIn("structuredContent", refused)
        # The first call leaves the window a minute after it was made. A
        # refused call never counted.
        self.assertIs(self.send(state, 160)["isError"], False)
        self.assertIs(self.send(state, 160.1)["isError"], True)


# Runs the server under an audit hook that records any network call,
# started process or file opened for writing, then prints what it saw.
AUDITED = r"""
import io, json, os, runpy, sys
seen = []
def hook(event, args):
    if event.split(".")[0] in ("socket", "subprocess") or event in (
            "os.system", "os.exec", "os.posix_spawn", "os.spawn",
            "os.remove", "os.rename", "os.mkdir", "os.rmdir"):
        seen.append(event)
    if event == "open":
        mode, flags = args[1], args[2]
        writing = os.O_WRONLY | os.O_RDWR | os.O_CREAT | os.O_APPEND
        if (mode and set(mode) & set("wax+")) or (flags or 0) & writing:
            seen.append("write " + str(args[0]))
sys.addaudithook(hook)
# Run the file as a client does, as a script rather than an import.
server = runpy.run_path(os.path.join(sys.argv[1], "swlc_register_mcp.py"),
                        run_name="audited")
out = io.BytesIO()
config = (server["parse_args"](["--register", sys.argv[2]])[0]
          if len(sys.argv) > 2 else server["DEMO"])
server["serve"](io.BytesIO(sys.stdin.buffer.read()), out, config)
sys.stdout.write(json.dumps({"seen": seen,
                             "replies": out.getvalue().decode()}))
"""


class SafetyTests(unittest.TestCase):
    def test_no_network_process_or_write_while_serving(self):
        messages = [{"jsonrpc": "2.0", "id": 1, "method": "initialize",
                     "params": {}}]
        for n, name in enumerate(TOOLS, 2):
            args = {"app_id": "APP-0001"} if name == "get_application" else {}
            messages.append({"jsonrpc": "2.0", "id": n,
                             "method": "tools/call",
                             "params": {"name": name, "arguments": args}})
        stdin = "".join(json.dumps(m) + "\n" for m in messages)
        with tempfile.TemporaryDirectory() as tmp:
            # A clean copy, so a written bytecode cache would show.
            copy = Path(tmp) / "repo"
            shutil.copytree(ROOT / "swlc", copy / "swlc",
                            ignore=shutil.ignore_patterns("__pycache__"))
            shutil.copytree(DATA, copy / "examples" / "register")
            for name in ("swlc_register_mcp.py", "VERSION"):
                shutil.copy(ROOT / name, copy / name)
            env = {k: v for k, v in os.environ.items()
                   if not k.startswith("PYTHON")}
            run = subprocess.run(
                [sys.executable, "-c", AUDITED, str(copy)],
                input=stdin, capture_output=True, text=True, env=env,
                check=True)
            report = json.loads(run.stdout)
            self.assertEqual(report["seen"], [])
            self.assertEqual(list(copy.rglob("__pycache__")), [])
        replies = [json.loads(x) for x in report["replies"].splitlines()]
        self.assertEqual(len(replies), 6)
        for reply in replies[1:]:
            self.assertIs(reply["result"]["isError"], False)

    def test_the_same_holds_for_your_own_register(self):
        messages = [{"jsonrpc": "2.0", "id": 1, "method": "initialize",
                     "params": {}},
                    {"jsonrpc": "2.0", "id": 2, "method": "tools/call",
                     "params": {"name": "applications_past_eol"}}]
        stdin = "".join(json.dumps(m) + "\n" for m in messages)
        with tempfile.TemporaryDirectory() as tmp:
            mine = Path(tmp).resolve() / "mine"
            shutil.copytree(ROOT / "templates" / "register", mine)
            with open(mine / "applications.csv", "a",
                      encoding="utf-8") as fh:
                fh.write("APP-1,First,\n")
            run = subprocess.run(
                [sys.executable, "-B", "-c", AUDITED, str(ROOT), str(mine)],
                input=stdin, capture_output=True, text=True, check=True)
        report = json.loads(run.stdout)
        self.assertEqual(report["seen"], [])
        reply = json.loads(report["replies"].splitlines()[1])
        self.assertIs(reply["result"]["isError"], False, reply)

    def test_server_imports_no_network_or_process_library(self):
        tree = ast.parse((ROOT / "swlc_register_mcp.py")
                         .read_text(encoding="utf-8"))
        banned = {"urllib", "http", "socket", "ssl", "ftplib", "smtplib",
                  "requests", "subprocess", "multiprocessing", "swlc_mcp"}
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                names = [a.name for a in node.names]
            elif isinstance(node, ast.ImportFrom):
                names = [node.module or ""]
            else:
                continue
            for name in names:
                self.assertNotIn(name.split(".")[0], banned)


if __name__ == "__main__":
    unittest.main()
