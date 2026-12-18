import os

import pytest

from harness.config import HarnessConfig
from harness.project import load_project
from project.tools import make_tools, safe_path
from project.validators import findings_cited, required_sections

GOOD = """# Brief

## Summary
Short summary.

## Key findings
- Triage time fell from 14 to 9 minutes. [source: sources/pilot_report.md]
- Staff want clearer escalation rules. [source: sources/staff_survey.md]

## Open questions
- The sources disagree on error rate.

## Sources
- sources/pilot_report.md
"""


@pytest.fixture
def ws(tmp_path):
    w = tmp_path / "workspace"
    (w / "sources").mkdir(parents=True)
    (w / "sources" / "pilot_report.md").write_text("report")
    (w / "sources" / "staff_survey.md").write_text("survey")
    out = tmp_path / "output"
    out.mkdir()
    return w, out


def test_safe_path_rejects_parent_escape(ws):
    w, _ = ws
    with pytest.raises(ValueError):
        safe_path(w, "../secret.md")


def test_safe_path_rejects_absolute(ws):
    w, _ = ws
    with pytest.raises(ValueError):
        safe_path(w, "/etc/passwd")


def test_safe_path_rejects_symlink_out(ws, tmp_path):
    w, _ = ws
    (tmp_path / "outside.md").write_text("x")
    os.symlink(tmp_path / "outside.md", w / "link.md")
    with pytest.raises(ValueError):
        safe_path(w, "link.md")


def _tools(ws):
    w, out = ws
    return {t.name: t for t in make_tools(w, out)}


def test_read_and_list_tools(ws):
    tools = _tools(ws)
    assert "sources/pilot_report.md" in tools["list_files"].fn(tools["list_files"].input_model(directory=None))
    assert tools["read_file"].fn(tools["read_file"].input_model(path="sources/pilot_report.md")) == "report"


def test_write_file_only_in_output(ws):
    w, out = ws
    write = _tools(ws)["write_file"]
    write.fn(write.input_model(path="brief.md", content="x"))
    assert (out / "brief.md").read_text() == "x"
    with pytest.raises(ValueError):
        write.fn(write.input_model(path="../workspace/sources/pilot_report.md", content="x"))


def _check(validator, text, tmp_path):
    p = tmp_path / "brief.md"
    p.write_text(text)
    return validator(p)


def test_validators_pass_on_good_brief(ws, tmp_path):
    w, _ = ws
    assert _check(required_sections, GOOD, tmp_path) == []
    assert _check(findings_cited(w), GOOD, tmp_path) == []


def test_missing_section_reported(tmp_path):
    errors = _check(required_sections, GOOD.replace("## Open questions", "## Questions"), tmp_path)
    assert any("## Open questions" in e for e in errors)


def test_sections_out_of_order_reported(tmp_path):
    text = GOOD.replace("## Summary\nShort summary.\n", "").replace("## Sources", "## Summary\nx\n\n## Sources")
    assert _check(required_sections, text, tmp_path)


def test_uncited_finding_reported(ws, tmp_path):
    w, _ = ws
    errors = _check(findings_cited(w), GOOD.replace(" [source: sources/staff_survey.md]", ""), tmp_path)
    assert len(errors) == 1 and "Staff want clearer" in errors[0]


def test_citation_to_missing_file_reported(ws, tmp_path):
    w, _ = ws
    errors = _check(findings_cited(w), GOOD.replace("staff_survey.md]", "nope.md]"), tmp_path)
    assert any("sources/nope.md" in e for e in errors)


def test_get_project_loads(tmp_path):
    cfg = HarnessConfig()
    cfg.paths.workspace, cfg.paths.output = str(tmp_path / "w"), str(tmp_path / "o")
    p = load_project(cfg)
    assert p.spec.deliverable == tmp_path / "o" / "brief.md"
    assert {t.name for t in p.tools} == {"list_files", "read_file", "write_file"}
    assert "<deliverable>" in p.system_prompt


def test_redact_emails_and_phones():
    from project.redact import redact
    assert redact("write to ana.p@firm.com or call +54 11 4567-8900") == "write to [email] or call [phone]"
    assert redact("triage fell from 14 to 9 minutes in 2026") == "triage fell from 14 to 9 minutes in 2026"


def test_project_exposes_policy_and_redactor(tmp_path):
    cfg = HarnessConfig()
    cfg.paths.workspace, cfg.paths.output = str(tmp_path / "w"), str(tmp_path / "o")
    p = load_project(cfg)
    assert "Never store" in p.memory_policy and p.redact("a@b.co") == "[email]"
    assert p.response_validators and "verbatim" in p.chat_system_prompt
