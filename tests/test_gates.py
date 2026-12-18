from harness.gates import landing_gate, validation_gate


def _dirs(tmp_path):
    out, ws = tmp_path / "output", tmp_path / "workspace"
    out.mkdir(); ws.mkdir()
    return out, ws


def test_landing_ok_when_present(tmp_path):
    out, ws = _dirs(tmp_path)
    (out / "brief.md").write_text("x")
    assert landing_gate(out / "brief.md", [out, ws]).ok


def test_landing_empty_file_fails(tmp_path):
    out, ws = _dirs(tmp_path)
    (out / "brief.md").write_text("")
    r = landing_gate(out / "brief.md", [out, ws])
    assert not r.ok and "empty" in r.message


def test_landing_moves_single_candidate(tmp_path):
    out, ws = _dirs(tmp_path)
    (ws / "drafts").mkdir()
    (ws / "drafts" / "my_brief.md").write_text("content")
    r = landing_gate(out / "brief.md", [out, ws])
    assert r.ok and (out / "brief.md").read_text() == "content" and r.actions


def test_landing_ignores_source_files(tmp_path):
    out, ws = _dirs(tmp_path)
    (ws / "sources").mkdir()
    (ws / "sources" / "a.md").write_text("src")
    r = landing_gate(out / "brief.md", [out, ws / "drafts"])
    assert not r.ok and not (out / "brief.md").exists()


def test_landing_ambiguous_lists_candidates(tmp_path):
    out, ws = _dirs(tmp_path)
    (out / "a.md").write_text("1")
    (out / "b.md").write_text("2")
    r = landing_gate(out / "brief.md", [out, ws])
    assert not r.ok and "a.md" in r.message and "b.md" in r.message


def test_landing_nothing_found_names_expected_path(tmp_path):
    out, ws = _dirs(tmp_path)
    r = landing_gate(out / "brief.md", [out, ws])
    assert not r.ok and str(out / "brief.md") in r.message


def test_validation_collects_all_errors(tmp_path):
    p = tmp_path / "f.md"
    p.write_text("x")
    r = validation_gate(p, [lambda _: ["missing A"], lambda _: [], lambda _: ["missing B"]])
    assert not r.ok and "1. missing A" in r.message and "2. missing B" in r.message


def test_validation_passes(tmp_path):
    assert validation_gate(tmp_path, [lambda _: []]).ok


def test_validation_validator_exception_reported_as_error(tmp_path):
    def broken(_):
        raise KeyError("boom")
    r = validation_gate(tmp_path, [broken])
    assert not r.ok and "broken" in r.message and "boom" in r.message
