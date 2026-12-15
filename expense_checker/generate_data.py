"""Seed reproducible synthetic claims and historical rows."""

import argparse
import csv
import random
from datetime import date, timedelta
from pathlib import Path


CATEGORIES = ("meal", "cab", "hotel", "train")
VENDORS = {"meal": "Cafe 12", "cab": "City Cabs", "hotel": "Value Inn", "train": "Railways"}


def generate_claims(count: int, seed: int) -> list[dict[str, object]]:
    rng = random.Random(seed)
    start = date(2026, 1, 1)
    rows = []
    for index in range(count):
        category = rng.choice(CATEGORIES)
        rows.append({"claim_id": f"CL-{index + 1:06d}", "employee_id": f"E{rng.randint(1, 100):03d}", "vendor": VENDORS[category], "date": (start + timedelta(days=rng.randint(0, 364))).isoformat(), "amount": round(rng.uniform(100, 6000), 2), "category": category, "receipt_id": f"R-{index + 1:06d}"})
    return rows


def write_csv(path: Path, rows: list[dict[str, object]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8") as output:
        writer = csv.DictWriter(output, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--dev", type=int, default=100)
    parser.add_argument("--history", type=int, default=50000)
    parser.add_argument("--seed", type=int, default=20261214)
    parser.add_argument("--output", type=Path, default=Path("data"))
    args = parser.parse_args()
    write_csv(args.output / "dev_claims.csv", generate_claims(args.dev, args.seed))
    write_csv(args.output / "claim_history.csv", generate_claims(args.history, args.seed + 1))


if __name__ == "__main__":
    main()
