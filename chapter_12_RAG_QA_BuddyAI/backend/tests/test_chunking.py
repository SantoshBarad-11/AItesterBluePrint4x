"""Chunking rules: the boundaries that decide retrieval quality."""

from __future__ import annotations

from app.chunkers import markdown_sections, window_text
from app.schema import Chunk


def test_empty_text_produces_no_windows():
    assert window_text("", 100, 20) == []
    assert window_text("   \n  ", 100, 20) == []


def test_short_text_is_one_window():
    windows = window_text("A short paragraph.", 100, 20)
    assert len(windows) == 1
    assert windows[0].text == "A short paragraph."


def test_windows_respect_the_size_budget_and_overlap():
    text = "\n\n".join(f"Sentence number {index} about the login page." for index in range(40))
    windows = window_text(text, 300, 60)
    assert len(windows) > 1
    assert all(len(window.text) <= 300 for window in windows)
    # Consecutive windows must overlap, or a phrase spanning the boundary becomes
    # unreachable by any single chunk.
    for first, second in zip(windows, windows[1:]):
        assert second.start < first.end


def test_overlap_larger_than_size_still_makes_progress():
    """A misconfigured overlap must not spin forever."""
    windows = window_text("x" * 5000, 100, 500)
    assert 1 < len(windows) < 200


def test_markdown_sections_carry_the_heading_path():
    markdown = """# Handbook

Intro text.

## 4. Flaky test policy

A test is flaky when it fails then passes on retry.

### 4.1 Quarantine

Two flaky builds in 7 days quarantine the test.
"""
    sections = dict(markdown_sections(markdown))
    assert "Handbook > 4. Flaky test policy" in sections
    assert "Handbook > 4. Flaky test policy > 4.1 Quarantine" in sections
    assert "fails then passes on retry" in sections["Handbook > 4. Flaky test policy"]


def test_chunk_id_is_stable_and_content_sensitive():
    metadata = {"source_type": "code", "doc_id": "repo/A.java", "chunk_index": 1}
    first = Chunk(text="void login() {}", metadata=dict(metadata))
    same = Chunk(text="void login() {}", metadata=dict(metadata))
    different = Chunk(text="void logout() {}", metadata=dict(metadata))
    assert first.id == same.id
    assert first.id != different.id


def test_chunk_id_is_a_valid_uuid_because_qdrant_requires_it():
    import uuid

    chunk = Chunk(text="anything", metadata={"source_type": "prd", "doc_id": "x", "chunk_index": 0})
    assert str(uuid.UUID(chunk.id)) == chunk.id


def test_metadata_is_measured_and_flattened():
    chunk = Chunk(text="hello world", metadata={"labels": ["a", "b"], "ticket_key": "QAB-1"})
    assert chunk.metadata["labels"] == ["a", "b"]
    assert chunk.metadata["char_count"] == 11
    assert chunk.metadata["token_estimate"] >= 1
    assert chunk.metadata["content_hash"]
