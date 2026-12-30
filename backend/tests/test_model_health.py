import threading
from datetime import timedelta

import httpx
import pytest
from pydantic import BaseModel
from sqlalchemy import select, update
from sqlalchemy.orm import Session

from dagsmith import base, db, model_health, providers
from test_providers import a_task, provider, set_model, web  # noqa: F401  (web is a fixture)

HERE = "http://127.0.0.1:9/v1"
GONE = ("Every routed provider reports the model as not found or removed upstream (1 attempt(s)). The catalog entry looks stale. "
        "Attempt trail: cloudflare/@cf/openai/x key1: model_not_found. Last error: Cloudflare API error 404")
MIXED = ("All 2 routed attempt(s) failed with upstream provider errors (rate_limited x1, model_not_found x1). "
         "Attempt trail: electronhub/x key1: rate_limited; cloudflare/x key2: model_not_found")
MONTH = ("All models rate-limited after 1 attempt. Soonest cooldown reset ~89s. Attempt trail: electronhub/x key1: rate_limited. "
         "Last error: Monthly OpenAI tokens limit exceeded (100,000 tokens for Free plan). Limit resets in 2 days")


@pytest.mark.parametrize("status,text,kind", [
    (404, GONE, "not_found"), (502, GONE, "not_found"), (400, "The model `x` does not exist", "not_found"), (404, "", "not_found"),
    (502, MIXED, "rate_limited"), (429, "All models exhausted: 4 routes checked. Soonest reset ~87s.", "rate_limited"),
    (429, "You exceeded your current quota, please check your plan and billing details. Please retry in 35.2s", "rate_limited"),
    (429, MONTH, "quota"), (429, "insufficient_quota", "quota"), (402, "Add credits", "quota"), (429, "limit reached for tokens per day", "quota"),
    (502, "All 1 routed attempt(s) failed. Attempt trail: nvidia/z key1: timeout. Last error: aborted", "timeout"), (504, "", "timeout"),
    (400, "This model's maximum context length is 8192 tokens", "too_long"), (413, "", "too_long"),
    (429, "Request too large for model x on tokens per minute", "too_long"),
    (401, "bad key", "auth"), (403, "", "auth"), (403, "Input was flagged by moderation", "bad_request"),
    (400, "max_tokens is too large", "bad_request"), (400, "the model x: tools are not supported here", "bad_request"),
    (503, "overloaded", "server"), (500, "", "server"), (409, "", "server")])
def test_failures_are_sorted(status, text, kind):
    assert model_health.failure_kind(status, text) == kind and kind in model_health.WORDS


def test_waits_are_read_from_plain_text():
    assert model_health.spoken_waits("Soonest reset ~8m") == [480]
    assert model_health.spoken_waits("wait for rate limits to reset. Soonest reset ~88s. 2 models skipped") == [88]
    assert model_health.spoken_waits("try again in 7m12.5s.") == [432.5] and model_health.spoken_waits("resets on 2027-01") == []


def test_rests_grow_and_have_an_end():
    rest = lambda *a: model_health.rest_seconds(*a, spread=1)
    assert [rest("rate_limited", n) for n in (1, 2, 3)] == [20, 40, 80] and rest("rate_limited", 5000) == 900
    assert rest("rate_limited", 1, 89) == 90 and rest("rate_limited", 1, float("inf")) == 86_400
    assert rest("not_found", 1) == 86_400 and rest("quota", 1, 89) == 3600 and rest("quota", 9) == 43_200
    assert rest("timeout", 1) > providers.LONGEST_WAIT_S and rest("server", 1) == 10 and rest("bad_request", 3) == rest("too_long", 1) == rest("unreachable", 1) == 0
    assert len({model_health.rest_seconds("rate_limited", 3) for _ in range(5)}) > 1


@pytest.mark.parametrize("model,fits", [
    ("auto", True), ("gpt-oss-120b", True), ("qwen3-30b-a3b", True), ("mixtral-8x7b", True), ("deepseek-v3.2", True), ("llama-3.2-11b-vision-instruct", True),
    ("fusion", False), ("llama-guard-4-12b", False), ("gemma-3n-e2b-it", False), ("llama-3.2-3b", False), ("smollm-1.7b", False), ("gemma-3-270m", False),
    ("text-embedding-3", False), ("whisper-large-v3", False), ("gpt-4o-mini-tts", False), ("dolphin-mistral-24b-uncensored", False), ("codestral-fim", False)])
