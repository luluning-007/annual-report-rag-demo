"""Public, temporary-session PDF question answering workbench."""
import json
import os
import re
import threading
import time
from http.cookies import SimpleCookie
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import unquote
from uuid import uuid4

import pypdfium2 as pdfium
from rank_bm25 import BM25Okapi

from my_baseline_batch import answer
from my_search import tokenize
from my_rerank import select_evidence
from my_table_rows import extract_rows


MAX_UPLOAD_BYTES = 8 * 1024 * 1024
INDEX_TTL_SECONDS = 60 * 60
MAX_ACTIVE_INDEXES = 20
MAX_INDEXES_PER_SESSION = 3
MAX_AI_PER_SESSION_PER_HOUR = 10
MAX_AI_GLOBAL_PER_HOUR = 40
SESSION_COOKIE = "rag_session"


class Index:
    def __init__(self, data, name):
        self.name = name
        self.id = uuid4().hex
        self.chunks = []
        year = ""
        with pdfium.PdfDocument(data) as pdf:
            self.pages = len(pdf)
            for i in range(self.pages):
                page = pdf[i]
                try:
                    tp = page.get_textpage()
                    try:
                        text = tp.get_text_bounded().strip()
                    finally:
                        tp.close()
                finally:
                    page.close()
                if not year:
                    match = re.search(r"(20\d{2})\s*年年度报告", text[:300])
                    if match:
                        year = match[1] + "年报 "
                for start in range(0, len(text), 350):
                    self.chunks.append(dict(page=i + 1, text=text[start:start + 400], kind="原文"))
                    if start + 400 >= len(text):
                        break
                for row in extract_rows(text, name, i + 1):
                    line = f"{row['table']} | {row['year']} 年度 | {row['label']} | {row['amount']} {row['unit']}"
                    self.chunks.append(dict(page=i + 1, text=line, kind="表格记录"))
        corpus = [tokenize(year + chunk["text"]) for chunk in self.chunks]
        if not any(corpus):
            raise ValueError("未提取到可检索文字。扫描件请先做 OCR。")
        self.engine = BM25Okapi(corpus)

    def retrieve(self, question):
        scores = self.engine.get_scores(tokenize(question))
        ids = sorted(range(len(scores)), key=scores.__getitem__, reverse=True)[:20]
        return select_evidence(question, [self.chunks[i] for i in ids])


class WorkbenchServer(ThreadingHTTPServer):
    daemon_threads = True
    request_queue_size = 8

    def __init__(self, address, handler):
        super().__init__(address, handler)
        self.indexes = {}
        self.lock = threading.RLock()
        self.ai_calls = []
        self.ai_calls_by_session = {}


