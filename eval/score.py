"""Recompute retrieval metrics from the 15 manually checked fact ranks."""
import csv
from collections import defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parent
METHODS = ("B", "C1", "C2", "C3")


def calculate(rows):
    if len(rows) != 15 or {int(row["题号"]) for row in rows} != set(range(1, 10)):
        raise ValueError("Expected 15 necessary facts across questions 1-9")
    output = []
    for method in METHODS:
        for k in range(1, 6):
            per_question = defaultdict(list)
            for row in rows:
                rank = int(row[method])
                per_question[int(row["题号"])].append(0 < rank <= k)
            hits = sum(sum(values) for values in per_question.values())
            output.append({
                "method": method,
                "k": k,
                "micro_recall": hits / 15,
                "macro_recall": sum(sum(v) / len(v) for v in per_question.values()) / 9,
                "complete_evidence": sum(all(v) for v in per_question.values()) / 9,
            })
    return output


def main():
    with (HERE / "fact_ranks.csv").open(encoding="utf-8-sig", newline="") as stream:
        computed = calculate(list(csv.DictReader(stream)))
    with (HERE / "metrics.csv").open(encoding="utf-8-sig", newline="") as stream:
        recorded = list(csv.DictReader(stream))
    for actual, expected in zip(computed, recorded, strict=True):
        assert actual["method"] == expected["method"] and actual["k"] == int(expected["k"])
        for key in ("micro_recall", "macro_recall", "complete_evidence"):
            assert abs(actual[key] - float(expected[key])) < 1e-12, (actual, expected)
    for row in computed:
        if row["k"] == 5:
            print(f"{row['method']}: Recall@5={row['micro_recall']:.1%}, "
                  f"Macro={row['macro_recall']:.1%}, "
                  f"complete={row['complete_evidence']:.1%}")
    print("Published metrics match all 15 fact ranks.")


if __name__ == "__main__":
    main()
