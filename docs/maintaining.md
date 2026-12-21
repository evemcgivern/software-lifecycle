# Maintaining

Notes for the maintainer. See also "Maintaining" in the
[README](../README.md).

## Go-public day checklist

Reference for the owner. Each step needs repository admin rights. Private vulnerability reporting,
secret scanning and push protection can only be set once the repository
is public.

1. Make the repository public.
2. Turn private vulnerability reporting on. SECURITY.md and the
   issue-template link send reporters there, and no email address is
   given.
3. Turn on secret scanning and push protection.
4. Set fork pull request approval to require approval for all outside
   contributors.
5. Confirm that "Allow GitHub Actions to create and approve pull
   requests" is still on in the Actions settings. The weekly end-of-life
   job opens its pull request with the job token.
6. Re-enable the daily KEV and weekly end-of-life workflows.
7. Run the daily KEV workflow by hand on main with `dry_run=true`, then
   with `dry_run=false`. Do this after the switch, because attestations
   on a private repository need a paid plan.
8. Check the new data release with `gh attestation verify` (the command
   is in the README).
9. Run the weekly end-of-life workflow by hand and merge its pull request
   as an admin, because CI does not run on pull requests opened by the
   job token.

## Release steps

Some releases add a data key that an older tool rejects (for example
`curation.json` `review_versions`). For those, in the same release PR:

1. Raise `MIN_TOOL_VERSION` in `refresh_data.py` to that release's
   version.
2. Raise the pin in `tests/test_bundled_data.py` to the same version.
3. Keep kev-daily off until that release is published.

Done for 0.7.0: `MIN_TOOL_VERSION` is 0.7.0 in that release PR.

## Daily KEV job: reviewing removals

The daily KEV job stops if an entry disappears from the previous verified
data release. The failed run logs the gate reasons and lists the removed
CVE IDs; the run summary also has the sanitized vendor and product names.
A removal is not evidence that a risk has been resolved.

1. Review the removals against the CISA catalog and its change history.
   Keep the last verified release if the removals cannot be explained.
2. In Actions, choose **KEV daily data release**, then **Run workflow**
   on main. Keep `dry_run=true`.
3. Set `allow_removed=true`, enter every removed ID in
   `approved_removals` (comma-separated, no spaces or duplicates), and
   enter a documented `removal_reason` (10 to 200 ASCII letters, digits,
   spaces or . , ; ( ) _ -; at least one letter or digit; no links).
   Leave `override_gate=false` unless a separate volume exception is
   justified. The approved set must exactly equal the removed set;
   missing, extra, duplicate or stale IDs stop the job.
4. Check the dry-run summary. Repeat with `dry_run=false` only after
   approval. The same exact-match gate runs again against the current
   feed, so a new or changed removal needs a new review.
5. Verify the published release and attestation. The approved IDs and
   reason are recorded in the run summary and release notes. Close the
   failure issue once the release passes.

Two limits apply to an approval:

- `approved_removals` holds at most 1,024 characters, which is about 70
  CVE IDs. A larger removal cannot be approved in one run. The job stays
  stopped. Keep the last verified release and open an issue.
- A change of more than 20% in the entry count also stops the job. That
  check is separate. It needs `override_gate=true` and its own reason, in
  addition to the removal approval.

For a local comparison of already downloaded snapshots:

```sh
python3 refresh_data.py check-kev --new new.json --old old.json --digest digest.md
```

The command writes a sanitized change digest even when the gate rejects
a schema-valid snapshot. To review an exception locally, add
`--allow-removed --approved-removals CVE-2099-0001 --removal-reason "Reviewed catalog change"`
with the actual reviewed IDs and reason instead of the example.
