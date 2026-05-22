"""Unit tests for vector_store — BM25 sparse vector determinism."""

import pytest
from app.rag.vector_store import build_sparse_vector


def test_build_sparse_vector_deterministic():
    """Same input must produce identical (indices, values) across two calls.

    Guards against regression to Python hash()-based tokenisation, which is
    randomised per-process via PYTHONHASHSEED and would break BM25 matching
    between ingest time and query time.
    """
    text = "Article 50 transparency obligation for providers"
    result_a = build_sparse_vector(text)
    result_b = build_sparse_vector(text)
    assert result_a == result_b, "build_sparse_vector must return identical results for the same input"


def test_build_sparse_vector_empty_string():
    """Empty string must return ([], []) — no division errors, no phantom tokens."""
    indices, values = build_sparse_vector("")
    assert indices == []
    assert values == []
