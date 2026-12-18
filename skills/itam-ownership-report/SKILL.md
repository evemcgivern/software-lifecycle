---
name: itam-ownership-report
description: Write the ownership report from the application register. Use for the question "which applications have no owner, and how risky are they". Part of the itam-expert set. Works in any agent.
---

# Ownership report

Follow the rules in `skills/itam-expert/SKILL.md`. You report. You do not assign people.

## Get the data

1. `applications_without_owner`: applications with no owner. It gives the worst
   lifecycle status of the software each one runs.
2. `get_application`: one application, when the reader asks about it.

No tool? Ask the person for the count that `--check` prints and the number of rows
with a blank `owner_id`.

## Report in this order

1. **Answer.** One sentence: how many applications have no owner.
2. **Risk order.** Sort the rows by worst status: past end of life first, then ends
   soon, then unknown, then mainstream support ended, then supported. Show IDs.
3. **Share.** Say what share of all applications have no owner.
4. **Why it matters.** An application with no owner has nobody to accept a risk, ask
   for a budget or retire it. Say that once.
5. **Decisions.** Name the role that should own each group. The tool names roles. You
   never name people. Mark each **Decision needed:**.

## Limits

- An owner is a team or a role. Do not ask for a person's name.
- The register shows an owner ID. It does not show if the owner knows about the application.
