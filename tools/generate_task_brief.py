from __future__ import annotations

import argparse
import datetime as dt
from pathlib import Path


WIKI_ROOT = Path(r"D:\KnowledgeHub\llm-wiki-project\wiki")
PROJECT_ROOT = Path(r"D:\ozon\ozon-platform")
AGENT_CONTEXT = [
    WIKI_ROOT / "agent_context" / "ozon-current.md",
    WIKI_ROOT / "agent_context" / "ozon-hot.md",
    WIKI_ROOT / "agent_context" / "ozon-blocker-index.md",
]

FORBIDDEN_PATHS = [
    ".env",
    ".env.*",
    "data/",
    "logs/",
    "tmp*/",
    "pytest*/",
    "*.db",
    "*.sqlite",
    "*.sqlite3",
    "*.har",
    "Chrome*/",
    "User Data/",
    "chrome_cdp_profile/",
    "debug_*/",
    "*.png",
    "*.jpg",
    "*.jpeg",
    "*.webp",
    "*.gif",
    "todos.md",
    "PROJECT_LANDING_PLAN.md",
]

ROUTES = [
    {
        "name": "provider/API auth failure",
        "keywords": ["401", "403", "token", "key", "api", "provider", "minimax", "deepseek", "glm", "auth", "embedding"],
        "confidence": "high",
        "requires_refresh": "true",
        "runbooks": [
            WIKI_ROOT / "projects" / "ozon" / "error-book" / "ai-provider-auth-failure.md",
        ],
        "validation": [
            "Use environment variables for secrets.",
            "Redact outputs and search changed files for secret prefixes before finishing.",
            "Provider/auth keywords outrank generic vision/image/detail/fact keywords.",
        ],
    },
    {
        "name": "product 38 vision findings validator stale report",
        "keywords": ["product 38", "product38", "vision findings", "validator stale", "stale report"],
        "confidence": "high",
        "requires_refresh": "true",
        "runbooks": [
            WIKI_ROOT / "projects" / "ozon" / "error-book" / "product38-vision-findings-validator-stale.md",
        ],
        "validation": [
            "Treat stale validator findings as a report freshness problem first.",
            "Do not widen into 1688 detail/fact intake unless current local evidence names that path.",
        ],
    },
    {
        "name": "LP-7 category/type blocker",
        "keywords": ["lp7", "lp-7", "platform-7", "fm-004", "category", "type", "description_category"],
        "confidence": "high",
        "requires_refresh": "false",
        "runbooks": [
            WIKI_ROOT / "projects" / "ozon" / "error-book" / "lp7-category-type-blocker.md",
            WIKI_ROOT / "projects" / "ozon" / "skills" / "lp7-category-type-blocker.md",
        ],
        "validation": [
            "Verify the category/type pair from current read-only evidence.",
            "Run only local preflight or guarded dry-run; do not publish.",
        ],
    },
    {
        "name": "1688 image selector Failed to fetch",
        "keywords": ["failed to fetch", "image-assets", "1688 image", "image selector", "save image"],
        "confidence": "high",
        "requires_refresh": "false",
        "runbooks": [
            WIKI_ROOT / "projects" / "ozon" / "error-book" / "1688-image-selection-failed-fetch.md",
            WIKI_ROOT / "projects" / "ozon" / "skills" / "1688-image-selection-save-failed-fetch-runbook.md",
        ],
        "validation": [
            "Check the local save endpoint and /image-assets route first.",
            "Capture the exact failing request/status before browser or OCR retries.",
        ],
    },
    {
        "name": "1688 detail/fact intake",
        "keywords": ["1688", "collection", "fact", "ocr", "vision", "detail", "weight", "dimension"],
        "confidence": "medium",
        "requires_refresh": "true",
        "runbooks": [
            WIKI_ROOT / "projects" / "ozon" / "skills" / "semiauto-1688-detail-page-intake-blocker.md",
        ],
        "validation": [
            "Keep collection intake wide.",
            "Route missing facts to extraction or manual repair; enforce completeness at local import/preflight.",
        ],
    },
]


def utc_now() -> dt.datetime:
    return dt.datetime.now(dt.timezone.utc).replace(microsecond=0)


def choose_route(task: str) -> dict[str, object] | None:
    normalized = task.casefold()
    for route in ROUTES:
        if any(keyword in normalized for keyword in route["keywords"]):
            return route
    return None


