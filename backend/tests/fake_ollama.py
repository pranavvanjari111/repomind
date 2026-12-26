"""A stand-in for the Ollama server, for tests and for trying the interface without a model.

It speaks the same HTTP API but holds NO language model: its texts are canned and always say so. It cannot show how good
a real model's analysis is.

    python -m tests.fake_ollama            # listens on http://localhost:11434
"""
import json
import re
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

MARK = "[stand-in model]"


def answer(schema: dict, prompt: str) -> dict:
    fields = schema["properties"]
    paths = re.findall(r"^- ([\w./-]+\.\w+)", prompt, re.M)
    if "overview" in fields:
        return {"overview": f"{MARK} This text stands in for the project summary.", "architecture": f"{MARK} This text stands in for the architecture explanation.",
                "execution_flow": [f"{MARK} First step", f"{MARK} Second step"], "unknowns": [f"{MARK} Deployment is not described"]}
    if "components" in fields:
        return {"components": [{"name": "Main part", "responsibility": f"{MARK} Holds the main files.", "files": paths[:2] + ["invented/file.py"]},
                               {"name": "Invented part", "responsibility": "Does not exist", "files": ["nowhere.py"]}],
                "folders": [{"path": "invented", "explanation": "Does not exist"}]}
    if "findings" in fields:
        rows = [(int(n), text) for n, text in re.findall(r"^(\d+)\| (.+)$", prompt, re.M) if len(text.strip()) > 15]
        found = {"severity": "HIGH", "category": "input-validation", "description": f"{MARK} Example of a model finding.", "why_it_matters": f"{MARK} Example.",
                 "confidence": "high", "needs_manual_check": False, "next_step": f"{MARK} Check this line."}
        real = [{**found, "title": "Example model finding", "evidence": rows[-1][1]}] if rows else []
        return {"findings": real + [{**found, "title": "Invented finding", "evidence": "this_code_is_not_in_the_file()"}]}
    if "recommendations" in fields:
        return {"recommendations": [{"title": "Separate configuration values", "priority": "medium", "files": ["README.md", "invented.py"],
                                     "current_situation": f"{MARK} Example.", "improvement": f"{MARK} Example.", "reason": f"{MARK} Example.",
                                     "steps": ["First", "Second"], "complexity": "easy"}]}
    original = re.search(r"<original>\n(.*?)\n</original>", prompt, re.S)
    comment = "#" if re.search(r"^File: .*\.py$", prompt, re.M) else "//"
    indent = re.match(r"\s*", original[1])[0]
    return {"suggested_code": f"{indent}{comment} {MARK} a real model would write the fix here\n{original[1]}", "explanation": f"{MARK} Example.", "why_better": f"{MARK} Example.",
            "imports": [], "assumptions": [f"{MARK} Not a real fix"], "complete": True}


class FakeOllama:
    """`mode`: ok, garbage (not JSON), slow, error (HTTP 500) or missing (model not installed)."""

    def __init__(self, port: int = 0, model: str = "qwen2.5-coder:3b", delay: float = 0.0):
        self.mode, self.model, self.delay = "ok", model, delay
        self.prompts: list[str] = []
        self.extra: list[str] = []          # more text for streamed answers
        self.stopped = False                # the reader left before a streamed answer ended
        outer = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *_):
                pass

            def reply(self, status: int, body: dict) -> None:
                data = json.dumps(body).encode()
                self.send_response(status)
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)

            def stream_answer(self) -> None:
                self.send_response(200)
                self.end_headers()
                try:
                    for piece in [f"{MARK} ", "A real model would ", "answer here.\n\n", "```python\n", "print('example')\n", "```\n", *outer.extra]:
                        self.wfile.write(json.dumps({"message": {"role": "assistant", "content": piece}, "done": False}).encode() + b"\n")
                        self.wfile.flush()
                        time.sleep(outer.delay)
                    self.wfile.write(json.dumps({"message": {"role": "assistant", "content": ""}, "done": True, "done_reason": "stop"}).encode() + b"\n")
                except (BrokenPipeError, ConnectionResetError):
                    outer.stopped = True

            def do_GET(self):
                self.reply(200, {"models": [] if outer.mode == "missing" else [{"name": outer.model}]})

            def do_POST(self):
                body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
                prompt = body["messages"][1]["content"]
                outer.prompts.append(json.dumps(body["messages"], ensure_ascii=False))
                time.sleep(3 if outer.mode == "slow" else outer.delay)
                if outer.mode == "missing":
                    return self.reply(404, {"error": "model not found"})
                if outer.mode == "error":
                    return self.reply(500, {"error": "out of memory"})
                if "format" not in body:
                    return self.stream_answer()
                text = "Sorry, I cannot do that." if outer.mode == "garbage" else f"```json\n{json.dumps(answer(body['format'], prompt))}\n```"
                try:
                    self.reply(200, {"message": {"role": "assistant", "content": text}, "done_reason": "stop"})
                except (BrokenPipeError, ConnectionResetError):
                    pass

        self.server = ThreadingHTTPServer(("127.0.0.1", port), Handler)
        self.url = f"http://127.0.0.1:{self.server.server_port}"
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    def close(self) -> None:
        self.server.shutdown()
        self.server.server_close()


if __name__ == "__main__":
    fake = FakeOllama(port=11434, delay=float(sys.argv[1]) if len(sys.argv) > 1 else 0.3)
    print(f"Stand-in Ollama (no real model) on {fake.url}. Press Ctrl+C to stop.")
    try:
        threading.Event().wait()
    except KeyboardInterrupt:
        fake.close()
