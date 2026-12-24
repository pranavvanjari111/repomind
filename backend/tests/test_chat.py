"""Chat: exact answers from the files, and answers from the (stand-in) model."""
import json
import threading
import time

import httpx
import pytest
import uvicorn

from app.agents.chat_agent import invented_paths
from app.core.config import get_settings
from app.main import app
from app.services import file_answers
from app.services.scanner_service import scan
from tests.conftest import SAMPLES, analyse, make_zip, sample_zip, upload


def ask(client, pid, question):
    r = client.post(f"/api/projects/{pid}/chat", json={"question": question})
    assert r.status_code == 200, r.text
    return [json.loads(x) for x in r.text.splitlines()]


def said(client, pid, question):
    last = ask(client, pid, question)[-1]
    assert last["type"] == "done", last
    return last["message"]


@pytest.fixture
def mern(client):
    return upload(client, sample_zip("mern_app")).json()["id"]


@pytest.mark.parametrize("question,expected", [
    ("where is authController.js?", "backend/controllers/authController.js"),
    ("Where is the file authcontroller", "backend/controllers/authController.js"),
    ("which folder is server.js in", "backend/server.js"),
    ("in which file is login defined?", "backend/controllers/authController.js:3"),
    ("where is the models folder", "backend/models/"),
    ("what is inside the controllers folder?", "taskController.js"),
    ("list files in backend/routes", "authRoutes.js"),
    ("what is code inside models folder", 'mongoose.model("User"'),
    ("show me the code of server.js", 'app.use("/api/auth", authRoutes);'),
    ("give me the login function code", "email: req.body.email"),
    ("show the folder structure", "└── "),
    ("what files are in this zip folder?", "authController.js"),
    ("how many files are there in this project", "14 files in total"),
    ("where is payment.js", "There is no `payment.js`"),
    ("show me authControler.js", "backend/controllers/authController.js"),
    ("show me the .env file", "may hold secrets"),
])
def test_questions_about_files_are_answered_without_the_model(client, ollama, mern, question, expected):
    message = said(client, mern, question)
    assert message["kind"] == "files" and expected in message["text"], message["text"]
    assert ollama.prompts == []


def test_shown_code_is_exact_and_in_a_code_block(client, mern):
    source = (SAMPLES / "mern_app/backend/server.js").read_text().rstrip("\n")
    assert f"```javascript\n{source}\n```" in said(client, mern, "show the full code of backend/server.js")["text"]
    login = said(client, mern, "show the code of the login function")["text"]
    assert "const login = async (req, res) => {\n    const user" in login and "module.exports" not in login


def test_this_file_refers_to_the_previous_answer(client, ollama, mern):
    said(client, mern, "where is taskController.js")
    assert "const deleteTask = async" in said(client, mern, "show me the code of this file")["text"]
    said(client, mern, "where is the routes folder")
    assert "taskRoutes.js" in said(client, mern, "what is inside this folder")["text"]
    assert ollama.prompts == []


@pytest.mark.parametrize("question,file", [
    ("how does the login work?", "authController.js"),
    ("explain server.js", "backend/server.js"),
    ("what does taskController.js do", "taskController.js"),
    ("is there input validation in authController.js?", "authController.js"),
    ("which database is used and where is the connection made", "backend/config/db.js"),
    ("write a test for deleteTask", "taskController.js"),
])
def test_other_questions_go_to_the_model_with_the_right_files(client, ollama, mern, question, file):
    events = ask(client, mern, question)
    assert [e["type"] for e in events][0] == "start" and events[-1]["message"]["kind"] == "model"
    assert file in " ".join(s["path"] for s in events[-1]["message"]["sources"])
    assert file in ollama.prompts[-1] and question in ollama.prompts[-1]
    assert "".join(e["text"] for e in events if e["type"] == "text").strip() == events[-1]["message"]["text"]
    assert len(ollama.prompts[-1]) < get_settings().ollama_num_ctx * 4


def test_secrets_stay_hidden(client, ollama, mern):
    shown = said(client, mern, "show the code of db.js")
    ask(client, mern, "explain the jwtSecret value in db.js")
    everything = shown["text"] + ollama.prompts[-1] + client.get(f"/api/projects/{mern}/chat").text
    assert "[REDACTED]" in shown["text"] and "hidden" in shown["note"]
    for secret in ("s3cr3t-signing-value-2024", "SuperSecret99", "do-not-leak"):
        assert secret not in everything


