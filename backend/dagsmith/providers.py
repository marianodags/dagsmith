"""One interface for every AI provider. Agents name a role, never a vendor."""
import os
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from urllib.parse import urlsplit

import httpx
import keyring
from keyring.errors import KeyringError
from pydantic import BaseModel
from sqlalchemy.orm import Session

from .db import AICall, AIProvider, ModelConfiguration, ProviderKind
from .safety import redact

SERVICE = "dagsmith-engineering-lab"
OLD_SERVICE = "jarvis-engineering-lab"  # the name before the rename; keys saved then still work
LONGEST_WAIT_S = 120  # once
WAIT_BUDGET_S = 900  # for one question in all, whichever model answers it
RETRYABLE = {408, 409, 429, 500, 502, 503, 504, 529}
OFFICIAL_ENV = {ProviderKind.ANTHROPIC: "ANTHROPIC_API_KEY", ProviderKind.OPENAI: "OPENAI_API_KEY"}
OFFICIAL_HOST = {ProviderKind.ANTHROPIC: "api.anthropic.com", ProviderKind.OPENAI: "api.openai.com"}


class ProviderError(Exception):
    def __init__(self, message: str, retryable: bool = False, wait_s: float = 0):
        super().__init__(redact(message))
        self.retryable = retryable
        self.wait_s = wait_s  # how long the provider itself asks to wait


class Stopped(ProviderError):
    """The task was stopped, so nothing more may be sent for it."""


@dataclass
class Patience:
    """How long one question may still wait for rate limits, and whether anyone still wants the answer."""
    alive: Callable[[], bool] = lambda: True
    left: float = field(default_factory=lambda: WAIT_BUDGET_S)

    def pause(self, seconds: float) -> None:
        while seconds > 0 and self.alive():  # short steps, so a stop counts at once
            time.sleep(min(seconds, 2))
            seconds -= 2


class Completion(BaseModel):
    text: str
    provider: str
    model: str
    tokens_in: int
    tokens_out: int
    cost_usd: float | None
    used_fallback: bool = False


def on_this_computer(url: str) -> bool:
    return urlsplit(url).hostname in {"127.0.0.1", "localhost", "::1"}


def check_url(url: str) -> str:
    """Keys only travel over HTTPS, or over plain HTTP to this same computer."""
    parts = urlsplit(url)
    if not parts.hostname or parts.username or parts.query or parts.fragment or parts.scheme not in {"http", "https"}:
        raise ValueError("Enter a plain http(s) address without a login, query or fragment")
    if parts.scheme == "http" and not on_this_computer(url):
        raise ValueError("Use https for any provider that is not on this computer")
    return url.rstrip("/")


def set_key(provider_id: str, key: str) -> None:
    keyring.set_password(SERVICE, provider_id, key)


def delete_key(provider_id: str) -> None:
    for service in (SERVICE, OLD_SERVICE):
        try:
            keyring.delete_password(service, provider_id)
        except KeyringError:
            pass  # nothing stored; key_source in every answer shows the real state


def get_key(provider: AIProvider) -> tuple[str | None, str]:
    """Returns the key and where it came from. The key itself never goes to the UI."""
    try:
        if key := keyring.get_password(SERVICE, provider.id) or keyring.get_password(OLD_SERVICE, provider.id):
            return key, "keychain"
    except KeyringError:
        pass
    # An official key from the environment may only go to that vendor's own host.
    if urlsplit(provider.base_url).hostname == OFFICIAL_HOST.get(provider.kind):
        if key := os.environ.get(OFFICIAL_ENV[provider.kind]):
            return key, "environment"
    return None, "none"


def _headers(provider: AIProvider) -> dict:
    key, _ = get_key(provider)
    if provider.kind == ProviderKind.ANTHROPIC:
        return {"anthropic-version": "2023-06-01", **({"x-api-key": key} if key else {})}
    return {"Authorization": f"Bearer {key}"} if key else {}


def _asked_wait(r: httpx.Response) -> float:
    """Seconds until the provider takes requests again: Retry-After, or the reset time in a gateway's answer."""
    try:
        return max(0.0, float(r.headers["retry-after"]))
    except (KeyError, ValueError):
        pass
    try:
        return max(0.0, float(r.json()["error"]["retryAtMs"]) / 1000 - time.time())
    except (KeyError, TypeError, ValueError):
        return 0.0


def _reason(r: httpx.Response) -> str:
    """The provider's own sentence, without the JSON around it."""
    try:
        text = r.json()["error"]["message"]
    except (KeyError, TypeError, ValueError):
        text = r.text
    return str(text)[:300]


