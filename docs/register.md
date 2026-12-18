# Demo application register

A register that an AI agent can query over MCP. It is meant for small and
medium businesses, not large enterprises.

It runs on two kinds of data:

- **The demo:** 1,000 made-up applications, for testing. No row describes a
  real organisation, application or person.
- **[Your own register](#use-your-own-register):** six CSV files that you
  fill in.

It is separate from [the counts server](mcp-setup.md), which reads inventory
exports and returns only counts.

## Data model

![Entity relationship diagram of the demo register](erd/register.png)

The source is [erd/register.html](erd/register.html). The rules are drawn in
[processes/register.md](processes/register.md).

An exception belongs to a software version, not to one application. It
covers every application that runs that version.

The first ten applications are written by hand, so each planted case can be
checked. A fixed seed makes the other 990.

Six CSV files are in `examples/register/`. To recreate them:

```bash
python3 examples/generate_register.py
```

## Tools

| Tool | Argument | Answers |
|---|---|---|
| `applications_past_eol` | `page`, optional | Which applications run past end of life? |
| `applications_without_owner` | `page`, optional | Which have no owner? |
| `applications_due_for_review` | `page`, optional | Which are due for review? |
| `get_application` | `app_id` | What is known about one application? |
| `applications_vendor_unsupported` | `page`, optional | Which run a version the vendor calls unsupported? |

Each tool declares an output schema and returns structured content. The
four list tools return 25 applications a page, with the total in `count` and
the number of pages in `pages`. The
server refuses more than 60 calls a minute. On the demo, status and review
answers use the fixed check date 2026-10-24.

## Connect a client

Add this to the client's MCP settings, with the full path to your copy:

```json
{"mcpServers": {"register": {"command": "python3",
  "args": ["/full/path/to/swlc_register_mcp.py"]}}}
```

On Windows use `py` for `python3`.

## Use your own register

1. Copy the folder `templates/register/` to a place outside this repo.
2. Fill in the six files. Excel or any spreadsheet can save them as CSV.
3. Check them. The command lists problems by file, spreadsheet row and
   column, and never prints what is in a cell:

   ```bash
   python3 swlc_register_mcp.py --register /full/path/to/my-register --check
   ```

4. Add the server to your client's MCP settings:

   ```json
   {"mcpServers": {"register": {"command": "python3",
     "args": ["/full/path/to/swlc_register_mcp.py",
              "--register", "/full/path/to/my-register"]}}}
   ```

Status and review answers then use today's date. The server reads the files
again on each call, so an edit shows at once.

## Propose end-of-life dates

A separate command, `swlc_register_propose.py`, reads your register and
writes two new files. It never changes your register and never uses the
network. It reads the data that ships with this tool, or a data folder you
name with `--data`. A fresh download is a separate `refresh_data.py` run, and
only when you ask for it by name.

```bash
python3 swlc_register_propose.py --register /full/path/to/my-register \
  --out /full/path/to/proposal
```

The output folder must be outside the register. The command refuses to
replace an earlier proposal.

- `proposed-changes.csv` has one row for each date, keyed by `version_id`.
  The columns are `publisher`, `field`, `current_value`, `proposed_value`,
  `matched_product`, `matched_cycle`, `snapshot_date`, `match_basis`,
  `proposal_code`, `decision` (blank, for you), `source` and `note`.
- `proposal_code` is `new` when the register has no date. It is `differs`
  when you typed another date. The command never applies either one. A
  `differs` row is a decision for you. A date you typed may come from your
  contract, so keep it until you check.
- `review-list.csv` holds versions the command does not guess: no match,
  more than one cycle, a list of versions in one cell, a catalog that says
  support ended with no date, a date you typed where the catalog has none, and any version that has a `vendor_notice`.
  It has no dates.
- The catalog's `eol` fills `eol_date`. It often means the end of security
  fixes. The catalog's `support` fills `support_ends`. It often means the
  end of active support. Vendors use their own terms. The catalog's
  extended support date shows in `note` only. It never goes in
  `extended_support_ends`, which is support you hold.
- Every proposal comes from a community catalog. It is not a vendor
  statement. Check the vendor's page before you edit your register.

A proposal for a real register may hold confidential names. Keep it on your
machine. The made-up demo needs `--data tests/fixtures/data`, because the
bundled data holds real products and the demo holds made-up ones.

### What leaves your machine

Whatever a tool returns goes to the AI provider of your client.

- **By default:** IDs, dates, statuses and counts. Names come back empty. You
  look up an ID in your own files.
- **With `--include-names`** added to `args`: also application, owner team,
  software, publisher and reviewer role names.
- **Never:** compensating controls, risk owner, approver and requester.

IDs are still your data. Each must be a prefix and a number, such as
`APP-12`, so an ID cannot carry a name. Ask whoever owns the data before you
connect a real register.

### What goes in the files

The first line of each template lists the columns.

| File | ID form | Notes |
|---|---|---|
| `applications` | `APP-1` | `owner_id` may be empty. |
| `owners` | `OWN-1` | One row for each team. |
| `software_versions` | `VER-1` | Dates may be empty. |
| `application_software` | none | Which application runs which version. |
| `exceptions` | `EXC-1` | `expires_on` is required. |
| `reviews` | `REV-1` | `quarter` looks like `2027-Q1`. |

- `extended_support_ends` is optional. It is the date a paid or later support
  period ends, if you hold one. It comes back in every answer. It never changes
  the status, because the register cannot check that the support was bought.
  A file without this column still works.
- `vendor_notice` is optional. Put the web address (`https://...`) of the
  vendor's notice that a version is unsupported. Use it when the vendor gives
  no date. The version keeps the status `unknown`. It shows in
  `applications_vendor_unsupported` and as `vendor_says_unsupported` in every
  answer. The address itself comes back only with `--include-names`. A file
  without this column still works.
- `date_source` is optional. Write where the dates came from, in up to 200
  characters. A web address, a contract name or a note all work. It may name an
  internal document, so it comes back only with `--include-names`.
- `date_checked` is optional. It is the day someone last checked the dates, as a
  date. It comes back in every answer, and is empty when you leave it blank.
  Neither column changes a status. `--check` prints how many versions have a
  source. A file without these columns still works.
- Write dates as `2027-03-01`. Spreadsheets often change them, so run the
  check after each save.
- A version with no `eol_date` has the status `unknown`, never `supported`.
  The past end-of-life answer says how many such versions are in use.
- Limits: 25 software versions and 100 reviews for one application, 10
  exceptions for one version, and 10 MB for one file.
- A review cannot be completed before its quarter starts.
- One bad row stops all answers until you fix it. A partial answer would
  count too few.

## Which applications run past end of life?

Tool: `applications_past_eol`. **168 applications**, on 7 pages. The first
five:

| ID | Application | Owner | Software | End of life | Exception |
|---|---|---|---|---|---|
| APP-0001 | Payroll Desk | Finance Systems | Example SQL 14 | 2025-11-30 | none |
| APP-0003 | Ticket Queue | Support Desk | Northwind Gateway 4.1 | 2026-06-30 | EXC-0001, to 2027-03-31 |
| APP-0005 | Records Archive | Records Office | Redwood Backup 1.0 | 2026-01-31 | EXC-0002, expired 2026-09-30 |
| APP-0007 | Visitor Log | none | Tidewater Suite 4.2 | 2026-03-31 | none |
| APP-0009 | Campaign Planner | Records Office | Quillbase Database 12.0 | 2026-10-24 | none |

## Which applications have no owner?

Tool: `applications_without_owner`. **72 applications**, on 3 pages. The
first five:

| ID | Application | Worst status |
|---|---|---|
| APP-0007 | Visitor Log | `past_eol` |
| APP-0010 | Report Builder | `supported` |
| APP-0027 | Ember Scheduler | `past_eol` |
| APP-0057 | Granite Catalog | `supported` |
| APP-0064 | Thistle Tracker | `supported` |

## Which applications are due for review?

Tool: `applications_due_for_review`. Due means no completed review in the
check date's calendar quarter, 2026-Q4. **359 applications**, on 15 pages.
The first five:

| ID | Application | Last review |
|---|---|---|
| APP-0002 | Expense Portal | 2026-08-11 |
| APP-0005 | Records Archive | 2026-05-19 |
| APP-0007 | Visitor Log | none |
| APP-0009 | Campaign Planner | 2026-09-30 |
| APP-0010 | Report Builder | 2026-07-28 |

## A run through a real client

Run on 2026-12-17 with Claude Code 2.1.352 and model `claude-sonnet-5-5`,
on macOS. The client's built-in tools were off, so the server was its only
tool. The file `mcp.json` holds the settings shown under "Connect a client".

```bash
claude -p "Using the register tools, which applications run past end of life, and is any of them covered by an exception?" \
  --mcp-config mcp.json --strict-mcp-config --tools "" \
  --allowedTools "mcp__register__*" --setting-sources ""
```

It called `applications_past_eol` seven times, one for each page. The start of
its answer:

> **168 applications run software past end of life, and 36 of them have a current exception for at least one version.** Only 33 of those are fully covered. The register assesses status as of 2026-10-24, not today (2026-12-17).
>
> | Exception position | Applications |
> |---|---|
> | All past-EOL software covered by a current exception | 33 |
> | Partly covered (another past-EOL version has none) | 3 |
> | Exception expired | 30 |
> | No exception | 102 |
> | **Total** | **168** |

The rest of the answer listed the application IDs by product. The four counts
and the total match a separate count made from the CSV files. The ID lists
were not checked one by one.

A second run on 2026-12-17 used `--register`, without `--include-names`, on a
copy of the made-up files. Asked which applications have no owner and what the
first two run, the client made five calls and answered with IDs. None of the
application, team, software or publisher names in those files appeared in any
tool result.

## What is demonstrated

- A six-table model with a generator that reproduces the files byte for byte
  (`tests/test_register.py`).
- Five read-only tools whose answers match their declared output schemas
  (`tests/test_register.py`).
- While serving all five tools, the server makes no network call, starts no
  process and writes no file (an audit-hook test in
  `tests/test_register.py`).
- Your own register from six CSV files: names hidden unless turned on, and a
  check that reports problems without cell contents
  (`tests/test_register_own.py`).
- Two questions answered through one real client, one time each.

## What is not demonstrated

- Any other client, operating system or model.
- The vendor notice on the 1,000-application demo. The demo has none, so
  that tool answers zero there. It is tested only on made-up files in
  `tests/test_register_own.py`.
- The MCP 2026-07-28 revision. The server speaks 2025-11-25 and earlier,
  which use an `initialize` handshake. A client that supports only
  2026-07-28 cannot use it ([#136](https://github.com/evemcgivern/software-lifecycle/issues/136)).
- A log of tool calls ([#137](https://github.com/evemcgivern/software-lifecycle/issues/137)).
- A time limit on a call. A call reads six local files of up to 10 MB each.
- A database, sign-in, roles or more than one user.
- A run on a real organisation's register. Your own register is tested only
  with made-up files.
- Speed at any size. The 1,000 applications use only 11 software versions.
- Protection from someone who can edit the repo. The made-up label is a
  guard against mistakes, not access control.
- A sandbox. The server is limited by its own code, not by the operating
  system.
- An independent security assessment.
