import argparse
import re
from pathlib import Path

from my_pdf_reader import read_page


# 匹配本次样本里的金额，保留负号，允许千位逗号。
AMOUNT = r"[-−]?\d[\d,]*\.\d+"

# 一条完整数据行：指标名称、可选附注、第一列金额、第二列金额。
ROW = re.compile(
    rf"(?P<label>.+?)\s+"
    rf"(?:(?P<note>[一二三四五六七八九十]+、\d+)\s+)?"
    rf"(?P<first>{AMOUNT})\s+(?P<second>{AMOUNT})"
)


def extract_rows(text, filename, page_number):
    table = None
    unit = None
    years = None

    for raw_line in text.splitlines():
        line = raw_line.strip()

        # 遇到新表，重新读取它自己的单位和表头。
        if line in {"合并利润表", "母公司利润表"}:
            table = line
            unit = None
            years = None
            continue

        if table is None:
            continue

        unit_match = re.fullmatch(
            r"单位\s*[：:]\s*(\S+)\s+币种\s*[：:]\s*(\S+)", line
        )
        if unit_match:
            unit = unit_match.group(2) + unit_match.group(1)
            continue

        header = re.fullmatch(
            r"项目\s+附注\s+(\d{4})\s*年度\s+(\d{4})\s*年度", line
        )
        if header:
            years = header.groups()
            continue

        if unit is None or years is None:
            continue

        row = ROW.fullmatch(line)
        if row is None:
            continue

        # 两列各生成一条记录，金额与它自己的列标题绑定。
        amounts = (row["first"], row["second"])
        for year, amount in zip(years, amounts):
            yield {
                "file": filename,
                "page": page_number,
                "table": table,
                "year": year,
                "label": row["label"],
                "amount": amount,
                "unit": unit,
            }


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("pdf", type=Path)
    parser.add_argument("--page", type=int, required=True)
    parser.add_argument("--keyword", default="")
    args = parser.parse_args()

    _, text = read_page(args.pdf, args.page)
    for record in extract_rows(text, args.pdf.name, args.page):
        if args.keyword in record["label"]:
            print(
                f"{record['table']} | {record['year']} 年度 | "
                f"{record['label']} | {record['amount']} {record['unit']} | "
                f"{record['file']} 第 {record['page']} 页"
            )