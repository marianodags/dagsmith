"""Fixed software lifecycle vocabulary shared by database checks, API and tests."""
from enum import StrEnum


class LifecycleType(StrEnum):
    ENGINEERING = "engineering"
    SOFTWARE = "software"
    HYBRID = "hybrid"


class SoftwareProjectType(StrEnum):
    WEB_APP = "web_app"
    MOBILE_APP = "mobile_app"
    DESKTOP_APP = "desktop_app"
    BACKEND = "backend"
    REST_API = "rest_api"
    GRAPHQL_API = "graphql_api"
    SAAS = "saas"
    ENTERPRISE = "enterprise"
    DEVELOPER_TOOLS = "developer_tools"
    AI_APPS = "ai_apps"
    AUTOMATION = "automation"
    FULL_STACK = "full_stack"
    OPEN_SOURCE = "open_source"


class StageCode(StrEnum):
    INCEPTION = "INCEPTION"
    PLANNING = "PLANNING"
    DEVELOPMENT = "DEVELOPMENT"
    QA = "QA"
    BUILD_RELEASE = "BUILD_RELEASE"
    CICD = "CICD"
    DEPLOYMENT = "DEPLOYMENT"
    OPERATIONS = "OPERATIONS"
    MAINTENANCE = "MAINTENANCE"
    FEEDBACK = "FEEDBACK"


class Workstream(StrEnum):
    SOFTWARE = "software"
    ENGINEERING = "engineering"
    SHARED = "shared"


class StageStatus(StrEnum):
    PLANNED = "planned"
    ACTIVE = "active"
    GATE_PENDING = "gate_pending"
    PASSED = "passed"
    RETURNED = "returned"
    BLOCKED = "blocked"
    CANCELLED = "cancelled"


class TransitionKind(StrEnum):
    FORWARD = "forward"
    RETURN = "return"
    ROLLBACK = "rollback"
    REOPEN = "reopen"


class TriggerType(StrEnum):
    GATE = "gate"
    QA_FAILURE = "qa_failure"
    INCIDENT = "incident"
    FEEDBACK = "feedback"
    SECURITY = "security"
    HUMAN = "human"
    OPS = "ops"


class GateOutcome(StrEnum):
    PASSED = "passed"
    FAILED = "failed"
    BLOCKED = "blocked"
    INCONCLUSIVE = "inconclusive"
    PENDING = "pending"


class RequirementKind(StrEnum):
    FUNCTIONAL = "functional"
    NON_FUNCTIONAL = "non_functional"
    CONSTRAINT = "constraint"


class Priority(StrEnum):
    MUST = "must"
    SHOULD = "should"
    COULD = "could"


class VerificationMethod(StrEnum):
    TEST = "test"
    INSPECTION = "inspection"
    ANALYSIS = "analysis"
    DEMONSTRATION = "demonstration"


class RecordStatus(StrEnum):
    PROPOSED = "proposed"
    APPROVED = "approved"


class RequirementStatus(StrEnum):
    PROPOSED = "proposed"
    APPROVED = "approved"
    RETIRED = "retired"


class RequirementVersionStatus(StrEnum):
    PROPOSED = "proposed"
    APPROVED = "approved"
    SUPERSEDED = "superseded"


class RiskLevel(StrEnum):
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"


class RiskStatus(StrEnum):
    OPEN = "open"
    MITIGATED = "mitigated"
    ACCEPTED = "accepted"
    CLOSED = "closed"


class AdrStatus(StrEnum):
    PROPOSED = "proposed"
    ACCEPTED = "accepted"
    REJECTED = "rejected"
    SUPERSEDED = "superseded"


class MilestoneStatus(StrEnum):
    PLANNED = "planned"
    ACTIVE = "active"
    DONE = "done"
    BLOCKED = "blocked"


class LinkType(StrEnum):
    DERIVES_FROM = "derives_from"
    SATISFIES = "satisfies"
    VERIFIES = "verifies"
    IMPLEMENTS = "implements"
    INCLUDES = "includes"
    DEPLOYS = "deploys"
    OBSERVES = "observes"
    RESOLVES = "resolves"
    DUPLICATES = "duplicates"
    AFFECTS = "affects"
    SUPERSEDES = "supersedes"


class ChangeStatus(StrEnum):
    PROPOSED = "proposed"
    APPROVED = "approved"
    REJECTED = "rejected"
    APPLIED = "applied"
    WITHDRAWN = "withdrawn"


class TestState(StrEnum):
    NOT_EXECUTED = "not_executed"
    PASSED = "passed"
    FAILED = "failed"
    SKIPPED = "skipped"
    BLOCKED = "blocked"
    INCONCLUSIVE = "inconclusive"


class ReleaseChannel(StrEnum):
    DEV = "dev"
    ALPHA = "alpha"
    BETA = "beta"
    RC = "rc"
    STABLE = "stable"


STAGE_CODES = [s.value for s in StageCode]
STAGE_NAMES = {
    "INCEPTION": "Inception and requirements",
    "PLANNING": "Planning and architecture",
    "DEVELOPMENT": "Development",
    "QA": "Quality assurance and testing",
    "BUILD_RELEASE": "Build and release",
    "CICD": "CI/CD integration",
    "DEPLOYMENT": "Deployment",
    "OPERATIONS": "Operations and monitoring",
    "MAINTENANCE": "Maintenance",
    "FEEDBACK": "Feedback and iteration",
}
# Hybrid projects get shared cross-domain review gates alongside software visits.
HYBRID_SHARED_STAGES = ["INCEPTION", "PLANNING", "QA", "BUILD_RELEASE", "DEPLOYMENT"]
OPEN_STAGE_STATUSES = ["active", "gate_pending", "blocked"]
LINK_TYPES = [x.value for x in LinkType]
SOFTWARE_PROJECT_TYPES = [x.value for x in SoftwareProjectType]
LIFECYCLES = [x.value for x in LifecycleType]
EVALUATOR_VERSION = "sdlc-gates-2026-12-31"
