from serviceatlas.scan.chunker import Chunker


def test_chunk_line_numbers():
    content = "\n".join(f"line{i}" for i in range(1, 201))
    chunks = Chunker(chunk_lines=80, overlap=10).chunk("f.py", content)
    assert chunks[0].start_line == 1
    assert chunks[0].end_line == 80
    # overlap of 10 -> next chunk starts at 71
    assert chunks[1].start_line == 71
    assert chunks[-1].end_line == 200


def test_chunk_empty():
    assert Chunker().chunk("f.py", "") == []


def test_chunk_short_file():
    chunks = Chunker().chunk("f.py", "a\nb\nc")
    assert len(chunks) == 1
    assert chunks[0].start_line == 1
    assert chunks[0].end_line == 3
    assert chunks[0].content == "a\nb\nc"