def _request(provider: AIProvider, method: str, path: str, timeout: float, body: dict | None = None) -> dict:
    try:
        r = httpx.request(method, provider.base_url + path, headers=_headers(provider), json=body, timeout=httpx.Timeout(timeout, connect=5),
                          trust_env=not on_this_computer(provider.base_url))  # a system proxy must not see text meant for this computer
    except httpx.TimeoutException as e:
        # A slow answer is not retried: the same long wait would just start again.
        raise ProviderError(f"{provider.name} did not answer in time", isinstance(e, httpx.ConnectTimeout)) from e
    except httpx.HTTPError as e:
        raise ProviderError(f"Cannot reach {provider.name}: {e}", True) from e
    if r.status_code >= 300:
        raise ProviderError(f"{provider.name} answered {r.status_code}: {_reason(r)}", r.status_code in RETRYABLE,
                            _asked_wait(r) if r.status_code in {429, 503, 529} else 0)
    try:
        return r.json()
    except ValueError as e:
        raise ProviderError(f"{provider.name} sent an answer that is not JSON") from e


def list_models(provider: AIProvider) -> list[str]:
    try:
        return sorted(m["id"] for m in _request(provider, "GET", "/models", 15).get("data") or [])
    except (KeyError, TypeError, AttributeError) as e:
        raise ProviderError(f"{provider.name} sent a model list Dagsmith cannot read") from e


def _call(provider: AIProvider, model: str, system: str, messages: list[dict], max_tokens: int, timeout: float) -> tuple[str, int, int]:
    if provider.kind == ProviderKind.ANTHROPIC:
        body = {"model": model, "max_tokens": max_tokens, "messages": messages, **({"system": system} if system else {})}
        path = "/messages"
    else:
        limit = "max_completion_tokens" if provider.kind == ProviderKind.OPENAI else "max_tokens"
        body = {"model": model, limit: max_tokens, "messages": [*([{"role": "system", "content": system}] if system else []), *messages]}
        path = "/chat/completions"
    data = _request(provider, "POST", path, timeout, body)
    try:
        usage = data.get("usage") or {}
        if provider.kind == ProviderKind.ANTHROPIC:
            text = "".join(b["text"] for b in data["content"] if b["type"] == "text")
            return text, usage.get("input_tokens", 0), usage.get("output_tokens", 0)
        return data["choices"][0]["message"]["content"] or "", usage.get("prompt_tokens", 0), usage.get("completion_tokens", 0)
    except (KeyError, IndexError, TypeError, AttributeError) as e:
        raise ProviderError(f"{provider.name} sent an answer Dagsmith cannot read") from e


def _attempt(db: Session, cfg: ModelConfiguration, role: str, system: str, messages: list[dict], max_tokens: int, task_id: str | None,
             patience: Patience) -> Completion:
    tries = 0
    while True:
        if not patience.alive():
            raise Stopped("The task was stopped")
        start = time.monotonic()
        call = AICall(role=role, provider=cfg.provider.name, model=cfg.model, ok=False, latency_ms=0, task_id=task_id)
        try:
            text, call.tokens_in, call.tokens_out = _call(cfg.provider, cfg.model, system, messages, max_tokens, cfg.timeout_s)
            call.ok = True
            if cfg.price_in is not None and cfg.price_out is not None:
                call.cost_usd = (call.tokens_in * cfg.price_in + call.tokens_out * cfg.price_out) / 1e6
            return Completion(text=text, provider=call.provider, model=call.model, tokens_in=call.tokens_in,
                              tokens_out=call.tokens_out, cost_usd=call.cost_usd)
        except ProviderError as e:
            call.error = str(e)
            # Background work waits as long as the provider asks. A person at the screen gets the error at once.
            # Waiting for a rate limit is not a failed try, so it has a time budget of its own.
            if limited := bool(e.wait_s and task_id):
                pause = e.wait_s + 1
            else:
                pause = min(2**tries, 8)
                tries += 1
            if not e.retryable or tries > cfg.max_retries or (limited and (pause > LONGEST_WAIT_S or pause > patience.left)):
                raise
            patience.left -= pause if limited else 0
        finally:
            call.latency_ms = int((time.monotonic() - start) * 1000)
            db.add(call)
            db.commit()
        patience.pause(pause)


def complete(db: Session, role: str, messages: list[dict], system: str = "", max_tokens: int = 1024,
             task_id: str | None = None, patience: Patience | None = None) -> Completion:
    """Ask the model set for this role. If it is unset or fails, use the "default" role."""
    configs = [c for r in dict.fromkeys([role, "default"]) if (c := db.get(ModelConfiguration, r))]
    if not configs:
        raise ProviderError("No model is set. Choose a default model in Settings")
    patience = patience or Patience()
    for i, cfg in enumerate(configs):
        try:
            return _attempt(db, cfg, role, system, messages, max_tokens, task_id, patience).model_copy(update={"used_fallback": i > 0})
        except ProviderError as e:
            if i == len(configs) - 1 or isinstance(e, Stopped):
                raise
    raise AssertionError("unreachable")
