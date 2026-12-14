"""Compare portable inference with locally saved original ML v3-C decisions."""

import argparse
import json
from pathlib import Path
from typing import cast

from carat_algorithms.core import CheckStatus
from carat_algorithms.text.trademark_consistency.model import PortableTrademarkPredictor


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--weights-dir", type=Path, required=True)
    parser.add_argument("--decisions", type=Path, required=True)
    args = parser.parse_args()
    rows = cast(list[dict[str, str]], json.loads(args.decisions.read_text(encoding="utf-8")))
    if len(rows) != 208:
        raise ValueError("Expected 208 reference decisions")
    predictor = PortableTrademarkPredictor(args.weights_dir)
    statuses = {"MATCH": CheckStatus.PASS, "MISMATCH": CheckStatus.WARNING, "REVIEW": CheckStatus.REVIEW}
    differences = []
    for index, row in enumerate(rows, start=1):
        result = predictor.predict(row["brand"], row["text"])
        if result is None:
            raise FileNotFoundError("Portable weights missing")
        if result.status != statuses[row["expected"]]:
            differences.append(index)
    print("Matching model decisions:", len(rows) - len(differences), "/", len(rows))
    if differences:
        print("Different row numbers:", differences)
        raise SystemExit(1)
    print("Parity OK")


if __name__ == "__main__":
    main()
