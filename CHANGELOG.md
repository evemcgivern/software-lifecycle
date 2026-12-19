# Changelog

## Unreleased

## 0.10.0 - 2026-12-18

- New demo: an application register, with 1,000 made-up applications, and a separate read-only MCP
  server, `swlc_register_mcp.py`. It can also read your own register from
  six CSV files, and then returns only IDs unless you add
  `--include-names`. See `docs/register.md`. The command-line
  tool and `swlc_mcp.py` do not change.
- The register has an optional `vendor_notice` column for a version that
  its vendor calls unsupported with no date. A new tool,
  `applications_vendor_unsupported`, lists those applications.
- The register also has an optional `extended_support_ends` date column. It is
  returned in every answer and never changes the status.
- The register also has optional `date_source` and `date_checked` columns,
  to record where a version's dates came from and when someone last checked
  them. The source comes back only with `--include-names`. Neither column
  changes the status. `--check` counts the versions that have a source.

- New command `swlc_register_propose.py`. It reads a register and writes
  proposed `eol_date` and `support_ends` values, and a list of versions it
  will not guess, to a new folder. It never changes the register and makes
  no network call.

## 0.9.0 - 2026-11-26

### When you upgrade

- **Some end-of-life findings can disappear.** An item whose version cell
  lists several versions, listed as past or near end of life only because
  of one of them, is now unmatched. It leaves those lists and loses any
  CISA KEV flag, so `--fail-on past_eol`, `ends_soon` or
  `review_urgently` can now pass for it. The new review flag and the
  `several_versions` counts show these items. Give each version its own
  row. To keep failing a run on them, add the new
  `--fail-on several_versions_past_eol`. It does not cover a listed
  version that only ends soon or has a KEV line. `--fail-on unmatched`
  fails on every unmatched item.
- `report.json` `schema_version` is now 4. A script that requires version
  3 needs updating. `--previous` still reads versions 1, 2 and 3.
- `--counts-only` and the desktop chat server print a new
  `several_versions` line. `preflight` prints two new counts.

### Changes

