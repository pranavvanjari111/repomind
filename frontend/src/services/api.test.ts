import { afterEach, expect, it, vi } from "vitest";
import { AxiosError, type AxiosAdapter } from "axios";
import { NOT_THE_API, askChat, errorMessage, getSession, http } from "./api";

/** A reply that arrives in the given pieces, cut at arbitrary places. */
const respond = (pieces: Uint8Array[]) => vi.stubGlobal("fetch", vi.fn(async () => new Response(new ReadableStream({ start(c) { pieces.forEach((p) => c.enqueue(p)); c.close(); } }))));
const bytes = (text: string) => new TextEncoder().encode(text);
afterEach(() => vi.unstubAllGlobals());

it("joins a streamed answer that is split in the middle of lines and characters", async () => {
  const all = bytes('{"type":"start","sources":[]}\n{"type":"text","text":"é"}\n{"type":"text","text":"!"}\n{"type":"done","message":{"text":"é!"}}\n');
  respond(Array.from(all, (_, i) => all.slice(i, i + 1)));
  const seen: string[] = [];
  expect((await askChat("p", "q", (t) => seen.push(t), new AbortController().signal)).text).toBe("é!");
  expect(seen).toEqual(["é", "é!"]);
});

it("reports errors and lost connections", async () => {
  const ask = () => askChat("p", "q", () => undefined, new AbortController().signal);
  respond([bytes('{"type":"error","detail":"No model"}\n')]);
  await expect(ask()).rejects.toThrow("No model");
  respond([bytes('{"type":"text","text":"half"}\n')]);
  await expect(ask()).rejects.toThrow("connection was lost");
});

it("recognises a server that is not the RepoMind API", async () => {
  const answer = (status: number, data: unknown): AxiosAdapter => async (config) => {
    const response = { status, data, statusText: "", headers: {}, config };
    if (status >= 400) throw new AxiosError("x", "x", config, null, response);
    return response;
  };
  for (const adapter of [answer(404, "NOT_FOUND"), answer(200, "<!doctype html>")]) {
    http.defaults.adapter = adapter;
    expect(errorMessage(await getSession().catch((e) => e))).toBe(NOT_THE_API);
  }
});