def test_history_is_kept_used_and_cleared(client, ollama, mern):
    said(client, mern, "where is server.js")
    said(client, mern, "why is cors used there?")
    assert "The file is at `backend/server.js`" in ollama.prompts[-1]
    assert [m["role"] for m in client.get(f"/api/projects/{mern}/chat").json()] == ["user", "assistant"] * 2
    assert client.delete(f"/api/projects/{mern}/chat").status_code == 204
    assert client.get(f"/api/projects/{mern}/chat").json() == []


def test_findings_are_used_for_questions_about_problems(client, ollama):
    pid, _ = analyse(client, sample_zip("python_cli"))
    ask(client, pid, "what are the biggest security problems?")
    assert "findings_from_analysis" in ollama.prompts[-1] and "SQL query built from variables" in ollama.prompts[-1]


@pytest.mark.parametrize("mode,text", [("missing", "ollama pull"), ("error", "HTTP 500")])
def test_model_problems_are_explained_and_not_stored(client, ollama, mern, mode, text):
    ollama.mode = mode
    last = ask(client, mern, "how does it work?")[-1]
    assert last["type"] == "error" and text in last["detail"]
    assert client.get(f"/api/projects/{mern}/chat").json() == []
    assert "backend/server.js" in said(client, mern, "where is server.js")["text"]


def test_leaving_always_ends_the_answer(client, ollama, mern):
    """A real server and real disconnects: more of them than there are model slots, so a leak would block the last ones."""
    server = uvicorn.Server(uvicorn.Config(app, port=0, log_level="error", lifespan="off"))
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()
    while not server.started:
        time.sleep(0.02)
    ollama.delay, ollama.extra = 0.02, ["more "] * 500
    url = f"http://127.0.0.1:{server.servers[0].sockets[0].getsockname()[1]}/api/projects/{mern}/chat"
    try:
        for i in range(6):
            with httpx.stream("POST", url, json={"question": f"explain everything about cors {i}"}, timeout=5, trust_env=False) as r:
                for n, line in enumerate(r.iter_lines()):
                    assert json.loads(line)["type"] in {"start", "text"}
                    if n == 3:
                        break
        deadline = time.monotonic() + 5
        while len(stored := httpx.get(url, trust_env=False).json()) < 12 and time.monotonic() < deadline:
            time.sleep(0.05)
        assert len(stored) == 12 and all("stopped" in m["note"] for m in stored if m["role"] == "assistant")
        assert ollama.stopped
    finally:
        server.should_exit = True
        thread.join(5)


def test_invented_files_are_pointed_out(client, ollama, mern):
    ollama.extra = ["See `backend/services/userService.js` and `server.js`."]
    note = said(client, mern, "how is a user loaded?")["note"]
    assert "backend/services/userService.js" in note and "server.js." not in note.replace("userService.js.", "")
    _, files = scan(SAMPLES / "mern_app", [])
    assert invented_paths("Node.js runs server.js and ./routes/authRoutes.js", "", files) == []


def test_long_files_are_shown_in_parts(client):
    body = "\n".join(f"value_{i} = {i}" for i in range(1, 1001))
    pid = upload(client, make_zip({"big.py": body, "a/index.js": "1;\n", "b/index.js": "2;\n", "c/index.js": "3;\n", "d/index.js": "4;\n"})).json()["id"]
    first = said(client, pid, "show code of big.py")["text"]
    assert "value_400 = 400\n```" in first and "show lines 401 to 800 of big.py" in first
    second = said(client, pid, "show lines 401 to 800 of big.py")["text"]
    assert "```python\nvalue_401 = 401" in second and "value_800 = 800\n```" in second
    assert "Which one" in said(client, pid, "show index.js")["text"]
    assert "only 1000 lines" in said(client, pid, "show lines 5000 to 5100 of big.py")["text"]


def test_backticks_in_code_cannot_break_the_block():
    assert file_answers.fence("a ``` b", "x.md").startswith("````markdown\n")


def test_validation(client, mern):
    assert client.post(f"/api/projects/{mern}/chat", json={"question": "   "}).status_code == 422
    assert client.post(f"/api/projects/{mern}/chat", json={"question": "x" * 2001}).status_code == 422
    assert client.post("/api/projects/none/chat", json={"question": "hi"}).status_code == 404
