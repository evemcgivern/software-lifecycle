"""The register server on a person's own register: IDs only unless they
turn names on."""
from __future__ import annotations

import contextlib
import io
import json
import shutil
import sys
import tempfile
import unittest
from datetime import date
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import swlc_register_mcp as server  # noqa: E402
from test_register import check, TOOLS  # noqa: E402

TEMPLATES = ROOT / "templates" / "register"
TODAY = date(2027, 3, 1)

# Every free-text cell holds SECRET, so a leak is easy to find.
FILES = {
    "owners": ["owner_id,team_name", "OWN-1,SECRET team"],
    "applications": ["app_id,app_name,owner_id",
                     "APP-1,SECRET payroll,OWN-1",
                     "APP-2,SECRET wiki,",
                     "APP-3,SECRET empty,OWN-1"],
    "software_versions": [
        "version_id,product,version,publisher,support_ends,eol_date",
        "VER-1,SECRET db,SECRET9,SECRET vendor,2025-01-01,2027-03-01",
        "VER-2,SECRET os,SECRET2,SECRET vendor,,",
        "VER-3,SECRET app,SECRET3,SECRET vendor,2026-01-01,"],
    "application_software": ["app_id,version_id", "APP-1,VER-1",
                             "APP-1,VER-2", "APP-2,VER-3",
                             "APP-2,VER-3"],
    "exceptions": [
        "reference,version_id,compensating_controls,risk_owner,approver,"
        "requested_by,expires_on",
        "EXC-1,VER-1,SECRET control,SECRET a,SECRET b,SECRET c,2027-12-31"],
    "reviews": ["review_id,app_id,quarter,completed_on,reviewer_role",
                "REV-1,APP-1,2027-Q1,2027-01-15,SECRET role"],
}


def register(folder: Path, encoding: str = "utf-8", **changed) -> Path:
    folder.mkdir(parents=True, exist_ok=True)
    for name, lines in dict(FILES, **changed).items():
        (folder / (name + ".csv")).write_text(
            "\n".join(lines) + "\n", encoding=encoding)
    return folder


