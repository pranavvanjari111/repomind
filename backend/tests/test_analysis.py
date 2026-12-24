"""The whole workflow through the API, against a stand-in Ollama server."""
import json
import time

import pytest

from app.agents.code_analyst import Chunk, locate, plan_review
from app.agents.llm import LLMBadOutput, OllamaLLM, parse_reply
from app.agents.code_analyst import ReviewReply
from app.core.config import get_settings
from app.core.database import connect
from app.services import analysis_service
from app.services.scanner_service import scan
from app.utils.file_utils import fingerprint
from app.utils.security import source_dir
from tests.conftest import analyse, make_zip, sample_zip, upload, wait


@pytest.mark.parametrize("name", ["python_cli", "react_app", "mern_app", "fastapi_app"])
def test_full_analysis(client, ollama, name):
    pid, run = analyse(client, sample_zip(name))
    assert run["status"] == "completed", run
    assert [s["status"] for s in run["stages"]] == ["done"] * 5
    base = f"/api/projects/{pid}"
    result = client.get(f"{base}/result").json()
    assert result["source_unchanged"] is True
    assert result["architecture"]["overview"] and result["architecture"]["diagram"]
    assert [c["name"] for c in result["architecture"]["components"]] == ["Main part"], "a component without real files is dropped"
    assert all("invented" not in f for c in result["architecture"]["components"] for f in c["files"])
    findings = client.get(f"{base}/findings").json()
    assert {f["source"] for f in findings} == {"rule", "model"}
    assert not any(f["title"] == "Invented finding" for f in findings) and result["coverage"]["discarded_findings"] > 0
    assert all(f["kind"] != "Confirmed defect" and f["confidence"] != "High" for f in findings if f["source"] == "model")
    assert client.get(f"{base}/recommendations").json()
    assert len(client.get(f"{base}/suggestions").json()) == 2
    report = client.get(f"{base}/report.md")
    assert "attachment" in report.headers["content-disposition"]
    for heading in ("Project overview", "Technology stack", "Architecture", "Project structure", "Findings", "Recommendations", "Suggested fixes", "Limits of this analysis"):
        assert f"## {heading}" in report.text


def test_secrets_never_reach_the_model_the_results_or_the_report(client, ollama):
    pid, _ = analyse(client, sample_zip("mern_app"))
    client.post(f"/api/findings/{next(f['id'] for f in client.get(f'/api/projects/{pid}/findings').json() if 'secret' in f['title'])}/suggestion")
    everything = "".join(ollama.prompts) + client.get(f"/api/projects/{pid}/report.md").text + client.get(f"/api/projects/{pid}/findings").text
    assert "authController" in everything
    for secret in ("SuperSecret99", "do-not-leak-this-value", "s3cr3t-signing-value-2024"):
        assert secret not in everything


def test_uploaded_code_is_never_run_or_changed(client, tmp_path):
    marker = tmp_path / "executed"
    evil = f"open({str(marker)!r}, 'w').write('x')\n"
    pid = upload(client, make_zip({"main.py": evil + "def f(a=[]):\n    return eval(a)\n", "conftest.py": evil, "setup.py": evil, "json.py": evil,
                                   "package.json": '{"scripts": {"preinstall": "touch executed"}}'})).json()["id"]
    before = fingerprint(source_dir(pid))
    client.post(f"/api/projects/{pid}/analysis")
    wait(client, pid)
    client.post(f"/api/findings/{client.get(f'/api/projects/{pid}/findings').json()[0]['id']}/suggestion?regenerate=true")
    assert not marker.exists() and fingerprint(source_dir(pid)) == before


def test_suggestions_are_stored_and_reused(client, ollama):
    pid, _ = analyse(client, sample_zip("mern_app"))
    done = {s["finding_id"] for s in client.get(f"/api/projects/{pid}/suggestions").json()}
    finding = next(f for f in client.get(f"/api/projects/{pid}/findings").json() if f["id"] not in done and f["file"].endswith("authController.js"))
    calls = len(ollama.prompts)
    first = client.post(f"/api/findings/{finding['id']}/suggestion").json()
    assert first["original_code"].startswith("const login = async") and first["original_start"] == 3 and first["file"] == finding["file"]
    assert client.post(f"/api/findings/{finding['id']}/suggestion").json() == first and len(ollama.prompts) == calls + 1
    client.post(f"/api/findings/{finding['id']}/suggestion?regenerate=true")
    assert len(ollama.prompts) == calls + 2
    assert client.post("/api/findings/nope/suggestion").status_code == 404


def test_filters(client):
    pid, _ = analyse(client, sample_zip("python_cli"))
    security = client.get(f"/api/projects/{pid}/findings", params={"severity": "High", "category": "Security"}).json()
    assert security and all(f["severity"] == "High" and f["category"] == "Security" for f in security)
    assert client.get(f"/api/projects/{pid}/findings", params={"severity": "Huge"}).status_code == 422


