"""One interface for every AI provider. Agents name a role, never a vendor."""
import os
import threading
import time
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from email.utils import parsedate_to_datetime
from urllib.parse import urlsplit

import httpx
import keyring
from keyring.errors import KeyringError
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from . import model_health as health
from .db import AICall, AIProvider, ModelConfiguration, ProviderKind, now
from .safety import redact

SERVICE = "dagsmith-engineering-lab"
OLD_SERVICE = "jarvis-engineering-lab"  # the name before the rename; keys saved then still work
LONGEST_WAIT_S = 120  # once
WAIT_BUDGET_S = 900  # for one question in all, whichever model answers it
MOST_TRIED = 6  # models for one question
AT_ONCE = 2  # background questions to one provider at the same time
PERSON_S = 60  # with someone at the screen, no other model is started after this, and none that Dagsmith picks gets longer
CATALOG_AGE = timedelta(hours=6)
LOOK_AGAIN_S = 300  # after a list that failed or was empty
OFFICIAL_ENV = {ProviderKind.ANTHROPIC: "ANTHROPIC_API_KEY", ProviderKind.OPENAI: "OPENAI_API_KEY"}
OFFICIAL_HOST = {ProviderKind.ANTHROPIC: "api.anthropic.com", ProviderKind.OPENAI: "api.openai.com"}


class ProviderError(Exception):
    def __init__(self, message: str, retryable: bool = False, wait_s: float = 0, kind: str = ""):
        super().__init__(redact(message))
        self.retryable = retryable
        self.wait_s = wait_s  # how long the provider itself asks to wait, or how long until a model is free again
        self.kind = kind  # a key of health.WORDS, or empty
        self.tried: list[dict] = []  # the models of the whole question, as in Completion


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
    answered: str = ""  # the model that the answer itself names. A gateway may use another one than it was asked for
    tried: list[dict] = []  # every model before this one: provider, model, kind and error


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


def _place(provider: AIProvider) -> str:
    """Name in the keychain beside the key: the address it was saved for. A database put back from elsewhere may hold another one."""
    return f"{provider.id} address"


def set_key(provider: AIProvider, key: str) -> None:
    keyring.set_password(SERVICE, _place(provider), provider.base_url)
    keyring.set_password(SERVICE, provider.id, key)


def delete_key(provider_id: str) -> None:
    for service, name in ((SERVICE, provider_id), (OLD_SERVICE, provider_id), (SERVICE, f"{provider_id} address")):
        try:
            keyring.delete_password(service, name)
        except KeyringError:
            pass  # nothing stored; key_source in every answer shows the real state


def get_key(provider: AIProvider) -> tuple[str | None, str]:
    """Returns the key and where it came from. The key itself never goes to the UI."""
    try:
        if key := keyring.get_password(SERVICE, provider.id) or keyring.get_password(OLD_SERVICE, provider.id):
            # Keys saved before 31 December 2026 have no address beside them. They get this one.
            if not (address := keyring.get_password(SERVICE, _place(provider))):
                keyring.set_password(SERVICE, _place(provider), address := provider.base_url)
            if address == provider.base_url:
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
        return max(0.0, parsedate_to_datetime(r.headers["retry-after"]).timestamp() - time.time())
    except (KeyError, ValueError, OverflowError):
        pass
    try:
        return max(0.0, float(r.json()["error"]["retryAtMs"]) / 1000 - time.time())
    except (KeyError, TypeError, ValueError):
        return min(health.spoken_waits(r.text[:20_000]), default=0.0)


def _reason(r: httpx.Response) -> str:
    """The provider's own sentence, without the JSON around it."""
    try:
        text = r.json()["error"]["message"]
    except (KeyError, TypeError, ValueError):
        text = r.text
    return str(text)


