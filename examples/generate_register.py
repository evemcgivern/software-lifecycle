#!/usr/bin/env python3
"""Write the made-up demo application register.

Run from the repo root: `python3 examples/generate_register.py`. It writes
six CSV files to examples/register/. Every application, owner, product,
date, exception and review is invented. There are 1,000 applications. The
first ten are written out by hand below, so each planted case can be read
here. A fixed seed makes the other 990, so the output never changes.

The product, publisher and team names come from the demo estate in
examples/generate.py. EXC-0001 and EXC-0002 repeat the made-up values in
examples/exceptions.csv.
"""
from __future__ import annotations

import argparse
import csv
import random
from pathlib import Path

HERE = Path(__file__).resolve().parent
LABEL = "made-up"
SEED = 20261024
TOTAL_APPS = 1000

OWNERS = [
    ("OWN-01", "Finance Systems"),
    ("OWN-02", "Infrastructure"),
    ("OWN-03", "Support Desk"),
    ("OWN-04", "HR Systems"),
    ("OWN-05", "Records Office"),
]

# (app_id, name, owner_id). An empty owner_id means no owner.
APPLICATIONS = [
    ("APP-0001", "Payroll Desk", "OWN-01"),
    ("APP-0002", "Expense Portal", "OWN-01"),
    ("APP-0003", "Ticket Queue", "OWN-03"),
    ("APP-0004", "Staff Directory", "OWN-04"),
    ("APP-0005", "Records Archive", "OWN-05"),
    ("APP-0006", "Timesheet Hub", "OWN-04"),
    ("APP-0007", "Visitor Log", ""),
    ("APP-0008", "Asset Tracker", "OWN-02"),
    ("APP-0009", "Campaign Planner", "OWN-05"),
    ("APP-0010", "Report Builder", ""),
]

# (version_id, product, version, publisher, support_ends, eol_date)
SOFTWARE_VERSIONS = [
    ("VER-01", "Tidewater Suite", "4.2", "Example Corp",
     "2024-06-30", "2026-03-31"),
    ("VER-02", "Tidewater Suite", "6.0", "Example Corp",
     "2028-06-30", "2029-06-30"),
    ("VER-03", "Example SQL", "14", "Sample Systems Inc",
     "2024-11-30", "2025-11-30"),
    ("VER-04", "Example SQL", "16", "Sample Systems Inc",
     "2028-11-30", "2031-11-30"),
    ("VER-05", "Brightline Editor", "7.0", "Fictional Software Ltd",
     "2025-12-31", "2028-12-31"),
    ("VER-06", "Brightline Editor", "8.0", "Fictional Software Ltd",
     "2028-12-31", "2030-12-31"),
    ("VER-07", "Northwind Gateway", "4.1", "Northwind Software",
     "2025-06-30", "2026-06-30"),
    ("VER-08", "Redwood Backup", "1.0", "Sample Systems Inc",
     "2025-01-31", "2026-01-31"),
    ("VER-09", "Lantern Viewer", "11.4", "Example Corp",
     "2026-12-31", "2027-03-31"),
    ("VER-10", "Copperfield Notes", "2.3", "Placeholder Labs",
     "2028-03-31", "2029-03-31"),
    # End of life on the check date itself.
    ("VER-11", "Quillbase Database", "12.0", "Placeholder Labs",
     "2025-10-24", "2026-10-24"),
]

# version_id: (date_source, date_checked). Made up. Other versions have none.
DATE_SOURCES = {
    "VER-01": ("example.invalid vendor page", "2026-09-15"),
    "VER-03": ("example.invalid vendor page", "2026-09-15"),
    "VER-05": ("example contract, section 4", "2026-06-30"),
    "VER-07": ("", "2026-02-10"),
}

APPLICATION_SOFTWARE = [
    ("APP-0001", "VER-02"), ("APP-0001", "VER-03"),
    ("APP-0002", "VER-05"), ("APP-0002", "VER-09"),
    ("APP-0003", "VER-04"), ("APP-0003", "VER-07"),
    ("APP-0004", "VER-02"), ("APP-0004", "VER-04"),
    ("APP-0005", "VER-08"), ("APP-0005", "VER-10"),
    ("APP-0006", "VER-04"), ("APP-0006", "VER-06"),
    ("APP-0007", "VER-01"),
    ("APP-0008", "VER-06"), ("APP-0008", "VER-09"),
    ("APP-0009", "VER-06"), ("APP-0009", "VER-11"),
    ("APP-0010", "VER-10"),
]

# (reference, version_id, compensating_controls, risk_owner, approver,
#  requested_by, expires_on). An exception covers every application that
# runs the version.
EXCEPTIONS = [
    ("EXC-0001", "VER-07",
     "Isolated network segment; no internet access",
     "Infrastructure lead", "Security lead", "Asset owner", "2027-03-31"),
    ("EXC-0002", "VER-08",
     "Offline copies only; restore tested quarterly",
     "Records lead", "Security lead", "Asset owner", "2026-09-30"),
]

