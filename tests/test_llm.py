"""The gateway client's failure paths: a silent big request (HTTP 524) moves to the route's fallback, and a gateway
that can't be reached costs the document no try (2026-11-12: MEEN 221 Exam 2 and Quiz 4)."""

import asyncio
import json
from collections.abc import Callable
from pathlib import Path
from typing import Any

import httpx
import pytest

from mnemosyne.generate.llm import LLMError, Router, Silent, Unreachable
from mnemosyne.pipeline import charged, problem

Handler = Callable[[httpx.Request], httpx.Response]


def router(tmp_path: Path, routes: str) -> Router:
    (tmp_path / "url").write_text("http://gateway.test/v1")
    (tmp_path / "key").write_text("k")
    (tmp_path / "llm.yaml").write_text(
        f"providers:\n  tamu: {{kind: openai, base_url_file: '{(tmp_path / 'url').as_posix()}',"
        f" api_key_file: '{(tmp_path / 'key').as_posix()}'}}\nroutes:\n{routes}")
    return Router(tmp_path / "llm.yaml")


@pytest.fixture
def gateway(monkeypatch: pytest.MonkeyPatch) -> Callable[[Handler], list[str]]:
    """Serve the client from a handler instead of the network; returns the models asked, in order."""
    real = httpx.AsyncClient

    async def no_wait(_s: float) -> None:
        return None

    def install(handler: Handler) -> list[str]:
        asked: list[str] = []

        def record(request: httpx.Request) -> httpx.Response:
            asked.append(json.loads(request.content)["model"])
            return handler(request)

        def client(**kw: Any) -> httpx.AsyncClient:
            return real(transport=httpx.MockTransport(record), **kw)

        monkeypatch.setattr("mnemosyne.generate.llm.httpx.AsyncClient", client)
        monkeypatch.setattr("mnemosyne.generate.llm.asyncio.sleep", no_wait)
        return asked

    return install


def reply(text: str) -> httpx.Response:
    return httpx.Response(200, json={"choices": [{"message": {"content": text}, "finish_reason": "stop"}]})


ROUTES = ("  graded: {provider: tamu, model: slow, fallback: graded_fast}\n"
          "  graded_fast: {provider: tamu, model: fast}\n"
          "  lecture: {provider: tamu, model: slow}\n")


def test_a_silent_request_moves_to_the_fallback_at_once(tmp_path: Path, gateway: Callable[[Handler], list[str]]) -> None:
    asked = gateway(lambda req: httpx.Response(524, text="timeout") if json.loads(req.content)["model"] == "slow"
                    else reply("debrief"))
    assert asyncio.run(router(tmp_path, ROUTES).complete("graded", "s", [])) == "debrief"
    assert asked == ["slow", "fast"], "no retries on the model that went silent"


def test_without_a_fallback_a_silent_request_is_retried_then_fails(
        tmp_path: Path, gateway: Callable[[Handler], list[str]]) -> None:
    asked = gateway(lambda _req: httpx.Response(524, text="timeout"))
    with pytest.raises(Silent):
        asyncio.run(router(tmp_path, ROUTES).complete("lecture", "s", []))
    assert asked == ["slow"] * 4
    assert issubclass(Silent, LLMError), "callers that catch LLMError still do"


def test_an_unreachable_gateway_costs_no_try(tmp_path: Path, gateway: Callable[[Handler], list[str]]) -> None:
    def refuse(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("All connection attempts failed", request=request)

    asked = gateway(refuse)
    with pytest.raises(Unreachable) as got:
        asyncio.run(router(tmp_path, ROUTES).complete("graded", "s", []))
    assert len(asked) == 4, "retried with backoff first"
    assert charged(got.value) == 0
    assert problem(str(got.value)) == "The TAMU gateway couldn't be reached: it tries again on every poll."


def test_a_fallback_that_also_fails_reports_its_own_failure(
        tmp_path: Path, gateway: Callable[[Handler], list[str]]) -> None:
    asked = gateway(lambda req: httpx.Response(524 if json.loads(req.content)["model"] == "slow" else 500, text="x"))
    with pytest.raises(LLMError, match="graded_fast via fast: HTTP 500"):
        asyncio.run(router(tmp_path, ROUTES).complete("graded", "s", []))
    assert asked == ["slow", "fast", "fast", "fast", "fast"]
