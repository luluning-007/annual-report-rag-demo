"""Compare retrieval on the ten official questions without calling the model."""
import json

from my_baseline_batch import ROOT, read_questions
from my_compare_search import load_chunks, load_table_chunks, search
from my_rerank import select_evidence


def main():
    ordinary = load_chunks()
    enriched = ordinary + load_table_chunks()
    rows = []
    for number, question in sorted(read_questions().items()):
        baseline = search(question, ordinary, top_k=5)
        candidates = search(question, enriched, top_k=20)
        first_five = candidates[:5]
        reranked = select_evidence(question, candidates)
        rows.append(dict(number=number, question=question, B=baseline,
                         C1=first_five, C2=reranked))
        print(f"题 {number:02}  C1→C2 前五条或顺序发生变化：{first_five != reranked}")

    dest = ROOT / "results/C1-C2-十题检索对照.json"
    dest.write_text(json.dumps(rows, ensure_ascii=False, indent=2), encoding="utf-8")
    print(dest)


if __name__ == "__main__":
    main()
