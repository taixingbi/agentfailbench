"""Normalization, deterministic sampling, and manifest/split generation.

Layout:
  data/normalized/<ds>/tasks.jsonl        agent-visible Tasks (all records, canonical JSON)
  data/normalized/<ds>/references.jsonl   hidden References (same order)
  data/normalized/<ds>/report.json        counts, exclusions, checksums
  data/manifests/{pilot,main_candidate}_manifest.json   selected task IDs + provenance (committed)
  data/{pilot,main}/{tasks,references}.jsonl            materialized splits (git-ignored)

Every output is byte-deterministic for a given set of pinned raw files and code version.
"""

from __future__ import annotations

import json
import random
from pathlib import Path

from agentfailbench.canonical import canonical_json, derive_seed, sha256_hex
from agentfailbench.datasets.adapters import ADAPTERS
from agentfailbench.datasets.sources import RAW_ROOT, load_source, sha256_file, verify_raw
from agentfailbench.schemas.task import Reference, Task

NORMALIZED_ROOT = Path("data/normalized")
MANIFEST_DIR = Path("data/manifests")
SAMPLING_VERSION = "p2-sampling-v1"
CONTROLLED = ("gsm8k", "humaneval", "hotpotqa")
TARGETS = {"pilot": 20, "main_candidate": 100}
SPLIT_DIRS = {"pilot": Path("data/pilot"), "main_candidate": Path("data/main")}


def _write_jsonl(path: Path, rows: list) -> str:
    path.parent.mkdir(parents=True, exist_ok=True)
    text = "".join(canonical_json(r) + "\n" for r in rows)
    path.write_text(text, encoding="utf-8")
    return "sha256:" + sha256_hex(text)


def normalize(name: str, raw_root: Path = RAW_ROOT, out_root: Path = NORMALIZED_ROOT) -> dict:
    source = load_source(name)
    status = verify_raw(source, raw_root)
    if any(v != "ok" for v in status.values()):
        raise FileNotFoundError(f"{name}: raw files missing {status}; run `datasets fetch`")
    adapter = ADAPTERS[name]
    recs = list(adapter.records(source, raw_root))
    ids = [r.task.task_id for r in recs]
    if len(ids) != len(set(ids)):
        raise ValueError(f"{name}: duplicate task IDs")
    if len(recs) != source.original_count:
        raise ValueError(
            f"{name}: {len(recs)} records != pinned original_count {source.original_count}"
        )
    d = out_root / name
    tasks_sha = _write_jsonl(d / "tasks.jsonl", [r.task for r in recs])
    refs_sha = _write_jsonl(d / "references.jsonl", [r.reference for r in recs])
    exclusions: dict[str, int] = {}
    for r in recs:
        if not r.eligible:
            exclusions[r.exclusion_reason] = exclusions.get(r.exclusion_reason, 0) + 1
    report = {
        "dataset": name,
        "adapter_version": adapter.adapter_version,
        "revision": source.revision.model_dump(),
        "raw_sha256": {f.path: f.sha256 for f in source.files},
        "records": len(recs),
        "eligible": sum(r.eligible for r in recs),
        "exclusions": exclusions,
        "excluded_task_ids": sorted(r.task.task_id for r in recs if not r.eligible),
        "eligible_task_ids_sha256": "sha256:"
        + sha256_hex("\n".join(sorted(r.task.task_id for r in recs if r.eligible))),
        "normalized_tasks_sha256": tasks_sha,
        "normalized_references_sha256": refs_sha,
    }
    (d / "report.json").write_text(json.dumps(report, indent=2, sort_keys=True) + "\n")
    return report


def _load_report(name: str, out_root: Path) -> dict:
    return json.loads((out_root / name / "report.json").read_text())


def _eligible_ids(name: str, out_root: Path) -> list[str]:
    report = _load_report(name, out_root)
    excluded = set(report["excluded_task_ids"])
    ids = sorted(
        t.task_id for t in _read_tasks(out_root / name / "tasks.jsonl") if t.task_id not in excluded
    )
    if "sha256:" + sha256_hex("\n".join(ids)) != report["eligible_task_ids_sha256"]:
        raise ValueError(f"{name}: eligible IDs do not match the normalization report")
    return ids


