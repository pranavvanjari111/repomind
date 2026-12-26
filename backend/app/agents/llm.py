"""A small client for Ollama that returns validated objects instead of free text."""
import json
import re
import time
from contextlib import contextmanager
from typing import Iterator, Protocol, TypeVar

import httpx
from pydantic import BaseModel, ValidationError

T = TypeVar("T", bound=BaseModel)
CHARS_PER_TOKEN = 3.0      # deliberately low for source code, so prompts stay inside the context window


class LLMError(Exception):
    """A model failure with a message that is safe to show to the user."""


class LLMUnavailable(LLMError):
    """The server or model cannot be used at all, so later calls in the same run would fail too."""


class LLMBadOutput(LLMError):
    """This reply was unusable. Other requests may still work."""


class LLM(Protocol):
    model: str
    prompt_chars: int

    def check(self) -> None: ...
    def generate(self, system: str, user: str, schema: type[T]) -> T: ...
    def stream(self, messages: list[dict]) -> Iterator[str]: ...


def parse_reply(text: str, schema: type[T]) -> T:
    """Validate a reply, tolerating the wrappers small models add around JSON."""
    text = re.sub(r"<think>.*?</think>", "", text, flags=re.S).strip()
    text = re.sub(r"^```(?:json)?\s*|\s*```$", "", text)
    start, end = text.find("{"), text.rfind("}")
    if start < 0 or end < start:
        raise ValueError("The reply contains no JSON object")
    return schema.model_validate(json.loads(text[start: end + 1], strict=False))


class OllamaLLM:
    def __init__(self, model: str, base_url: str, num_ctx: int, max_output: int, timeout: float, api_key: str = ""):
        self.model, self.base_url = model, base_url.rstrip("/")
        self.num_ctx, self.max_output, self.timeout = num_ctx, max_output, timeout
        # trust_env=False: a system proxy must not catch requests to a model on this computer.
        self.client = httpx.Client(timeout=httpx.Timeout(timeout, connect=10.0), trust_env=False,
                                   headers={"Authorization": f"Bearer {api_key}"} if api_key else {})
        # Room left for the system prompt and the question, after reserving space for the answer.
        self.prompt_chars = int((num_ctx - max_output - 300) * CHARS_PER_TOKEN)

    def close(self) -> None:
        self.client.close()

    def installed(self) -> list[str]:
        try:
            r = self.client.get(f"{self.base_url}/api/tags", timeout=10.0)
            r.raise_for_status()
            return [m["name"] for m in r.json()["models"]]
        except httpx.TransportError as exc:
            raise LLMUnavailable(f"Could not reach Ollama at {self.base_url}. Start Ollama and try again.") from exc
        except httpx.HTTPStatusError as exc:
            if exc.response.status_code == 401:
                raise LLMUnavailable("The computer that runs the model refused the key. Check OLLAMA_API_KEY.") from exc
            raise LLMUnavailable(f"The computer that runs the model is not ready (HTTP {exc.response.status_code} from {self.base_url}). "
                                 "Check that Ollama and, if you use them, the gateway and the tunnel are running.") from exc
        except (ValueError, KeyError, TypeError) as exc:
            raise LLMUnavailable(f"The server at {self.base_url} did not answer like Ollama. Check OLLAMA_BASE_URL.") from exc

    def check(self) -> None:
        """Raise LLMUnavailable unless the configured model can be used."""
        names = self.installed()
        if self.model not in names and f"{self.model}:latest" not in names:
            have = f" Installed: {', '.join(names[:6])}." if names else ""
            raise LLMUnavailable(f"The model {self.model} is not installed in Ollama. Run: ollama pull {self.model}.{have}")

    def generate(self, system: str, user: str, schema: type[T]) -> T:
        messages = [{"role": "system", "content": system}, {"role": "user", "content": user}]
        problem = ""
        for _ in range(2):                    # one retry when the reply does not fit the schema
            text, cut_off = self._chat(messages, schema)
            try:
                return parse_reply(text, schema)
            except (ValueError, ValidationError) as exc:
                problem = "the reply was cut off" if cut_off else "the reply did not have the expected structure"
                detail = "Your reply was too long and was cut off. Answer again, much shorter." if cut_off else f"Your reply was not valid: {str(exc)[:300]}. Answer again with JSON only."
                messages = messages[:2] + [{"role": "user", "content": detail}]
        raise LLMBadOutput(f"The model's answer could not be used: {problem}")

    def stream(self, messages: list[dict]) -> Iterator[str]:
        """Yield a free-text reply piece by piece. Closing the generator also stops the model."""
        with self._readable_errors():
            for text, cut_off in self._pieces(messages):
                if text:
                    yield text
                if cut_off:
                    yield "\n\n*The answer reached the length limit and was cut off here.*"

    def _chat(self, messages: list[dict], schema: type[BaseModel]) -> tuple[str, bool]:
        with self._readable_errors():
            pieces = list(self._pieces(messages, format=schema.model_json_schema()))
            return "".join(text for text, _ in pieces), any(cut_off for _, cut_off in pieces)

    def _pieces(self, messages: list[dict], **extra) -> Iterator[tuple[str, bool]]:
        """(text, whether the length limit was reached). Always streamed, because a tunnel may hang up on a silent request."""
        payload = {"model": self.model, "messages": messages, "stream": True, "keep_alive": "10m",
                   "options": {"temperature": 0.1, "num_ctx": self.num_ctx, "num_predict": self.max_output}, **extra}
        with self.client.stream("POST", f"{self.base_url}/api/chat", json=payload) as r:
            r.raise_for_status()
            deadline = time.monotonic() + self.timeout
            for line in r.iter_lines():
                # The gateway sends empty lines while the model is silent, so the client's own timeout never fires.
                if time.monotonic() > deadline:
                    raise httpx.ReadTimeout("The model took too long")
                if not line:
                    continue
                data = json.loads(line)
                if data.get("error"):
                    if data.get("status") == 503:
                        raise LLMUnavailable("The computer that runs the model lost its connection to Ollama.")
                    raise LLMBadOutput("Ollama stopped with an error. The model may need more memory than is available.")
                yield str(data["message"].get("content") or ""), data.get("done_reason") == "length"

    @contextmanager
    def _readable_errors(self):
        try:
            yield
        except httpx.TimeoutException as exc:
            raise LLMBadOutput("The model took too long to answer. Try a smaller model or raise LLM_TIMEOUT_SECONDS.") from exc
        except httpx.TransportError as exc:
            raise LLMUnavailable(f"The connection to Ollama at {self.base_url} was lost.") from exc
        except httpx.HTTPStatusError as exc:
            if exc.response.status_code == 401:
                raise LLMUnavailable("The computer that runs the model refused the key. Check OLLAMA_API_KEY.") from exc
            if exc.response.status_code == 404:
                raise LLMUnavailable(f"The model {self.model} is not installed in Ollama. Run: ollama pull {self.model}") from exc
            raise LLMBadOutput(f"Ollama reported an error (HTTP {exc.response.status_code}). The model may need more memory than is available.") from exc
        except (ValueError, KeyError, TypeError) as exc:
            raise LLMBadOutput("Ollama sent an answer that could not be read.") from exc
