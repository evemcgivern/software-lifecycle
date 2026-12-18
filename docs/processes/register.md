# Processes of the demo application register

These three diagrams show what the code does. They do not describe any
organisation's process. On your own register, names are hidden unless you
turn them on, and the check date is today.

## Contents

- [How the server handles a tool call](#how-the-server-handles-a-tool-call)
- [How a version gets its status](#how-a-version-gets-its-status)
- [When an application is due for review](#when-an-application-is-due-for-review)

## How the server handles a tool call

A call is checked before any file is read.

![Flowchart of a tool call](agent-request.png)

Read from `swlc_register_mcp.py`: `dispatch` and `handle_call` (protocol
checks), `call_tool` (argument checks and refusals) and `load` (file checks).
Source: [agent-request.html](agent-request.html).

## How a version gets its status

![Flowchart of the lifecycle status rule](lifecycle-status.png)

Read from `_state` in `swlc/assess.py`, the same rule the command-line tool
uses. Source: [lifecycle-status.html](lifecycle-status.html).

## When an application is due for review

![Flowchart of the review rule](review-due.png)

Read from `applications_due_for_review` in `swlc_register_mcp.py`. Source:
[review-due.html](review-due.html).

## Not checked

- The diagrams are drawn by hand from the code. No test compares them with it.
