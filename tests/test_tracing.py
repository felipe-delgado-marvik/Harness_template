import json

from harness.tracing import Tracer, new_run_dir


def test_tracer_appends_jsonl(tmp_path):
    t = Tracer(tmp_path)
    t.event("a", x=1)
    t.event("b", y=[1, 2])
    lines = (tmp_path / "trace.jsonl").read_text().splitlines()
    assert len(lines) == 2
    rec = json.loads(lines[0])
    assert rec["kind"] == "a" and "ts" in rec and rec["x"] == 1


def test_tracer_saves_transcript_and_result(tmp_path):
    t = Tracer(tmp_path)
    assert json.loads(t.save_transcript([{"role": "user"}]).read_text()) == [{"role": "user"}]
    assert json.loads(t.save_result({"status": "done"}).read_text())["status"] == "done"


def test_new_run_dir_unique(tmp_path):
    a, b = new_run_dir(tmp_path), new_run_dir(tmp_path)
    assert a != b and a.is_dir() and b.is_dir() and a.name.startswith("run-")