- A version cell that lists several versions is no longer decided from one
  of them (issues #118 and #125). Before, an item could show as
  `supported` while the cell held another version. A list is a one-line
  cell of only version numbers that pick two or more different release
  cycles, or a cell with more than one line. When the name gives the
  product, the item is unmatched with the new reason code
  `SEVERAL_VERSIONS`. Such a cell is also no longer used to link a part
  to its parent suite.
- A one-line list is not detected when it holds another word (such as
  `LTS`) or when only one of its numbers picks a cycle. Many of these now
  get a warning (issue #127): the result is unchanged, `report.md` lists
  matched items under "Version cells to check", `report.json` has the new
  key `possible_version_list`, and the counts line adds `possible=P`.
  `--fail-on` does not read the warning, and a cell with fewer than two
  dotted numbers gets none.
- A cell with more than 50 distinct numbers and no other words is never
  decided from one of them.
- Review flag: for these items, `report.md` and the new item key
  `several_versions` say when at least one listed version is past end of
  life, and show the KEV line when it applies. The item stays unmatched.
  `--counts-only` and the desktop chat server print one new
  `several_versions` line.
- New `--fail-on several_versions_past_eol`: exit 10 when an item with
  several versions has a listed version past end of life. It is off unless
  you name it.
- `preflight` counts version cells with more than one line, with the new
  fix code `MULTI_LINE_VERSION`, and one-line cells that may list several
  versions, with the new fix code `POSSIBLE_VERSION_LIST`.

## 0.8.0 - 2026-11-26

### When you upgrade

- `report.json` `schema_version` is now 3. A script that requires version
  2 needs updating. `--previous` still reads versions 1, 2 and 3.
- `report.md` and `--counts-only` output have new data-quality figures,
  and `report.json` has new keys.
- `preflight` now lists `export_support`. In `--json` its found title
  moved from `other_columns` to `columns`.
- The support-date check is off unless you add `--compare-support`.

### Changes

- A run now shows how clean the rows it read were (issue #107): rows
  matched, rows with a blank owner cell, rows with no digit in the version
  cell, and rows identical to an earlier row. `report.md` shows counts
  with percentages, `report.json` has the new key `counts.data_quality`,
  and `--counts-only` and the desktop chat server print one new
  `data_quality` line. They are not a score.
- `report.json` records which inventory file a run read: the new key
  `meta.inventory` holds the file's SHA-256 and the export date (issue
  #106). The date is only what you give with the new `--export-date`
  flag; otherwise it is `null`. Neither appears in `report.md`,
  `report.csv` or `--counts-only` output.
- New `--compare-support` flag for the optional `export_support` column
  (issue #108). It is off by default, so a run without it lists the same
  items and exits the same way as before. With it, a support date that
  differs from the endoflife.date support date lists the item under "dates
  disagree" with the new code `SUPPORT_DATE_DIFFERENT`, so
  `--fail-on dates_disagree` can then exit 10 where it passed before. A
  date equal to the end-of-life date is not flagged, because many exports
  mean that by "end of support". The check never changes a state and does
  not run when the item has another date code or an active golden source.
  The export's text is in the new item key `support_export_raw`.
  A warning counts the items whose support date was not compared, and
  another says when no support-date column was recognized. `preflight`
  now lists `export_support` as found or not found, with the new fix
  code `NO_EXPORT_SUPPORT`; in `--json` the found title moved from
  `other_columns` to `columns`. With `--compare-support`,
  `--counts-only` also prints a `support_dates` line.
  `report.json` `schema_version` is now 3; `--previous` still accepts a
  version 1 or 2 report.
- Reworded the three issue forms and added three more (issue #72): a
  test of an assistant or the MCP server, a column-name problem with an
  export (headers only), and a mistake in the docs or crosswalk. Every
  form opens with a warning not to paste inventory data and has a
  required checkbox. The issue-form config now links private
  vulnerability reporting. The forms use `assistant-setup` and
  `export-profile`, which do not exist yet. Docs and tests only.
- Relabelled four benchmark gold rows by the maintainer's decision
  (issue #74): LibreOffice 6.0.1, MySQL 4.0.1, Notepad++ 6.0.1 and PHP
  4.0.1 now expect the product with any cycle, not cycle `none`.
  Upstream endoflife.date added those old cycles, which stopped the
  weekly data job. The hand and catalog count stays 758 on the bundled
  data and on the new cycles. `docs/sop.md` gives this as an example.
  Tests and docs only.
- Refreshed the bundled endoflife.date snapshot (issues #101 and #104):
  dated 2026-11-25, upstream commit `eda9a80`. The bundled CISA KEV
  snapshot is still dated 2026-10-30; the data releases carry newer KEV
  data.
- A CouchDB 2.0.1 row now gets the product with no cycle: Apache did not
  publish that version (issue #101). Two Tomcat 4 benchmark rows now
  expect cycle 4.
- Added a project website, with the demo output and screenshots (issues
  #87 and #94).
- Rewrote the README and docs in plainer words, added term explainers and
  badges, and said who built the tool and why (issues #86 and #89). The
  README also no longer says KEV data is published every day: a data
  release goes out only when the data changed.
- `docs/sop.md` now says who may see item IDs.
- Added the results of a vendor-evidence pilot under `pilots/`. Its
  search helper is not part of the tool.
- Added a design note for reading an SBOM as an inventory input, and
  recorded the decision to defer it (issue #19). No SBOM reader is built.
- Test changes only: speed limits now count CPU time, four benchmark
  cycles are stricter and benchmark case dates follow the data (issues
  #78, #79, #82 and #90).

## 0.7.0 - 2026-11-01

- Recorded the maintainer's install test of the `.mcpb` package (issue
  #66). One Mac, 2026-11-01: Claude Desktop showed an install dialog with
  its own warning, installed the extension, and both tools ran with the
  same counts as the manual route. That Mac already had uv and a cached
  Python, so a Mac without them, Windows and other app versions are
  Unverified. `docs/mcp-setup.md`, the README and
  `docs/assistant-setup.md` now say the package was installed and run
  once on one Mac. Docs and tests only.
- Added a one-click Desktop Extension package (`.mcpb`) for Claude
  Desktop (issue #66). `python3 tools/build_mcpb.py --out DIR` builds it
  from an allow-list: the counts-only server, the tool, its bundled data,
  `LICENSE` and `THIRD-PARTY.md`. The same files give the same bytes, and
  any other file stops the build. It uses the `uv` server type, declares
  no third-party packages and is unsigned. `docs/mcp-setup.md` has a new
  "One-click package (Claude Desktop)" section; the manual route stays
  the longest-tested one. That page now also records Claude Desktop's approval prompt, seen once on one Mac on
  2026-11-01, and advises **Allow once**. No change to `swlc_mcp.py` or
  `swlc/`.
- Recorded the by-hand test of the counts-only MCP server in Claude
  Desktop and the ChatGPT desktop app (issue #59). One Mac, 2026-11-01,
  synthetic demo inventory. Both tools ran and returned only counts. The
  ChatGPT approval prompt, the three safety settings and a bare `python3`
  command in Claude Desktop are still Unverified. `docs/mcp-setup.md` now
  has a "Tested so far" section and recommends the full path to Python;
  the README and `docs/assistant-setup.md` point to it. The `.mcpb` package
  is not built (issue #66). Docs and tests only.
- Internet Explorer 11 rows now get the product `internet-explorer` with
  no cycle, date or state, and are listed under "Names to review" with the
  new review code `shared_support_lines` (issue #21). IE 11 follows the
  Windows it runs on, and its builds are shared by desktop, Server, LTSB
  and LTSC editions, so the generic cycle 11 (past end of life on
  2022-06-15 per Microsoft; the catalog lists 2022-06-14) is no longer
  used. A version that names its line (`11-ltsc`, `11-server`) keeps that
  line's cycle. Internet Explorer 9 and 10 are unchanged. A golden-source
  row is not applied to a flagged item (it has no cycle), and the report
  warns when one names such an item's product ("N item(s) have a
  golden-source row that was not applied: no cycle, see Names to
  review."). A `--previous` report of
  an unsupported version now gets a warning that names the version.
  The new hand-kept `curation.json` key `review_versions` lists the
  version prefixes. `report.json` `schema_version` is now 2; `--previous`
  still accepts a version 1 report. A tool from 0.6.0 or earlier refuses
  this `curation.json` with a data error.
- Fixed the crosswalk and themes against the framework text (issue #61).
  PM-5 is no longer cited for end of life. COBIT 2019 cells now name
  practice IDs, all Partial. CIS 2.1, 2.2, 7.1 and 7.2 and the NIST cells
  that were read are no longer hedged; the rest stay Unverified.
  `docs/usage.md` now agrees with the crosswalk on ISO/IEC 19770-1
  clause 8.3. Docs and tests only.
- Updated the crosswalk from the newly checked framework text (issue
  #64). The ISO/IEC 27001, ISO/IEC 19770-1, NIST CSF 2.0 and NIST SP
  800-53 cells are now checked against the standard text and no longer
  listed as Unverified. Dropped 27001 A.5.33, CSF GV.RM-02 and 800-53
  PM-16; added 27001 A.5.2, 19770-1 6.2.4, 8.5 and 10.1 and Annex A
  Retirement, and 800-53 CA-6 and RA-3. Most of the new citations are
  Partial. Amendment 1 (2024) to 27001 and 19770-1 was not opened. `itil4` and `iso20000_1` stay
  Unverified, with the reasons in `docs/themes.md`. Docs and tests only.

## 0.6.0 - 2026-11-01

- Added `swlc_mcp.py`, an optional local MCP server for desktop chat apps
  (part of issue #52). It offers two tools, `preflight` and
  `check_counts`, each taking only the path to a `.csv` file. It returns
  only fixed labels and numbers: no cell text, column titles or item IDs.
  It refuses a path whose file itself is a symlink (a symlinked parent
  folder is followed), folders, non-CSV paths and files over the tool's
  size limit. Each CSV gets its own report folder next to it,
  `swlc-out-<file name>`. `docs/mcp-setup.md` explains how to add it to
  the ChatGPT desktop app and, untested, to Claude Desktop, and what it
  does not protect. The README, usage, quick start, procedure, glossary,
  SECURITY.md and CONTRIBUTING.md point to it. The one-click Claude
  Desktop package is not built yet.
- `preflight` now ends with a second command line for an AI assistant:
  the same `check` command with `--counts-only`, which prints counts only
  (issue #54). `preflight --json` has one new optional key,
  `next_command_counts_only`. `next_command` and `preflight_version` (1)
  are unchanged.
- Added `docs/assistant-setup.md`: which AI assistants can run the tool,
  the privacy rule, and a copy-paste prompt for each kind of assistant. The
  README now opens with a "Start here" chooser. `AGENTS.md` gains rules for
  an agent asked to run the tool on an inventory, and `CLAUDE.md` imports
  it (issue #51).
- Docs and tests now describe the public repository (issue #47).
  SECURITY.md, CONTRIBUTING.md, the README and the quick start no longer
  say the repository is private or that scheduled workflows are paused.
  `docs/maintaining.md` has a go-public day checklist for the owner. The
  hashed banned-term scan now also covers `CHANGELOG.md`,
  `THIRD-PARTY.md`, `examples/` and `swlc/`.
- Refreshed the bundled CISA KEV snapshot (issue #48): catalog 2026.10.23
  to 2026.10.30, 1756 to 1766 entries (10 added, none removed). End-of-life
  data is unchanged.

- Ease-of-use fixes (issue #45). `preflight` now checks the owner column
  (a missing column puts every item on "Ownerless"; blank owner cells are
  named) and the export end-of-life date column (cells not in
  YYYY-MM-DD form, such as day-first dates, are counted, because they put
  items on "Dates disagree"). Its JSON gains `columns.owner`,
  `columns.export_eol` and `unreadable_date_cells`; owner and export_eol
  no longer appear under `other_columns`. Under "Next command" a line
  tells Windows users to type `py` instead of `python3`. An unmatched
  item whose product is known now reads "Product known; version not
  matched." in `report.md` instead of "Product matched by a curated
  alias."; `match_source` in `report.json` is unchanged and
  `schema_version` stays 1. `examples/sample-report.md` carries a note
  under its title that the Hostile Corp rows are planted tests of how the
  tool handles unsafe text; a real run's `report.md` has no such note.
  The demo writes to `../swlc-demo` in every doc.

## 0.5.0 - 2026-10-31

- Docs for report readers (issue #42): `docs/quick-start.md`, one page
  for macOS, Linux and Windows (preflight first, a short output folder,
  what "KEV overlay is not current" means); `docs/glossary.md`, plain
  meanings of the report's words; and `examples/sample-report.md`, the
  demo's real `report.md`, written by `examples/generate.py` and checked
  byte for byte by `tests/test_e2e.py`. `docs/checklist.md` uses the
  report heading "In CISA KEV, past or near end of life" and adds
  preflight and support records. `docs/sop.md` says matching covers only
  the products endoflife.date lists. The report format is unchanged.
- The inventory's `count` column now orders the findings (issue #37).
  Each item gets `install_count`, the sum of its rows' count cells: a
  count from your file, not discovered installs. A cell must be a whole
  number from 0 to 1000000000; comma groups of three (`1,234`) and a
  decimal part of zeros only (`12.0`) are read. Any other cell is ignored
  and counted in
  `counts.count_invalid_cells`. Each list in `report.json`, each section
  of `report.md` and the rows of `report.csv` go largest count first,
  then items with no count, then by item ID. `report.md` shows "Count
  (from your file): N" on items with a count; `report.csv` gains a last
  column "Count (from your file)", after "Support records (from your
  file)"; `--counts-only` prints `count_total N`. Without a count column
  the order and `report.md` are unchanged. A count never changes a
  state, a list's members, a class, an item ID or `--fail-on`.
  `schema_version` stays 1.
- Docs wording before publication (issue #36): the claims line is now
  "Runs locally with no network by default; not independently assessed."
  in the README, SECURITY.md and `report.md`. The BOD 26-04 sentence cites
  its cisa.gov page. The go-public checklist moved to
  `docs/maintaining.md`. The README says who the tool is for and when not
  to use it, and that the `count` column is read but not used to rank or
  filter findings. `docs/sop.md` step 5 makes renewing a support record
  the contract owner's decision, with dates from the contract. The
  ISO/IEC 19770-1 sentence in `docs/usage.md` no longer claims what the
  standard requires and marks its clause Not found / Unverified.

- New `preflight INVENTORY` command (issue #38): reads an export offline
  and says whether it is readable, its row count, which profile fits best
  and how, which name, publisher, version, count and parent columns were
  found, blank and placeholder cell counts, and what to fix, with the
  `check` command to run next. `--json` prints the same result. It prints
  column titles and numbers only, never a cell value, and writes nothing.
- Windows (issue #31): `.gitattributes` checks text files out with LF, so
  the bundled data matches `data/manifest.json` after a Windows clone. The
  informational `test-windows` job passes, with POSIX-only checks skipped.
  A test shows a CRLF inventory gives the same items as an LF one. README
  says Windows is not a supported platform yet.
- New optional `--support-records FILE` (issue #32): a hand-kept CSV of
  the support records you hold (your reference, an endoflife.date product
  ID, an optional cycle or version, a kind and an end date). `report.md`
  shows a line on past and near end-of-life items that have one and a
  "Support records" section; `report.csv` always has a new last column,
  empty without the flag, so "Review reason" is no longer last;
  `report.json` adds the item key `support_records` (always present, empty
  by default) and `counts.support_records`; `--counts-only` prints one
  count line, and `meta.override_hashes` gains the file's hash when the
  flag is used. The file holds at most 2,000 rows and 25 records per
  product. A lifecycle and renewal aid, not a licence or audit
  position. A record never changes a state, a list or `--fail-on`, and
  the tool does not check that it was paid for or is current.
  `schema_version` stays 1.
- `report.md` shows the KEV list under the heading "In CISA KEV, past or
  near end of life" instead of "Review urgently" (issue #29). "Urgently"
  set a priority the tool cannot back: the match is on vendor and
  product, never version. The JSON list key `review_urgently` and the
  `--fail-on` name keep their names; `schema_version` stays 1.
- `report.md` says its counts are inventory rows, not installs: the
  summary line reads "(inventory rows, not installs)" and each item's
  "Rows" label is now "Inventory rows". JSON keys are unchanged. Docs say
  the same in README, `docs/usage.md`, `docs/sop.md` and
  `docs/report-schema.md`.
- CI has an informational Windows test job (`test-windows`, Python 3.12,
  `continue-on-error`). It is not a required check and does not rename
  the five `test` checks.
- Docs say plainly that an item ID is an unsalted, truncated hash of
  publisher, name and version: it keeps names out of counts and findings,
  but a guessed product can be confirmed against it, so IDs need the same
  care as the inventory. README, `docs/usage.md`, `docs/report-schema.md`
  and `SECURITY.md`. A keyed ID option is still open in issue #26.
- Matching looks up only the aliases whose key starts with the name's
  first word, instead of testing every alias on every row (issue #23).
  The lookup is built once per loaded data folder. Results are
  unchanged. Matching 100,000 rows (best of 3) took 3.9 s before and
  1.3 s after on Python 3.15, and 4.6 s and 1.4 s on Python 3.9, with
  155 aliases. With 600 made-up aliases it stays at 1.4 s and 1.5 s.
  The test limit drops from 20 s to 10 s.

## 0.4.0 - 2026-10-30

- Names to review (issue #12): an unmatched row whose name is a one-word
  product title and no publisher, refused because nothing confirms the
  product (`title_needs_publisher`) or because the title is not on the
  version-in-name list (`title_not_on_list`), carries a new item key
  `ambiguity` with the code and a fixed reason. `counts.ambiguous_review`
  counts them. `report.md` lists them in a "Names to review" section,
  `report.csv` adds a trailing "Review reason" column, and
  `--counts-only` prints `ambiguous_review N`. They stay in the unmatched
  list, never feed `--fail-on`, and claim no product, cycle or date.
  Matching results are unchanged; `schema_version` stays 1.
- Microsoft edition names and OS release names (issue #17): 75 new
  aliases in `aliases.json` (94 in all, for 19 products). Windows 11 by
  edition (Home, Pro, Pro Education and Pro for Workstations map to the
  `-w` cycles, Education and Enterprise to the `-e` cycles), Windows 10
  Enterprise LTSB 2015 and 2016 and LTSC 2019 and 2021, Windows 7 and
  8.1, Windows Server 2003 and 2008 R2, SQL Server 2008 R2 service packs
  and "SQL Server <year>", Exchange Server, SharePoint Server, Office
  LTSC 2024, Office 2011 for Mac, Visual Studio 2019 and 2022 editions,
  named .NET runtime, SDK and ASP.NET Core forms, `.NET Framework
  Runtime` names, `Debian GNU/Linux`, Ubuntu Server, macOS release names
  and SUSE Linux Enterprise Server service packs. The two Windows Server
  aliases accept the edition word `evaluation`. Where the name and the
  version column both carry a version or a build the alias's map lists,
  they must agree, or the row gets the product with no cycle; a build
  the map does not list is ignored. Exchange,
  SharePoint, .NET Framework and macOS matches carry the CISA KEV vendor
  and product pair the catalog uses for them. Families with no source
  for the name, or a name that cannot pick a cycle, stay unmatched; see
  "Known limits of matching" in `docs/usage.md`. The data format stays 2
  and `schema_version` stays 1.
- Matching checks each alias entry once instead of on every row; results
  are unchanged. With 94 aliases the old check made matching about four
  times slower.
- The benchmark gains 56 hand rows for these aliases (traps, conflicts
  and a few positives). The hand and catalog floor rises from 482 to
  549 and the classification floor from 294 to 297. Two corpus rows for
  Windows 10 Enterprise LTSC 2019 and 2021 now expect the LTSC cycles.
- Held OS and Microsoft names (issue #20): 61 new aliases (155 in all,
  for 24 products). `PowerShell 7-x64` (PowerShell 7.0 to 7.6 only), Red
  Hat Enterprise Linux 7 Server names, RHEL 8.0 to 8.10 (Ootpa) and 9.0
  to 9.8 (Plow), Rocky Linux 8.4 to 8.10 (Green Obsidian) and 9.0 to 9.7
  (Blue Onyx), `AlmaLinux` and AlmaLinux 8.3 to 10.2 by codename, and
  `Oracle Linux Server`. Each name form has two public sources. A
  release name with a codename matches only as an exact name whose
  number and codename are one pair on the vendor's list, and the version
  column must be that release. All of them need the vendor in the
  publisher; rows with a blank publisher stay unmatched.
- New optional alias field `numbered_words`: a word that must be
  followed by one whole number. The Exchange Server alias uses it, so
  "Microsoft Exchange Server 2019 Cumulative Update 14" matches 2019; the
  update number is not checked against the build. The data format stays
  2 and `schema_version` stays 1.
- Internet Explorer 11 stays as it was (issue #21).
- The benchmark gains 257 hand rows for these names. The hand and
  catalog floor rises from 549 to 751 and the classification floor from
  297 to 299. Matching 100,000 rows (best of 3) took 4.6 s on main and
  6.3 s with 155 aliases on Python 3.15, and 5.2 s and 8.2 s on Python
  3.9; the test limit is 20 s. Each alias is checked against every row,
  so the headroom shrinks as aliases are added.

## 0.3.0 - 2026-10-26

- Matching by product title splits a wider version token off a name:
  digit-led build or distro parts after `.`, `-` or `+`, a few named build
  tags (`hf`, `eks`, `gke`, `I001`, `.v20211001`) and a glued `patchN`
  (`Eclipse Jetty 9.3.30.v20211001`, `Amazon EKS 1.27-eks-53`,
  `Eclipse Temurin 20.0.2+9`). Other words (`8.0-router`) and pre-release
  or milestone suffixes (`2.1-beta`, `-rc1`, `-M1`, `.CR1`, `-ea`) are not
  split.
- Version-in-name rule: a row with no publisher whose name is a coined
  one-word title plus a version (`Kibana 8.15.3`) matches when the version
  decides exactly one cycle. Ordinary words, common names, names another
  product shares (Go, Flux, Salt, Quasar, Rocket.Chat) and titles shared
  with a same-named PyPI, npm or RubyGems client (redis, podman,
  elasticsearch) or VS Code or JetBrains extension (ESLint, MySQL,
  PostgreSQL) are left out; a Kubernetes `-gke.` or `-eks-` build is not
  upstream Kubernetes; a row with a publisher still needs the
  vendor check, and exclusions still win. See "How names are matched" in
  `docs/usage.md`.
- `curation.json` gains publisher names for 31 one-word titles (30 new
  entries and one added phrase), each with a source, and an exclusion that
  keeps Google's Google Go app from matching Go. A `publisher_aliases`
  entry may carry an optional `gold` key naming the benchmark row it
  protects; the data format is unchanged.
- The benchmark gains 83 hand rows for these rules: 70 traps that must
  stay unmatched and 13 positives. Correct rows rise from 1,163 (of 1,798
  rows that should match) to 1,333 (of 1,811): hand and catalog 450 to
  482, generated 713 to 851. Wrong matches: none found on the benchmark;
  unknown in general. The rate on a real estate is unknown.

## 0.2.0 - 2026-10-25

- Item classification: every item gets a `classification` (`governable`,
  `component`, `bundle_member` or `unknown`) with `classification_basis`,
  and parts get `parent_ref`, `inherited_from` and `inherited_lifecycle`.
  `counts` gains `classification`, `unmatched_breakdown` and
  `inherited_attention`. `curation.json` gains `classification_rows`,
  `classification_products` and `bundle_parents`. A part shows its
  parent's date, labelled as the parent's.
- The inventory gains an optional parent column (`Parent`, `Parent
  Software`, `Suite`, `Bundle`). Placeholder cells such as `n/a` count as
  blank.
- `--governable-only` leaves components and bundle members out of
  `report.md` and `report.csv`. `report.json` is unchanged and `unknown`
  items are never hidden. `--fail-on` is unchanged and never reads
  inherited dates.
- Known limits are in `docs/usage.md`, "Known limits".
- The benchmark gains a labelled silver sample of public catalog rows,
  scored per source with the floor `silver_correct_min`. See
  `tests/benchmark/README.md`.

- Data format 2: the data folder gains `products.json` (a product catalog
  generated from the endoflife.date product files: id, title, category,
  vendor and owner names) and `curation.json` (hand-kept maintainer
  decisions: publisher aliases for 42 products, 13 one-word allowlist
  entries, 2 exclusions, 2 products left out of title matching and older
  version numbering for 2 products). A format 1 folder still loads, with a warning
  that generated matching is off. The weekly job regenerates and
  summarises the catalog; the daily release ships both files. See
  `data/manifest.json` for the bundled release.
- Matching by product title: names that equal an endoflife.date product
  title now match, with vendor checks on one-word titles, and
  `curation.json` now holds hand-kept publisher aliases, a one-word
  allowlist, exclusions and a list of products left out. Each item in the
  report gains `match_source`: `curated`, `generated`, or `null` when
  no product is known.
- `report.md` gains a fixed notice line under the summary counts.
- The first run after the upgrade shows a large `diff.changed_state`: rows
  that were unmatched now match.
- Golden-source and exception rows keyed by product id now reach newly
  matched rows. Check them once.
- `kev: false` means "no match under those rules". It does not mean the
  software is known safe.
- Moved into its own repository from the agent-skills kit.
- `check` command: reads an inventory CSV, matches it to bundled
  endoflife.date data, and writes `report.json`, `report.md` and
  `report.csv`.
- KEV needs-review overlay, golden-sources, exceptions and tracking
  override files, `--previous` diff, `--fail-on`, `--counts-only`.
- `verify-data` command and a bundled data release (see `data/manifest.json`).
- Profiles `flexera`, `servicenow-mbs` and `rapid7` (Unverified).
- Demo estate in `examples/`.
- Documentation: README, `docs/usage.md`, `docs/report-schema.md`,
  `docs/sop.md`, `docs/checklist.md`, `docs/platform-guide.md`,
  `docs/themes.md` and `docs/crosswalk.csv`.
- Templates in `templates/`.
- SECURITY.md updated, CONTRIBUTING.md, AGENTS.md and CLAUDE.md added,
  with pull request and issue templates and CODEOWNERS in `.github/`.
- Tests that keep the docs, templates and crosswalk true to the code
  (`tests/test_docs.py`).
