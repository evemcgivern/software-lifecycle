# AGENTS.md

This repo is `software-lifecycle`: an offline, standard-library Python tool
that finds software past or near end of life in an inventory export. It
adds a CISA KEV "needs review" flag. Experiment status, maintained as time
allows.

## If a user asks you to run the tool on their inventory

The inventory is confidential. Follow these rules:

- Do not open, read, print, summarise or quote the inventory, or the files
  `report.md`, `report.csv` and `report.json`. Do not upload or attach them.
  Tell the user where the report files are and let them read the files.
- Do not open the files of the user's application register. You may run
  `python3 swlc_register_mcp.py --register FOLDER --check`.
- Run no networked command. Run `refresh_data.py` only if the user asks
  for it by name.
- Say "Not found" or "Unverified" instead of guessing.
- Check Python is 3.9 or newer (`python3 --version`, or `py --version` on
  Windows). Install nothing.
- Run these two commands from the repo root, with the inventory and the
  output folder outside the repo (on Windows, use `py` for `python3`):
  1. `python3 software_lifecycle.py preflight ../inventory.csv`
  2. `python3 software_lifecycle.py check ../inventory.csv --counts-only --out ../swlc-out`
- Give the user only the counts. Do not list the item IDs back.

Full steps, ready-made prompts and privacy notes are in
[docs/assistant-setup.md](docs/assistant-setup.md).

## If a user asks you to help fill in their register or inventory

The data is confidential. You guide the user. The user keeps the data.

- Do not open the register or inventory files. Do not ask the user to
  paste rows into the chat. A header row (column names only) is allowed.
- Never put the user's data into this repo, an issue or a commit.
- Steps, with the register first:
  1. Tell the user to copy `templates/register/` to a folder outside the
     repo.
  2. Use "What goes in the files" in `docs/register.md` to explain each
     column. The first line of each template file lists the columns.
  3. Match the columns of the user's own export (a spreadsheet, a
     discovery tool, a device list) to the template columns by name. The
     user does the copying.
  4. Tell the user to leave an unknown date blank. Never estimate a date.
     A version with no `eol_date` has the status `unknown`.
  5. Run `python3 swlc_register_mcp.py --register FOLDER --check`. Report
     the counts and the error text. Name the file and column to fix.
- For an inventory, follow the steps in the section above. Use
  `preflight` the same way.
- Say "Not found" or "Unverified" instead of guessing.

## If a user asks a question about their software or register

Use the itam-expert skill, `skills/itam-expert/SKILL.md`. It covers
end of life, end of support, ownership, review and exceptions. It routes you
to the report skill that fits. Answer from the register tools and the report
counts. Say "Not found" or "Unverified" instead of guessing. The register
server cannot change a register, so tell the user to edit the files.

## Commands

No install step. Run from the repo root.

- Tests: `python3 -B -m unittest discover -s tests`
- One module: `python3 -B -m unittest discover -s tests -p 'test_x.py'`
  (do not use `tests.test_x` or `-t`).
- Demo: `python3 software_lifecycle.py check examples/software-inventory.csv --data tests/fixtures/data --as-of 2026-10-24 --golden examples/golden-sources.csv --exceptions examples/exceptions.csv --tracking examples/tracking.csv --support-records examples/support-records.csv --out ../swlc-demo`
- Verify data: `python3 software_lifecycle.py verify-data`
- On any real inventory: add `--counts-only --out DIR` and never read the
  report files.

## Layout

- `software_lifecycle.py`: entry point.
- `swlc_mcp.py`: the counts-only MCP server for desktop chat apps (two
  tools, standard library only). See `docs/mcp-setup.md`.
- `swlc_register_mcp.py`: a separate read-only MCP server over an
  application register: the made-up one in `examples/register/` (written by
  `examples/generate_register.py`), or the user's own with `--register`.
  Names are returned only with `--include-names`. A caller cannot pass a
  path. Blank files are in `templates/register/`. See `docs/register.md`.
- `swlc_register_propose.py`: reads a register and writes proposed dates
  and a review list to a new folder. Never changes the register, never
  uses the network. See `docs/register.md`.
- `skills/itam-expert/SKILL.md`: the coordinator of plain Markdown skills
  for any agent. It gives practice advice and the way to the four report
  skills in `skills/` (end of life, ownership, review, exception). Read it
  when you explain a report or a register answer.
- `mcpb/`: the Claude Desktop package sources (`manifest.json`,
  `pyproject.toml`, a short `README.md`). The version comes from
  `VERSION` at build time.
- `tools/build_mcpb.py`: builds the `.mcpb` package from an allow-list
  into `dist/` (git ignores it). Never commit a built package.
- `swlc/cli.py`: flags, exit codes, `run()`.
- `swlc/inputs.py`: CSV reading, column aliases, item IDs.
- `swlc/preflight.py`: the `preflight` command's checks and output.
- `swlc/matching.py`: names to product and cycle.
- `swlc/catalog_match.py`: matching by endoflife.date product title.
- `swlc/normalize.py`: name and version cleanup.
- `swlc/classify.py`: item class (governable, component, bundle member,
  unknown) and parent links.