def test_only_general_chat_models_may_step_in(model, fits):
    assert model_health.general_chat(model) is fits


# --- a pretended gateway ---

@pytest.fixture
def gateway(client, web, dbs):
    """A provider on this computer. `box.fails` maps a model to its failures, `box.models` is its list."""
    class Box:
        id = provider(client, url=HERE)["id"]
        models = [{"id": "auto"}, {"id": "small-9b", "context_window": 8000}, {"id": "tiny-3b", "context_window": 128_000},
                  {"id": "off-70b", "context_window": 128_000, "available": False}, {"id": "nosize-70b"},
                  {"id": "big-70b", "name": "Big", "context_window": 128_000, "supported_parameters": ["tools"]}, {"id": "huge-70b", "context_window": 1_000_000}]
        fails: dict = {}
        lists = 0

        @staticmethod
        def asked():
            return [c["json"]["model"] for c in web.calls if c["method"] == "POST"]

    box, good = Box(), web.reply
    box.fails = {"auto": lambda: httpx.Response(500)}

    def reply(c):
        if c["method"] == "GET":
            box.lists += 1
            return httpx.Response(200, json={"data": box.models}) if isinstance(box.models, list) else box.models()
        fail = box.fails.get(c["json"]["model"])
        return fail() if fail else good(c)
    web.reply = reply
    set_model(client, "default", box.id)
    return box


def limited(seconds=3600):
    return lambda: httpx.Response(429, headers={"Retry-After": str(seconds)}, json={"error": {"message": "Too many requests"}})


def gone():
    return httpx.Response(404, json={"error": {"message": GONE}})


def row(dbs, model) -> db.AIModel:
    dbs.expire_all()
    return dbs.scalar(select(db.AIModel).where(db.AIModel.model == model))


def test_the_catalog_keeps_only_what_the_provider_says(client, gateway, dbs):
    gateway.models += [{"id": "x" * 161}, {"id": "odd", "name": 5, "context_window": -1, "context_length": True}, {"id": "long", "name": "n" * 900}, {"id": "auto"}]
    assert client.post(f"/api/providers/{gateway.id}/refresh").json() == {"offered": 8}
    assert (row(dbs, "big-70b").name, row(dbs, "big-70b").context, row(dbs, "big-70b").abilities["tools"]) == ("Big", 128_000, True)
    assert row(dbs, "nosize-70b").context is None and "tools" not in row(dbs, "nosize-70b").abilities and not row(dbs, "off-70b").listed
    assert row(dbs, "odd").context is None and row(dbs, "odd").name == "" and len(row(dbs, "long").name) == 200 and row(dbs, "x" * 161) is None
    gateway.models = [{"id": "auto"}]
    client.post(f"/api/providers/{gateway.id}/refresh")
    assert row(dbs, "auto").listed and not row(dbs, "big-70b").listed and row(dbs, "big-70b").context == 128_000


@pytest.mark.parametrize("reply", [lambda: httpx.Response(200, json={"data": [1]}), lambda: httpx.Response(200, json=[1]), lambda: httpx.Response(500), lambda: httpx.Response(200, json={"data": {"a": 1}})])
def test_a_bad_list_is_a_clear_error_and_never_breaks_a_question(client, gateway, reply):
    gateway.models, gateway.fails["default-model"] = reply, gone
    assert client.post(f"/api/providers/{gateway.id}/refresh").status_code == 502
    assert "not found" in client.post("/api/models/default/test").json()["detail"]


def test_a_stale_name_is_asked_once_and_another_model_answers(client, gateway, dbs):
    gateway.fails["default-model"] = gone
    task = a_task(client, dbs)
    done = providers.complete(dbs, "planner", [], task_id=task)
    assert gateway.asked() == ["default-model", "auto", "big-70b"] and gateway.lists == 1
    assert done.model == "big-70b" and done.used_fallback and [(t["model"], t["kind"]) for t in done.tried] == [("default-model", "not_found"), ("auto", "server")]
    again = providers.complete(dbs, "planner", [], task_id=task)
    assert gateway.asked()[3:] == ["big-70b"] and gateway.lists == 1  # neither the lost model nor the list again
    assert again.tried[0]["kind"] == "not_found" and again.tried[0]["error"].startswith("Not asked")
    assert row(dbs, "default-model").fail_kind == "not_found" and row(dbs, "big-70b").last_ok
    assert [c.ok for c in dbs.query(db.AICall)] == [False, False, True, True]


