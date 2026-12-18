---
name: itam-exception-report
description: Write the exception report from the application register. Use for the question "which exceptions cover software past end of life, and which have expired". Part of the itam-expert set. Works in any agent.
---

# Exception report

Follow the rules in `skills/itam-expert/SKILL.md`. You report. You do not approve.

## Get the data

An exception is a recorded decision to keep a version in use after its end of life.
Each version in a tool answer lists its exceptions with a reference, an expiry date
and an `expired` flag.

1. `applications_past_eol`: every row shows the exceptions on each version.
2. `get_application`: one application, when the reader asks about it.

The compensating controls, the risk owner and the approver are never returned. Do not
ask for them. Tell the person to read them in their own register file.

## Report in this order

1. **Answer.** One sentence: how many past end of life versions have an active
   exception, an expired one, or none.
2. **No exception.** These are open findings. List them first. Show IDs.
3. **Expired.** An expired exception is an open finding again. List these next.
4. **Active.** Then the ones that expire soonest. At most 10.
5. **Decisions.** Renew, replace or retire. The approver chooses. Mark each
   **Decision needed:**.

## Limits

- An exception is a decision with an end date. It is not a fix.
- The register shows that an exception exists. It does not show that its controls work.
