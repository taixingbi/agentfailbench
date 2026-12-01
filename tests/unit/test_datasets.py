"""Provenance configs, checksum-verified fetch, and adapters on synthetic raw files."""

import gzip
import hashlib
import json

import httpx
import pytest
import respx

from multiagentfailbench.datasets.adapters import (
    ADAPTERS,
    HOTPOT_MAX_INPUT_CHARS,
    render_hotpot_input,
)
from multiagentfailbench.datasets.sources import (
    ChecksumError,
    DatasetSource,
    fetch,
    list_sources,
    verify_raw,
)
from multiagentfailbench.schemas import Task


def test_every_source_has_complete_provenance():
    sources = {s.name: s for s in list_sources()}
    assert set(sources) == {"gsm8k", "humaneval", "hotpotqa", "mast"}
    for s in sources.values():
        assert s.license and s.license_evidence and s.official_source and s.paper
        assert len(s.revision.value) == 40  # exact commit / HF revision, never a branch
        assert s.downloaded_at and s.original_count > 0
        for f in s.all_files():
            assert s.revision.value in f.url or (
                s.taxonomy_files and s.taxonomy_files.revision.value in f.url
            ), f"{f.url} is not pinned to a revision"
        if s.role == "controlled":
            assert s.evaluation_split in s.available_splits
            assert s.available_splits[s.evaluation_split] == s.original_count
    assert sources["mast"].role == "observational"


def _source(tmp_name="toy", content=b"hello\n") -> DatasetSource:
    return DatasetSource.model_validate(
        {
            "name": tmp_name,
            "title": "t",
            "role": "controlled",
            "official_source": "x",
            "paper": "p",
            "license": "MIT",
            "license_evidence": "e",
            "revision": {"kind": "git_commit", "value": "a" * 40},
            "files": [
                {
                    "url": f"https://example.test/{'a' * 40}/f.txt",
                    "path": "f.txt",
                    "sha256": hashlib.sha256(content).hexdigest(),
                    "size": len(content),
                }
            ],
            "available_splits": {"test": 1},
            "evaluation_split": "test",
            "original_count": 1,
            "downloaded_at": "2026-11-28",
        }
    )


@respx.mock
def test_fetch_verifies_checksum_and_keeps_verified_files(tmp_path):
    src = _source()
    route = respx.get(src.files[0].url).mock(return_value=httpx.Response(200, content=b"hello\n"))
    assert fetch(src, tmp_path)["f.txt"] == "downloaded"
    assert fetch(src, tmp_path)["f.txt"] == "ok"
    assert route.call_count == 1  # second call verified, did not re-download


@respx.mock
def test_fetch_rejects_wrong_bytes_and_leaves_nothing(tmp_path):
    src = _source()
    respx.get(src.files[0].url).mock(return_value=httpx.Response(200, content=b"tampered\n"))
    with pytest.raises(ChecksumError):
        fetch(src, tmp_path)
    assert not any((tmp_path / "toy").glob("*"))


def test_verify_detects_local_corruption(tmp_path):
    src = _source()
    (tmp_path / "toy").mkdir()
    (tmp_path / "toy" / "f.txt").write_bytes(b"corrupt\n")
    with pytest.raises(ChecksumError):
        verify_raw(src, tmp_path)


def _write_raw(tmp_path):
    (tmp_path / "gsm8k").mkdir()
    (tmp_path / "gsm8k" / "test.jsonl").write_text(
        json.dumps(
            {
                "question": "Tom has 3 apples and buys 4. How many?",
                "answer": "He has 3+4=<<3+4=7>>7 apples.\n#### 7",
            }
        )
        + "\n"
        + json.dumps({"question": "Q2?", "answer": "Work...\n#### 1,000"})
        + "\n"
    )
    (tmp_path / "humaneval").mkdir()
    with gzip.open(tmp_path / "humaneval" / "HumanEval.jsonl.gz", "wt") as f:
        f.write(
            json.dumps(
                {
                    "task_id": "HumanEval/7",
                    "entry_point": "add",
                    "prompt": 'def add(a, b):\n    """Return a + b."""\n',
                    "canonical_solution": "    return a + b\n",
                    "test": "def check(candidate):\n    assert candidate(1, 2) == 3\n",
                }
            )
            + "\n"
        )
    import pyarrow as pa
    import pyarrow.parquet as pq

    (tmp_path / "hotpotqa").mkdir()
    row = {
        "id": "5a8b57f25542995d1e6f1371",
        "question": "Same nationality?",
        "answer": "yes",
        "type": "comparison",
        "level": "hard",
        "supporting_facts": {"title": ["A"], "sent_id": [0]},
        "context": {"title": ["A", "B"], "sentences": [["A is X.", " A2."], ["B is X."]]},
    }
    pq.write_table(
        pa.Table.from_pylist([row]), tmp_path / "hotpotqa" / "validation-00000-of-00001.parquet"
    )


def test_adapters_on_synthetic_raw(tmp_path, monkeypatch):
    from multiagentfailbench.datasets.sources import load_source

    _write_raw(tmp_path)
    g = list(ADAPTERS["gsm8k"].records(load_source("gsm8k"), tmp_path))
    assert [r.task.task_id for r in g] == ["gsm8k_test_000000", "gsm8k_test_000001"]
    assert g[0].reference.answer == "7" and g[1].reference.answer == "1,000"
    assert "<<" not in g[0].task.input and "####" not in g[0].task.input
    assert g[0].task.evaluator_type == "numeric_exact_match"

    h = list(ADAPTERS["humaneval"].records(load_source("humaneval"), tmp_path))
    t, r = h[0].task, h[0].reference
    assert t.task_id == "humaneval_test_000007" and t.metadata["source_id"] == "HumanEval/7"
    assert "check(" not in t.input and "return a + b" not in t.input
    assert r.tests and r.extra["canonical_solution"]

    q = list(ADAPTERS["hotpotqa"].records(load_source("hotpotqa"), tmp_path))
    t, r = q[0].task, q[0].reference
    assert t.task_id == "hotpotqa_validation_5a8b57f25542995d1e6f1371"
    assert (
        t.input == "Question: Same nationality?\n\nContext:\n[1] A\nA is X. A2.\n\n[2] B\nB is X."
    )
    assert r.supporting_facts == (("A", 0),) and r.answer == "yes"
    assert "support" not in t.input.lower()


def test_task_metadata_carries_no_answer_fields(tmp_path):
    _write_raw(tmp_path)
    from multiagentfailbench.datasets.sources import load_source

    forbidden = {"answer", "tests", "test", "canonical_solution", "supporting_facts", "rationale"}
    for name in ("gsm8k", "humaneval", "hotpotqa"):
        for rec in ADAPTERS[name].records(load_source(name), tmp_path):
            assert not forbidden & set(rec.task.metadata)
            assert set(Task.model_fields) >= set(rec.task.model_dump())


def test_hotpot_render_is_order_preserving_and_unmarked():
    text = render_hotpot_input("q?", ["T2", "T1"], [["b."], ["a."]])
    assert text.index("[1] T2") < text.index("[2] T1")
    assert HOTPOT_MAX_INPUT_CHARS == 12_000  # frozen (D-012); change = new adapter version
