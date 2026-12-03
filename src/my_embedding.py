"""C3: pretrained Chinese embedding retrieval on the same C1 corpus."""
import argparse
import hashlib
import json
import os
import time
from datetime import datetime

import numpy as np

from my_baseline_batch import ROOT, read_questions
from my_compare_search import load_chunks, load_table_chunks


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--model", default="BAAI/bge-small-zh-v1.5")
    parser.add_argument("--device", default="cpu")
    args = parser.parse_args()

    # Keep model downloads inside the project workspace; the default user cache
    # may be outside the writable project directory on managed Windows setups.
    hf_home = ROOT / "data/processed/huggingface-home"
    hf_home.mkdir(parents=True, exist_ok=True)
    os.environ.setdefault("HF_HOME", str(hf_home))
    os.environ.setdefault("HF_HUB_CACHE", str(hf_home / "hub"))

    from sentence_transformers import SentenceTransformer

    chunks = load_chunks() + load_table_chunks()
    questions = read_questions()
    texts = [f"{c['year']}年报 {c['text']}" for c in chunks]
    fingerprint = hashlib.sha256(
        json.dumps([args.model, texts], ensure_ascii=False).encode("utf-8")
    ).hexdigest()
    cache = ROOT / "data/processed/embedding-vectors"
    cache.mkdir(parents=True, exist_ok=True)
    vectors_path = cache / f"{fingerprint}.npy"

    print(f"语料片段：{len(chunks)}；题目：{len(questions)}", flush=True)
    print(f"加载 Embedding：{args.model} ({args.device})", flush=True)
    model = SentenceTransformer(args.model, device=args.device)
    encode_start = time.perf_counter()
    if vectors_path.exists():
        vectors = np.load(vectors_path, allow_pickle=False)
        encode_seconds = 0.0
        print(f"读取向量缓存：{vectors_path.name}", flush=True)
    else:
        vectors = model.encode(
            texts, batch_size=32, normalize_embeddings=True,
            show_progress_bar=True, convert_to_numpy=True
        )
        temp_path = vectors_path.with_suffix(".tmp")
        with temp_path.open("wb") as f:
            np.save(f, vectors)
        temp_path.replace(vectors_path)
        encode_seconds = time.perf_counter() - encode_start
        print(f"已建立语料向量：{encode_seconds:.2f} 秒", flush=True)

    run_dir = ROOT / "results" / f"C3-embedding-{datetime.now().strftime('%Y%m%d-%H%M%S')}"
    run_dir.mkdir(parents=True)
    config = {
        "method": "pretrained dense embedding retrieval only",
        "model": args.model,
        "device": args.device,
        "corpus_chunks": len(chunks),
        "corpus_sha256": fingerprint,
        "embedding_dimensions": int(vectors.shape[1]),
        "query_instruction": "为这个句子生成表示以用于检索相关文章：",
        "candidate_k": 5,
        "corpus_vector_seconds_first_run": round(encode_seconds, 4),
        "vector_cache": str(vectors_path.relative_to(ROOT)),
        "reranking": False,
        "random_seed": None,
    }
    (run_dir / "config.json").write_text(
        json.dumps(config, ensure_ascii=False, indent=2), encoding="utf-8"
    )

    total_query_seconds = 0.0
    for number, question in sorted(questions.items()):
        start = time.perf_counter()
        query = model.encode(
            "为这个句子生成表示以用于检索相关文章：" + question,
            normalize_embeddings=True, convert_to_numpy=True,
        )
        scores = vectors @ query
        ranked = np.argsort(-scores, kind="stable")[:5]
        elapsed = time.perf_counter() - start
        total_query_seconds += elapsed
        result = {
            "number": number,
            "question": question,
            "method": "C3-Embedding",
            "model": args.model,
            "top5": [
                {**chunks[int(i)], "rank": rank + 1, "score": float(scores[int(i)])}
                for rank, i in enumerate(ranked)
            ],
            "query_seconds": round(elapsed, 6),
        }
        dest = run_dir / f"{number:02}.json"
        dest.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
        print(f"题 {number:02} 已保存，检索 {elapsed:.3f} 秒", flush=True)

    config["query_seconds_total"] = round(total_query_seconds, 4)
    config["query_seconds_average"] = round(total_query_seconds / len(questions), 4)
    (run_dir / "config.json").write_text(
        json.dumps(config, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    print(f"完成：{run_dir}", flush=True)


if __name__ == "__main__":
    main()
