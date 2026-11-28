"""Namespace audit: invariants from master plan §19.1 that are checkable in P1."""

from __future__ import annotations

import json
from collections import Counter
from pathlib import Path

from agentfailbench.canonical import canonical_json
from agentfailbench.config import ResolvedExperiment
from agentfailbench.experiments.manifest import RunManifest, plan_runs
from agentfailbench.experiments.runner import load_status
from agentfailbench.tracing.reader import TraceIntegrityError, read_trace


def audit_namespace(exp: ResolvedExperiment, write: bool = True) -> dict:
    ns: Path = exp.namespace_dir
    errors: list[str] = []
    manifest_path = ns / "run_manifest.json"
    if not manifest_path.exists():
        return {"ok": False, "errors": [f"no manifest at {manifest_path}"], "namespace": str(ns)}

    manifest = RunManifest.model_validate(json.loads(manifest_path.read_text(encoding="utf-8")))
    if canonical_json(manifest) != canonical_json(plan_runs(exp)):
        errors.append("stored manifest differs from the manifest the current config produces")
    if manifest.config_hash != exp.config_hash:
        errors.append("manifest config_hash mismatch")

    planned = {p.run_id: p for p in manifest.planned}
    traces = (
        {p.stem: p for p in (ns / "traces").glob("*.jsonl")} if (ns / "traces").exists() else {}
    )
    leftovers = list((ns / "traces").glob("*.tmp")) if (ns / "traces").exists() else []

    terminal = Counter()
    for run_id, path in traces.items():
        if run_id not in planned:
            errors.append(f"trace {run_id} not in manifest")
            continue
        try:
            tr = read_trace(path)
        except TraceIntegrityError as e:
            errors.append(f"trace {run_id}: {e}")
            continue
        if tr.run_id != run_id:
            errors.append(f"trace file {run_id} contains run {tr.run_id}")
        if tr.config_hash != exp.config_hash:
            errors.append(f"trace {run_id} has config_hash {tr.config_hash}")
        if tr.task_id != planned[run_id].task_id:
            errors.append(f"trace {run_id} task mismatch")
        if not tr.of_type("evaluation"):
            errors.append(f"trace {run_id} has no evaluation event")
        terminal[tr.termination().payload["reason"]] += 1

    status = load_status(ns)
    status_counts = Counter(r.run_id for r in status)
    dups = [r for r, c in status_counts.items() if c > 1]
    if dups:
        errors.append(f"duplicate run_status entries: {dups[:5]}")
    if set(status_counts) != set(traces):
        errors.append(
            f"run_status/trace mismatch: {len(set(status_counts) ^ set(traces))} run(s) differ"
        )
    if any(r.config_hash != exp.config_hash for r in status):
        errors.append("run_status contains a foreign config_hash")

    report = {
        "ok": not errors,
        "namespace": str(ns),
        "config_hash": exp.config_hash,
        "planned_runs": len(planned),
        "completed_runs": len(traces),
        "missing_runs": len(set(planned) - set(traces)),
        "complete": set(planned) == set(traces),
        "terminal_states": dict(terminal),
        "tmp_leftovers": [p.name for p in leftovers],
        "errors": errors,
    }
    if write:
        (ns / "audit_report.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    return report