def test_a_lost_model_comes_back_when_it_is_listed_anew_or_you_retry(client, gateway, dbs):
    gateway.fails["big-70b"] = gone
    refresh = lambda: client.post(f"/api/providers/{gateway.id}/refresh")
    refresh()
    model_health.failed(dbs, gateway.id, "big-70b", "not_found", "gone", 0)
    dbs.commit()
    refresh()
    assert row(dbs, "big-70b").rest_until  # the stale line was there all the time
    had, gateway.models = gateway.models, []
    refresh()
    gateway.models = had
    refresh()
    assert row(dbs, "big-70b").rest_until is None
    model_health.failed(dbs, gateway.id, "big-70b", "not_found", "gone", 0)
    dbs.commit()
    assert client.post(f"/api/providers/{gateway.id}/models/retry", json={"model": "big-70b"}).status_code == 204
    assert row(dbs, "big-70b").rest_until is None


def test_a_busy_model_does_not_fail_a_task(client, gateway, dbs, monkeypatch):
    pauses = []
    monkeypatch.setattr(providers.time, "sleep", pauses.append)
    gateway.fails = {"default-model": limited(60)}
    done = providers.complete(dbs, "default", [], task_id=a_task(client, dbs))
    assert done.model == "auto" and pauses == [] and row(dbs, "default-model").fails == 1


def test_a_wrapped_limit_is_not_asked_again_after_a_second(client, gateway, dbs):
    gateway.models, gateway.fails["default-model"] = [], lambda: httpx.Response(502, json={"error": {"message": MIXED}})
    client.put("/api/models/default", json={"provider_id": gateway.id, "model": "default-model", "max_retries": 5})
    with pytest.raises(providers.ProviderError) as e:
        providers.complete(dbs, "default", [], task_id=a_task(client, dbs), patience=providers.Patience(left=5))
    assert len(gateway.asked()) == 1 and e.value.kind == "rate_limited" and e.value.wait_s > 15


def test_a_big_question_goes_whole_to_a_bigger_model(client, gateway, web, dbs):
    client.post(f"/api/providers/{gateway.id}/refresh")
    client.put("/api/models/default", json={"provider_id": gateway.id, "model": "small-9b"})
    text = "The requirement. " * 24_000  # about 136,000 tokens
    done = providers.complete(dbs, "default", [{"role": "user", "content": text}], "rules", task_id=a_task(client, dbs))
    assert done.model == "huge-70b" and "small-9b" not in gateway.asked() and "big-70b" not in gateway.asked()
    assert web.calls[-1]["json"]["messages"] == [{"role": "system", "content": "rules"}, {"role": "user", "content": text}]
    assert done.tried[0] == {"provider": "P-openai_compatible", "model": "small-9b", "kind": "too_long", "error": done.tried[0]["error"]}


def test_a_question_too_big_for_all_says_how_big_it_is(client, gateway, dbs):
    client.post(f"/api/providers/{gateway.id}/refresh")
    client.put("/api/models/default", json={"provider_id": gateway.id, "model": "small-9b"})
    client.patch(f"/api/providers/{gateway.id}", json={"auto_pick": False})
    with pytest.raises(providers.ProviderError, match="needs about 11,024 tokens.*takes 8,000") as e:
        providers.complete(dbs, "default", [{"role": "user", "content": "x" * 30_000}], task_id=a_task(client, dbs))
    assert e.value.kind == "too_long" and gateway.asked() == []


def test_nobody_else_is_asked_without_your_word(client, gateway, web, dbs):
    """Another provider can cost money and sees your text."""
    far = client.post("/api/providers", json={"name": "Far", "kind": "openai_compatible", "base_url": "https://far.example/v1"}).json()
    assert far["auto_pick"] is False and next(p for p in client.get("/api/providers").json() if p["id"] == gateway.id)["auto_pick"] is True
    client.patch(f"/api/providers/{gateway.id}", json={"auto_pick": False})
    gateway.fails["default-model"] = gone
    with pytest.raises(providers.ProviderError):
        providers.complete(dbs, "default", [], task_id=a_task(client, dbs))
    assert gateway.asked() == ["default-model"] and gateway.lists == 0
    assert client.patch(f"/api/providers/{far['id']}", json={"auto_pick": True}).json()["auto_pick"] is True
    assert client.post("/api/models/default/test").json()["model"] == "big-70b"
    assert [c["url"].split("/")[2] for c in web.calls[-3:]] == ["far.example"] * 3
    assert client.patch(f"/api/providers/{far['id']}", json={"base_url": "https://new.example/v1"}).json()["auto_pick"] is False


