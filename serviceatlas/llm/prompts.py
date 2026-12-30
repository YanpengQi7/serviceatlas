"""Prompt templates for SRE doc generation, Q&A, reliability impact, onboarding.

All prompts are deterministic and structured. The shared system prompt enforces
the citation contract: cite only provided ``[S#]`` IDs and mark uncertainty
explicitly. Nothing here invents infrastructure.
"""

from __future__ import annotations

from dataclasses import dataclass

SYSTEM_PROMPT = (
    "You are ServiceAtlas, a precise SRE analysis engine. "
    "You write concise, factual reliability/operations content from provided "
    "source excerpts. Rules you must follow strictly:\n"
    "1. Cite evidence using ONLY the provided source IDs in the form [S1], [S2]. "
    "Never invent source IDs, file paths, or line numbers.\n"
    "2. If the sources do not support a claim, do not make it. Prefer saying "
    "'not evident from the provided sources'.\n"
    "3. Explicitly mark uncertainty and unknowns.\n"
    "4. Do not invent infrastructure, services, or configuration that is not in "
    "the sources.\n"
    "5. Write clean GitHub-flavoured Markdown. Do not include a top-level H1 "
    "title (the page already has one)."
)


@dataclass
class PageSpec:
    """Definition of one generated wiki page."""

    name: str          # internal key, e.g. "architecture"
    filename: str      # output filename, e.g. "architecture.md"
    title: str         # human title for the H1
    keywords: list[str]  # used to select relevant source chunks
    instruction: str   # page-specific guidance for the model


PAGE_SPECS: list[PageSpec] = [
    PageSpec(
        name="service-overview",
        filename="service-overview.md",
        title="Service Overview",
        keywords=["main", "app", "server", "route", "router", "endpoint", "config", "init",
                  "service", "auth", "health"],
        instruction=(
            "Describe the service from an operator's perspective: what it does, its "
            "critical user flows, entry points (API routes / workers), and how a "
            "request flows through it. Keep it oriented toward someone running it in "
            "production, not someone refactoring it."
        ),
    ),
    PageSpec(
        name="dependencies",
        filename="dependencies.md",
        title="Dependencies",
        keywords=["import", "client", "db", "database", "redis", "cache", "queue", "kafka",
                  "http", "external", "api", "timeout", "retry"],
        instruction=(
            "Map runtime dependencies (databases, caches, queues, external HTTP APIs) "
            "and internal module dependencies. For each external dependency give: what "
            "uses it, and its failure behaviour if known. Use the provided dependency "
            "graph as the backbone. Present external dependencies as a table: "
            "Dependency | Used By | Failure Behaviour | Source."
        ),
    ),
    PageSpec(
        name="runbook",
        filename="runbook.md",
        title="Oncall Runbook",
        keywords=["health", "start", "shutdown", "depend", "redis", "db", "queue", "retry",
                  "timeout", "circuit", "log", "error", "except", "fail", "alert"],
        instruction=(
            "Write an oncall runbook with these sections: Service Purpose, Critical "
            "User Flows, External Dependencies, Health Checks, Startup / Shutdown, "
            "Common Failure Modes, Debugging Checklist, Observability (metrics/logs/"
            "traces if any), and Unknowns. Use the provided reliability signals and "
            "dependency graph. Mark anything not evident from the sources as 'Unknown' "
            "— never invent infrastructure, alerts, or dashboards."
        ),
    ),
    PageSpec(
        name="observability",
        filename="observability.md",
        title="Observability coverage",
        keywords=["metric", "prometheus", "log", "logger", "logging", "trace", "span",
                  "opentelemetry", "alert", "dashboard", "grafana", "health"],
        instruction=(
            "Assess observability coverage. A deterministic coverage table is "
            "appended automatically below your text — do NOT reproduce it. In your "
            "prose: briefly note what instrumentation EXISTS (cite [S#]), then list "
            "the most important GAPS as actionable recommendations (e.g. 'no alert "
            "rule found for X', 'no latency metric on the external call'). Frame "
            "missing items as 'no evidence found', not certainties. Be specific to "
            "this service's dependencies and critical paths."
        ),
    ),
]

PAGE_SPEC_BY_NAME = {spec.name: spec for spec in PAGE_SPECS}


def page_user_prompt(spec: PageSpec, sources_block: str, extra_context: str = "") -> str:
    """Build the user prompt for generating one SRE doc."""
    parts = [
        f"Generate the body of the '{spec.title}' SRE doc.",
        spec.instruction,
        "",
        "Structure your answer with these sections (## headings):",
        "## Summary",
        "## Key Findings",
        "## Open Questions",
        "(Do NOT write a 'Source References' section — that is added automatically. "
        "Just cite [S#] inline where relevant.)",
    ]
    if extra_context:
        parts += ["", "Additional context:", extra_context]
    parts += [
        "",
        "Sources:",
        sources_block or "(no sources available)",
    ]
    return "\n".join(parts)


def ask_user_prompt(question: str, wiki_context: str, sources_block: str) -> str:
    """Build the user prompt for answering a question."""
    return "\n".join(
        [
            f"Question: {question}",
            "",
            "Answer using the wiki context and sources below. Structure your answer:",
            "## Answer",
            "## Evidence",
            "## Uncertainty / Missing Info",
            "## Suggested Files To Inspect Next",
            "Cite [S#] inline. If evidence is insufficient, say so plainly.",
            "",
            "Wiki context:",
            wiki_context or "(no wiki pages available)",
            "",
            "Sources:",
            sources_block or "(no sources available)",
        ]
    )


def onboarding_user_prompt(wiki_context: str, sources_block: str) -> str:
    """Build the user prompt for generating an onboarding document."""
    return "\n".join(
        [
            "Generate a new-hire onboarding document for this service.",
            "Structure it as:",
            "## What This Service Does",
            "## Architecture At A Glance",
            "## Key Modules & Classes",
            "## How To Run It Locally",
            "## Where To Look First",
            "## Gotchas & Risks",
            "Cite [S#] inline. Mark unknowns explicitly.",
            "",
            "Wiki context:",
            wiki_context or "(no wiki pages available)",
            "",
            "Sources:",
            sources_block or "(no sources available)",
        ]
    )


def reliability_impact_user_prompt(
    diff_summary: str,
    settings_block: str,
    importers: str,
    sources_block: str,
) -> str:
    """Build the user prompt for the review of changed reliability settings."""
    return "\n".join(
        [
            "You are reviewing a pull request for PRODUCTION RELIABILITY risk "
            "(an SRE review, not a style review). Be conservative: if uncertain, "
            "say 'uncertain'. Do NOT claim production impact without evidence.",
            "",
            "Write exactly these two sections (### headings):",
            "### Risks",
            "  Bullet list, most serious first. Only risks that follow from the "
            "changed settings below. Cite [S#]. Write 'None evident' if so.",
            "### Check before merge",
            "  At most five checkboxes, specific to this change.",
            "",
            "Cite [S#] inline using ONLY the provided source IDs.",
            "",
            "Diff summary:",
            diff_summary or "(none)",
            "",
            "Settings changed, before and after (found without a model):",
            settings_block,
            "",
            "Files that import the changed files:",
            importers or "(none found)",
            "",
            "Sources (new version of the files):",
            sources_block or "(no sources available)",
        ]
    )
