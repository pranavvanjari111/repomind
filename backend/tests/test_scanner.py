"""Technology detection, routes, imports, the diagram and secret redaction, on the four sample projects."""
import pytest

from app.services import architecture_map, static_checks
from app.services.scanner_service import scan
from app.utils.security import redact
from tests.conftest import SAMPLES


def run(name, tmp_path=None):
    return scan(SAMPLES / name, [])


def edges(result):
    return {(e.source, e.target) for e in result.imports}


@pytest.mark.parametrize("name,technologies,entries", [
    ("python_cli", {"Python", "SQLite"}, {"main.py"}),
    ("react_app", {"TypeScript", "React", "React Router", "Tailwind CSS", "Vite"}, {"src/main.tsx"}),
    ("mern_app", {"JavaScript", "React", "Express", "MongoDB (Mongoose)", "Vite"}, {"backend/server.js", "frontend/src/main.jsx"}),
    ("fastapi_app", {"Python", "FastAPI", "SQLAlchemy", "Uvicorn"}, {"app/main.py"}),
])
def test_detection(name, technologies, entries):
    result, _ = run(name)
    assert technologies <= {t.name for t in result.technologies}
    assert entries <= {e.path for e in result.entry_points}
    assert all(t.evidence for t in result.technologies)


def test_nothing_is_detected_without_evidence():
    names = {t.name for t in run("python_cli")[0].technologies}
    assert names == {"Python", "SQLite"}


def test_mern_relationships():
    result, _ = run("mern_app")
    assert {("backend/server.js", "backend/routes/authRoutes.js"), ("backend/routes/authRoutes.js", "backend/controllers/authController.js"),
            ("backend/controllers/authController.js", "backend/models/User.js"), ("frontend/src/App.jsx", "frontend/src/api/client.js")} <= edges(result)
    assert {(r.method, r.path) for r in result.routes} == {("POST", "/login"), ("GET", "/"), ("DELETE", "/:id")}
    links, diagram, _ = architecture_map.build(result)
    http = [(x.source, x.target) for x in links if x.kind == "http"]
    assert ("frontend/src/api", "backend/routes") in http
    assert any(x.kind == "database" and x.target == "MongoDB (Mongoose)" for x in links)
    assert diagram.startswith("flowchart LR") and "HTTP" in diagram


def test_python_and_alias_imports():
    assert {("main.py", "expenses/storage.py"), ("expenses/report.py", "expenses/storage.py")} <= edges(run("python_cli")[0])
    assert {("app/main.py", "app/routers/items.py"), ("app/routers/items.py", "app/services/stock.py")} <= edges(run("fastapi_app")[0])
    assert {("src/App.tsx", "src/components/NoteCard.tsx"), ("src/App.tsx", "src/services/notes.ts")} <= edges(run("react_app")[0])


def test_no_diagram_without_evidence(tmp_path):
    (tmp_path / "a.py").write_text("x = 1\n")
    links, diagram, note = architecture_map.build(scan(tmp_path, [])[0])
    assert links == [] and diagram is None and "not enough evidence" in note


def test_typed_api_calls_and_nested_functions(tmp_path):
    (tmp_path / "api.ts").write_text('export const list = async () => (await api.get<Item[]>("/items")).data;\n'
                                     "export const render = (x) => x.map((e) => {\n" + "".join(f"  use({i});\n" for i in range(12)) + "});\n")
    result, files = scan(tmp_path, [])
    assert [c.url for c in result.http_calls] == ["/items"]
    assert static_checks.run_checks(result, files)[0] == [], "a function is not a duplicate of itself"


def test_ambiguous_urls_make_no_link(tmp_path):
    (tmp_path / "web").mkdir(); (tmp_path / "one").mkdir(); (tmp_path / "two").mkdir()
    (tmp_path / "web" / "a.js").write_text('fetch("/health");\nfetch("/orders/7");\nfetch(`/${page}`);\n')
    for name, path in (("one", "/api/health"), ("two", "/health")):
        (tmp_path / name / "main.py").write_text(f"@app.get('{path}')\ndef h():\n    return 1\n")
    result, _ = scan(tmp_path, [])
    assert architecture_map.build(result)[0] == []


def test_diagram_stays_readable(tmp_path):
    for i in range(40):
        folder = tmp_path / "app" / f"part{i}"
        folder.mkdir(parents=True)
        (folder / "a.py").write_text(f"from app.part{(i + 1) % 40} import a\n")
    (tmp_path / "main.py").write_text("from app.part1 import a\n")
    links, _, _ = architecture_map.build(scan(tmp_path, [])[0])
    assert {n for x in links for n in (x.source, x.target)} == {"(project root)", "app"}


