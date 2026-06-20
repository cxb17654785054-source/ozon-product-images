import json
from pathlib import Path

from tests.test_ozon_hermes_artifact_audit import _write_required_artifacts
from tools.build_ozon_hermes_artifact_audit_report import build_report, main


def test_build_hermes_artifact_audit_report_writes_blocked_result(tmp_path):
    research_dir = tmp_path / "data" / "research"
    templates_dir = tmp_path / "data" / "ozon_templates"
    research_dir.mkdir(parents=True)
    templates_dir.mkdir(parents=True)
    _write_required_artifacts(research_dir)
    output_path = tmp_path / "data" / "research" / "hermes_artifact_audit_report_read_only.json"

    report = build_report(project_root=tmp_path, output_path=output_path)

    saved = json.loads(output_path.read_text(encoding="utf-8"))
    assert report["status"] == "blocked"
    assert saved["read_only"] is True
    assert saved["template_file_count"] == 0
    assert "hermes_backend_exploration_missing_evidence" in saved["blockers"]
    assert "official_xls_template_missing" in saved["blockers"]
    assert saved["safety_flags"]["ozon_write_performed"] is False


def test_build_hermes_artifact_audit_report_cli(tmp_path):
    research_dir = tmp_path / "data" / "research"
    templates_dir = tmp_path / "data" / "ozon_templates"
    research_dir.mkdir(parents=True)
    templates_dir.mkdir(parents=True)
    _write_required_artifacts(research_dir)
    output_path = tmp_path / "report.json"

    exit_code = main(["--project-root", str(tmp_path), "--output-path", str(output_path)])

    saved = json.loads(Path(output_path).read_text(encoding="utf-8"))
    assert exit_code == 0
    assert saved["status"] == "blocked"
    assert saved["output_path"] == str(output_path)