def test_a_refused_key_closes_the_provider_until_there_is_a_new_one(client, gateway, vault, dbs):
    client.patch(f"/api/providers/{gateway.id}", json={"api_key": "odd-looking-key"})
    gateway.fails["default-model"] = lambda: httpx.Response(401, json={"error": {"message": "Wrong key: odd-looking-key"}})
    assert "odd-looking-key" not in client.post("/api/models/default/test").text
    task = a_task(client, dbs)
    with pytest.raises(providers.ProviderError, match="refused the key.*Save a new key"):
        providers.complete(dbs, "default", [], task_id=task)
    assert gateway.asked() == ["default-model"]
    health = client.get("/api/providers/health")
    mine = next(p for p in health.json() if p["id"] == gateway.id)
    assert mine["key_refused"] and mine["usable"] == 0 and mine["last_error"]["kind"] == "auth"
    assert "odd-looking-key" not in health.text + str([c.error for c in dbs.query(db.AICall)]) + row(dbs, "default-model").error
    gateway.fails = {}
    client.patch(f"/api/providers/{gateway.id}", json={"api_key": "new"})
    assert providers.complete(dbs, "default", [], task_id=task).model == "default-model"


def test_the_number_of_models_for_one_question_is_bounded(client, gateway, dbs):
    gateway.models = [{"id": f"m{i}-70b", "context_window": 100_000} for i in range(20)]
    gateway.fails = {m: gone for m in ["default-model", *(m["id"] for m in gateway.models)]}
    with pytest.raises(providers.ProviderError, match="No model could answer") as e:
        providers.complete(dbs, "default", [], task_id=a_task(client, dbs))
    assert len(gateway.asked()) == providers.MOST_TRIED == len(e.value.tried)


def test_a_person_gets_the_answer_or_the_reason_at_once(client, gateway, dbs, monkeypatch):
    pauses = []
    monkeypatch.setattr(providers.time, "sleep", pauses.append)
    gateway.models, gateway.fails["default-model"] = [], limited(300)
    with pytest.raises(providers.ProviderError):
        providers.complete(dbs, "default", [])
    with pytest.raises(providers.ProviderError, match="default-model: too many requests. The first is free again in about 5 minutes"):
        providers.complete(dbs, "default", [])
    assert gateway.asked() == ["default-model"] and pauses == []


def test_background_work_shares_two_places_per_provider(client, gateway, web, dbs):
    task, busy, most, gate = a_task(client, dbs), [], [], threading.Event()
    good = web.reply

    def slow(c):
        busy.append(1)
        most.append(len(busy))
        gate.wait(0.3)
        busy.pop()
        return good(c)
    web.reply = slow

    def ask():
        with Session(db.engine) as s:
            providers.complete(s, "default", [], task_id=task)
    threads = [threading.Thread(target=ask) for _ in range(5)]
    [t.start() for t in threads]
    [t.join(20) for t in threads]
    assert len(most) == 5 and max(most) == providers.AT_ONCE


def test_no_database_lock_is_held_during_a_call(client, gateway, web, dbs):
    good = web.reply

    def reply(c):
        with Session(db.engine) as other:
            other.add(db.Setting(key=f"k{len(web.calls)}", value="x"))
            other.commit()
        return good(c)
    web.reply = reply
    dbs.add(db.Setting(key="mine", value="x"))
    gateway.fails["default-model"] = gone
    assert providers.complete(dbs, "default", []).model == "big-70b"


def test_the_agent_keeps_every_hop(client, gateway, web, dbs):
    class Answer(BaseModel):
        ok: bool
    gateway.fails["default-model"], good = gone, web.reply
    web.reply = lambda c: good(c) if c["method"] == "GET" or c["json"]["model"] in gateway.fails else httpx.Response(
        200, json={"model": "really-this", "choices": [{"message": {"content": '{"ok": true}'}}]})
    ctx = base.Context(dbs, a_task(client, dbs), "planner", "n", "d")
    assert ctx.ask(Answer, "s", "r").ok and ctx.model == "P-openai_compatible: really-this"
    assert [(m["asked"], m["answered"], [t["kind"] for t in m["tried"]]) for m in ctx.models] == [("default-model", "really-this", ["not_found", "server"])]


