---
name: itam-review-report
description: Write the review cadence report from the application register. Use for the question "which applications are due for review this quarter, and what happened at the last review". Part of the itam-expert set. Works in any agent.
---

# Review report

Follow the rules in `skills/itam-expert/SKILL.md`. You report. You do not review.

## Get the data

1. `applications_due_for_review`: applications with no completed review in the
   current quarter. Each row has its last review.
2. `get_application`: all reviews of one application.

No tool? Ask the person for the `--check` counts and the quarter they want.

## Report in this order

1. **Answer.** One sentence: how many applications are due, and for which quarter.
2. **Never reviewed.** List these first. They have no last review.
3. **Longest overdue.** Then the rows with the oldest last review. At most 10. Show IDs.
4. **Cadence.** Say what share of applications had a review this quarter.
5. **Decisions.** Who reviews each group and by when. Mark each **Decision needed:**.

## Limits

- Due means no completed review in the current calendar quarter. Say that.
- The register holds the date and the reviewer role. It does not hold what the review found.
- A completed review is not proof that the software is supported.
