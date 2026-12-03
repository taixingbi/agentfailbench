"""Paper-portfolio invariants: every claim has one home paper and all cited evidence exists."""

from collections import Counter
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[2]
PORTFOLIO = ROOT / "papers" / "portfolio.yaml"
STATUSES = {"drafted", "assemblable", "needs_new_study", "design_only"}


def _load() -> dict:
    return yaml.safe_load(PORTFOLIO.read_text(encoding="utf-8"))


def test_each_claim_has_exactly_one_home() -> None:
    data = _load()
    homes = Counter(c for p in data["papers"] for c in p["home"])
    claims = set(data["claims"])
    assert set(homes) == claims, f"claims without a home: {claims - set(homes)}"
    dup = {c: n for c, n in homes.items() if n > 1}
    assert not dup, f"claims homed in more than one paper: {dup}"


def test_cited_claims_are_defined_and_not_self_homed() -> None:
    data = _load()
    claims = set(data["claims"])
    for p in data["papers"]:
        assert set(p["cites"]) <= claims, p["id"]
        assert not set(p["cites"]) & set(p["home"]), p["id"]


def test_paper_fields_valid() -> None:
    papers = _load()["papers"]
    ids = [p["id"] for p in papers]
    assert len(ids) == len(set(ids))
    for p in papers:
        assert p["status"] in STATUSES, p["id"]


def test_evidence_paths_exist() -> None:
    missing = [
        f"{p['id']}: {rel}"
        for p in _load()["papers"]
        for rel in [*p["evidence"], *p["figures"], *p["source_text"]]
        if not (ROOT / rel).is_file()
    ]
    assert not missing, "missing evidence files:\n" + "\n".join(missing)
