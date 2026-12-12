"""Generate a reproducible synthetic history for the offline demo."""
import argparse
import csv
import math
from datetime import date, timedelta
from pathlib import Path
from random import Random

from dynamix import constants as C


def generate(path: Path, draws: int, seed: int, *, ball: int = 1, weight: float = 1.0) -> None:
    """Multiply one main ball's fair marginal inclusion probability by weight."""
    if type(ball) is not int or not 1 <= ball <= 50:
        raise ValueError("ball must be a main number from 1 through 50")
    if (type(weight) not in (int, float) or not 0 <= weight <= 10
            or not math.isfinite(weight)):
        raise ValueError("weight must be finite and between 0 and 10 inclusive")
    if path.resolve() == (C.REPO_ROOT / "DATA.csv").resolve():
        raise ValueError("Choose a demo destination outside the repository DATA.csv path")
    if draws < 1:
        raise ValueError("draws must be positive")
    rng = Random(seed)
    start = date(2000, 1, 1)
    others = [number for number in range(1, 51) if number != ball]
    # Check the final date before creating the destination.
    _ = start + timedelta(days=draws - 1)
    with path.open("x", encoding="utf-8", newline="") as stream:
        writer = csv.writer(stream, lineterminator="\n")
        writer.writerow(["Date", *(f"TS_{i}" for i in range(1, 8))])
        for offset in range(draws):
            if weight == 1:
                main = sorted(rng.sample(range(1, 51), 5))
            else:
                planted = [ball] if rng.random() < weight / 10 else []
                main = sorted(planted + rng.sample(others, 5 - len(planted)))
            stars = sorted(rng.sample(range(1, 13), 2))
            writer.writerow([(start + timedelta(days=offset)).strftime("%d/%m/%Y"), *main, *stars])


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--draws", type=int, default=200)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--ball", type=int, default=1, help="planted main ball (1-50)")
    parser.add_argument("--weight", type=float, default=1.0,
                        help="multiple of fair 10%% inclusion probability (0-10)")
    args = parser.parse_args()
    generate(args.output, args.draws, args.seed, ball=args.ball, weight=args.weight)
    print(f"Generated {args.draws} synthetic draws at {args.output.resolve()} (seed {args.seed})")


if __name__ == "__main__":
    main()
