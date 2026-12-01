"""Namespace audit: invariants from master plan §19.1 that are checkable in P1."""

from __future__ import annotations

import json
from collections import Counter
from pathlib import Path

from multiagentfailbench.canonical import canonical_json, file_sha256
from multiagentfailbench.config import ResolvedExperiment
from multiagentfailbench.experiments.manifest import RunManifest, plan_runs
from multiagentfailbench.experiments.replay import audit_replay_set
from multiagentfailbench.experiments.runner import effective_results, load_status
from multiagentfailbench.tracing.reader import TraceIntegrityError, read_trace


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
    versions = Counter()
    heads: dict[str, str | None] = {}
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
        versions[tr.schema_version] += 1
        heads[run_id] = tr.head_hash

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
    for r in status:  # completed-run checksums recorded at commit time (P2+ runs)
        if r.run_id not in traces:
            continue
        if r.trace_sha256 is not None and r.trace_sha256 != file_sha256(traces[r.run_id]):
            errors.append(f"trace {r.run_id}: file checksum differs from run_status")
        if r.trace_head_hash is not None and r.trace_head_hash != heads.get(r.run_id):
            errors.append(f"trace {r.run_id}: head hash differs from run_status")

    checksum_errors = verify_checksum_file(ns)
    errors.extend(checksum_errors)

    replay_reports = []
    for set_dir in sorted(p for p in (ns / "replays").glob("*") if p.is_dir()):
        rep, rep_errors = audit_replay_set(exp, set_dir)
        replay_reports.append(rep)
        errors.extend(rep_errors)
    unscored = sum(1 for r in effective_results(ns) if r.evaluation_error)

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
        "trace_schema_versions": dict(versions),
        "unscored_runs": unscored,
        "replay_sets": replay_reports,
        "integrity_note": (
            "hashes detect accidental corruption and edits that do not "
            "recompute hashes; they do not prove authenticity"
        ),
        "errors": errors,
    }
    if write:
        (ns / "audit_report.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
        if not errors:
            write_checksum_file(ns)
    return report


CHECKSUM_FILE = "checksums.sha256"
_TRACKED = ("run_manifest.json", "config.json", "run_status.jsonl")


def _tracked_files(ns: Path) -> list[Path]:
    files = [ns / f for f in _TRACKED if (ns / f).exists()]
    files += sorted((ns / "traces").glob("*.jsonl")) if (ns / "traces").exists() else []
    return files


def verify_checksum_file(ns: Path) -> list[str]:
    """Files recorded in an earlier audit must be unchanged (append-only files may grow)."""
    path = ns / CHECKSUM_FILE
    if not path.exists():
        return []
    errors = []
    for line in path.read_text(encoding="utf-8").splitlines():
        digest, rel = line.split("  ", 1)
        f = ns / rel
        if rel == "run_status.jsonl":
            continue  # append-only; covered per run via trace_sha256
        if not f.exists():
            errors.append(f"{rel} recorded in {CHECKSUM_FILE} is missing")
        elif file_sha256(f).split(":", 1)[1] != digest:
            errors.append(f"{rel} changed since it was recorded in {CHECKSUM_FILE}")
    return errors


def write_checksum_file(ns: Path) -> None:
    lines = [
        f"{file_sha256(f).split(':', 1)[1]}  {f.relative_to(ns).as_posix()}"
        for f in _tracked_files(ns)
    ]
    (ns / CHECKSUM_FILE).write_text("\n".join(lines) + "\n", encoding="utf-8")
