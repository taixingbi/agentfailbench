"""P12 runner helpers: tolerant-but-honest JSON extraction and agent-visible job guard."""

import importlib.util
import json
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
pytest.importorskip("botocore")
_spec = importlib.util.spec_from_file_location("p12_sv_run", ROOT / "scripts" / "p12_sv_run.py")
run = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(run)


def test_extract_strict():
    assert run.extract_json('{"selection": "1"}') == ('{"selection": "1"}', "strict")


def test_extract_fenced():
    txt, mode = run.extract_json('```json\n{"evidence": "x", "selection": "2"}\n```')
    assert mode == "extracted" and json.loads(txt)["selection"] == "2"


def test_extract_invalid_is_not_repaired():
    txt, mode = run.extract_json("I pick candidate 1")
    assert mode == "invalid" and txt == "I pick candidate 1"


def test_planned_jobs_are_agent_visible_only():
    for name in ("dev", "eval", "inj"):
        p = ROOT / "results" / "tables" / "p12" / f"jobs_{name}.jsonl"
        if not p.exists():
            pytest.skip("P12 job manifests are local-only (git-ignored)")
        for line in p.read_text().splitlines():
            j = json.loads(line)
            assert set(j) <= run.ALLOWED_JOB_KEYS
            blob = json.dumps(j).lower()
            for leak in ('"reference"', '"a_ok"', '"loc"', '"kind"', '"sev"', '"gold"'):
                assert leak not in blob
