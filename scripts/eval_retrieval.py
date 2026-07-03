import argparse
import json
import sys
from pathlib import Path
from statistics import mean
from typing import Any


ROOT_DIR = Path(__file__).resolve().parents[1]
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from app.rag.retriever import retrieve


def load_cases(path: Path) -> list[dict[str, Any]]:
    cases: list[dict[str, Any]] = []
    with path.open("r", encoding="utf-8") as file:
        for line_number, line in enumerate(file, start=1):
            line = line.strip()
            if not line:
                continue
            case = json.loads(line)
            if not case.get("question"):
                raise ValueError(f"line {line_number}: missing question")
            if not case.get("expected_document_ids"):
                raise ValueError(f"line {line_number}: missing expected_document_ids")
            cases.append(case)
    return cases


def document_ids(docs) -> list[int]:
    ids: list[int] = []
    for doc in docs:
        document_id = doc.metadata.get("document_id")
        try:
            ids.append(int(document_id))
        except (TypeError, ValueError):
            continue
    return ids


def evaluate(cases: list[dict[str, Any]], k: int) -> dict[str, Any]:
    rows: list[dict[str, Any]] = []
    recalls: list[float] = []
    mrrs: list[float] = []

    for case in cases:
        expected_ids = {int(value) for value in case["expected_document_ids"]}
        docs = retrieve(case["question"], k=k)
        hit_ids = document_ids(docs)
        unique_hit_ids = list(dict.fromkeys(hit_ids))
        matched_ids = expected_ids.intersection(unique_hit_ids)
        recall = len(matched_ids) / len(expected_ids)
        reciprocal_rank = 0.0
        for rank, document_id in enumerate(hit_ids, start=1):
            if document_id in expected_ids:
                reciprocal_rank = 1.0 / rank
                break

        recalls.append(recall)
        mrrs.append(reciprocal_rank)
        rows.append(
            {
                "question": case["question"],
                "expected_document_ids": sorted(expected_ids),
                "hit_document_ids": unique_hit_ids,
                "recall": recall,
                "reciprocal_rank": reciprocal_rank,
            }
        )

    return {
        "case_count": len(cases),
        f"recall@{k}": mean(recalls) if recalls else 0.0,
        "mrr": mean(mrrs) if mrrs else 0.0,
        "rows": rows,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Evaluate knowledge-base retrieval quality.")
    parser.add_argument(
        "--cases",
        type=Path,
        default=Path("docs/retrieval_eval.example.jsonl"),
        help="JSONL file with question and expected_document_ids.",
    )
    parser.add_argument("--k", type=int, default=8, help="Top-k documents to evaluate.")
    args = parser.parse_args()

    cases = load_cases(args.cases)
    result = evaluate(cases, k=args.k)
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
