"""Re-score the fixed 15 development facts against the latest C3-Embedding run."""
import csv
import json
import re
import shutil
from collections import defaultdict
from pathlib import Path

from my_baseline_batch import ROOT

FACTS = [
    (1, "2022合并销售费用，数值及口径", 2022, 49, "86,146,682.92", "销售费用"),
    (2, "2024合并财务费用含符号", 2024, 154, "-240,504,105.54", "财务费用"),
    (3, "2024合并营业收入", 2024, 154, "3,638,911,068.29", "营业收入"),
    (3, "2024母公司营业收入", 2024, 155, "557,366,228.07", "母公司利润表"),
    (4, "年度收入差额（接受本年收入及同比反推，保留两位）", 2024, 154, "3,638,911,068.29", "2,285,738,498.23"),
    (4, "年度收入同比增幅", 2024, 154, "3,638,911,068.29", "2,285,738,498.23"),
    (5, "2023合并研发费用（精度足以算到万元两位）", 2023, 140, "681,812,435.36", "研发费用"),
    (5, "可比2022合并研发费用（同精度）", 2023, 140, "563,487,414.32", "研发费用"),
    (6, "需求下滑导致客户去库存及出货减少", 2023, 55, "客户去库存", "出货量"),
    (7, "季度增长主因：DDR5接口芯片需求旺、出货增加", 2024, 17, "DDR5 内存接口芯片需求旺盛", "出货量增加"),
    (8, "2023年度DDR5进展（一般产品用途不计）", 2023, 41, "DDR5", "RCD芯片"),
    (8, "2024年度DDR5进展（接受两份产品表对比得到的应用范围扩展）", 2024, 48, "DDR5", "RCD芯片"),
    (9, "优化库存管理、加快周转", 2023, 14, "优化库存管理", "加快库存周转"),
    (9, "年末存货账面价值", 2023, 14, "4.82 亿元", "存货账面价值"),
    (9, "较一季度末降幅", 2023, 14, "第一季度末降低 41.10%", "存货账面价值"),
]


def main():
    runs = sorted((ROOT / "results").glob("C3-embedding-*"))
    if not runs:
        raise SystemExit("No C3-embedding output found")
    run = runs[-1]
    ranks = []
    review = []
    for number, label, year, page, cue_a, cue_b in FACTS:
        data = json.loads((run / f"{number:02}.json").read_text(encoding="utf-8"))
        hit_rank = 0
        hit_text = ""
        candidates = [item for item in data["top5"] if item["year"] == year and item["page"] == page]
        normalize = lambda text: re.sub(r"\s+", "", text)
        if number == 4:
            # The difference and growth rate both require both annual values;
            # their first complete support is the later of the two evidence ranks.
            ranks_for_values = []
            for cue in (cue_a, cue_b):
                match = next((item for item in candidates if normalize(cue) in normalize(item["text"])), None)
                if match:
                    ranks_for_values.append(match["rank"])
            if len(ranks_for_values) == 2:
                hit_rank = max(ranks_for_values)
                hit_text = "2024 年、2023 年两条营业收入记录均命中。"
        else:
            for item in candidates:
                text = normalize(item["text"])
                if normalize(cue_a) in text and normalize(cue_b) in text:
                    hit_rank = item["rank"]
                    hit_text = item["text"]
                    break
        ranks.append(hit_rank)
        review.append({"题号":number,"必要事实":label,"Embedding首命中排名":hit_rank,
                       "核对页":page,"判定线索":f"{cue_a} / {cue_b}",
                       "检索片段":hit_text[:260]})

    rank_file = ROOT / "results" / "四组事实首次命中排名.csv"
    metric_file = ROOT / "results" / "四组统一指标.csv"
    rank_backup = rank_file.with_name("四组事实首次命中排名-LSA历史版.csv")
    metric_backup = metric_file.with_name("四组统一指标-LSA历史版.csv")
    if not rank_backup.exists(): shutil.copy2(rank_file, rank_backup)
    if not metric_backup.exists(): shutil.copy2(metric_file, metric_backup)

    with rank_file.open(encoding="utf-8-sig", newline="") as f:
        old_rows = list(csv.DictReader(f))
        fields = list(old_rows[0].keys())
    if len(old_rows) != len(FACTS):
        raise ValueError(f"Expected {len(FACTS)} fact rows, got {len(old_rows)}")
    for row, rank in zip(old_rows, ranks):
        row["C3"] = str(rank)
    with rank_file.open("w", encoding="utf-8-sig", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=fields); writer.writeheader(); writer.writerows(old_rows)

    by_method = defaultdict(list)
    for row in old_rows:
        by_method["B"].append((int(row["题号"]), int(row["B"])))
        by_method["C1"].append((int(row["题号"]), int(row["C1"])))
        by_method["C2"].append((int(row["题号"]), int(row["C2"])))
        by_method["C3"].append((int(row["题号"]), int(row["C3"])))
    metric_rows=[]
    for method, facts in by_method.items():
        for k in range(1,6):
            hit_count=sum(1 for _,rank in facts if 0 < rank <= k)
            per_question=defaultdict(list)
            for q,rank in facts: per_question[q].append(1.0 if 0 < rank <= k else 0.0)
            complete=sum(1 for vals in per_question.values() if all(vals))/9
            metric_rows.append({"method":method,"k":k,"micro_recall":hit_count/15,
                                "macro_recall":sum(sum(vals)/len(vals) for vals in per_question.values())/len(per_question),
                                "complete_evidence":complete})
    with metric_file.open("w",encoding="utf-8",newline="") as f:
        writer=csv.DictWriter(f,fieldnames=["method","k","micro_recall","macro_recall","complete_evidence"])
        writer.writeheader(); writer.writerows(metric_rows)
    with (run / "fact_review.json").open("w",encoding="utf-8") as f:
        json.dump(review,f,ensure_ascii=False,indent=2)
    with (ROOT / "results" / "C3-Embedding事实核验.csv").open("w",encoding="utf-8-sig",newline="") as f:
        writer=csv.DictWriter(f,fieldnames=list(review[0].keys())); writer.writeheader(); writer.writerows(review)

    print(f"Run: {run}")
    print("C3-Embedding first-hit ranks:", ranks)
    print("Recall@5 micro/macro/complete:")
    for row in metric_rows:
        if row["k"]==5: print(row["method"],*(f"{row[k]:.3%}" for k in ("micro_recall","macro_recall","complete_evidence")))
    print(f"Updated {rank_file} and {metric_file}; preserved LSA history.")


if __name__ == "__main__":
    main()