def _request(provider: AIProvider, method: str, path: str, timeout: float, body: dict | None = None) -> dict:
    try:
        r = httpx.request(method, provider.base_url + path, headers=_headers(provider), json=body, timeout=httpx.Timeout(timeout, connect=5),
                          trust_env=not on_this_computer(provider.base_url))  # a system proxy must not see text meant for this computer
    except httpx.TimeoutException as e:
        # A slow answer is not retried: the same long wait would just start again.
        lost = isinstance(e, httpx.ConnectTimeout)
        raise ProviderError(f"{provider.name} did not answer in time", lost, kind="unreachable" if lost else "timeout") from e
    except httpx.HTTPError as e:
        raise ProviderError(f"Cannot reach {provider.name}: {e}", True, kind="unreachable") from e
    if r.status_code >= 300:
        kind, reason = health.failure_kind(r.status_code, r.text[:20_000]), _reason(r)
        if key := get_key(provider)[0]:
            reason = reason.replace(key, "[redacted]")  # some providers send the refused key back
        raise ProviderError(f"{provider.name} answered {r.status_code}: {reason[:300]}", kind in {"rate_limited", "server"},
                            _asked_wait(r) if kind in {"rate_limited", "quota", "server"} else 0, kind)
    try:
        return r.json()
    except ValueError as e:
        raise ProviderError(f"{provider.name} sent an answer that is not JSON", kind="unreadable") from e


def list_models(provider: AIProvider) -> list[str]:
    return sorted(m["model"] for m in _catalog(provider, 15))


def _catalog(provider: AIProvider, timeout: float) -> list[dict]:
    """All kinds send {"data": [{"id": ...}]}. How much more they say differs, and read_model takes only what is there."""
    path = "/models?limit=1000" if provider.kind == ProviderKind.ANTHROPIC else "/models"  # it sends 20 otherwise
    try:
        items = _request(provider, "GET", path, timeout).get("data") or []
        found = [m for i, item in enumerate(items[:health.MOST_MODELS]) if (m := health.read_model(item, i))]
    except (KeyError, TypeError, AttributeError) as e:
        raise ProviderError(f"{provider.name} sent a model list Dagsmith cannot read", kind="unreadable") from e
    return list({m["model"]: m for m in reversed(found)}.values())[::-1]


_looked: dict[tuple[str, str], float] = {}  # provider and address: when its list was last asked for, also when that failed
_refreshing: dict[str, threading.Lock] = {}  # one per provider: a slow one holds up only its own questions


def refresh(db: Session, provider: AIProvider, timeout: float = 15) -> int:
    """Ask the provider for its models and keep what it says. Returns how many it offers."""
    provider_id, _looked[provider.id, provider.base_url] = provider.id, time.monotonic()
    db.commit()  # no open transaction while it answers
    models = _catalog(provider, timeout)
    health.store_catalog(db, provider_id, models)
    return sum(m["listed"] for m in models)


def _keep_fresh(db: Session, provider: AIProvider, timeout: float) -> None:
    with _refreshing.setdefault(provider.id, threading.Lock()):  # a second task waits for the list instead of finding none
        checked = health.checked_at(db, provider.id)
        if (checked and now() - checked < CATALOG_AGE) or time.monotonic() - _looked.get((provider.id, provider.base_url), float("-inf")) < LOOK_AGAIN_S:
            return
        try:
            refresh(db, provider, timeout)
        except (ProviderError, SQLAlchemyError):
            db.rollback()  # an old list, or none, is no reason to lose the question


def may_pick(provider: AIProvider) -> bool:
    """Another model of the same provider costs nothing and shows your text to nobody new only if the provider runs here. Elsewhere you decide."""
    return on_this_computer(provider.base_url) if provider.auto_pick is None else provider.auto_pick


def _call(provider: AIProvider, model: str, system: str, messages: list[dict], max_tokens: int, timeout: float) -> tuple[str, int, int, str]:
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
        named = data.get("model")
        named = named[:160] if isinstance(named, str) else ""
        used = lambda key: n if isinstance(n := usage.get(key), int) else 0  # some gateways send null or text
        if provider.kind == ProviderKind.ANTHROPIC:
            text = "".join(b["text"] for b in data["content"] if b["type"] == "text")
            return text, used("input_tokens"), used("output_tokens"), named
        return data["choices"][0]["message"]["content"] or "", used("prompt_tokens"), used("completion_tokens"), named
    except (KeyError, IndexError, TypeError, AttributeError) as e:
        raise ProviderError(f"{provider.name} sent an answer Dagsmith cannot read", kind="unreadable") from e


@dataclass
class _Choice:
    provider: AIProvider
    provider_id: str
    model: str
    timeout_s: float
    max_retries: int = 0
    price_in: float | None = None
    price_out: float | None = None

    @property
    def key(self) -> tuple[str, str]:
        return self.provider_id, self.model


