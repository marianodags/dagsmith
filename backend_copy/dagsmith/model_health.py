"""What Dagsmith knows about each AI model: what its provider says, how it did when it was asked, and when it may be asked again."""
import math
import random
import re
from datetime import datetime, timedelta, timezone

from sqlalchemy import case, delete, func, or_, select, update
from sqlalchemy.dialects.sqlite import insert
from sqlalchemy.orm import Session

from .db import AICall, AIModel, now
from .safety import redact

SMALLEST_CONTEXT = 32_000  # an agent's question and its answer need this much room
MOST_MODELS = 2000
DAY = 86_400
WORDS = {"not_found": "the provider no longer has it", "rate_limited": "too many requests", "quota": "its free or paid amount is used up",
         "server": "the provider had an error", "timeout": "no answer in time", "unreachable": "the provider cannot be reached",
         "auth": "the provider refused the key", "too_long": "the question is too long for it", "bad_request": "it refused the question",
         "unreadable": "its answer could not be read"}

# --- sorting a failure ---

_GONE = re.compile(r"model_not_found|unknown model|no such model|invalid model|not a valid model|model \S* ?is not supported|"
                   r"model.{0,160}?(not found|does(n.t| not) exist|no longer|decommissioned|removed upstream)", re.S)
_LONG = re.compile(r"context.?length|context.?window|maximum context|(prompt|input|request|message)s? (is|are) too (long|large)|request too large|reduce the length|"
                   r"input token count.{0,40}exceeds")
_LASTING = re.compile(r"month|daily|per.?day|insufficient_quota|resets? in \d+ ?(h|d)")
_PAID = re.compile(r"quota|credit|billing|payment")
_WAIT = re.compile(r"(?:reset|retry|again|wait)\D{0,40}?((?:\d+(?:\.\d+)?\s*(?:ms|days?|hours?|hrs?|minutes?|mins?|seconds?|secs?|[dhms])(?![a-z])\s*)+)")
_PART = re.compile(r"(\d+(?:\.\d+)?)\s*(ms|[dhms])")
_UNIT = {"ms": 0.001, "s": 1, "m": 60, "h": 3600, "d": DAY}


def spoken_waits(text: str) -> list[float]:
    """Seconds, from sentences such as "Soonest reset ~8m" or "try again in 7m12s"."""
    return [sum(float(n) * _UNIT[u] for n, u in _PART.findall(found)) for found in _WAIT.findall(text.lower())]


def failure_kind(status: int, text: str) -> str:
    """Why a provider refused, from its status and its whole answer."""
    t = text.lower()
    # A gateway tries several routes and lists what each one said. One route that is only busy means the model still exists.
    routes = re.findall(r"\bkey\d+: ([a-z_]+)", t)
    if routes and all(r == "model_not_found" for r in routes):
        return "not_found"
    if "rate_limited" in routes:
        return "quota" if len(routes) == 1 and _LASTING.search(t) else "rate_limited"
    if "timeout" in routes:
        return "timeout"
    if status == 401:
        return "auth"
    if status == 402:
        return "quota"
    if status == 413 or (status in {400, 422, 500, 502} and _LONG.search(t)) or (status == 429 and "request too large" in t):
        return "too_long"
    if status == 429:
        return "quota" if _LASTING.search(t) or (_PAID.search(t) and not spoken_waits(t)) else "rate_limited"
    if status == 404 or (status in {400, 403, 410, 422, 500, 502} and _GONE.search(t)):
        return "not_found"
    if status == 403:  # also used for refused content, and that says nothing about the key
        return "auth" if not t.strip() or re.search(r"key|auth|permission|forbidden|credential|denied", t) else "bad_request"
    if status in {408, 504}:
        return "timeout"
    return "server" if status >= 500 or status == 409 else "bad_request"


