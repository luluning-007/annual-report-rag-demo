import json
import re
import sys
from pathlib import Path

from rank_bm25 import BM25Okapi

ROOT = Path(__file__).resolve().parents[1]


def tokenize(text):
    """中文按相邻两个汉字切词，英文和数字按连续字符保留。"""
    tokens = []
    for part in re.findall(r"[\u4e00-\u9fff]+|[a-zA-Z0-9]+", text.lower()):
        if len(part) > 1 and "\u4e00" <= part[0] <= "\u9fff":
            tokens.extend(part[i:i + 2] for i in range(len(part) - 1))
        else:
            tokens.append(part)
    return tokens


def load_chunks():
    chunks = []
    path = ROOT / "data" / "processed" / "pages.jsonl"
    with path.open(encoding="utf-8") as file:
        for line in file:
            page = json.loads(line)
            text = page["text"].strip()
            for start in range(0, len(text), 350):
                chunks.append({
                    "year": page["report_year"],
                    "page": page["pdf_page"],
                    "text": text[start:start + 400],
                })
                if start + 400 >= len(text):
                    break
    return chunks


if __name__ == "__main__":
    question = sys.argv[1]
    chunks = load_chunks()

    # 每个片段连同报告年份一起建索引，保留片段与页码的对应关系。
    corpus = [tokenize(f"{c['year']}年报 {c['text']}") for c in chunks]
    index = BM25Okapi(corpus)

    scores = index.get_scores(tokenize(question))
    top_five = sorted(range(len(chunks)), key=lambda i: scores[i], reverse=True)[:5]

    for rank, i in enumerate(top_five, start=1):
        c = chunks[i]
        print(f"\n第 {rank} 名｜{c['year']} 年报第 {c['page']} 页")
        print(c["text"])