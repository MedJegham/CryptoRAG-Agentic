"""LLM factory (Groq through LangChain), rate-limit handling and usage accounting."""

from __future__ import annotations

import re
import threading
import time
from collections import defaultdict
from functools import lru_cache
from typing import Any

import groq
from langchain_core.callbacks import BaseCallbackHandler
from langchain_core.outputs import LLMResult
from langchain_groq import ChatGroq

from agentic import config


class LLMUnavailable(RuntimeError):
    """The LLM cannot be called (missing key, quota exhausted, network error...)."""


def _retry_after_seconds(exc: groq.RateLimitError) -> float:
    """Seconds to wait before retrying, read from the 429 response."""
    headers = getattr(getattr(exc, "response", None), "headers", {}) or {}
    value = headers.get("retry-after")
    if value:
        try:
            return float(value)
        except ValueError:
            pass
    match = re.search(r"try again in (?:(\d+)m)?([\d.]+)s", str(exc))
    if match:
        return int(match.group(1) or 0) * 60 + float(match.group(2))
    return 20.0


class RateLimitedChatGroq(ChatGroq):
    """ChatGroq that waits for the quota to come back instead of failing on HTTP 429.

    The Groq free tier limits tokens per minute and requests per day for each
    model. Short waits are absorbed transparently; if the announced wait is
    longer than MAX_RATE_LIMIT_WAIT_S the error is raised as LLMUnavailable.
    """

    max_wait_s: float = config.MAX_RATE_LIMIT_WAIT_S

    def _generate(self, messages, stop=None, run_manager=None, **kwargs):  # noqa: D401
        for attempt in range(8):
            try:
                return super()._generate(messages, stop=stop, run_manager=run_manager, **kwargs)
            except groq.RateLimitError as exc:
                wait = _retry_after_seconds(exc)
                if wait > self.max_wait_s or attempt == 7:
                    raise LLMUnavailable(
                        f"Groq quota exhausted for {self.model_name} (retry in {wait:.0f}s)") from exc
                USAGE.record_wait(self.model_name, wait)
                time.sleep(wait + 1)
            except (groq.APIConnectionError, groq.APITimeoutError):
                if attempt >= 1:
                    raise
                time.sleep(2)
            except groq.APIStatusError as exc:
                if exc.status_code >= 500 and attempt < 2:
                    time.sleep(3)
                    continue
                raise
        raise LLMUnavailable("unreachable")


@lru_cache(maxsize=None)
def get_llm(model: str, max_tokens: int = 1500, reasoning_effort: str | None = "low") -> ChatGroq:
    """Return a (cached) chat model. gpt-oss models accept a reasoning effort."""
    if not config.GROQ_API_KEY:
        raise LLMUnavailable("GROQ_API_KEY is not set. Copy .env.example to .env and add your key.")
    kwargs: dict[str, Any] = {}
    if model.startswith("openai/gpt-oss") and reasoning_effort:
        kwargs["reasoning_effort"] = reasoning_effort
    if model.startswith("qwen/"):
        kwargs["reasoning_format"] = "hidden"
    # The usage tracker is attached to the model itself so that every call is
    # counted, including those made inside the agents' sub-graphs.
    return RateLimitedChatGroq(model=model, temperature=config.TEMPERATURE, max_tokens=max_tokens,
                               max_retries=0, timeout=90, callbacks=[USAGE], **kwargs)


# --------------------------------------------------------------------------- #
# Usage accounting (LLM calls and tokens per model), shared by every LLM call
# --------------------------------------------------------------------------- #
class UsageTracker(BaseCallbackHandler):
    """LangChain callback counting LLM calls and tokens (input / output) per model.

    raise_error=False: a bookkeeping failure must never break an answer.
    """

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self.reset()

    def reset(self) -> None:
        with self._lock:
            self.calls: dict[str, int] = defaultdict(int)
            self.input_tokens: dict[str, int] = defaultdict(int)
            self.output_tokens: dict[str, int] = defaultdict(int)
            self.errors = 0
            self.rate_limit_wait_s = 0.0

    def on_llm_end(self, response: LLMResult, **kwargs: Any) -> None:
        model = (response.llm_output or {}).get("model_name", "unknown")
        usage_in = usage_out = 0
        for generations in response.generations:
            for gen in generations:
                meta = getattr(getattr(gen, "message", None), "usage_metadata", None) or {}
                usage_in += meta.get("input_tokens", 0)
                usage_out += meta.get("output_tokens", 0)
        if not usage_in and response.llm_output:
            token_usage = response.llm_output.get("token_usage", {}) or {}
            usage_in = token_usage.get("prompt_tokens", 0)
            usage_out = token_usage.get("completion_tokens", 0)
        with self._lock:
            self.calls[model] += 1
            self.input_tokens[model] += usage_in
            self.output_tokens[model] += usage_out

    def on_llm_error(self, error: BaseException, **kwargs: Any) -> None:
        with self._lock:
            self.errors += 1

    def record_wait(self, model: str, seconds: float) -> None:
        with self._lock:
            self.rate_limit_wait_s += seconds

    def record_raw(self, model: str, prompt_tokens: int, completion_tokens: int) -> None:
        """For calls made outside LangChain (prompt-guard classifier, classic RAG)."""
        with self._lock:
            self.calls[model] += 1
            self.input_tokens[model] += prompt_tokens
            self.output_tokens[model] += completion_tokens

    def snapshot(self) -> dict:
        with self._lock:
            models = sorted(set(self.calls) | set(self.input_tokens))
            per_model = {m: {"calls": self.calls[m], "input_tokens": self.input_tokens[m],
                             "output_tokens": self.output_tokens[m]} for m in models}
            return {
                "llm_calls": sum(self.calls.values()),
                "input_tokens": sum(self.input_tokens.values()),
                "output_tokens": sum(self.output_tokens.values()),
                "errors": self.errors,
                "rate_limit_wait_s": round(self.rate_limit_wait_s, 1),
                "per_model": per_model,
            }


USAGE = UsageTracker()


def usage_delta(before: dict, after: dict) -> dict:
    """Usage consumed between two snapshots."""
    per_model = {}
    for model, val in after["per_model"].items():
        prev = before["per_model"].get(model, {"calls": 0, "input_tokens": 0, "output_tokens": 0})
        diff = {k: val[k] - prev[k] for k in val}
        if any(diff.values()):
            per_model[model] = diff
    return {
        "llm_calls": after["llm_calls"] - before["llm_calls"],
        "input_tokens": after["input_tokens"] - before["input_tokens"],
        "output_tokens": after["output_tokens"] - before["output_tokens"],
        "errors": after["errors"] - before["errors"],
        "rate_limit_wait_s": round(after["rate_limit_wait_s"] - before["rate_limit_wait_s"], 1),
        "per_model": per_model,
    }