def rest_seconds(kind: str, fails: int, asked: float = 0, spread: float | None = None) -> float:
    """How long a model is left alone after a failure, the `fails`-th in a row. `asked` is what the provider itself wants."""
    spread = random.uniform(0.85, 1.15) if spread is None else spread  # so waiting tasks do not all come back at once
    grown = 2 ** min(fails - 1, 12) * spread
    if kind == "auth":
        return 365 * DAY  # a new key or your retry ends it
    if kind == "not_found":
        return DAY
    if kind == "rate_limited":
        return min(max(asked, min(2**fails, 60)) + 1 if asked else min(20 * grown, 900), DAY)
    if kind == "quota":
        return min(max(asked, min(3600 * grown, DAY / 2)), DAY)
    if kind == "timeout":
        return min(150 * grown, 3600)
    if kind in {"server", "unreadable"}:
        return min(max(asked + 1 if asked else 0, min(10 * grown, 600)), DAY)
    return 0  # unreachable is seen at once each time, and the other kinds are about the question, not the model


# --- what fits a question ---

def estimate(text: str) -> int:
    """Tokens, on the high side: English has about 4 bytes to a token, JSON and code about 3."""
    return math.ceil(len(text.encode("utf-8", "replace")) / 3)


# shortcut: judged by name, use a stated purpose when providers send one
_NOT_CHAT = re.compile(r"guard|safety|moderat|embed|rerank|whisper|voxtral|\btts\b|speech|audio|transcri|vision-?only|\bocr\b|image|video|diffusion|translat|\bmt\b|"
                       r"uncensor|heretic|abliterat|role-?play|\brp\b|dolphin|venice|euryale|lunaris|stheno|mytho|magnum|rocinante|cydonia|unslop|noromaid|goliath|"
                       r"\bfim\b|\bbase\b|\breward\b|\bfusion\b|deep-?research|computer-?use|robotics|realtime|\blive\b|\b\d{3}m\b")
_SIZE = re.compile(r"(?<![a-df-z0-9.])(\d+(?:\.\d+)?)b(?![a-z0-9])")  # 30 in "qwen3-30b-a3b", 2 in "gemma-3n-e2b"


def general_chat(model: str, name: str = "") -> bool:
    text = f"{model} {name}".lower().replace("_", "-")
    sizes = [float(n) for n in _SIZE.findall(text)]
    return not _NOT_CHAT.search(text) and not (sizes and max(sizes) < 7)


# --- the catalog ---

def read_model(item: dict, rank: int) -> dict | None:
    """One line of a provider's list. What it does not say stays unknown."""
    model = item["id"]
    if not isinstance(model, str) or not 0 < len(model) <= 160:
        return None  # a cut id would name another model
    name = item.get("display_name") or item.get("name") or ""
    context = next((n for k in ("context_window", "context_length", "max_input_tokens")
                    if isinstance(n := item.get(k), int) and not isinstance(n, bool) and 0 < n <= 100_000_000), None)
    abilities: dict = {"rank": rank}  # the place in the provider's own list, which is often best first
    if isinstance(can := item.get("supported_parameters"), list):
        abilities |= {"tools": "tools" in can, "json": "response_format" in can or "structured_outputs" in can}
    shape = item.get("architecture") if isinstance(item.get("architecture"), dict) else item
    if isinstance(takes := shape.get("input_modalities"), list):
        abilities["input"] = [str(x)[:20] for x in takes[:8]]
    return {"model": model, "name": name[:200] if isinstance(name, str) else "", "context": context, "abilities": abilities,
            "listed": item.get("available") is not False}