def test_health_shows_only_what_is_on_record(client, gateway, web, dbs):
    mine = lambda: next(p for p in client.get("/api/providers/health").json() if p["id"] == gateway.id)
    assert (mine()["reachable"], mine()["day"]["success"], mine()["models"], mine()["listed"]) == (None, None, [], 0) and web.calls == []
    gateway.fails["default-model"] = limited(600)
    client.post("/api/models/default/test")
    p = mine()
    assert p["reachable"] and (p["listed"], p["usable"], p["resting"]) == (6, 5, 1)  # auto failed as well
    assert (p["day"]["calls"], p["day"]["tokens_in"]) == (3, 1000) and p["day"]["success"] == pytest.approx(1 / 3)
    by = {m["model"]: m for m in p["models"]}
    assert {k: m["status"] for k, m in by.items()} == {"default-model": "resting", "auto": "resting", "big-70b": "ok"}
    assert by["default-model"]["kind"] == "rate_limited" and by["default-model"]["rest_until"].endswith("Z") and by["big-70b"]["context"] == 128_000

    def down(c):
        raise httpx.ConnectError("refused")
    web.reply = down
    client.post("/api/models/default/test")
    assert mine()["reachable"] is False


def test_an_old_list_is_read_again_only_when_another_model_is_needed(client, gateway, dbs):
    client.post(f"/api/providers/{gateway.id}/refresh")
    dbs.execute(update(db.AIModel).values(checked_at=db.now() - timedelta(hours=7)))
    dbs.commit()
    providers._looked.clear()
    client.post("/api/models/default/test")
    assert gateway.lists == 1
    gateway.fails["default-model"] = gone
    client.post("/api/models/default/test")
    assert gateway.lists == 2


def test_anthropic_and_ollama_lists(client, web, dbs):
    web.reply = lambda c: httpx.Response(200, json={"data": [{"type": "model", "id": "claude-x", "display_name": "Claude X"}]})
    pid = provider(client, "anthropic", "https://api.anthropic.com/v1")["id"]
    assert client.post(f"/api/providers/{pid}/refresh").json() == {"offered": 1} and web.calls[0]["url"].endswith("/models?limit=1000")
    assert row(dbs, "claude-x").name == "Claude X" and row(dbs, "claude-x").context is None
    assert client.delete(f"/api/providers/{pid}").status_code == 204 and row(dbs, "claude-x") is None


# --- found by the independent review of 31 December 2026 ---

@pytest.mark.parametrize("usage", [{"prompt_tokens": None, "completion_tokens": None}, {"prompt_tokens": "12", "completion_tokens": 3}])
@pytest.mark.parametrize("price", [{}, {"price_in": 2, "price_out": 10}])
def test_odd_token_counts_do_not_lose_a_good_answer(client, web, usage, price):
    set_model(client, "default", provider(client, url=HERE)["id"], **price)
    web.reply = lambda c: httpx.Response(200, json={"choices": [{"message": {"content": "READY"}}], "usage": usage})
    assert client.post("/api/models/default/test").status_code == 200


def test_a_no_to_other_models_stays_when_the_address_changes(client):
    url = f"/api/providers/{provider(client, url=HERE)['id']}"
    assert client.patch(url, json={"auto_pick": False}).json()["auto_pick"] is False
    assert client.patch(url, json={"base_url": "http://127.0.0.1:8/v1"}).json()["auto_pick"] is False


def test_one_slow_model_list_does_not_hold_another_provider(client, monkeypatch):
    slow, other = provider(client, url=HERE)["id"], provider(client, "ollama", "http://127.0.0.1:8/v1")["id"]
    begun, go_on = threading.Event(), threading.Event()

    def catalog(p, _):
        if p.id == slow:
            begun.set()
            go_on.wait(10)
        return []
    monkeypatch.setattr(providers, "_catalog", catalog)

    def ask(pid):
        with Session(db.engine) as s:
            providers._keep_fresh(s, s.get(db.AIProvider, pid), 15)
    first, second = (threading.Thread(target=ask, args=(pid,)) for pid in (slow, other))
    first.start()
    assert begun.wait(5)
    second.start()
    second.join(5)
    waited = second.is_alive()
    go_on.set()
    first.join()
    second.join()
    assert not waited
