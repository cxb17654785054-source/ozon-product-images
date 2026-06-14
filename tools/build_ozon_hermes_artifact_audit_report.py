"""Build a read-only audit report for Hermes Ozon upload artifacts."""
from __future__ import annotations

import argparse
import json
import sys
from datetime import UTC, datetime
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parents[1]
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from app.services.ozon_hermes_artifact_audit import audit_hermes_upload_artifacts

DEFAULT_OUTPUT_PATH = Path("data/research/hermes_artifact_audit_report_read_only.json")


def _utc_now() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds").replace("+00:00", "Z")


def _write_json_atomic(path: Path, data: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = path.with_suffix(".tmp")
    tmp_path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    tmp_path.replace(path)


def build_report(
    project_root: Path | str = Path("."),
    output_path: Path | str = DEFAULT_OUTPUT_PATH,
) -> dict:
    """Write the current Hermes artifact audit report."""
    root = Path(project_root)
    output = Path(output_path)
    report = audit_hermes_upload_artifacts(root)
    report.update(
        {
            "success": True,
            "generated_at": _utc_now(),
            "output_path": str(output),
            "project_root": str(root),
        }
    )
    _write_json_atomic(output, report)
    return report


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--project-root", type=Path, default=Path("."))
    parser.add_argument("--output-path", type=Path, default=DEFAULT_OUTPUT_PATH)
    args = parser.parse_args(argv)

    report = build_report(project_root=args.project_root, output_path=args.output_path)
    print(
        json.dumps(
            {
                "success": report["success"],
                "status": report["status"],
                "blockers": report["blockers"],
                "template_file_count": report["template_file_count"],
                "output_path": report["output_path"],
                "safety_flags": report["safety_flags"],
            },
            ensure_ascii=False,
            indent=2,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