def require_context_files() -> list[str]:
    missing = [str(path) for path in AGENT_CONTEXT if not path.exists()]
    if missing:
        raise SystemExit("Missing agent context files:\n" + "\n".join(missing))
    return [str(path) for path in AGENT_CONTEXT]


def render_brief(task: str) -> str:
    generated_at = utc_now()
    expires_at = generated_at + dt.timedelta(hours=12)
    context_files = require_context_files()
    route = choose_route(task)

    if route is None:
        route_name = "unmatched Ozon task"
        confidence = "low"
        requires_refresh = "true"
        runbooks = [
            str(WIKI_ROOT / "agent_context" / "ozon-hot.md"),
            "Search only D:\\KnowledgeHub\\llm-wiki-project\\wiki\\projects\\ozon by exact task keyword.",
        ]
        validation = [
            "Pick one matched page before reading more.",
            "If no page matches, report the missing route instead of broad scanning.",
        ]
    else:
        route_name = str(route["name"])
        confidence = str(route["confidence"])
        requires_refresh = str(route["requires_refresh"])
        runbooks = [str(path) for path in route["runbooks"]]
        validation = list(route["validation"])

    allowed_paths = [
        "D:\\KnowledgeHub\\llm-wiki-project\\wiki\\agent_context\\*.md",
        "D:\\KnowledgeHub\\llm-wiki-project\\wiki\\projects\\ozon\\error-book\\*.md",
        "D:\\KnowledgeHub\\llm-wiki-project\\wiki\\projects\\ozon\\skills\\<one routed page>.md",
        "D:\\ozon\\ozon-platform\\docs\\runbooks\\codex-low-usage.md",
        "Task-specific source files named by the user or the routed runbook.",
    ]
    validation_commands = [
        "py -3.14 -m py_compile D:\\ozon\\ozon-platform\\tools\\generate_task_brief.py",
        "py -3.14 D:\\ozon\\ozon-platform\\tools\\generate_task_brief.py --task \"<task>\" --output D:\\ozon\\ozon-platform\\TASK_BRIEF.md",
    ]

    lines = [
        "# Ozon Task Brief",
        "",
        f"- generated_at: {generated_at.isoformat()}",
        f"- expires_at: {expires_at.isoformat()}",
        f"- task: {task}",
        f"- route: {route_name}",
        f"- confidence: {confidence}",
        f"- requires_refresh: {requires_refresh}",
        f"- source_files: {', '.join(context_files)}",
        f"- allowed_paths: {', '.join(allowed_paths)}",
        f"- forbidden_paths: {', '.join(FORBIDDEN_PATHS)}",
        f"- validation_commands: {' ; '.join(validation_commands)}",
        "",
        "## Required Context Files",
        "",
        *[f"- {path}" for path in context_files],
        "",
        "## Required Runbooks",
        "",
        *[f"- {path}" for path in runbooks],
        "",
        "## Allowed Files",
        "",
        *[f"- {path}" for path in allowed_paths],
        "",
        "## Forbidden Paths And Actions",
        "",
        *[f"- {path}" for path in FORBIDDEN_PATHS],
        "- No real publish, price, stock, warehouse, account, cookie, token, or live backend writes.",
        "- No API key values in wiki, logs, generated briefs, code, screenshots, or session captures.",
        "",
        "## Validation Commands",
        "",
        "```powershell",
        *validation_commands,
        "```",
        "",
        "## Task-Specific Validation",
        "",
        *[f"- {item}" for item in validation],
        "",
        "## Output Limit",
        "",
        "- Report only changed files, commands run, exit status, and remaining blocker.",
        "- Keep the final report under 1000 Chinese characters unless the user asks for detail.",
        "",
    ]
    return "\n".join(lines)


def main() -> int:
    parser = argparse.ArgumentParser(description="Generate a low-context Ozon task brief.")
    parser.add_argument("--task", required=True, help="Short task description used for deterministic routing.")
    parser.add_argument(
        "--output",
        default=str(PROJECT_ROOT / "TASK_BRIEF.md"),
        help="Output markdown path. Defaults to D:\\ozon\\ozon-platform\\TASK_BRIEF.md.",
    )
    args = parser.parse_args()

    output = Path(args.output)
    output.write_text(render_brief(args.task), encoding="utf-8")
    print(f"Wrote {output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