def store_catalog(db: Session, provider_id: str, models: list[dict]) -> None:
    at, usable = now(), {m["model"] for m in models if m["listed"]}
    back = usable.intersection(db.scalars(select(AIModel.model).where(
        AIModel.provider_id == provider_id, AIModel.listed.is_(False), AIModel.checked_at.is_not(None), AIModel.fail_kind == "not_found")))
    db.execute(update(AIModel).where(AIModel.provider_id == provider_id).values(listed=False, checked_at=at), execution_options={"synchronize_session": False})
    if models:
        new = insert(AIModel.__table__)
        said = {k: new.excluded[k] for k in ("name", "context", "abilities", "listed", "checked_at")}
        db.execute(new.on_conflict_do_update(index_elements=["provider_id", "model"], set_=said),
                   [{**m, "provider_id": provider_id, "checked_at": at, "fail_kind": "", "error": "", "fails": 0} for m in models])
    for model in back:  # it was gone and is there again
        release(db, provider_id, model)
    db.commit()
    db.expire_all()


# --- the memory of each model ---

def _utc(value: datetime | None) -> datetime | None:
    return value and value.replace(tzinfo=timezone.utc)  # SQLite drops the zone


def state(db: Session, provider_id: str, model: str) -> tuple[int | None, datetime | None, str]:
    """Its context, until when it rests, and why. A refused key rests every model of the provider."""
    row = db.execute(select(AIModel.context, AIModel.rest_until, AIModel.fail_kind).where(AIModel.provider_id == provider_id, AIModel.model == model)).first()
    context, until, kind = row or (None, None, "")
    if refused := refused_until(db, provider_id):
        return context, refused, "auth"
    until = _utc(until)
    return context, until if until and until > now() else None, kind


def refused_until(db: Session, provider_id: str) -> datetime | None:
    return _utc(db.scalar(select(func.max(AIModel.rest_until)).where(AIModel.provider_id == provider_id, AIModel.fail_kind == "auth", AIModel.rest_until > now())))


def _set(db: Session, provider_id: str, model: str, **values) -> None:
    db.execute(insert(AIModel.__table__).values(provider_id=provider_id, model=model, name="", abilities={}, listed=True, fail_kind="", error="", fails=0)
               .on_conflict_do_nothing())
    db.execute(update(AIModel).where(AIModel.provider_id == provider_id, AIModel.model == model).values(**values), execution_options={"synchronize_session": False})


def worked(db: Session, provider_id: str, model: str) -> None:
    db.execute(update(AIModel).where(AIModel.provider_id == provider_id, AIModel.fail_kind == "auth").values(rest_until=None, fail_kind="", error="", fails=0),
               execution_options={"synchronize_session": False})  # so the key is good after all
    _set(db, provider_id, model, last_ok=now(), fail_kind="", error="", fails=0, rest_until=None)


def failed(db: Session, provider_id: str, model: str, kind: str, error: str, asked: float) -> None:
    values = {"last_fail": now(), "fail_kind": kind, "error": redact(error)[:500]}
    if kind not in {"too_long", "bad_request"}:
        fails = 1 + (db.scalar(select(AIModel.fails).where(AIModel.provider_id == provider_id, AIModel.model == model)) or 0)
        rest = rest_seconds(kind, fails, asked)
        values |= {"fails": fails, "rest_until": now() + timedelta(seconds=rest) if rest else None}
    _set(db, provider_id, model, **values)


def release(db: Session, provider_id: str, model: str | None = None) -> None:
    """End the rest of one model, or of all models of a provider. A refused key closed the whole provider, so that ends too."""
    query = update(AIModel).where(AIModel.provider_id == provider_id).values(rest_until=None, fails=0)
    db.execute(query.where(or_(AIModel.model == model, AIModel.fail_kind == "auth")) if model else query, execution_options={"synchronize_session": False})


def forget(db: Session, provider_id: str) -> None:
    db.execute(delete(AIModel).where(AIModel.provider_id == provider_id))


def checked_at(db: Session, provider_id: str) -> datetime | None:
    return _utc(db.scalar(select(func.max(AIModel.checked_at)).where(AIModel.provider_id == provider_id)))


