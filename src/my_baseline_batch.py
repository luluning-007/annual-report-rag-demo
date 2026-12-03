"""Run questions 2–10 from the course question sheet with the student's search script."""
import argparse
import json
import os
from pathlib import Path
import subprocess
import sys
from urllib.request import Request, urlopen
from xml.etree import ElementTree as ET
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[1]
RESULTS = ROOT / "results/my-baseline"
PROMPT = "仅根据所给年报片段回答。核对报表口径、年份和单位。给出答案，并注明依据的片段排名、年报年份和PDF页码。证据不足时请说明。"


def read_questions():
    public_json = ROOT / "eval/questions.json"
    if public_json.exists():
        questions = {int(key): value for key, value in json.loads(public_json.read_text(encoding="utf-8")).items()}
        if set(questions) != set(range(1, 11)):
            raise ValueError("公开题单需包含编号 1 至 10 的题目")
        return questions
    sheet = ROOT / "docs/澜起科技年报问答评测题单.docx"
    ns = {"w": "http://schemas.openxmlformats.org/wordprocessingml/2006/main"}
    with ZipFile(sheet) as archive:
        document = ET.fromstring(archive.read("word/document.xml"))
    questions = {}
    for row in document.findall(".//w:tr", ns):
        cells = ["".join(t.text or "" for t in cell.findall(".//w:t", ns))
                 for cell in row.findall("w:tc", ns)]
        if len(cells) == 3 and cells[0].isdigit():
            questions[int(cells[0])] = cells[2]
    if set(questions) != set(range(1, 11)):
        raise ValueError("题单需包含编号 1 至 10 的题目")
    return questions


def retrieve(question):
    proc = subprocess.run([sys.executable, "-X", "utf8", str(ROOT / "src/my_search.py"), question],
                          env={**os.environ, "PYTHONIOENCODING": "utf-8"},
                          capture_output=True, text=True, encoding="utf-8", check=True)
    return proc.stdout.strip()


def answer(question, evidence, key):
    messages = [{"role":"system", "content":PROMPT},
                {"role":"user", "content":f"问题：{question}\n\n检索片段：\n{evidence}"}]
    payload = dict(model="deepseek-flash", temperature=0, thinking={"type":"disabled"}, messages=messages)
    request = Request("https://api.deepseek.com/chat/completions",
                      data=json.dumps(payload).encode("utf-8"),
                      headers={"Content-Type":"application/json", "Authorization":"Bearer "+key})
    with urlopen(request, timeout=120) as response:
        data = json.loads(response.read().decode("utf-8"))
    choice = data["choices"][0]
    if not choice["message"]["content"] or choice.get("finish_reason") != "stop":
        raise RuntimeError("模型回答为空或未完整结束")
    return dict(question=question, evidence=evidence, answer=choice["message"]["content"],
                model=data["model"], request_id=data["id"], usage=data.get("usage"),
                system_prompt=PROMPT)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--run", action="store_true", help="调用模型并保存第 2–10 题")
    args = parser.parse_args()
    questions = read_questions()
    if not args.run:
        print(questions[2], retrieve(questions[2]), sep="\n")
        raise SystemExit(0)
    key = os.environ.get("DEEPSEEK_API_KEY")
    if not key:
        raise SystemExit("当前环境缺少 DEEPSEEK_API_KEY")
    RESULTS.mkdir(parents=True, exist_ok=True)
    for number in range(2, 11):
        dest = RESULTS / f"B-{number:02}.json"
        if dest.exists():
            saved = json.loads(dest.read_text(encoding="utf-8"))
            if saved.get("question") != questions[number] or not saved.get("answer"):
                raise ValueError(f"请核查已有记录 {dest.name}")
            print(f"第 {number} 题已保存，跳过")
            continue
        print(f"第 {number} 题正在运行", flush=True)
        result = answer(questions[number], retrieve(questions[number]), key)
        tmp = dest.with_suffix(".tmp")
        tmp.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
        tmp.replace(dest)
        print(f"已保存 {dest.name}", flush=True)
