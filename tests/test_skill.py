"""The itam-expert skills: plain Markdown that any agent can follow, with
names that match the tools."""
from __future__ import annotations

import re
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import swlc_register_mcp as register  # noqa: E402

REPORTS = {
    "itam-eol-report": ("applications_past_eol",
                        "applications_vendor_unsupported", "get_application"),
    "itam-ownership-report": ("applications_without_owner",
                              "get_application"),
    "itam-review-report": ("applications_due_for_review", "get_application"),
    "itam-exception-report": ("applications_past_eol", "get_application"),
}
ALL = ("itam-expert",) + tuple(REPORTS)


def body(name: str = "itam-expert") -> str:
    path = ROOT / "skills" / name / "SKILL.md"
    return path.read_text(encoding="utf-8")


class SkillTests(unittest.TestCase):
    def test_no_other_skill_folder_exists(self):
        found = sorted(p.name for p in (ROOT / "skills").iterdir())
        self.assertEqual(found, sorted(ALL))

    def test_frontmatter_has_a_name_and_a_description(self):
        for name in ALL:
            match = re.match(
                r"---\nname: (.+)\ndescription: (.+)\n---\n", body(name))
            self.assertIsNotNone(match, name)
            self.assertEqual(match.group(1), name)
            self.assertLessEqual(len(match.group(2)), 500, name)

    def test_no_agent_or_tool_is_named(self):
        # Any agent must be able to follow them.
        for name in ALL:
            low = body(name).lower()
            for word in ("claude", "codex", "gemini", "copilot", ".claude",
                         "mcp__", "subagent"):
                self.assertNotIn(word, low, "%s: %s" % (name, word))

    def test_agents_file_links_to_the_coordinator(self):
        agents = (ROOT / "AGENTS.md").read_text(encoding="utf-8")
        self.assertIn("skills/itam-expert/SKILL.md", agents)

    def test_the_coordinator_routes_to_every_report(self):
        text = body()
        for name in REPORTS:
            self.assertIn("skills/%s/SKILL.md" % name, text)

    def test_every_report_follows_the_coordinator(self):
        for name in REPORTS:
            self.assertIn("skills/itam-expert/SKILL.md", body(name))

    def test_fields_and_tools_named_exist(self):
        text = body()
        columns = {c for cols in register.COLUMNS.values() for c in cols}
        columns |= {c for cols in register.OPTIONAL.values() for c in cols}
        for column in ("eol_date", "support_ends", "extended_support_ends",
                       "vendor_notice"):
            self.assertIn("`%s`" % column, text)
            self.assertIn(column, columns)
        tools = {t["name"] for t in register.TOOLS}
        for name, used in REPORTS.items():
            for tool in used:
                self.assertIn(tool, tools)
                self.assertIn("`%s`" % tool, body(name), name)
        # Every tool name in a skill is a real tool.
        for name in ALL:
            for tool in re.findall(r"`(applications_\w+|get_application)`",
                                   body(name)):
                self.assertIn(tool, tools, name)

    def test_the_eol_report_shows_the_extended_support_date(self):
        self.assertIn("extended_support_ends", body("itam-eol-report"))

    def test_vulnerable_only_in_a_never_sentence(self):
        for name in ALL:
            for sentence in re.split(r"(?<=[.!?])\s+", body(name)):
                if "vulnerable" in sentence.lower():
                    self.assertIn("never", sentence.lower(), sentence)

    def test_they_hold_no_private_path_or_employer_name(self):
        for name in ALL:
            low = body(name).lower()
            for word in ("/users/", "/applications/", "google drive",
                         "las vegas", "lvs", "watermark", "licensed to"):
                self.assertNotIn(word, low, "%s: %s" % (name, word))

    def test_they_name_no_standard_and_have_no_clause_number(self):
        # General practice only: no standard is named or cited.
        for name in ALL:
            text = body(name)
            for word in (r"\bISO\b", r"\bIEC\b", r"\bNIST\b", r"COBIT",
                         r"IAITAM", r"CSAM", r"CAMP", r"\bCIS\b", r"42001",
                         r"19770", r"\bKPA"):
                self.assertIsNone(re.search(word, text),
                                  "%s: %s" % (name, word))
            self.assertIsNone(re.search(r"\b[A-Z]\.\d+(\.\d+)?\b", text))
            self.assertIsNone(re.search(r"clauses? \d", text, re.I))

    def test_short_sentences(self):
        for name in ALL:
            for line in body(name).splitlines():
                if line.startswith(("|", "---", "#", "name:",
                                    "description:")):
                    continue
                for sentence in re.split(r"(?<=[.!?])\s+", line):
                    self.assertLessEqual(len(sentence.split()), 30, sentence)


if __name__ == "__main__":
    unittest.main()