class Handler(BaseHTTPRequestHandler):
    server_version = "DocumentWorkbench/1.0"

    def log_message(self, fmt, *args):
        # Do not log questions, filenames, or request bodies.
        super().log_message(fmt, *args)

    def reply(self, status, value):
        data = json.dumps(value, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.end_headers()
        self.wfile.write(data)

    def session_id(self):
        cookie = SimpleCookie()
        try:
            cookie.load(self.headers.get("Cookie", ""))
        except Exception:
            return None
        morsel = cookie.get(SESSION_COOKIE)
        value = morsel.value if morsel else ""
        if len(value) != 32:
            return None
        try:
            int(value, 16)
            return value
        except ValueError:
            return None

    def do_GET(self):
        if self.path == "/healthz":
            self.send_response(200)
            self.send_header("Content-Length", "2")
            self.end_headers()
            self.wfile.write(b"ok")
            return
        if self.path != "/":
            return self.send_error(404)
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        secure = "; Secure" if os.getenv("RENDER") else ""
        cookies = self.headers.get("Cookie", "")
        if not any(part.strip().startswith(SESSION_COOKIE + "=") for part in cookies.split(";")):
            self.send_header("Set-Cookie", f"{SESSION_COOKIE}={uuid4().hex}; HttpOnly; SameSite=Lax; Path=/; Max-Age=7200{secure}")
        self.end_headers()
        self.wfile.write(Path(__file__).with_name("workbench.html").read_bytes())

    def prune_indexes(self, now):
        expired = [key for key, item in self.server.indexes.items()
                   if now - item["last_used"] > INDEX_TTL_SECONDS]
        for key in expired:
            self.server.indexes.pop(key, None)

    def allow_ai_call(self, session, now):
        hour_ago = now - 3600
        self.server.ai_calls = [stamp for stamp in self.server.ai_calls if stamp > hour_ago]
        own = [stamp for stamp in self.server.ai_calls_by_session.get(session, []) if stamp > hour_ago]
        self.server.ai_calls_by_session[session] = own
        if len(own) >= MAX_AI_PER_SESSION_PER_HOUR or len(self.server.ai_calls) >= MAX_AI_GLOBAL_PER_HOUR:
            return False
        own.append(now)
        self.server.ai_calls.append(now)
        return True

    def do_POST(self):
        if self.headers.get("X-Workbench") != "1":
            return self.send_error(403)
        session = self.session_id()
        if not session:
            return self.reply(401, dict(error="会话已过期，请刷新页面后重试。"))
        try:
            length = int(self.headers.get("Content-Length", 0))
            if not 0 < length <= MAX_UPLOAD_BYTES:
                raise ValueError("PDF 最大 8 MB；问题请求也请控制在此限制内。")
            data = self.rfile.read(length)
            now = time.time()
            if self.path == "/index":
                if not data.startswith(b"%PDF-"):
                    raise ValueError("上传文件不是有效 PDF。")
                with self.server.lock:
                    self.prune_indexes(now)
                    session_indexes = sum(item["session"] == session for item in self.server.indexes.values())
                    if session_indexes >= MAX_INDEXES_PER_SESSION:
                        raise ValueError("本会话最多同时保留 3 份索引，请刷新页面或等待临时索引过期。")
                name = unquote(self.headers.get("X-Name", "document.pdf"))
                name = Path(name.replace("\\", "/")).name[:160] or "document.pdf"
                index = Index(data, name)
                with self.server.lock:
                    self.prune_indexes(time.time())
                    if len(self.server.indexes) >= MAX_ACTIVE_INDEXES:
                        oldest = min(self.server.indexes, key=lambda key: self.server.indexes[key]["last_used"])
                        self.server.indexes.pop(oldest, None)
                    self.server.indexes[index.id] = dict(index=index, session=session, last_used=now)
                return self.reply(200, dict(id=index.id, pages=index.pages, chunks=len(index.chunks)))
            if self.path != "/ask":
                return self.send_error(404)
            req = json.loads(data)
            with self.server.lock:
                self.prune_indexes(now)
                item = self.server.indexes.get(req.get("id"))
                if item is None or item["session"] != session:
                    raise ValueError("当前索引已过期或不属于本会话，请重新上传并建立索引。")
                item["last_used"] = now
            index = item["index"]
            question = req["question"].strip()
            if not question:
                raise ValueError("请输入问题。")
            if len(question) > 2000:
                raise ValueError("问题最多 2000 个字符。")
            hits = index.retrieve(question)
            evidence = "\n\n".join(
                f"第 {i} 名｜{index.name} 第 {hit['page']} 页\n{hit['text']}"
                for i, hit in enumerate(hits, 1)
            )
            result = dict(question=question, file=index.name, hits=hits, answer=None)
            if req.get("generate"):
                key = os.getenv("DEEPSEEK_API_KEY")
                if not key:
                    result["notice"] = "云端尚未配置模型密钥，已返回检索证据。"
                else:
                    with self.server.lock:
                        allowed = self.allow_ai_call(session, now)
                    if not allowed:
                        return self.reply(429, dict(error="当前公开演示的模型调用额度已达上限，请稍后再试。"))
                    try:
                        result["answer"] = answer(question, evidence, key)["answer"]
                    except Exception:
                        result["notice"] = "模型请求失败，已保留检索证据。"
            return self.reply(200, result)
        except (ValueError, KeyError, pdfium.PdfiumError, json.JSONDecodeError) as exc:
            self.reply(400, dict(error=str(exc)))


if __name__ == "__main__":
    port = int(os.getenv("PORT", "8765"))
    server = WorkbenchServer(("0.0.0.0", port), Handler)
    print(f"Listening on 0.0.0.0:{port}", flush=True)
    server.serve_forever()
