import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { AxiosError, type AxiosResponse } from "axios";
import { MemoryRouter } from "react-router-dom";
import { beforeEach, describe, expect, it, vi } from "vitest";
import App from "./App";
import * as api from "./services/api";
import * as fx from "./test/fixtures";

vi.mock("./services/api", async (original) => {
  const real = await original<typeof import("./services/api")>();
  const mocked = Object.fromEntries(Object.entries(real).map(([k, v]) => [k, typeof v === "function" ? vi.fn() : v]));
  return { ...mocked, errorMessage: real.errorMessage, isNotFound: real.isNotFound, reportUrl: real.reportUrl, SIGNED_OUT: real.SIGNED_OUT, NOT_THE_API: real.NOT_THE_API };
});
const m = vi.mocked(api);
const show = (path: string) => render(<MemoryRouter initialEntries={[path]}><App /></MemoryRouter>);
const failure = (status: number, detail?: string) => new AxiosError("x", "x", undefined, undefined, { status, data: { detail } } as AxiosResponse);

beforeEach(() => {
  vi.resetAllMocks();
  m.getSession.mockResolvedValue({ required: false, signed_in: true });
  m.getChat.mockResolvedValue([]);
  m.getHealth.mockResolvedValue({ model: "m", model_ready: true, model_problem: null, limits: { upload_mb: 1, extracted_mb: 5, file_mb: 2, files: 100 } });
  m.listProjects.mockResolvedValue([fx.project]);
  m.getProject.mockResolvedValue(fx.project);
  m.getRun.mockResolvedValue(fx.run);
  m.getResult.mockResolvedValue(fx.result);
  m.getFindings.mockResolvedValue(fx.findings);
  m.getRecommendations.mockResolvedValue([]);
  m.getSuggestions.mockResolvedValue([]);
});

describe("upload page", () => {
  const zip = (size = 10) => new File([new Uint8Array(size)], "shop.zip");

  it("uploads, starts the analysis and shows its progress", async () => {
    m.uploadProject.mockResolvedValue(fx.project);
    m.startAnalysis.mockResolvedValue(fx.run);
    m.getRun.mockResolvedValue({ ...fx.run, status: "running" });
    show("/");
    await userEvent.upload(await screen.findByLabelText("Project ZIP"), zip());
    await userEvent.click(screen.getByRole("button", { name: "Start analysis" }));
    expect(await screen.findByText("Scanning project")).toBeInTheDocument();
    expect(m.startAnalysis).toHaveBeenCalledWith("p1");
  });

  it("refuses files that are too large and explains server errors", async () => {
    show("/");
    await screen.findByText(/up to 1 MB/);
    await userEvent.upload(screen.getByLabelText("Project ZIP"), zip(2 * 1024 * 1024));
    expect(screen.getByRole("alert")).toHaveTextContent("larger than 1 MB");
    m.uploadProject.mockRejectedValue(failure(400, "Archive contains a path traversal entry"));
    await userEvent.upload(screen.getByLabelText("Project ZIP"), zip());
    await userEvent.click(screen.getByRole("button", { name: "Start analysis" }));
    expect(await screen.findByText(/path traversal/)).toBeInTheDocument();
  });

  it("warns when the model is missing", async () => {
    m.getHealth.mockResolvedValue({ model: "m", model_ready: false, model_problem: "Run: ollama pull m", limits: { upload_mb: 1, extracted_mb: 5, file_mb: 2, files: 100 } });
    show("/");
    expect(await screen.findByText(/ollama pull m/)).toBeInTheDocument();
  });
});

