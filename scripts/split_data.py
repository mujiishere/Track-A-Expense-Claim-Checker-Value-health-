"""Seeded split script: seals at least 30 test claims before any tuning."""
from __future__ import annotations

import json
import random
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
RAW_CLAIMS = ROOT / "data" / "raw" / "all_claims.json"
PROCESSED_DIR = ROOT / "data" / "processed"
SEED = 42
TEST_SIZE = 30


def main() -> None:
    if not RAW_CLAIMS.exists():
        raise FileNotFoundError(f"Run scripts/generate_data.py first: {RAW_CLAIMS} missing")

    claims = json.loads(RAW_CLAIMS.read_text(encoding="utf-8"))
    rng = random.Random(SEED)
    indices = list(range(len(claims)))
    rng.shuffle(indices)

    test_idx = set(indices[:TEST_SIZE])
    test_claims = [claims[i] for i in sorted(test_idx)]
    dev_claims = [claims[i] for i in range(len(claims)) if i not in test_idx]

    PROCESSED_DIR.mkdir(parents=True, exist_ok=True)
    (PROCESSED_DIR / "sealed_test.json").write_text(json.dumps(test_claims, indent=2), encoding="utf-8")
    (PROCESSED_DIR / "dev.json").write_text(json.dumps(dev_claims, indent=2), encoding="utf-8")
    print(f"Split complete (seed={SEED}): dev={len(dev_claims)}, sealed_test={len(test_claims)}")


if __name__ == "__main__":
    main()