def _read_tasks(path: Path) -> list[Task]:
    with open(path, encoding="utf-8") as f:
        return [Task.model_validate(json.loads(ln)) for ln in f if ln.strip()]


def _read_refs(path: Path) -> list[Reference]:
    with open(path, encoding="utf-8") as f:
        return [Reference.model_validate(json.loads(ln)) for ln in f if ln.strip()]


def sample(
    seed: int = 42, out_root: Path = NORMALIZED_ROOT, manifest_dir: Path = MANIFEST_DIR
) -> dict[str, dict]:
    """Seeded selection per dataset: sort eligible IDs, seeded shuffle, first 20 = pilot,
    next 100 = main candidate. Disjoint by construction; independent of any model outcome."""
    per_split: dict[str, dict] = {s: {} for s in TARGETS}
    for name in CONTROLLED:
        ids = _eligible_ids(name, out_root)
        need = sum(TARGETS.values())
        if len(ids) < need:
            raise ValueError(f"{name}: only {len(ids)} eligible, need {need}")
        rng = random.Random(derive_seed(seed, name, SAMPLING_VERSION))
        order = rng.sample(ids, k=need)
        report = _load_report(name, out_root)
        source = load_source(name)
        start = 0
        for split, k in TARGETS.items():
            chosen = order[start : start + k]
            start += k
            per_split[split][name] = {
                "source": source.official_source,
                "license": source.license,
                "revision": source.revision.model_dump(),
                "raw_sha256": report["raw_sha256"],
                "adapter_version": report["adapter_version"],
                "normalized_tasks_sha256": report["normalized_tasks_sha256"],
                "normalized_references_sha256": report["normalized_references_sha256"],
                "eligible_count": len(ids),
                "excluded": report["exclusions"],
                "n_selected": len(chosen),
                "task_ids": sorted(chosen),
            }
    manifests = {}
    for split, datasets in per_split.items():
        m = {
            "manifest_version": "1",
            "split": split,
            "status": (
                "development (pilot)"
                if split == "pilot"
                else "CANDIDATE - not frozen; the main research manifest is frozen in P6"
            ),
            "sampling": {
                "seed": seed,
                "procedure_version": SAMPLING_VERSION,
                "procedure": (
                    "per dataset: sort eligible task_ids; "
                    "rng = random.Random(derive_seed(seed, dataset, procedure_version)); "
                    "order = rng.sample(ids, 120); pilot = order[:20]; "
                    "main_candidate = order[20:120]"
                ),
                "outcome_independent": True,
            },
            "datasets": datasets,
            "total": sum(d["n_selected"] for d in datasets.values()),
        }
        manifest_dir.mkdir(parents=True, exist_ok=True)
        (manifest_dir / f"{split}_manifest.json").write_text(
            json.dumps(m, indent=2, sort_keys=True) + "\n"
        )
        manifests[split] = m
    return manifests


def build_split(
    split: str, out_root: Path = NORMALIZED_ROOT, manifest_dir: Path = MANIFEST_DIR
) -> dict:
    """Materialize a split's combined tasks/references files from its manifest."""
    m = json.loads((manifest_dir / f"{split}_manifest.json").read_text())
    tasks: list[Task] = []
    refs: list[Reference] = []
    for name in CONTROLLED:
        entry = m["datasets"][name]
        tpath, rpath = out_root / name / "tasks.jsonl", out_root / name / "references.jsonl"
        if "sha256:" + sha256_file(tpath) != entry["normalized_tasks_sha256"]:
            raise ValueError(f"{name}: normalized tasks differ from manifest checksum")
        if "sha256:" + sha256_file(rpath) != entry["normalized_references_sha256"]:
            raise ValueError(f"{name}: normalized references differ from manifest checksum")
        wanted = set(entry["task_ids"])
        ts = {t.task_id: t for t in _read_tasks(tpath) if t.task_id in wanted}
        rs = {r.reference_id: r for r in _read_refs(rpath)}
        for tid in entry["task_ids"]:
            tasks.append(ts[tid])
            refs.append(rs[ts[tid].reference_id])
    d = SPLIT_DIRS[split]
    return {
        "split": split,
        "tasks": len(tasks),
        "tasks_sha256": _write_jsonl(d / "tasks.jsonl", tasks),
        "references_sha256": _write_jsonl(d / "references.jsonl", refs),
        "dir": str(d),
    }