describe("sign-in", () => {
  it("asks for the password only when one is required", async () => {
    m.getSession.mockResolvedValue({ required: true, signed_in: false });
    m.signIn.mockRejectedValueOnce(failure(401, "That password is not correct.")).mockResolvedValue(undefined);
    show("/");
    await userEvent.type(await screen.findByLabelText("Password"), "wrong");
    await userEvent.click(screen.getByRole("button", { name: "Sign in" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("not correct");
    await userEvent.click(screen.getByRole("button", { name: "Sign in" }));
    expect(await screen.findByLabelText("Project ZIP")).toBeInTheDocument();
  });
});

describe("chat", () => {
  const reply = (text: string, extra = {}) => ({ role: "assistant" as const, text, kind: "files" as const, sources: [], folders: [], note: "", created_at: "", ...extra });

  it("shows code as a formatted block that can be copied", async () => {
    const user = userEvent.setup();
    m.askChat.mockResolvedValue(reply("**`a.py`**\n\n```python\ndef f():\n    return 1\n```"));
    show("/projects/p1/chat");
    await user.type(await screen.findByLabelText("Your question"), "show a.py{Enter}");
    expect(await screen.findByText("Python")).toBeInTheDocument();
    expect(screen.getByText("Read directly from your files")).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Copy code" }));
    await waitFor(async () => expect(await navigator.clipboard.readText()).toBe("def f():\n    return 1"));
  });

  it("never renders HTML, images or links from an answer", async () => {
    m.getChat.mockResolvedValue([reply('<img src=x onerror="alert(1)"> ![pixel](https://evil.example/a.png) [click](https://evil.example)', { kind: "model" })]);
    show("/projects/p1/chat");
    expect(await screen.findByText(/check it against the code/)).toBeInTheDocument();
    expect(document.querySelector(".answer img, .answer a")).toBeNull();
  });

  it("keeps the question when the answer fails", async () => {
    m.askChat.mockRejectedValue(new Error("Could not reach Ollama"));
    show("/projects/p1/chat");
    await userEvent.type(await screen.findByLabelText("Your question"), "why?{Enter}");
    expect(await screen.findByRole("alert")).toHaveTextContent("Could not reach Ollama");
    expect(screen.getByLabelText("Your question")).toHaveValue("why?");
  });
});

describe("progress page", () => {
  it("does not hide a partial result behind a success message", async () => {
    m.getRun.mockResolvedValue({ ...fx.run, status: "partial" });
    show("/projects/p1/progress");
    expect(await screen.findByText("Ollama stopped")).toBeInTheDocument();
    expect(screen.getByText(/some parts are missing/)).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "View results" })).toBeInTheDocument();
  });

  it("is where a project without results leads", async () => {
    m.getResult.mockRejectedValue(failure(404, "No finished analysis"));
    m.getRun.mockRejectedValue(failure(404, "Not analysed"));
    show("/projects/p1");
    expect(await screen.findByRole("button", { name: "Start analysis" })).toBeInTheDocument();
  });
});

describe("dashboard", () => {
  it("shows the overview and marks AI text", async () => {
    show("/projects/p1");
    expect(await screen.findByText("A small shop.")).toBeInTheDocument();
    expect(screen.getByText("AI")).toBeInTheDocument();
    expect(screen.getByText(/compared before and after the analysis and are unchanged/)).toBeInTheDocument();
  });

  it("filters findings", async () => {
    show("/projects/p1/findings");
    await userEvent.selectOptions(await screen.findByLabelText("Severity"), "Low");
    expect(screen.getByText("Slow loop")).toBeInTheDocument();
    expect(screen.queryByText("SQL query built from variables")).not.toBeInTheDocument();
  });

  it("requests a fix, shows it with its warning and copies it", async () => {
    const user = userEvent.setup();
    m.requestSuggestion.mockResolvedValue(fx.suggestion);
    show("/projects/p1/findings?open=f1");
    await user.click(await screen.findByRole("button", { name: "Suggest a fix" }));
    expect(await screen.findByText("Check it first.")).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Copy code" }));
    await waitFor(() => expect(screen.getByText("Copied")).toBeInTheDocument());
    expect(await navigator.clipboard.readText()).toBe("db.execute(q, (x,))");
  });

  it("explains a failed fix and lets the user try again", async () => {
    m.requestSuggestion.mockRejectedValue(failure(503, "Could not reach Ollama"));
    show("/projects/p1/findings?open=f1");
    await userEvent.click(await screen.findByRole("button", { name: "Suggest a fix" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("Could not reach Ollama");
    expect(screen.getByRole("button", { name: "Suggest a fix" })).toBeEnabled();
  });

  it("offers the report as a download", async () => {
    show("/projects/p1/report");
    expect(await screen.findByRole("link", { name: /Download Markdown/ })).toHaveAttribute("href", "/api/projects/p1/report.md");
  });
});
