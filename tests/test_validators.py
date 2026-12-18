from harness.validators import quotes_verified, verify_quotes


def _root(tmp_path):
    (tmp_path / "docs").mkdir()
    (tmp_path / "docs" / "a.md").write_text("The pilot ran for six weeks\nwith the Tier-1 support team.")
    (tmp_path.parent / "secret.md").write_text("top secret content here")
    return tmp_path


def test_ok_with_whitespace_normalised(tmp_path):
    text = 'It says "pilot ran for six weeks with the Tier-1" [source: docs/a.md].'
    assert verify_quotes(text, _root(tmp_path)) == []


def test_curly_quotes_accepted(tmp_path):
    text = 'It says “pilot ran for six weeks” [source: docs/a.md].'
    assert verify_quotes(text, _root(tmp_path)) == []


def test_missing_quote_reported(tmp_path):
    errors = verify_quotes('"pilot ran for ten weeks" [source: docs/a.md]', _root(tmp_path))
    assert len(errors) == 1 and "pilot ran for ten weeks" in errors[0] and "docs/a.md" in errors[0]


def test_missing_file_reported(tmp_path):
    errors = verify_quotes('"pilot ran for six weeks" [source: docs/nope.md]', _root(tmp_path))
    assert errors and "docs/nope.md" in errors[0]


def test_escape_reported(tmp_path):
    errors = verify_quotes('"top secret content" [source: ../secret.md]', _root(tmp_path))
    assert errors and "outside" in errors[0]


def test_factory(tmp_path):
    v = quotes_verified(_root(tmp_path))
    assert v('"pilot ran for six weeks" [source: docs/a.md]') == []
    assert v.__name__ == "quotes_verified"
