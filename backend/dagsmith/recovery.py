"""Why a task failed, whether waiting can help, and what to do next. A passing trouble is tried again by itself, a missing ability never is."""
from datetime import datetime, timedelta

from .base import AgentError, Context
from .db import now
from .providers import ProviderError
from .registry import Gap

KINDS = {  # kind: (name, does it pass by itself?, what to do)
    "provider_unavailable": ("AI provider unavailable", True, "Dagsmith tries again. If it stays, look at Model health in Settings"),
    "rate_limited": ("AI provider is at its limit", True, "For a short limit Dagsmith waits and tries again by itself. For a used-up quota, wait until it is filled again or choose another model in Settings, then press Try again"),
    "prompt_too_large": ("Too much text for every model that can be used", False, "Choose a model with a larger context in Settings"),
    "bad_answer": ("The AI model gave no usable answer", False, "Try again, or choose another model for this agent in Settings"),
    "setup": ("An AI provider is not set up", False, "Open Settings and check the provider, its key and the chosen model"),
    "missing_ability": ("Dagsmith cannot do this yet", False, "This needs new code in Dagsmith. Trying again changes nothing"),
    "missing_tool": ("A program is missing", False, "Install the program that is named, then try again"),
    "missing_data": ("Something it needs is missing", False, "Add what is named, then try again"),
    "unsupported_calculation": ("No calculation fits", False, "Name the numbers you know in the description, or do this calculation by hand"),
    "invalid_input": ("The input does not fit", False, "Correct what is named, then do the earlier task again"),
    "compile_failed": ("The program did not compile", False, "This is a fault in Dagsmith's code or tools. Read the compiler's message"),
    "test_failed": ("A test or design rule failed", False, "Read which one. The result was not saved, because it is not right yet"),
    "files_changed": ("Files changed since they were made", False, "Do the task that made these files again"),
    "dependency_failed": ("Waits for another task", False, "Solve the task that is named first. This one then goes on by itself"),
    "approval_required": ("Waits for you", False, "Read the result that is named, then approve or reject it"),
    "safety_block": ("Stopped for safety", False, "This is refused on purpose"),
    "interrupted": ("Dagsmith closed", False, "Press Try again"),
    "other": ("It failed", False, "Read the reason, then try again"),
}
FROM_PROVIDER = {"rate_limited": "rate_limited", "quota": "rate_limited", "server": "provider_unavailable", "timeout": "provider_unavailable", "unreachable": "provider_unavailable",
                 "not_found": "setup", "auth": "setup", "too_long": "prompt_too_large", "unreadable": "bad_answer", "bad_request": "bad_answer", "no_model": "setup"}
PAUSES = (60, 300)  # seconds before the first and the second try that Dagsmith makes by itself. Then a person decides
LONGEST = 1800  # a provider that asks for more than this gets no try by itself


def kind_of(e: Exception) -> str:
    if isinstance(e, ProviderError):
        if e.kind == "not_found" and e.wait_s:  # the last model asked is gone, but another one only rests
            return "rate_limited"
        return FROM_PROVIDER.get(e.kind, "provider_unavailable" if e.retryable else "other")
    return e.kind if isinstance(e, AgentError) and e.kind in KINDS else "other"


def record(kind: str, **facts) -> dict:
    name, passing, advice = KINDS[kind]
    return {"kind": kind, "name": name, "passing": passing, "advice": advice, "at": now().isoformat(timespec="seconds"), **{k: v for k, v in facts.items() if v}}


def failed(e: Exception, ctx: Context, inputs: dict[str, int], before: dict | None) -> dict:
    """The record of one failed try: its kind, what it worked with, and when Dagsmith tries again, if it does."""
    kind, done = kind_of(e), (before or {}).get("tries", 0)
    made = record(kind, inputs=inputs, tools=ctx.ran, models=ctx.models)
    wait = max(getattr(e, "wait_s", 0), PAUSES[done]) if made["passing"] and done < len(PAUSES) else 0
    if 0 < wait <= LONGEST:
        made |= {"tries": done + 1, "again_at": (now() + timedelta(seconds=wait)).isoformat()}
    return made


def missing(gap: Gap) -> dict:
    """An ability that has to be built. It is a request for new code, never a reason to ask again."""
    return record("missing_ability", build={"ability": gap.missing, "works_for": gap.known, "otherwise": gap.otherwise})


def rests(failure: dict | None) -> float:
    """Seconds until Dagsmith tries this task again by itself."""
    again = (failure or {}).get("again_at")
    return max(0.0, (datetime.fromisoformat(again) - now()).total_seconds()) if again else 0.0