def fitting(db: Session, provider_id: str, need: int) -> list[tuple[str, datetime | None, str]]:
    """Listed models that can take this question, the ones that already answered here first: (model, rests until, why)."""
    rows = db.execute(select(AIModel.model, AIModel.name, AIModel.context, AIModel.abilities, AIModel.last_ok, AIModel.rest_until, AIModel.fail_kind)
                      .where(AIModel.provider_id == provider_id, AIModel.listed, AIModel.checked_at.is_not(None))).all()
    # "auto" lets a gateway choose for itself, so it may leave its size open.
    fit = [r for r in rows if (r.context or r.model == "auto") and (r.context is None or r.context >= max(need, SMALLEST_CONTEXT)) and general_chat(r.model, r.name)]
    fit.sort(key=lambda r: (r.last_ok is None, r.abilities.get("rank", MOST_MODELS)))
    return [(r.model, until if (until := _utc(r.rest_until)) and until > now() else None, r.fail_kind) for r in fit]


# --- for the screen ---

def _use(db: Session, name: str, days: int) -> dict:
    # shortcut: calls are stored under the provider's name, so a renamed provider starts at zero. Store its id when that matters
    calls, ok, tokens_in, tokens_out = db.execute(select(func.count(), func.sum(case((AICall.ok, 1), else_=0)), func.sum(AICall.tokens_in), func.sum(AICall.tokens_out))
                                                  .where(AICall.provider == name, AICall.at >= now() - timedelta(days=days))).one()
    return {"calls": calls, "success": ok / calls if calls else None, "tokens_in": tokens_in or 0, "tokens_out": tokens_out or 0}


def summary(db: Session, provider_id: str, name: str, chosen: set[str]) -> dict:
    """The facts about one provider and about each of its models that was asked or is chosen. Read from the records only: nothing is sent."""
    iso = lambda d: d and _utc(d).isoformat().replace("+00:00", "Z")
    rows = db.execute(select(*(getattr(AIModel, c) for c in ("model", "name", "context", "listed", "checked_at", "last_ok", "last_fail", "fail_kind", "error", "rest_until")))
                      .where(AIModel.provider_id == provider_id)).all()
    refused = refused_until(db, provider_id)
    rests = lambda r: refused or (_utc(r.rest_until) if r.rest_until and _utc(r.rest_until) > now() else None)
    listed = [r for r in rows if r.listed and r.checked_at]
    seen = [r for r in rows if r.last_ok or r.last_fail or r.model in chosen]
    seen.sort(key=lambda r: max((d for d in (r.last_ok, r.last_fail) if d), default=datetime.min), reverse=True)
    bad = max((r for r in rows if r.fail_kind and r.last_fail), key=lambda r: r.last_fail, default=None)
    heard = max((d for r in rows for d in (r.checked_at, r.last_ok, r.last_fail if r.fail_kind not in {"", "unreachable"} else None) if d), default=None)
    lost = max((r.last_fail for r in rows if r.fail_kind == "unreachable" and r.last_fail), default=None)
    return {
        "reachable": None if not heard and not lost else bool(heard and (not lost or heard > lost)),
        "key_refused": bool(refused), "listed": len(listed), "resting": sum(1 for r in listed if rests(r)), "usable": sum(1 for r in listed if not rests(r)),
        "checked_at": iso(max((r.checked_at for r in rows if r.checked_at), default=None)),
        "last_error": bad and {"at": iso(bad.last_fail), "model": bad.model, "kind": bad.fail_kind, "error": bad.error},
        "day": _use(db, name, 1), "week": _use(db, name, 7),
        "models": [{"model": r.model, "name": r.name, "context": r.context, "listed": r.listed if r.checked_at else None,
                    "status": "resting" if rests(r) else "failing" if r.fail_kind else "ok" if r.last_ok else "unknown", "rest_until": iso(rests(r)),
                    "last_ok": iso(r.last_ok), "last_fail": iso(r.last_fail), "kind": r.fail_kind, "error": r.error} for r in seen[:100]]}