@pytest.mark.parametrize("mode,message", [("missing", "ollama pull"), ("garbage", "expected structure"), ("error", "HTTP 500")])
def test_model_problems_keep_the_factual_results(client, ollama, mode, message):
    ollama.mode = mode
    pid, run = analyse(client, sample_zip("fastapi_app"))
    assert run["status"] == "partial"
    states = {s["key"]: s for s in run["stages"]}
    assert states["scan"]["status"] == "done" and states["architecture"]["status"] == "partial" and message in states["architecture"]["detail"]
    assert client.get(f"/api/projects/{pid}/result").json()["architecture"]["diagram"]
    assert all(f["source"] == "rule" for f in client.get(f"/api/projects/{pid}/findings").json())
    assert client.get(f"/api/projects/{pid}/result").json()["coverage"]["model_reviewed"] == []
    assert client.get(f"/api/projects/{pid}/report.md").status_code == 200
    finding = client.get(f"/api/projects/{pid}/findings").json()[0]["id"]
    assert client.post(f"/api/findings/{finding}/suggestion").status_code == 503


def test_ollama_not_running(client, ollama, monkeypatch):
    monkeypatch.setattr(get_settings(), "ollama_base_url", "http://127.0.0.1:9")
    health = client.get("/api/health").json()
    assert health["model_ready"] is False and "Start Ollama" in health["model_problem"]
    _, run = analyse(client, sample_zip("python_cli"))
    assert run["status"] == "partial" and ollama.prompts == []


def test_a_system_proxy_does_not_block_the_local_model(ollama, monkeypatch):
    for name in ("HTTP_PROXY", "http_proxy", "ALL_PROXY"):
        monkeypatch.setenv(name, "http://127.0.0.1:9")
    for name in ("NO_PROXY", "no_proxy"):
        monkeypatch.delenv(name, raising=False)
    OllamaLLM(ollama.model, ollama.url, 8192, 2048, 5).check()


def test_timeout(ollama):
    ollama.mode = "slow"
    with pytest.raises(LLMBadOutput, match="too long"):
        OllamaLLM(ollama.model, ollama.url, 8192, 2048, 0.3).generate("s", "u", ReviewReply)


def test_cancel_and_conflicts(client, ollama):
    ollama.delay = 0.4
    pid = upload(client, sample_zip("mern_app")).json()["id"]
    assert client.get(f"/api/projects/{pid}/analysis").status_code == 404
    client.post(f"/api/projects/{pid}/analysis")
    assert client.post(f"/api/projects/{pid}/analysis").status_code == 409
    assert client.delete(f"/api/projects/{pid}").status_code == 409
    time.sleep(0.2)
    client.post(f"/api/projects/{pid}/analysis/cancel")
    run = wait(client, pid)
    assert run["status"] == "cancelled" and not any(s["status"] == "running" for s in run["stages"])
    assert client.get(f"/api/projects/{pid}/result").status_code == 404


def test_a_restart_marks_unfinished_runs_as_failed(client):
    pid, _ = analyse(client, sample_zip("python_cli"))
    with connect() as c:
        c.execute("UPDATE analysis_runs SET status = 'running'")
    analysis_service.recover_interrupted()
    assert "restarted" in client.get(f"/api/projects/{pid}/analysis").json()["error"]


def test_large_projects_are_limited_and_the_rest_is_listed(client, ollama, monkeypatch):
    monkeypatch.setattr(get_settings(), "max_review_chunks", 5)
    files = {f"src/m{i}.py": f"def f{i}():\n    return {i}\n\nVALUE = {i}\n" for i in range(12)}
    files["main.py"] = "\n".join(f"value_number_{i} = compute_something({i}, 'text')" for i in range(1500))
    pid, run = analyse(client, make_zip(files))
    result = client.get(f"/api/projects/{pid}/result").json()
    main = next(f for f in result["coverage"]["model_reviewed"] if f["path"] == "main.py")
    assert main["reviewed_lines"] < main["lines"]
    assert len(result["coverage"]["model_reviewed"]) + len(result["coverage"]["not_reviewed"]) == 13
    text = " ".join(result["limitations"])
    assert "main.py" in text and "checked by rules but not read by the model" in text
    assert max(len(p) for p in ollama.prompts) < get_settings().ollama_num_ctx * 4


def test_chunks_cover_every_line(tmp_path):
    (tmp_path / "main.py").write_text("\n".join(f"line_{i} = {i}" for i in range(1, 401)))
    result, files = scan(tmp_path, [])
    chunks, _ = plan_review(result, files, 2000, 99, 99)
    assert {n for c in chunks for n in range(c.start, c.end + 1)} == set(range(1, 401))


def test_evidence_must_exist():
    lines = ["def f(x):", "    if x == 1:", "        return go( x )", "    return None"]
    chunk = Chunk("a.py", 1, 4, "")
    assert locate("return go(x)", chunk, lines) == (3, 3)
    assert locate("2|     if x == 1:\n3|         return go( x )", chunk, lines) == (2, 3)
    assert locate("if x == 1: return go(x)", chunk, lines) == (2, 3)
    assert locate("return gone(x)", chunk, lines) is None and locate("x", chunk, lines) is None and locate("", chunk, lines) is None


def test_untidy_replies_are_understood():
    item = {"title": "T", "severity": "high", "category": "error handling", "description": ["a", "b"], "why_it_matters": None, "evidence": "x", "confidence": "?", "next_step": "n"}
    reply = parse_reply(f"<think>hmm {{}}</think>\n```json\n{json.dumps({'findings': [item]})}\n```", ReviewReply)
    assert (reply.findings[0].severity, reply.findings[0].category, reply.findings[0].confidence) == ("High", "Error handling", "Low")
    with pytest.raises(ValueError):
        parse_reply("no json", ReviewReply)
