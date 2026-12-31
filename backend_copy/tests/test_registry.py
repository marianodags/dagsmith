"""The list of abilities must be true, and the queue must use it."""
from pathlib import Path

from dagsmith import capabilities, recovery, registry
from dagsmith.agents import AGENTS, READY

HERE = Path(__file__).parent


def test_every_agent_has_an_entry_and_every_entry_is_true():
    assert {s.agent for s in registry.SKILLS} == {a.id for a in AGENTS.values() if a.run} and len({s.id for s in registry.SKILLS}) == len(registry.SKILLS)
    tools = {t.id for t in capabilities.TOOLS}
    for s in registry.SKILLS:
        a = AGENTS[s.agent]
        assert s.output == a.output and set(s.inputs) <= {*a.inputs, "InventionBrief"} and set(s.tools) <= tools and set(s.machines) <= registry.MACHINES.keys(), s.id
        assert s.operations and s.limits and s.validated_by and not s.limits.endswith("."), s.id
        assert s.tests and all((HERE / t).is_file() for t in s.tests), s.id
        assert 0 < s.maturity < registry.MATURITY.index("Real-world validated"), s.id  # nobody built anything yet


def test_a_machine_without_an_entry_is_a_gap_and_a_known_one_is_not():
    for agent in ("embedded_engineer", "software_engineer", "simulation_engineer", "test_engineer"):
        assert registry.gap(agent, {"CircuitDesign": {}}) is None and registry.gap(agent, {"CircuitDesign": {"family": "microfactory"}}) is None
        found = registry.gap(agent, {"CircuitDesign": {"family": "rocket"}})
        assert "rocket" in found.missing and found.known and found.otherwise
    assert registry.gap("documentation_engineer", {"CircuitDesign": {"family": "rocket"}}) is None  # it does not depend on the machine
    assert registry.gap("embedded_engineer", {}) is None  # not known yet


def test_the_planner_reads_the_limits():
    for a in READY:
        assert registry.brief(a.id)
    assert "only for the plant waterer and the Microfactory sorting machine" in registry.brief("embedded_engineer") and "never loads one onto a board" in registry.brief("embedded_engineer")


def test_the_route_lists_abilities(client):
    body = client.get("/api/registry").json()
    assert body["gaps"] == [] and len(body["skills"]) == len(registry.SKILLS) and body["levels"][0] == "Planned"


def test_only_a_passing_trouble_is_tried_again(monkeypatch):
    from types import SimpleNamespace
    from dagsmith.base import AgentError
    from dagsmith.providers import ProviderError
    monkeypatch.setattr(recovery, "PAUSES", (60, 300))
    ctx = SimpleNamespace(ran=[], models=[])
    limited = ProviderError("busy", True, 90)
    limited.kind = "rate_limited"
    first = recovery.failed(limited, ctx, {"EngineeringPlan": 1}, None)
    assert first["kind"] == "rate_limited" and first["tries"] == 1 and 80 < recovery.rests(first) <= 90 and first["inputs"] == {"EngineeringPlan": 1}
    second = recovery.failed(limited, ctx, {}, first)
    assert second["tries"] == 2 and recovery.rests(second) > 200
    assert "again_at" not in recovery.failed(limited, ctx, {}, second)  # then a person decides
    limited.wait_s = 7200
    assert "again_at" not in recovery.failed(limited, ctx, {}, None)
    gone = ProviderError("gone", kind="not_found")
    assert recovery.failed(gone, ctx, {}, None)["kind"] == "setup" and not recovery.rests(recovery.failed(gone, ctx, {}, None))
    for kind in ("compile_failed", "test_failed", "missing_ability", "safety_block", "missing_tool"):
        found = recovery.failed(AgentError("no", kind), ctx, {}, None)
        assert found["kind"] == kind and not found["passing"] and "again_at" not in found
    assert recovery.failed(AgentError("no", "made up"), ctx, {}, None)["kind"] == "other" and recovery.failed(ValueError(), ctx, {}, None)["kind"] == "other"
