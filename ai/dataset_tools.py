"""Rebuild the documented synthetic dataset; training never labels predictions."""

import csv
from pathlib import Path
import random

from core.campus_data import FEATURE_NAMES


def generate_dataset(path=None):
    # Generate balanced mixed-feature teaching examples with reproducible labels.
    # Separate training, validation and test rows before any model is fitted.
    path = Path(path) if path else Path(__file__).parent.parent / "data/priority_dataset.csv"
    rng = random.Random(2026)
    rows = []
    for split, per_class in [("train", 120), ("validation", 30), ("test", 50)]:
        counts = dict.fromkeys(["Low", "Normal", "High", "Critical"], 0)
        while min(counts.values()) < per_class:
            values = [rng.randint(0, 10) for _ in range(4)] + [rng.randint(0, 2000)]
            x = [v / limit for v, limit in zip(values, [10, 10, 10, 10, 2000])]
            score = sum(w * v for w, v in zip([0.30, 0.36, 0.22, 0.07, 0.05], x)) + rng.gauss(0, 0.012)
            label = "Critical" if score >= 0.75 else "High" if score >= 0.50 else "Normal" if score >= 0.25 else "Low"
            if counts[label] < per_class:
                rows.append(values + [label, split])
                counts[label] += 1
    path.parent.mkdir(exist_ok=True, parents=True)
    with path.open("w", newline="", encoding="utf-8") as stream:
        writer = csv.writer(stream)
        writer.writerow(FEATURE_NAMES + ["priority", "split"])
        writer.writerows(rows)
    return len(rows)


if __name__ == "__main__":
    print(f"Created {generate_dataset()} synthetic examples.")
