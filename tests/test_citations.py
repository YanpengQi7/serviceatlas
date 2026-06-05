from pathlib import Path

from serviceatlas.store import Chunk
from serviceatlas.wiki.citations import pack_sources, render_references, validate_citations


def _write(root: Path, rel: str, lines: int) -> None:
    p = root / rel
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text("\n".join(f"line{i}" for i in range(1, lines + 1)), encoding="utf-8")


def test_valid_citation_kept(tmp_path):
    _write(tmp_path, "a.py", 50)
    chunks = [Chunk("a.py", 1, 20, "body")]
    packet = pack_sources(chunks)
    res = validate_citations("See [S1] for details.", packet, tmp_path)
    assert res.valid_ids == ["S1"]
    assert res.invalid_ids == []
    assert "[S1]" in res.text


def test_unknown_id_stripped(tmp_path):
    _write(tmp_path, "a.py", 50)
    packet = pack_sources([Chunk("a.py", 1, 20, "body")])
    res = validate_citations("Bad [S9] ref.", packet, tmp_path)
    assert res.valid_ids == []
    assert res.invalid_ids == ["S9"]
    assert "[S9]" not in res.text


def test_line_range_out_of_bounds_stripped(tmp_path):
    _write(tmp_path, "a.py", 10)  # only 10 lines
    packet = pack_sources([Chunk("a.py", 1, 99, "body")])
    res = validate_citations("Out of range [S1].", packet, tmp_path)
    assert res.invalid_ids == ["S1"]
    assert "[S1]" not in res.text


def test_missing_file_stripped(tmp_path):
    packet = pack_sources([Chunk("ghost.py", 1, 5, "body")])
    res = validate_citations("Ghost [S1].", packet, tmp_path)
    assert res.invalid_ids == ["S1"]


def test_render_references(tmp_path):
    _write(tmp_path, "a.py", 50)
    packet = pack_sources([Chunk("a.py", 1, 20, "body")])
    out = render_references(["S1"], packet)
    assert "a.py:L1-L20" in out