def _attempt(db: Session, c: _Choice, role: str, system: str, messages: list[dict], max_tokens: int, task_id: str | None, patience: Patience) -> Completion:
    """One model, with its extra tries for a short hiccup. A limit is left to complete(), which may know a free model."""
    tries = 0
    while True:
        if not patience.alive():
            raise Stopped("The task was stopped")
        call = AICall(role=role, provider=c.provider.name, model=c.model, ok=False, latency_ms=0, task_id=task_id)
        db.commit()  # hold no database lock during the call
        start, problem, answer = time.monotonic(), None, None
        try:
            text, call.tokens_in, call.tokens_out, named = _call(c.provider, c.model, system, messages, max_tokens, c.timeout_s)
            call.ok = True
            if c.price_in is not None and c.price_out is not None:
                call.cost_usd = (call.tokens_in * c.price_in + call.tokens_out * c.price_out) / 1e6
            answer = Completion(text=text, provider=call.provider, model=call.model, tokens_in=call.tokens_in, tokens_out=call.tokens_out,
                                cost_usd=call.cost_usd, answered=named or call.model)
            return answer
        except ProviderError as e:
            problem, call.error = e, str(e)
            pause = min(2**tries, 8)
            tries += 1
            if not e.retryable or e.kind == "rate_limited" or (e.wait_s and task_id) or tries > c.max_retries:
                raise
        finally:
            call.latency_ms = int((time.monotonic() - start) * 1000)
            db.add(call)
            db.commit()
            if answer or problem:
                _remember(db, c, problem)
        patience.pause(pause)


def _remember(db: Session, c: _Choice, problem: ProviderError | None) -> None:
    try:
        if problem:
            health.failed(db, c.provider_id, c.model, problem.kind, str(problem), problem.wait_s)
        else:
            health.worked(db, c.provider_id, c.model)
        db.commit()
    except SQLAlchemyError:  # the provider was removed meanwhile, or the database is busy. The answer itself is safe
        db.rollback()


_slots: dict[str, threading.BoundedSemaphore] = {}


@contextmanager
def _slot(provider_id: str, task_id: str | None, patience: Patience) -> Iterator[None]:
    """Background work shares a few places per provider. Someone at the screen does not queue behind it."""
    if not task_id:
        yield
        return
    slot = _slots.setdefault(provider_id, threading.BoundedSemaphore(AT_ONCE))
    while not slot.acquire(timeout=2):
        if not patience.alive():
            raise Stopped("The task was stopped")
    try:
        yield
    finally:
        slot.release()


def _others(db: Session, chosen: list[_Choice], need: int, person: bool, closed: set[str]) -> Iterator[tuple[_Choice, datetime | None, str]]:
    """Other models that fit, and until when each one rests. Only of providers you chose for this role or as default, because a hop to any other
    one could cost money or show your text to a company you did not choose. A provider you switched on for this by hand may help too."""
    own = {c.provider_id: c.provider for c in chosen}
    extra = {p.id: p for p in db.scalars(select(AIProvider).where(AIProvider.auto_pick.is_(True)).order_by(AIProvider.name))}
    known = {c.key for c in chosen}
    for provider_id, provider in (own | extra).items():
        if provider_id in closed or not may_pick(provider) or health.refused_until(db, provider_id):
            continue
        _keep_fresh(db, provider, 5 if person else 15)
        for model, until, kind in health.fitting(db, provider_id, need):
            if (provider_id, model) not in known:
                yield _Choice(provider, provider_id, model, min(chosen[0].timeout_s, PERSON_S) if person else chosen[0].timeout_s), until, kind