def test_exclusions_are_reported(tmp_path):
    for name in ("dist/a.js", "vendor/b.js", "src/index.js", "src/app.min.js", "logo.png", "package-lock.json"):
        (tmp_path / name).parent.mkdir(exist_ok=True)
        (tmp_path / name).write_text("const x = 1;\nconst y = 2;\nconst z = 3;\n")
    result, _ = scan(tmp_path, [{"path": ".env", "reason": "May hold secrets"}])
    assert [f.path for f in result.files] == ["src/index.js"]
    assert {"dist/", "vendor/", "src/app.min.js", "*.png", "package-lock.json", ".env"} == {e.path for e in result.excluded}


def titles(name):
    result, files = run(name)
    return {(f.title, f.file, f.line_start) for f in static_checks.run_checks(result, files)[0]}


def test_rules_find_the_planted_problems():
    assert {("Mutable default argument", "expenses/storage.py", 10), ("SQL query built from variables", "expenses/storage.py", 19),
            ("Errors are silently ignored", "expenses/report.py", 9)} == titles("python_cli")
    assert {("Raw HTML is inserted into the page", "src/components/NoteCard.tsx", 7), ("Errors are silently ignored", "src/services/notes.ts", 8),
            ("npm packages accept any version", "package.json", 6)} <= titles("react_app")
    mern = titles("mern_app")
    assert {("Request handler does not handle failures", "backend/controllers/authController.js", 3), ("Possible hard-coded secret", "backend/config/db.js", 3),
            ("Request handler does not handle failures", "backend/controllers/taskController.js", 11)} <= mern
    assert ("Request handler does not handle failures", "backend/controllers/taskController.js", 3) not in mern, "protected by try/catch"
    assert {("SQL query built from variables", "app/services/stock.py", 9), ("HTTP request without a timeout", "app/services/stock.py", 14),
            ("Python packages without a version", "requirements.txt", 2), ("Unfinished work is marked in the code", "app/services/stock.py", 13)} == titles("fastapi_app")


def test_correct_code_raises_no_findings(tmp_path):
    (tmp_path / "ok.py").write_text('import requests, subprocess\n\n\ndef f(db, x, items=None):\n    try:\n        db.execute("SELECT * FROM t WHERE id = ?", (x,))\n'
                                    '        subprocess.run(["ls", x])\n        return requests.get(x, timeout=5)\n    except ValueError as exc:\n        raise RuntimeError("bad") from exc\n')
    (tmp_path / "ok.js").write_text('const password = getPassword();\nconst label = "Enter your password";\nasync function h(req, res) {\n  await go().catch(next);\n  res.end();\n}\n')
    result, files = scan(tmp_path, [])
    assert static_checks.run_checks(result, files)[0] == []


def test_syntax_errors_and_odd_files_do_not_stop_a_scan(tmp_path):
    (tmp_path / "bad.py").write_text("def broken(:\n    pass\n")
    (tmp_path / "bad.ts").write_text("export const = {{{{ ((( \n")
    (tmp_path / "package.json").write_text('["not an object"]')
    (tmp_path / "pyproject.toml").write_text("= broken")
    (tmp_path / "deep.js").write_text("(" * 5000)
    (tmp_path / "latin.py").write_bytes(b"name = '\xe9'\n")
    result, files = scan(tmp_path, [])
    assert [f.title for f in static_checks.run_checks(result, files)[0] if f.file == "bad.py"] == ["Python file has a syntax error"]


@pytest.mark.parametrize("text,path,hidden", [
    ('password = "hunter2hunter"', "a.py", "hunter2hunter"),
    ("const apiKey: string = 'abcd1234efgh'", "a.ts", "abcd1234efgh"),
    ('{"clientSecret": "zx81zx81"}', "a.json", "zx81zx81"),
    ("db_password: tiger99", "a.yaml", "tiger99"),
    ("url = 'postgres://bob:tiger99@host/db'", "a.py", "tiger99"),
    ("k = 'AKIAABCDEFGHIJKLMNOP'", "a.py", "AKIAABCDEFGHIJKLMNOP"),
    ("-----BEGIN RSA PRIVATE KEY-----\nMIIabc\nxyz\n-----END RSA PRIVATE KEY-----\nend", "a.txt", "MIIabc"),
])
def test_redaction(text, path, hidden):
    safe, lines = redact(text, path)
    assert hidden not in safe and lines and safe.count("\n") == text.count("\n")


@pytest.mark.parametrize("text", ['password = "your-password"', 'token = os.environ["TOKEN"]', "const secret = process.env.SECRET", 'const TOKEN_KEY = "app_token"', 'msg = "Invalid password"', 'API_KEY="${API_KEY}"'])
def test_placeholders_are_left_alone(text):
    assert redact(text, "a.py") == (text, [])
