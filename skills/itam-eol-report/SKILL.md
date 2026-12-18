---
name: itam-eol-report
description: Write the end of life and end of support report from the application register. Use for the question "which applications run software that is past, or near, the end of vendor support". Part of the itam-expert set. Works in any agent.
---

# End of life report

Follow the rules in `skills/itam-expert/SKILL.md`. You report. You do not decide.

## Get the data

Use these tools of the register server. Each returns 25 applications a page.
Ask for every page before you give a total.

1. `applications_past_eol`: applications on a version past its end of life date.
   It also gives `versions_without_eol_date`.
2. `applications_vendor_unsupported`: applications on a version the vendor calls
   unsupported, with or without a date.
3. `get_application`: one application, when the reader asks about it.

No tool? Ask the person to run `--check` and give you the counts it prints.

## Report in this order

1. **Answer.** One sentence: how many applications run past end of life, as of which date.
2. **Counts.** Past end of life. On a vendor notice with no date. With no date and no notice.
3. **Top rows.** At most 10 rows, oldest end of life date first. Show IDs.
   Show names only if the tool returned them.
4. **What is not known.** Versions with no date are gaps. They are not safe.
   Say how many.
5. **Extended support.** For each row with `extended_support_ends`, show the date.
   Say that the register cannot check that the support was bought.
6. **Exceptions.** For each row, say if an exception covers it and if it has expired.
7. **Decisions.** For each row the owner chooses replace, upgrade, retire or accept the
   risk. Mark each **Decision needed:**.

## Limits

- Use the dates the register holds. Do not look up or guess a date.
- Say which check date the answer used.
- A past end of life status is a support fact. It does not mean the software is
  attacked or broken.
