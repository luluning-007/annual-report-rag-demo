import re

from my_compare_search import load_chunks, load_table_chunks, search


def select_evidence(question, candidates, top_k=5):
    """对明确要求比较多张报表的问题，优先覆盖各张表。"""
    scopes = [
        name for name in ("合并利润表", "母公司利润表")
        if name in question
    ]

    # 第一版只处理明确点名两张表、且只有一个年份的问题。
    years = set(re.findall(r"(?:19|20)\d{2}", question))
    if len(scopes) < 2 or len(years) != 1:
        return candidates[:top_k]

    year = years.pop()
    selected = []

    for scope in scopes:
        for candidate in candidates:
            if candidate.get("kind") != "表格记录":
                continue

            # 记录格式：表名 | 指标年度 | 行名 | 金额与单位
            fields = [s.strip() for s in candidate["text"].split("|")]
            if len(fields) != 4:
                continue

            table, period, label, _ = fields
            # “其中：营业收入”和“一、营业收入”统一为“营业收入”。
            label = re.sub(r"^(?:其中[：:]|[一二三四五六七八九十]+、)\s*", "", label)

            if table == scope and period == f"{year} 年度" and label and label in question:
                selected.append(candidate)
                break

    for candidate in candidates:
        if len(selected) >= top_k:
            break
        if candidate not in selected:
            selected.append(candidate)

    return selected


if __name__ == "__main__":
    question = "根据 2024 年报，合并利润表和母公司利润表分别列示了多少营业收入？"
    chunks = load_chunks() + load_table_chunks()
    candidates = search(question, chunks, top_k=20)
    selected = select_evidence(question, candidates)

    for rank, item in enumerate(selected, start=1):
        original_rank = candidates.index(item) + 1
        print(f"\n新排名 {rank} | 原排名 {original_rank} | "
              f"{item['year']} 年报第 {item['page']} 页")
        print(item["text"])