class OwnCase(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.folder = register(Path(tmp.name).resolve() / "mine")
        patcher = mock.patch.object(server, "today", return_value=TODAY)
        patcher.start()
        self.addCleanup(patcher.stop)

    def config(self, names: bool = False):
        return server.Config(self.folder, False, names)

    def call(self, name, arguments=None, names=False):
        return server.call_tool(
            name, {} if arguments is None else arguments, self.config(names))

    def answer(self, name, arguments=None, names=False):
        result = self.call(name, arguments, names)
        self.assertIs(result["isError"], False, result)
        schema = {t["name"]: t["outputSchema"]
                  for t in server.tools(self.config(names))}[name]
        check(result["structuredContent"], schema)
        return result["structuredContent"]

    def every_answer(self, names=False):
        out = [self.answer(n, names=names) for n in TOOLS[:3]]
        out += [self.answer("get_application", {"app_id": "APP-%d" % n},
                            names) for n in (1, 2, 3)]
        return out


class IdsOnlyTests(OwnCase):
    def test_no_name_from_the_files_is_returned(self):
        for out in self.every_answer():
            self.assertNotIn("SECRET", json.dumps(out))
            self.assertIs(out["names_included"], False)
            self.assertEqual(out["data_label"], "your register")

    def test_ids_statuses_and_dates_are_returned(self):
        app = self.answer("get_application",
                          {"app_id": "APP-1"})["application"]
        self.assertEqual((app["app_id"], app["owner_id"], app["owner"],
                          app["app_name"]), ("APP-1", "OWN-1", None, None))
        self.assertEqual(
            [(v["version_id"], v["status"], v["eol_date"], v["product"])
             for v in app["versions"]],
            [("VER-1", "past_eol", "2027-03-01", None),
             ("VER-2", "unknown", None, None)])

    def test_the_tools_say_names_are_hidden(self):
        for tool in server.tools(self.config()):
            self.assertNotIn("made up", tool["description"])
            self.assertIn("Names are hidden", tool["description"])

    def test_names_come_back_when_turned_on(self):
        app = self.answer("get_application", {"app_id": "APP-1"},
                          names=True)["application"]
        self.assertEqual(app["app_name"], "SECRET payroll")
        self.assertEqual(app["owner"], "SECRET team")
        self.assertEqual(app["versions"][0]["product"], "SECRET db")
        self.assertEqual(app["reviews"][0]["reviewer_role"], "SECRET role")
        # Never returned, names on or off.
        self.assertNotIn("SECRET control", json.dumps(app))

    def test_an_id_that_is_really_a_name_is_refused(self):
        register(self.folder, applications=[
            "app_id,app_name,owner_id", "SECRET payroll,x,"])
        for names in (False, True):
            result = self.call("applications_without_owner", names=names)
            self.assertIs(result["isError"], True)
            self.assertNotIn("SECRET", json.dumps(result))


class RealDataTests(OwnCase):
    def test_status_uses_today_and_missing_dates_are_unknown(self):
        out = self.answer("applications_past_eol")
        self.assertEqual(out["as_of"], "2027-03-01")
        self.assertEqual([a["app_id"] for a in out["applications"]],
                         ["APP-1"])
        # VER-2 has no date at all. VER-3 has only an ended support date.
        self.assertEqual(out["versions_without_eol_date"], 2)
        app = self.answer("get_application",
                          {"app_id": "APP-2"})["application"]
        self.assertEqual([v["status"] for v in app["versions"]], ["unknown"])

    def test_no_owner_and_no_software(self):
        out = self.answer("applications_without_owner")
        self.assertEqual([(a["app_id"], a["worst_status"])
                          for a in out["applications"]],
                         [("APP-2", "unknown")])
        app = self.answer("get_application",
                          {"app_id": "APP-3"})["application"]
        self.assertEqual(app["versions"], [])

    def test_due_for_review_uses_the_current_quarter(self):
        out = self.answer("applications_due_for_review")
        self.assertEqual(out["current_quarter"], "2027-Q1")
        self.assertEqual([a["app_id"] for a in out["applications"]],
                         ["APP-2", "APP-3"])

    def test_header_only_files_are_fine(self):
        register(self.folder, exceptions=FILES["exceptions"][:1],
                 reviews=FILES["reviews"][:1])
        self.assertEqual(
            self.answer("applications_due_for_review")["count"], 3)

    def test_applications_are_listed_in_number_order(self):
        register(self.folder, applications=[
            FILES["applications"][0], "APP-11,x,", "APP-2,y,",
            "APP-1,z,"], application_software=FILES[
                "application_software"][:1], reviews=FILES["reviews"][:1])
        out = self.answer("applications_without_owner")
        self.assertEqual([a["app_id"] for a in out["applications"]],
                         ["APP-1", "APP-2", "APP-11"])

    def test_a_spreadsheet_byte_order_mark_is_read(self):
        register(self.folder, encoding="utf-8-sig")
        self.assertEqual(self.answer("applications_past_eol")["count"], 1)


class CheckTests(OwnCase):
    def problems(self):
        ok, lines = server.check_register(self.folder)
        return ok, "\n".join(lines)

    def test_a_good_register_passes_with_counts(self):
        ok, text = self.problems()
        self.assertIs(ok, True, text)
        self.assertIn("applications: 3", text)
        self.assertNotIn("SECRET", text)

    def test_problems_name_file_row_and_column_but_no_cell(self):
        cases = [
            ("software_versions", 1, "eol_date",
             "VER-1,SECRET,1,v,,3/1/2027"),
            ("applications", 1, "owner_id", "APP-1,SECRET,OWN-9"),
            ("applications", 1, "app_id", "SECRET,x,"),
            ("applications", 1, "app_name", "APP-1," + "SECRET" * 40 + ",")]
        for name, row, column, line in cases:
            register(self.folder, **{name: [FILES[name][0], line]})
            ok, text = self.problems()
            self.assertIs(ok, False, line)
            self.assertIn("%s.csv row %d: %s" % (name, row + 1, column), text)
            self.assertNotIn("SECRET", text)

    def test_missing_column_duplicate_id_and_missing_file(self):
        register(self.folder, owners=["owner_id", "OWN-1"])
        self.assertIn("owners.csv: missing column team_name",
                      self.problems()[1])
        register(self.folder, owners=FILES["owners"] + ["OWN-1,x"])
        self.assertIn("owners.csv row 3: owner_id", self.problems()[1])
        register(self.folder)
        (self.folder / "reviews.csv").unlink()
        self.assertIn("reviews.csv", self.problems()[1])

    def test_an_empty_applications_file_is_a_problem(self):
        register(self.folder, applications=FILES["applications"][:1])
        self.assertIs(self.problems()[0], False)

    def test_a_refused_register_answers_with_a_fixed_message(self):
        register(self.folder, applications=["app_id,app_name,owner_id",
                                            "SECRET,SECRET,SECRET"])
        result = self.call("applications_past_eol")
        self.assertIs(result["isError"], True)
        self.assertIn("--check", result["content"][0]["text"])
        self.assertNotIn("SECRET", json.dumps(result))


class MessyDataTests(OwnCase):
    def one_row(self, name, line):
        register(self.folder)
        register(self.folder, **{name: [FILES[name][0], line]})
        return server.check_register(self.folder)

    def test_links_to_rows_that_do_not_exist(self):
        for name, line, column in (
                ("applications", "APP-1,x,OWN-9", "owner_id"),
                ("application_software", "APP-1,VER-9", "version_id"),
                ("reviews", "REV-1,APP-9,2027-Q1,2027-01-01,r", "app_id")):
            ok, lines = self.one_row(name, line)
            self.assertIs(ok, False, line)
            self.assertIn("%s.csv row 2: %s" % (name, column),
                          "\n".join(lines))

    def test_blank_and_loose_dates(self):
        ok, lines = self.one_row(
            "exceptions", "EXC-1,VER-1,c,r,a,q,")
        self.assertIn("expires_on is empty", "\n".join(lines))
        # Newer Pythons read these forms. The server must not, on any.
        for loose in ("20270301", "2027-W09-1", "2027-02-30"):
            ok, lines = self.one_row(
                "software_versions", "VER-1,p,1,v,," + loose)
            self.assertIn("eol_date is not a date", "\n".join(lines))

    def test_a_loose_quarter_is_refused_not_counted_as_due(self):
        ok, lines = self.one_row(
            "reviews", "REV-1,APP-1,Q1 2027,2027-01-01,r")
        self.assertIn("quarter is not in the form", "\n".join(lines))

    def test_spaces_around_an_id_are_removed(self):
        register(self.folder, applications=[
            FILES["applications"][0], " APP-1 ,x, OWN-1 ", "APP-2,y,   ",
            "APP-3,z,OWN-1"])
        self.assertEqual(
            self.answer("applications_without_owner")["count"], 1)

    def test_a_file_in_another_encoding_is_reported(self):
        (self.folder / "owners.csv").write_bytes(
            b"owner_id,team_name\nOWN-1,SECRET caf\xe9\n")
        ok, lines = server.check_register(self.folder)
        self.assertIn("owners.csv: not readable as UTF-8", "\n".join(lines))
        self.assertNotIn("SECRET", "\n".join(lines))

    def test_a_linked_file_is_refused(self):
        real = self.folder / "elsewhere.txt"
        (self.folder / "owners.csv").rename(real)
        try:
            (self.folder / "owners.csv").symlink_to(real)
        except OSError:
            self.skipTest("this system does not allow links")
        self.assertIs(server.check_register(self.folder)[0], False)

    def test_a_new_quarter_is_seen_while_the_server_runs(self):
        with mock.patch.object(server, "today",
                               return_value=date(2027, 4, 1)):
            out = self.answer("applications_due_for_review")
        self.assertEqual((out["current_quarter"], out["count"]),
                         ("2027-Q2", 3))


class LimitTests(OwnCase):
    def refused(self, **files):
        register(self.folder)
        register(self.folder, **files)
        ok, lines = server.check_register(self.folder)
        self.assertIs(ok, False, lines)
        return "\n".join(lines)

    def test_an_unreadable_file_is_reported_without_the_path(self):
        real_open = io.open

        def deny(path, *args, **kwargs):
            if str(path).endswith("owners.csv"):
                raise PermissionError(13, "denied", str(path))
            return real_open(path, *args, **kwargs)

        out = io.StringIO()
        argv = ["x", "--register", str(self.folder), "--check"]
        with mock.patch.object(server.io, "open", deny), \
                mock.patch.object(sys, "argv", argv), \
                contextlib.redirect_stdout(out):
            self.assertEqual(server.main(), 1)
        self.assertIn("owners.csv: cannot be read", out.getvalue())
        self.assertNotIn(self.folder.parent.name, out.getvalue())

    def test_row_numbers_are_the_spreadsheet_rows(self):
        text = self.refused(owners=["owner_id,team_name", "OWN-1,a", "",
                                    ",", "SECRET,b"])
        self.assertIn("owners.csv row 5: owner_id", text)
        register(self.folder, owners=["owner_id,team_name", "OWN-1,a", ",",
                                      ""])
        self.assertIs(server.check_register(self.folder)[0], True)

    def test_extra_cells_are_reported_not_dropped(self):
        text = self.refused(owners=["owner_id,team_name",
                                    "OWN-1,a,SECRET"])
        self.assertIn("owners.csv row 2: has more cells", text)
        self.assertNotIn("SECRET", text)

    def test_a_review_cannot_be_completed_before_its_quarter(self):
        text = self.refused(reviews=[
            FILES["reviews"][0], "REV-1,APP-1,2027-Q1,2019-01-01,r"])
        self.assertIn("reviews.csv row 2: completed_on is before", text)

    def test_one_reply_cannot_grow_without_limit(self):
        def rows(name, form, count):
            return [FILES[name][0]] + [form % n for n in range(count)]

        many = server.MAX_EXCEPTIONS_PER_VERSION + 1
        self.assertIn("more than", self.refused(exceptions=rows(
            "exceptions", "EXC-%d,VER-1,c,r,a,q,2027-01-01", many)))
        many = server.MAX_REVIEWS_PER_APPLICATION + 1
        self.assertIn("more than", self.refused(reviews=rows(
            "reviews", "REV-%d,APP-1,2027-Q1,2027-01-01,r", many)))
        many = server.MAX_VERSIONS_PER_APPLICATION + 1
        self.assertIn("more than", self.refused(
            software_versions=rows("software_versions",
                                   "VER-%d,p,1,v,,", many),
            application_software=rows("application_software",
                                      "APP-1,VER-%d", many),
            exceptions=FILES["exceptions"][:1]))


class NothingLeaksTests(OwnCase):
    def test_a_name_in_any_column_reaches_no_reply_or_log(self):
        for name, lines in FILES.items():
            columns = lines[0].split(",")
            for index, column in enumerate(columns):
                cells = lines[1].split(",")
                cells[index] = "SECRET cell"
                register(self.folder)
                register(self.folder, **{name: [lines[0], ",".join(cells)]})
                log = io.StringIO()
                with contextlib.redirect_stderr(log):
                    said = [self.call(tool) for tool in TOOLS[:3]]
                said.append(server.check_register(self.folder))
                self.assertNotIn(
                    "SECRET", json.dumps(said) + log.getvalue(),
                    (name, column))

    def test_the_folder_path_reaches_no_reply_or_instruction(self):
        config = self.config()
        said = [server.instructions(config), server.tools(config),
                self.every_answer()]
        (self.folder / "reviews.csv").unlink()
        said.append(self.call("applications_past_eol"))
        self.assertNotIn(self.folder.parent.name, json.dumps(said))


class ArgumentTests(OwnCase):
    def test_no_arguments_is_the_demo(self):
        config, checking = server.parse_args([])
        self.assertEqual((config, checking), (server.DEMO, False))

    def test_own_register_is_ids_only_unless_asked(self):
        config, _ = server.parse_args(["--register", str(self.folder)])
        self.assertEqual(config, self.config())
        config, _ = server.parse_args(
            ["--register", str(self.folder), "--include-names"])
        self.assertIs(config.names, True)

    def test_bad_arguments_stop_the_server(self):
        for argv in (["--register", "relative/folder"],
                     ["--include-names"], ["--check"], ["--nonsense"],
                     ["--register"]):
            with contextlib.redirect_stderr(io.StringIO()):
                with self.assertRaises(SystemExit, msg=argv):
                    server.parse_args(argv)

    def test_the_caller_still_cannot_pass_a_folder(self):
        result = self.call("applications_past_eol",
                           {"register": str(self.folder)})
        self.assertIs(result["isError"], True)


EXTENDED = [
    "version_id,product,version,publisher,support_ends,eol_date,"
    "extended_support_ends",
    "VER-1,SECRET db,SECRET9,SECRET vendor,2025-01-01,2027-03-01,2028-06-30",
    "VER-2,SECRET os,SECRET2,SECRET vendor,,,2029-01-31",
    "VER-3,SECRET app,SECRET3,SECRET vendor,2026-01-01,,"]


class ExtendedSupportTests(OwnCase):
    def versions(self, names=False):
        app = self.answer("get_application", {"app_id": "APP-1"},
                          names)["application"]
        return {v["version_id"]: v for v in app["versions"]}

    def test_a_register_without_the_column_returns_none(self):
        for v in self.versions().values():
            self.assertIsNone(v["extended_support_ends"])

    def test_the_date_comes_back_and_the_status_is_unchanged(self):
        register(self.folder, software_versions=EXTENDED)
        versions = self.versions()
        self.assertEqual(versions["VER-1"]["extended_support_ends"],
                         "2028-06-30")
        self.assertEqual(versions["VER-1"]["status"], "past_eol")
        # No eol_date, so still unknown. An extended date is not a status.
        self.assertEqual(versions["VER-2"]["extended_support_ends"],
                         "2029-01-31")
        self.assertEqual(versions["VER-2"]["status"], "unknown")

    def test_it_is_a_date_so_it_comes_back_with_names_off(self):
        register(self.folder, software_versions=EXTENDED)
        self.assertEqual(
            self.versions(names=False)["VER-2"]["extended_support_ends"],
            "2029-01-31")

    def test_a_bad_date_is_a_problem_without_its_text(self):
        rows = EXTENDED[:2] + ["VER-2,a,b,c,,,SECRET soon"]
        register(self.folder, software_versions=rows)
        ok, lines = server.check_register(self.folder)
        self.assertFalse(ok)
        text = "\n".join(lines)
        self.assertIn("extended_support_ends is not a date", text)
        self.assertNotIn("SECRET", text)

    def test_check_counts_versions_with_the_date(self):
        register(self.folder, software_versions=EXTENDED)
        ok, lines = server.check_register(self.folder)
        self.assertTrue(ok)
        self.assertIn("software versions with an extended support date: 2",
                      lines)


SOURCED = [
    "version_id,product,version,publisher,support_ends,eol_date,"
    "date_source,date_checked",
    "VER-1,SECRET db,SECRET9,SECRET vendor,2025-01-01,2027-03-01,"
    "SECRET contract 7,2026-11-02",
    "VER-2,SECRET os,SECRET2,SECRET vendor,,,,2026-10-01",
    "VER-3,SECRET app,SECRET3,SECRET vendor,2026-01-01,,,"]


class DateSourceTests(OwnCase):
    def versions(self, names=False):
        app = self.answer("get_application", {"app_id": "APP-1"},
                          names)["application"]
        return {v["version_id"]: v for v in app["versions"]}

    def test_a_register_without_the_columns_returns_none(self):
        for v in self.versions().values():
            self.assertIsNone(v["date_source"])
            self.assertIsNone(v["date_checked"])

    def test_the_day_comes_back_with_names_off(self):
        register(self.folder, software_versions=SOURCED)
        versions = self.versions()
        self.assertEqual(versions["VER-1"]["date_checked"], "2026-11-02")
        self.assertEqual(versions["VER-2"]["date_checked"], "2026-10-01")

    def test_the_source_comes_back_only_with_names_on(self):
        register(self.folder, software_versions=SOURCED)
        self.assertIsNone(self.versions(names=False)["VER-1"]["date_source"])
        self.assertEqual(self.versions(names=True)["VER-1"]["date_source"],
                         "SECRET contract 7")
        # A blank source is None, even with names on.
        self.assertIsNone(self.versions(names=True)["VER-2"]["date_source"])

    def test_nothing_leaks_with_names_off(self):
        register(self.folder, software_versions=SOURCED)
        self.assertNotIn("SECRET", json.dumps(self.every_answer()))

    def test_neither_column_changes_a_status(self):
        before = {k: v["status"] for k, v in self.versions().items()}
        register(self.folder, software_versions=SOURCED)
        after = {k: v["status"] for k, v in self.versions().items()}
        self.assertEqual(before, after)
        # A checked day with no eol_date is still unknown.
        self.assertEqual(after["VER-2"], "unknown")

    def test_a_bad_day_is_a_problem_without_its_text(self):
        for bad in ("SECRET soon", "2026-13-01", "11/02/2026"):
            rows = SOURCED[:2] + ["VER-2,a,b,c,,,,%s" % bad, SOURCED[3]]
            register(self.folder, software_versions=rows)
            ok, lines = server.check_register(self.folder)
            self.assertFalse(ok)
            text = "\n".join(lines)
            self.assertIn("date_checked is not a date", text)
            self.assertNotIn("SECRET", text)

    def test_a_source_over_200_characters_is_a_problem(self):
        rows = SOURCED[:2] + ["VER-2,a,b,c,,,%s," % ("x" * 201), SOURCED[3]]
        register(self.folder, software_versions=rows)
        ok, lines = server.check_register(self.folder)
        self.assertFalse(ok)
        self.assertIn("date_source is longer than 200 characters",
                      "\n".join(lines))

    def test_a_source_of_exactly_200_characters_passes(self):
        rows = SOURCED[:2] + ["VER-2,a,b,c,,,%s," % ("x" * 200), SOURCED[3]]
        register(self.folder, software_versions=rows)
        self.assertTrue(server.check_register(self.folder)[0])

    def test_a_source_with_a_control_character_is_a_problem(self):
        rows = SOURCED[:2] + ['VER-2,a,b,c,,,"line\nbreak",', SOURCED[3]]
        register(self.folder, software_versions=rows)
        ok, lines = server.check_register(self.folder)
        self.assertFalse(ok)
        self.assertIn("date_source has a line break", "\n".join(lines))

    def test_check_counts_versions_with_a_source(self):
        register(self.folder, software_versions=SOURCED)
        ok, lines = server.check_register(self.folder)
        self.assertTrue(ok)
        self.assertIn("software versions with a date source: 1", lines)

    def test_check_counts_zero_without_the_column(self):
        ok, lines = server.check_register(self.folder)
        self.assertIn("software versions with a date source: 0", lines)


class TemplateTests(OwnCase):
    def test_templates_have_the_columns_and_no_rows(self):
        self.assertEqual(sorted(p.stem for p in TEMPLATES.glob("*.csv")),
                         sorted(FILES))
        for name, lines in FILES.items():
            # A template also lists the optional columns.
            header = (TEMPLATE_VERSIONS if name == "software_versions"
                      else lines[0])
            self.assertEqual(
                (TEMPLATES / (name + ".csv")).read_text(encoding="utf-8"),
                header + "\n", name)

    def test_templates_with_one_application_pass_the_check(self):
        shutil.rmtree(self.folder)
        shutil.copytree(TEMPLATES, self.folder)
        with open(self.folder / "applications.csv", "a",
                  encoding="utf-8") as fh:
            fh.write("APP-1,First,\n")
        ok, lines = server.check_register(self.folder)
        self.assertIs(ok, True, lines)


if __name__ == "__main__":
    unittest.main()


TEMPLATE_VERSIONS = ("version_id,product,version,publisher,support_ends,"
                     "eol_date,extended_support_ends,vendor_notice,"
                     "date_source,date_checked")
NOTICE = "https://vendor.example/notice"
VERSIONS_WITH_NOTICE = [
    "version_id,product,version,publisher,support_ends,eol_date,"
    "vendor_notice",
    "VER-1,SECRET db,SECRET9,SECRET vendor,2025-01-01,2027-03-01,",
    "VER-2,SECRET os,SECRET2,SECRET vendor,,,%s" % NOTICE,
    "VER-3,SECRET app,SECRET3,SECRET vendor,2026-01-01,,"]


class VendorNoticeTests(OwnCase):
    def with_notice(self, rows=None):
        register(self.folder, software_versions=rows or VERSIONS_WITH_NOTICE)

    def test_a_register_without_the_column_still_works(self):
        out = self.answer("applications_vendor_unsupported")
        self.assertEqual((out["count"], out["applications"]), (0, []))

    def test_an_application_on_a_noticed_version_is_listed(self):
        self.with_notice()
        out = self.answer("applications_vendor_unsupported")
        self.assertEqual(out["count"], 1)
        row = out["applications"][0]
        self.assertEqual(row["app_id"], "APP-1")
        self.assertEqual([v["version_id"] for v in row["versions"]],
                         ["VER-2"])
        # No date was given, so the status stays unknown.
        self.assertEqual(row["versions"][0]["status"], "unknown")
        self.assertIs(row["versions"][0]["vendor_says_unsupported"], True)

    def test_other_versions_say_false(self):
        self.with_notice()
        app = self.answer("get_application",
                          {"app_id": "APP-1"})["application"]
        self.assertEqual([v["vendor_says_unsupported"]
                          for v in app["versions"]], [False, True])

    def test_the_web_address_comes_back_only_with_names_on(self):
        self.with_notice()
        for names, expected in ((False, None), (True, NOTICE)):
            out = self.answer("applications_vendor_unsupported", names=names)
            self.assertEqual(
                out["applications"][0]["versions"][0]["vendor_notice_url"],
                expected)

    def test_nothing_else_leaks_with_names_off(self):
        self.with_notice()
        out = self.answer("applications_vendor_unsupported")
        self.assertNotIn("SECRET", json.dumps(out))
        self.assertNotIn("vendor.example", json.dumps(out))

    def test_a_bad_value_is_a_problem_without_its_text(self):
        for bad in ("SECRET notice", "http://vendor.example/x",
                    "https://vendor.example/a b",
                    "https://vendor.example/" + "x" * 400):
            rows = VERSIONS_WITH_NOTICE[:2] + [
                "VER-2,a,b,c,,,%s" % bad.replace(",", "")]
            register(self.folder, software_versions=rows)
            ok, lines = server.check_register(self.folder)
            self.assertFalse(ok)
            text = "\n".join(lines)
            self.assertIn("vendor_notice is not an https:// web address",
                          text)
            self.assertNotIn("SECRET", text)

    def test_check_counts_noticed_versions(self):
        self.with_notice()
        ok, lines = server.check_register(self.folder)
        self.assertTrue(ok)
        self.assertIn("software versions with a vendor notice: 1", lines)

    def test_the_demo_answer_is_empty_and_valid(self):
        result = server.call_tool("applications_vendor_unsupported", {})
        self.assertIs(result["isError"], False)
        self.assertEqual(result["structuredContent"]["count"], 0)