# (review_id, app_id, quarter, completed_on, reviewer_role). Completed
# reviews only. APP-0007 has none.
REVIEWS = [
    ("REV-0001", "APP-0001", "2026-Q3", "2026-07-14", "Application owner"),
    ("REV-0002", "APP-0001", "2026-Q4", "2026-10-06", "Application owner"),
    ("REV-0003", "APP-0002", "2026-Q3", "2026-08-11", "Application owner"),
    ("REV-0004", "APP-0003", "2026-Q4", "2026-10-13", "Application owner"),
    ("REV-0005", "APP-0004", "2026-Q4", "2026-10-20", "ITAM lead"),
    ("REV-0006", "APP-0005", "2026-Q2", "2026-05-19", "ITAM lead"),
    ("REV-0007", "APP-0006", "2026-Q4", "2026-10-02", "Application owner"),
    ("REV-0008", "APP-0008", "2026-Q4", "2026-10-09", "Infrastructure lead"),
    ("REV-0009", "APP-0009", "2026-Q3", "2026-09-30", "Application owner"),
    ("REV-0010", "APP-0010", "2026-Q3", "2026-07-28", "ITAM lead"),
]

# Words for the generated application names, 40 by 25.
AREAS = (
    "Amber Aspen Basalt Beacon Birch Bramble Cedar Cinder Cobalt Comet "
    "Coral Cypress Delta Ember Fern Flint Garnet Granite Harbor Hazel "
    "Indigo Juniper Kestrel Lagoon Larch Lichen Maple Meadow Nimbus Onyx "
    "Opal Orchid Pebble Quartz Raven Sable Sienna Slate Thistle Willow"
).split()
KINDS = (
    "Archive Board Booking Broker Catalog Console Desk Digest Directory "
    "Gateway Intake Journal Ledger Locker Monitor Planner Portal Queue "
    "Register Relay Roster Scheduler Tracker Vault Viewer"
).split()

# How often a generated application picks each version, VER-01 to VER-11.
# Supported versions weigh most, so a small share is past end of life.
WEIGHTS = (2, 25, 3, 25, 5, 20, 2, 2, 6, 14, 1)


def generated() -> tuple:
    """(applications, links, reviews) for APP-0011 onwards."""
    rng = random.Random(SEED)
    names = [a + " " + k for a in AREAS for k in KINDS]
    rng.shuffle(names)
    versions = [row[0] for row in SOFTWARE_VERSIONS]
    owners = [row[0] for row in OWNERS]
    apps, links, reviews = [], [], []
    for n in range(len(APPLICATIONS) + 1, TOTAL_APPS + 1):
        app_id = "APP-%04d" % n
        owner = "" if rng.random() < 0.06 else rng.choice(owners)
        apps.append((app_id, names.pop(), owner))
        picked = set()
        for _ in range(rng.choice((1, 1, 2, 2, 3))):
            picked.add(rng.choices(versions, WEIGHTS)[0])
        links.extend((app_id, v) for v in sorted(picked))
        draw = rng.random()
        if draw >= 0.05:  # the rest have never been reviewed
            quarter, month, days = (
                ("2026-Q4", 10, 23) if draw >= 0.35 else
                ("2026-Q3", 8, 28) if draw >= 0.12 else
                ("2026-Q2", 5, 28))
            reviews.append((
                "REV-%04d" % (len(REVIEWS) + len(reviews) + 1), app_id,
                quarter,
                "2026-%02d-%02d" % (month, rng.randrange(1, days + 1)),
                rng.choice(("Application owner", "ITAM lead",
                            "Infrastructure lead"))))
    return apps, links, reviews


_APPS, _LINKS, _REVIEWS = generated()
APPLICATIONS += _APPS
APPLICATION_SOFTWARE += _LINKS
REVIEWS += _REVIEWS

TABLES = {
    "owners": (("owner_id", "team_name"), OWNERS),
    "applications": (("app_id", "app_name", "owner_id"), APPLICATIONS),
    "software_versions": (("version_id", "product", "version", "publisher",
                           "support_ends", "eol_date", "date_source",
                           "date_checked"),
                          [row + DATE_SOURCES.get(row[0], ("", ""))
                           for row in SOFTWARE_VERSIONS]),
    "application_software": (("app_id", "version_id"), APPLICATION_SOFTWARE),
    "exceptions": (("reference", "version_id", "compensating_controls",
                    "risk_owner", "approver", "requested_by", "expires_on"),
                   EXCEPTIONS),
    "reviews": (("review_id", "app_id", "quarter", "completed_on",
                 "reviewer_role"), REVIEWS),
}


def write(out: Path) -> None:
    out.mkdir(parents=True, exist_ok=True)
    for name, (columns, rows) in TABLES.items():
        with open(out / (name + ".csv"), "w", newline="",
                  encoding="utf-8") as fh:
            writer = csv.writer(fh, lineterminator="\n")
            writer.writerow(("data_label",) + columns)
            writer.writerows((LABEL,) + row for row in rows)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--out", default=str(HERE / "register"),
                        help="folder to write (default: examples/register)")
    write(Path(parser.parse_args().out))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