- `swlc/assess.py`: states, lists, codes, the report dict.
- `swlc/overrides.py`: golden-sources, exceptions, tracking loaders.
- `swlc/support.py`: support-records loader and the item key it adds.
- `swlc/data.py`: loads and checks bundled data.
- `swlc/report.py`: JSON, Markdown and CSV output.
- `swlc/safeio.py`: safe file writing.
- `swlc/errors.py`: error types.
- `refresh_data.py`: the only networked file. Builds data releases.
- `data/`: generated data, except `aliases.json`, `profiles.json` and
  `curation.json`, which are hand-kept by the maintainer. `products.json`
  is generated by `refresh_data.py` from the same upstream files as
  `eol/`.
- `examples/`: the synthetic demo estate.
- `docs/`: usage, report schema, procedure, checklist, platform guide,
  themes, crosswalk, maintainer notes.
- `templates/`: blank input and override files.
- `tests/`: the suite. `tests/fixtures/` is generated.
- `tests/benchmark/`: the gold benchmark (`gold.csv`, `floor.json`) scored
  by `tests/test_benchmark.py`. Never lower `floor.json`. Never change a gold
  row to make a rule pass. A wrong match is a bug in the rule.
- `.github/workflows/`: `ci.yml`, `kev-daily.yml`, `eol-weekly.yml`.

## Hard rules

- Never put real inventory data into prompts, repo files, issues or
  commits. Use synthetic data only.
- `data/aliases.json`, `data/profiles.json` and `data/curation.json` are
  maintainer-owned, hand-kept files. Profiles are pre-filled column alias
  lists, unverified against real exports. Edits need a source URL (in
  `data/curation.json`, a source URL or a reason) and tests. Each alias needs
  a source URL, a positive corpus row and a negative corpus row. Edition
  words come only from the vendor's own edition list. See "Ground rules" in
  `CONTRIBUTING.md`.
- Ratchet for `tests/benchmark/floor.json`: never lower it. It holds
  correct-row minimums (`hand_catalog_correct_min`, `generated_correct_min`,
  `classification_correct_min`, `parent_cases_correct_min`,
  `silver_correct_min`) and ceilings
  (`soft_wrong_max`, `governable_as_part_max`, `wrong_parent_max`). Raise a
  minimum or lower a ceiling by hand in the commit that earns it. Held-out gold rows are never used
  to choose an entry. Every one-word allowlist entry and every exclusion cites
  a gold row. Every curated entry has a source or a reason.
- Add a publisher alias or an exclusion in four steps: 1. find the public
  source (a vendor page) and a gold row that shows the case, adding the row
  to `tests/benchmark/gold.csv` if there is none. 2. Add the entry to
  `data/curation.json` with its `reason` and `source` (and `gold` for an
  exclusion). Keep lists sorted. 3. Run the full suite and the benchmark
  (`SWLC_BENCH_REPORT=1 python3 -B -m unittest discover -s tests -p
  'test_benchmark.py'`): no wrong match, no drop in correct rows. 4. Raise
  `floor.json` if correct rows went up, and commit the entry, the gold row
  and the floor together. `curation.json` is not written by
  `refresh_data.py`. A `bundle_parents` entry (also `classification_rows` and
  `classification_products`) follows the same four steps, with a gold row
  that carries its `classification` and `expected_parent`. A
  `review_versions` entry follows them too, with a gold row whose
  `expected_cycle` is `none`.
- Never hand-edit any other generated file in `data/`, `tests/fixtures/data` or
  `tests/fixtures/expected-report.json`. Regenerate the first with
  `tests/make_fixtures.py` and the second with `UPDATE_GOLDEN=1` (see
  `tests/test_e2e.py`).
- Never add dependencies. Standard library only, Python 3.9 floor.
- Never add network use under `swlc/`.
- Never write the word "vulnerable" except in sentences that say the tool
  never says it. Never call a release "signed".
- Keep the claims line and the KEV line exact.
- Workflows: pin every `uses:` to a full commit SHA, put no `${{ }}`
  inside `run:` blocks, use least-privilege `permissions`, and never use
  `pull_request_target`.
- Schema promise: within a `schema_version`, keys are never removed,
  renamed or changed in meaning. Adding a state, list, reason code or
  decision code bumps `schema_version`. See `docs/report-schema.md`.

## Git rules

- Branch name `type/NNNN-name`, where NNNN is the issue number.
- One concern per commit. Subject `type(scope): summary`, lowercase, 50
  characters or fewer.
- Never push to main. Open a pull request.
- Never force-push, never rewrite shared history, never skip hooks.
- If a hook, a test, a guard or branch protection blocks you, stop and ask
  in the issue. Do not work around it.

## Tests that guard the docs and the weekly job

- `tests/test_docs.py` checks docs against the code: flag tables, report
  keys, templates, links, fixed wording, banned terms.
- `tests/test_weekly_gate.py` copies the tree, applies the weekly job's
  manifest step with later dates, and runs the whole suite. A test that
  depends on the bundled data's dates fails it. Use fixture data or the
  manifest's own dates.

## Decisions that belong to the maintainer

Ask before changing: the wording of claims, the report schema, data
sources, the review date, or the experiment status.

## Design intent

Read `docs/usage.md`, `docs/report-schema.md` and `docs/sop.md`. When
unsure, ask in the issue.
