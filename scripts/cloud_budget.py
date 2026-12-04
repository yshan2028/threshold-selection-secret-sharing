"""Calculate an explicitly supplied quotation; never invent rates or claim a cap."""
import argparse
import json
import math
from pathlib import Path


def estimate(value):
    keys = ("instance_count", "hours", "compute_per_instance_hour", "disk_total_per_hour",
            "ipv4_total_per_hour", "egress_and_other_fixed", "reserve_fraction", "approved_cap")
    if any(type(value.get(k)) not in (int, float) or not math.isfinite(value[k])
           or value[k] < 0 for k in keys):
        raise ValueError("Complete finite nonnegative quoted rates/cap are required; null is not zero.")
    if (not value.get("official_quote_url") or not value.get("quote_date")
            or not value.get("provider") or not value.get("region")):
        raise ValueError("Dated official provider/region quotation is required.")
    if value["instance_count"] < 1 or value["hours"] <= 0 or value["approved_cap"] <= 0:
        raise ValueError("Positive resources, duration and approved cap are required.")
    hourly = (value["instance_count"] * value["compute_per_instance_hour"]
              + value["disk_total_per_hour"] + value["ipv4_total_per_hour"])
    base = hourly * value["hours"] + value["egress_and_other_fixed"]
    total = base * (1 + value["reserve_fraction"])
    return {"estimated_total": round(total, 2), "currency": value["currency"],
            "within_supplied_cap": total <= value["approved_cap"],
            "not_a_billing_guarantee": True}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("quotation", type=Path)
    args = parser.parse_args()
    try:
        print(json.dumps(estimate(json.loads(args.quotation.read_text())), indent=2))
    except ValueError as exc:
        parser.exit(2, f"NOT QUOTED: {exc}\n")
