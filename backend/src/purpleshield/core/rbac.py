"""Roles and permissions (docs/ARCHITECTURE.md §10.2).

Permissions and the role→permission matrix live in code, so they are reviewed
like code; which user holds which role lives in the database. A user may hold
several roles and gets the union of their permissions.
"""

from collections.abc import Iterable
from enum import StrEnum


class Role(StrEnum):
    ADMIN = "admin"
    RED_ANALYST = "red_analyst"
    BLUE_ANALYST = "blue_analyst"
    PURPLE_ANALYST = "purple_analyst"
    VIEWER = "viewer"


class Permission(StrEnum):
    # Administration
    USERS_MANAGE = "users:manage"
    AGENTS_MANAGE = "agents:manage"
    SETTINGS_MANAGE = "settings:manage"
    AUDIT_READ = "audit:read"
    # Assets and jobs
    ASSETS_READ = "assets:read"
    ASSETS_CREATE = "assets:create"
    ASSETS_APPROVE = "assets:approve"
    JOBS_READ = "jobs:read"
    # Red Team
    ASSESSMENTS_RUN = "assessments:run"
    FINDINGS_READ = "findings:read"
    FINDINGS_MANAGE = "findings:manage"
    # Blue Team
    EVENTS_READ = "events:read"
    RULES_READ = "rules:read"
    RULES_WRITE = "rules:write"
    ALERTS_READ = "alerts:read"
    ALERTS_TRIAGE = "alerts:triage"
    INCIDENTS_MANAGE = "incidents:manage"
    # Purple Team
    SCENARIOS_RUN = "scenarios:run"
    RUNS_RETEST = "runs:retest"
    VALIDATION_READ = "validation:read"
    GAPS_MANAGE = "gaps:manage"
    # Everyone with an account
    REPORTS_READ = "reports:read"


P = Permission

ROLE_PERMISSIONS: dict[Role, frozenset[Permission]] = {
    Role.ADMIN: frozenset(
        {
            P.USERS_MANAGE,
            P.AGENTS_MANAGE,
            P.SETTINGS_MANAGE,
            P.AUDIT_READ,
            P.ASSETS_READ,
            P.ASSETS_CREATE,
            P.ASSETS_APPROVE,
            P.JOBS_READ,
            P.REPORTS_READ,
        }
    ),
    Role.RED_ANALYST: frozenset(
        {
            P.ASSETS_READ,
            P.ASSETS_CREATE,
            P.JOBS_READ,
            P.ASSESSMENTS_RUN,
            P.FINDINGS_READ,
            P.FINDINGS_MANAGE,
            P.SCENARIOS_RUN,
            P.ALERTS_READ,
            P.VALIDATION_READ,
            P.REPORTS_READ,
        }
    ),
    Role.BLUE_ANALYST: frozenset(
        {
            P.ASSETS_READ,
            P.JOBS_READ,
            P.EVENTS_READ,
            P.RULES_READ,
            P.RULES_WRITE,
            P.ALERTS_READ,
            P.ALERTS_TRIAGE,
            P.INCIDENTS_MANAGE,
            P.FINDINGS_READ,
            P.VALIDATION_READ,
            P.REPORTS_READ,
        }
    ),
    Role.PURPLE_ANALYST: frozenset(
        {
            P.ASSETS_READ,
            P.JOBS_READ,
            P.SCENARIOS_RUN,
            P.RUNS_RETEST,
            P.GAPS_MANAGE,
            P.VALIDATION_READ,
            P.FINDINGS_READ,
            P.ALERTS_READ,
            P.EVENTS_READ,
            P.RULES_READ,
            P.REPORTS_READ,
        }
    ),
    Role.VIEWER: frozenset({P.REPORTS_READ}),
}

ROLE_DESCRIPTIONS: dict[Role, str] = {
    Role.ADMIN: "Users, roles, asset scope and system settings.",
    Role.RED_ANALYST: "Authorised assessments and scenario runs; findings.",
    Role.BLUE_ANALYST: "Events, rules, alerts and incident management.",
    Role.PURPLE_ANALYST: "Result comparison, re-tests, gaps and reporting.",
    Role.VIEWER: "Read-only dashboard and reports.",
}


def permissions_for(roles: Iterable[Role]) -> frozenset[Permission]:
    granted: set[Permission] = set()
    for role in roles:
        granted |= ROLE_PERMISSIONS[role]
    return frozenset(granted)
