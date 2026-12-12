"""Generate a reproducible synthetic history for the offline demo."""
import argparse
import csv
from datetime import date, timedelta
from pathlib import Path
from random import Random

from dynamix import constants as C


def generate(path: Path, draws: int, seed: int) -> None:
    if path.resolve() == (C.REPO_ROOT / "DATA.csv").resolve():
        raise ValueError("Choose a demo destination outside the repository DATA.csv path")
    if draws < 1:
        raise ValueError("draws must be positive")
    rng = Random(seed)
    start = date(2000, 1, 1)
    # Check the final date before creating the destination.
    _ = start + timedelta(days=draws - 1)
    with path.open("x", encoding="utf-8", newline="") as stream:
        writer = csv.writer(stream, lineterminator="\n")
        writer.writerow(["Date", *(f"TS_{i}" for i in range(1, 8))])
        for offset in range(draws):
            main = sorted(rng.sample(range(1, 51), 5))
            stars = sorted(rng.sample(range(1, 13), 2))
            writer.writerow([(start + timedelta(days=offset)).strftime("%d/%m/%Y"), *main, *stars])


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--draws", type=int, default=200)
    parser.add_argument("--seed", type=int, default=42)
    args = parser.parse_args()
    generate(args.output, args.draws, args.seed)
    print(f"Generated {args.draws} synthetic draws at {args.output.resolve()} (seed {args.seed})")


if __name__ == "__main__":
    main()
