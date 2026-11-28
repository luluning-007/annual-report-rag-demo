import argparse
from pathlib import Path

import pypdfium2 as pdfium


def read_page(pdf_path: Path, page_number: int) -> tuple[int, str]:
    """读取用户指定的一页，并返回文档总页数和该页文本。"""
    with pdfium.PdfDocument(pdf_path) as document:
        total_pages = len(document)

        if not 1 <= page_number <= total_pages:
            raise ValueError(f"页码应在 1 到 {total_pages} 之间")

        # 用户从第 1 页开始数，PDF 库从下标 0 开始数。
        page = document[page_number - 1]
        try:
            text_page = page.get_textpage()
            try:
                text = text_page.get_text_bounded()
            finally:
                text_page.close()
        finally:
            page.close()

    return total_pages, text.strip()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="查看 PDF 指定页的文本")
    parser.add_argument("pdf", type=Path, help="PDF 文件路径")
    parser.add_argument("--page", type=int, default=1, help="页码，从 1 开始")
    args = parser.parse_args()

    total, text = read_page(args.pdf, args.page)

    print(f"文件：{args.pdf.name}")
    print(f"页码：{args.page} / {total}")
    print(text if text else "本页未提取到文字，可能是扫描页或空白页。")