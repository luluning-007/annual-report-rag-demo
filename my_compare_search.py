import json

from rank_bm25 import BM25Okapi

from my_search import ROOT, load_chunks, tokenize
from my_table_rows import extract_rows


def load_table_chunks():
    """从所有页面提取可识别的利润表记录，保留来源。"""
    records = []
    path = ROOT / "data" / "processed" / "pages.jsonl"

    with path.open(encoding="utf-8") as file:
        for line in file:
            page = json.loads(line)
            report_year = page["report_year"]
            page_number = page["pdf_page"]

            for row in extract_rows(
                page["text"], f"{report_year}.pdf", page_number
            ):
                records.append({
                    "year": report_year,
                    "page": page_number,
                    "text": (
                        f"{row['table']} | {row['year']} 年度 | "
                        f"{row['label']} | {row['amount']} {row['unit']}"
                    ),
                    "kind": "表格记录",
                })

    return records


def search(question, chunks, top_k=5):
    """沿用 B 组的分词、BM25 和排序方式。"""
    corpus = [
        tokenize(f"{chunk['year']}年报 {chunk['text']}")
        for chunk in chunks
    ]
    index = BM25Okapi(corpus)
    scores = index.get_scores(tokenize(question))
    ranked = sorted(range(len(chunks)), key=lambda i: scores[i], reverse=True)
    return [chunks[i] for i in ranked[:top_k]]


if __name__ == "__main__":
    question = "根据 2024 年报，合并利润表和母公司利润表分别列示了多少营业收入？"

    ordinary = load_chunks()
    table_rows = load_table_chunks()
    print(f"普通片段：{len(ordinary)} 条；新增表格记录：{len(table_rows)} 条")

    for name, chunks in [
        ("B：普通片段", ordinary),
        ("C1：普通片段＋表格记录", ordinary + table_rows),
    ]:
        print(f"\n===== {name} =====")
        for rank, chunk in enumerate(search(question, chunks), start=1):
            kind = chunk.get("kind", "普通片段")
            print(f"\n第 {rank} 名 | {chunk['year']} 年报第 {chunk['page']} 页 | {kind}")
            print(chunk["text"])