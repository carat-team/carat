"""Run exported research models using only the public input contract."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any, cast

import joblib
import scipy.sparse as sparse

from features import feature_rows, visible_text


def predict(bundle_path: Path, samples: list[dict[str, Any]], artifact_root: Path) -> list[dict[str, Any]]:
    bundle = cast(Any, joblib).load(bundle_path)
    selected = [sample for sample in samples if sample["task"] == bundle["task"]]
    numeric = bundle["scaler"].transform(bundle["dict_vectorizer"].transform(feature_rows(selected, artifact_root)))
    vectorizer = bundle["char_vectorizer"]
    features = (
        cast(Any, sparse).hstack(
            [numeric, vectorizer.transform([visible_text(sample) for sample in selected])], format="csr"
        )
        if vectorizer
        else numeric
    )
    scores = bundle["classifier"].predict_proba(features)[:, 1]
    return [
        {"case_id": sample["case_id"], "score": float(score)} for sample, score in zip(selected, scores, strict=True)
    ]


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--model", type=Path, required=True)
    parser.add_argument("--inputs", type=Path, required=True)
    parser.add_argument("--artifact-root", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    samples = [json.loads(line) for line in args.inputs.read_text(encoding="utf-8").splitlines()]
    predictions = predict(args.model, samples, args.artifact_root)
    args.output.write_text("".join(json.dumps(row) + "\n" for row in predictions), encoding="utf-8")


if __name__ == "__main__":
    main()
