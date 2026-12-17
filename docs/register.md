# Demo application register

A small register that an AI agent can query over MCP. It is meant for small
and medium businesses, not large enterprises. It holds 1,000 applications. **All of its data is
made up.** No row describes a real organisation, application or person.

It is separate from [the counts server](mcp-setup.md). That one is for real
inventories and returns only counts. This one returns names and rows, so it
reads only the demo files.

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

Each tool declares an output schema and returns structured content. The
three list tools return 25 applications a page, with the total in `count` and
the number of pages in `pages`. The
server refuses more than 60 calls a minute. Status and review answers use the fixed check
date 2026-10-24.

## Connect a client

Add this to the client's MCP settings, with the full path to your copy:

```json
{"mcpServers": {"register": {"command": "python3",
  "args": ["/full/path/to/swlc_register_mcp.py"]}}}
```

On Windows use `py` for `python3`.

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

## What is demonstrated

- A six-table model with a generator that reproduces the files byte for byte
  (`tests/test_register.py`).
- Four read-only tools whose answers match their declared output schemas
  (`tests/test_register.py`).
- While serving all four tools, the server makes no network call, starts no
  process and writes no file (an audit-hook test in
  `tests/test_register.py`).
- One question answered through one real client, once.

## What is not demonstrated

- Any other client, operating system or model. The run above was not repeated.
- The MCP 2026-07-28 revision. The server speaks 2025-11-25 and earlier,
  which use an `initialize` handshake. A client that supports only
  2026-07-28 cannot use it ([#136](https://github.com/evemcgivern/software-lifecycle/issues/136)).
- A log of tool calls ([#137](https://github.com/evemcgivern/software-lifecycle/issues/137)).
- A time limit on a call. A call reads six small local files.
- A database, sign-in, roles or more than one user.
- Real data, or speed at any size. The 1,000 applications use only 11
  software versions.
- Protection from someone who can edit the repo. The made-up label is a
  guard against mistakes, not access control.
- A sandbox. The server is limited by its own code, not by the operating
  system.
- An independent security assessment.