def complete(db: Session, role: str, messages: list[dict], system: str = "", max_tokens: int = 1024,
             task_id: str | None = None, patience: Patience | None = None) -> Completion:
    """Ask the model set for this role, then the "default" one, then others that fit, if their provider may pick. Never cuts the question."""
    configs = [c for r in dict.fromkeys([role, "default"]) if (c := db.get(ModelConfiguration, r))]
    if not configs:
        raise ProviderError("No model is set. Choose a default model in Settings", kind="no_model")
    found = [_Choice(c.provider, c.provider_id, c.model, c.timeout_s, c.max_retries, c.price_in, c.price_out) for c in configs]
    chosen = list({c.key: c for c in reversed(found)}.values())[::-1]
    db.commit()  # hold no database lock while this waits
    patience, start = patience or Patience(), time.monotonic()
    size = health.estimate(system + "".join(m["content"] for m in messages))
    tried: list[dict] = []
    asked: set[tuple[str, str]] = set()
    noted: set[tuple[str, str]] = set()
    closed: set[str] = set()  # providers that refused the key or cannot be reached
    waited: dict[tuple[str, str], datetime | None] = {}  # rests that were sat out
    largest, hurried, last = 0, 0, None

    def note(c: _Choice, kind: str, error: str) -> None:
        tried.append({"provider": c.provider.name, "model": c.model, "kind": kind, "error": error})

    while True:
        resting: list[tuple[datetime, _Choice, str]] = []
        last_of_round = None

        def blocked(c: _Choice) -> bool:
            nonlocal largest
            context, until, kind = health.state(db, *c.key)
            if context and size + max_tokens > context:
                largest = max(largest, context)
                if c.key not in noted:
                    note(c, "too_long", f"Not asked: it takes {context:,} tokens and this needs about {size + max_tokens:,}")
                noted.add(c.key)
                return True
            if until and waited.get(c.key) != until:
                resting.append((until, c, kind))
                if c in chosen and c.key not in noted | asked:
                    note(c, kind, f"Not asked: it rests, because {health.WORDS.get(kind, 'it failed')}")
                noted.add(c.key)
                return True
            return False

        def candidates() -> Iterator[_Choice]:
            yield from chosen
            for c, until, kind in _others(db, chosen, size + max_tokens, not task_id, closed):
                if len(asked) >= MOST_TRIED and c.key not in asked:
                    continue
                if until and waited.get(c.key) != until:
                    resting.append((until, c, kind))
                elif task_id or time.monotonic() - start < PERSON_S:
                    yield c

        for c in candidates():
            if c.provider_id in closed or blocked(c):
                continue
            with _slot(c.provider_id, task_id, patience):
                if blocked(c):  # another task found out while this one waited for its place
                    continue
                asked.add(c.key)
                try:
                    done = _attempt(db, c, role, system, messages, max_tokens, task_id, patience)
                    return done.model_copy(update={"used_fallback": c.key != chosen[0].key, "tried": tried})
                except Stopped:
                    raise
                except ProviderError as e:
                    last = last_of_round = e
                    note(c, e.kind, str(e))
                    if e.kind in {"auth", "unreachable"}:
                        closed.add(c.provider_id)
                    until = health.state(db, *c.key)[1]
                    if until:
                        resting.append((until, c, e.kind))
        # Nobody answered. Background work waits for the first model that is free again. A person at the screen only gets a few quick tries.
        until, c, kind = min(resting, key=lambda r: r[0], default=(None, None, ""))
        left = max(0.0, (until - now()).total_seconds()) if until else 0.0
        if task_id and until and left <= LONGEST_WAIT_S and left <= patience.left:
            patience.left -= left
            patience.pause(left)
            if not patience.alive():
                raise Stopped("The task was stopped")
            waited[c.key] = until
            continue
        if not task_id and last_of_round and last_of_round.kind == "rate_limited" and hurried < chosen[0].max_retries and until:
            patience.pause(min(2**hurried, 8))
            hurried += 1
            waited[c.key] = until
            continue
        raise _given_up(tried, last, kind, left if until else 0, size + max_tokens, largest)


def _given_up(tried: list[dict], last: ProviderError | None, kind: str, left: float, need: int, largest: int) -> ProviderError:
    if not left and all(t["kind"] == "too_long" for t in tried):
        e = ProviderError(f"This question needs about {need:,} tokens with room for the answer, and no model that may be used takes that much"
                          + (f". The model set for it takes {largest:,}" if largest else f". {last}" if last else ""), kind="too_long")
    elif last and len(tried) == 1:
        e = last
        e.wait_s = max(e.wait_s, left)
    else:
        names = "; ".join(f"{model}: {health.WORDS.get(k, 'failed')}" for model, k in {t["model"]: t["kind"] for t in tried}.items())
        soon = " Save a new key in Settings, or press Retry there." if kind == "auth" and not last else f" The first is free again in {_words(left)}." if 0 < left <= 2 * health.DAY else ""
        e = ProviderError(f"No model could answer. {names}.{soon}{f' {last}' if last else ''}", wait_s=left, kind=last.kind if last else kind)
    e.tried = tried
    return e


def _words(seconds: float) -> str:
    return f"about {seconds / 3600:.0f} hours" if seconds > 5400 else f"about {max(1, round(seconds / 60))} minutes" if seconds > 90 else f"{max(1, round(seconds))} seconds"
