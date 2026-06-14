"""Validate LP-7 Online Table / official XLS evidence intake JSON."""
from __future__ import annotations

import argparse
import json
import sys
from datetime import UTC, datetime
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parents[1]
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from app.services.ozon_online_table_evidence_intake import validate_lp7_online_table_evidence

DEFAULT_INPUT_PATH = Path("data/research/lp7_online_table_evidence_intake_template.json")
DEFAULT_OUTPUT_PATH = Path("data/research/lp7_online_table_evidence_intake_report_read_only.json")


def _utc_now() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds").replace("+00:00", "Z")


def _write_json_atomic(path: Path, data: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = path.with_suffix(".tmp")
    tmp_path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    tmp_path.replace(path)


def build_report(input_path: Path | str = DEFAULT_INPUT_PATH, output_path: Path | str = DEFAULT_OUTPUT_PATH) -> dict:
    """Read an evidence JSON file and write a read-only validation report."""
    input_file = Path(input_path)
    output_file = Path(output_path)
    evidence = json.loads(input_file.read_text(encoding="utf-8"))
    report = validate_lp7_online_table_evidence(evidence)
    report.update(
        {
            "success": True,
            "generated_at": _utc_now(),
            "input_path": str(input_file),
            "output_path": str(output_file),
        }
    )
    _write_json_atomic(output_file, report)
    return report


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--input", dest="input_path", type=Path, default=DEFAULT_INPUT_PATH)
    parser.add_argument("--output", dest="output_path", type=Path, default=DEFAULT_OUTPUT_PATH)
    args = parser.parse_args(argv)

    report = build_report(input_path=args.input_path, output_path=args.output_path)
    print(
        json.dumps(
            {
                "success": report["success"],
                "status": report["status"],
                "blockers": report["blockers"],
                "input_path": report["input_path"],
                "output_path": report["output_path"],
                "read_only": report["read_only"],
                "safety_flags": report["safety_flags"],
            },
            ensure_ascii=False,
            indent=2,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
