#!/usr/bin/env python3
"""Screen Open E-Commerce 1.0 and print the counts of Section 4.1.

Streams the file from Harvard Dataverse, checks its MD5 against the
repository metadata and prints row counts, the date range and respondent
counts as JSON. No row-level data are saved. Needs network access.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import io
import json
import urllib.request
from collections import Counter
from datetime import date
from typing import TextIO

DATASET_DOI = "10.7910/DVN/YGLYDY"
DATASET_VERSION = 1
DATAFILE_ID = 7616235
DATAFILE_NAME = "amazon-purchases.csv"
METADATA_URL = (
    "https://dataverse.harvard.edu/api/datasets/:persistentId/"
    f"?persistentId=doi:{DATASET_DOI}"
)
DATAFILE_URL = f"https://dataverse.harvard.edu/api/access/datafile/{DATAFILE_ID}"
ABSTRACT_COVERAGE_END = date(2022, 12, 31)
COLLECTION_END = date(2023, 3, 20)


class HashingReader(io.RawIOBase):
    """Pass through a binary response while hashing the exact downloaded bytes."""

    def __init__(self, response: object, digest: object) -> None:
        self.response = response
        self.digest = digest

    def readable(self) -> bool:
        return True

    def readinto(self, buffer: bytearray) -> int:
        chunk = self.response.read(len(buffer))
        if not chunk:
            return 0
        self.digest.update(chunk)
        buffer[: len(chunk)] = chunk
        return len(chunk)

    def close(self) -> None:
        try:
            self.response.close()
        finally:
            super().close()


def six_year_cutoff(screening_date: date) -> date:
    try:
        return screening_date.replace(year=screening_date.year - 6)
    except ValueError:
        return screening_date.replace(year=screening_date.year - 6, day=28)


def read_file_metadata() -> tuple[str, int]:
    request = urllib.request.Request(
        METADATA_URL, headers={"User-Agent": "open-ecommerce-screen/1.0"}
    )
    with urllib.request.urlopen(request, timeout=60) as response:
        payload = json.load(response)

    version = payload["data"]["latestVersion"]
    if int(version["versionNumber"]) != DATASET_VERSION:
        raise RuntimeError(
            "Dataverse latest version changed; verify the new version before screening."
        )

    matching = [
        entry["dataFile"]
        for entry in version["files"]
        if int(entry["dataFile"]["id"]) == DATAFILE_ID
    ]
    if len(matching) != 1 or matching[0]["filename"] != DATAFILE_NAME:
        raise RuntimeError("The expected version-1 CSV file was not found.")

    checksum = matching[0]["checksum"]
    if checksum["type"].upper() != "MD5":
        raise RuntimeError("Unexpected Dataverse checksum type.")
    return checksum["value"].lower(), int(matching[0]["filesize"])


def screen_rows(rows: TextIO, screening_date: date) -> dict[str, object]:
    cutoff = six_year_cutoff(screening_date)
    counts: Counter[str] = Counter()
    by_year_recent: Counter[int] = Counter()
    by_year_abstract_period: Counter[int] = Counter()
    respondents_to_collection_end: set[str] = set()
    first_date: date | None = None
    last_date: date | None = None

    reader = csv.DictReader(rows)
    required_columns = {"Order Date", "Survey ResponseID"}
    if not required_columns.issubset(reader.fieldnames or []):
        raise ValueError("The CSV is missing required date or respondent columns.")

    for row in reader:
        counts["rows_total"] += 1
        raw_date = (row.get("Order Date") or "").strip()
        try:
            event_date = date.fromisoformat(raw_date)
        except ValueError:
            counts["unparseable_dates"] += 1
            continue

        first_date = event_date if first_date is None else min(first_date, event_date)
        last_date = event_date if last_date is None else max(last_date, event_date)

        if cutoff <= event_date <= screening_date:
            counts["rows_in_six_year_window"] += 1
            by_year_recent[event_date.year] += 1

        if cutoff <= event_date <= min(ABSTRACT_COVERAGE_END, screening_date):
            counts["rows_in_abstract_coverage"] += 1
            by_year_abstract_period[event_date.year] += 1

        if cutoff <= event_date <= min(COLLECTION_END, screening_date):
            counts["rows_through_collection_end"] += 1
            response_id = (row.get("Survey ResponseID") or "").strip()
            if response_id:
                respondents_to_collection_end.add(response_id)

        if event_date > COLLECTION_END:
            counts["rows_after_collection_end"] += 1

    return {
        "screening_date": screening_date.isoformat(),
        "rolling_six_year_start": cutoff.isoformat(),
        "abstract_coverage_end": ABSTRACT_COVERAGE_END.isoformat(),
        "paper_collection_end": COLLECTION_END.isoformat(),
        "rows_total": counts["rows_total"],
        "unparseable_dates": counts["unparseable_dates"],
        "date_min": first_date.isoformat() if first_date else None,
        "date_max": last_date.isoformat() if last_date else None,
        "rows_in_six_year_window": counts["rows_in_six_year_window"],
        "rows_in_abstract_coverage": counts["rows_in_abstract_coverage"],
        "rows_through_collection_end": counts["rows_through_collection_end"],
        "respondents_through_collection_end": len(respondents_to_collection_end),
        "rows_after_collection_end": counts["rows_after_collection_end"],
        "rows_by_year_in_six_year_window": dict(sorted(by_year_recent.items())),
        "rows_by_year_in_abstract_coverage": dict(
            sorted(by_year_abstract_period.items())
        ),
    }


def run(screening_date: date) -> dict[str, object]:
    expected_md5, expected_size = read_file_metadata()
    request = urllib.request.Request(
        DATAFILE_URL, headers={"User-Agent": "open-ecommerce-screen/1.0"}
    )
    digest = hashlib.md5()
    with urllib.request.urlopen(request, timeout=120) as response:
        stream = io.TextIOWrapper(
            io.BufferedReader(HashingReader(response, digest)),
            encoding="utf-8-sig",
            newline="",
        )
        result = screen_rows(stream, screening_date)

    actual_md5 = digest.hexdigest()
    if actual_md5 != expected_md5:
        raise RuntimeError(
            "Downloaded file checksum does not match Dataverse metadata."
        )

    result.update(
        {
            "dataset_doi": DATASET_DOI,
            "dataset_version": DATASET_VERSION,
            "datafile_id": DATAFILE_ID,
            "datafile": DATAFILE_NAME,
            "datafile_bytes": expected_size,
            "datafile_md5_verified": actual_md5,
            "record_level_data_saved": False,
        }
    )
    return result


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--screening-date",
        required=True,
        type=date.fromisoformat,
        help="ISO date that ends the rolling six-year window (YYYY-MM-DD)",
    )
    return parser.parse_args()


def main() -> None:
    arguments = parse_args()
    print(json.dumps(run(arguments.screening_date), indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
