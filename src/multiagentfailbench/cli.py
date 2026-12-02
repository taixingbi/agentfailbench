from __future__ import annotations

import asyncio
import json
import os
import shutil
from pathlib import Path
from typing import Annotated

import httpx
import typer

from multiagentfailbench.config import ConfigError, load_experiment, load_model_config
from multiagentfailbench.experiments.audit import audit_namespace
from multiagentfailbench.experiments.environment import capture_environment
from multiagentfailbench.experiments.manifest import dry_run_summary, plan_runs
from multiagentfailbench.experiments.runner import ExperimentError, reevaluate, run_experiment

app = typer.Typer(no_args_is_help=True, add_completion=False, help="MultiAgentFailBench CLI")
manifest_app = typer.Typer(no_args_is_help=True, help="Experiment manifests")
experiment_app = typer.Typer(no_args_is_help=True, help="Run experiments")
app.add_typer(manifest_app, name="manifest")
app.add_typer(experiment_app, name="experiment")
datasets_app = typer.Typer(no_args_is_help=True, help="Dataset acquisition and preparation")
evaluators_app = typer.Typer(no_args_is_help=True, help="Evaluator validation")
app.add_typer(datasets_app, name="datasets")
app.add_typer(evaluators_app, name="evaluators")

ConfigOpt = Annotated[Path, typer.Option("--config", "-c", help="Experiment YAML")]
BackendOpt = Annotated[
    str | None, typer.Option("--backend", help="Override the model backend (only 'mock')")
]


def _echo(obj: object) -> None:
    typer.echo(json.dumps(obj, indent=2, default=str))


def _load(config: Path, backend: str | None):
    if backend not in (None, "mock"):
        raise typer.BadParameter("--backend supports only 'mock'")
    try:
        return load_experiment(config, backend_override=backend)  # type: ignore[arg-type]
    except ConfigError as e:
        typer.echo(f"CONFIG ERROR: {e}", err=True)
        raise typer.Exit(2) from None


@app.command()
def doctor(
    probe: Annotated[bool, typer.Option(help="GET /models on configured endpoints")] = False,
    models_dir: Path = Path("configs/models"),
) -> None:
    """Report the local environment and the status of model endpoints (values are not printed)."""
    env = capture_environment()
    env["tools"] = {t: bool(shutil.which(t)) for t in ("uv", "docker", "nvidia-smi", "git")}
    endpoints = []
    for p in sorted(models_dir.glob("*.yaml")):
        try:
            m = load_model_config(p)
        except ConfigError as e:
            endpoints.append({"config": str(p), "error": str(e)})
            continue
        if m.backend != "openai_compat":
            continue
        url = os.environ.get(m.base_url_env or "")
        entry: dict = {"config": str(p), "env_var": m.base_url_env, "set": bool(url)}
        if probe and url:
            try:
                r = httpx.get(url.rstrip("/") + "/models", timeout=10.0)
                r.raise_for_status()
                entry["served_models"] = [d.get("id") for d in r.json().get("data", [])]
            except Exception as e:  # noqa: BLE001 - diagnostic output only
                entry["probe_error"] = type(e).__name__
        endpoints.append(entry)
    env["endpoints"] = endpoints
    _echo(env)


@manifest_app.command("validate")
def manifest_validate(config: ConfigOpt, backend: BackendOpt = None) -> None:
    """Validate a config and print its hash and planned-run count."""
    exp = _load(config, backend)
    m = plan_runs(exp)
    _echo(
        {
            "valid": True,
            "config_hash": exp.config_hash,
            "planned_runs": len(m.planned),
            "namespace": str(exp.namespace_dir),
        }
    )


@experiment_app.command("run")
def experiment_run(
    config: ConfigOpt,
    backend: BackendOpt = None,
    dry_run: Annotated[bool, typer.Option("--dry-run", help="Plan only; no model calls")] = False,
    limit: Annotated[int | None, typer.Option(help="Execute at most N pending runs")] = None,
) -> None:
    """Run (or resume) an experiment. Completed runs are never re-executed."""
    exp = _load(config, backend)
    if dry_run:
        _echo(dry_run_summary(exp))
        return
    try:
        summary = asyncio.run(run_experiment(exp, limit=limit))
    except ExperimentError as e:
        typer.echo(f"EXPERIMENT ERROR: {e}", err=True)
        raise typer.Exit(1) from None
    _echo(summary.__dict__)


@experiment_app.command("resume")
def experiment_resume(config: ConfigOpt, backend: BackendOpt = None) -> None:
    """Execute only the runs that are missing from the namespace."""
    experiment_run(config=config, backend=backend, dry_run=False, limit=None)


@experiment_app.command("replay")
def experiment_replay(
    config: ConfigOpt,
    condition: Annotated[str, typer.Option("--condition", help="Chain condition to replay")],
    edge: Annotated[str, typer.Option("--edge", help="Edge to replay from, e.g. planner-executor")],
    reps: Annotated[int, typer.Option("--reps", min=1, help="Replays per source run")] = 1,
    backend: BackendOpt = None,
    limit: Annotated[int | None, typer.Option(help="Execute at most N pending replays")] = None,
) -> None:
    """Identity replay of every completed run of a condition from one edge (noise floor)."""
    from multiagentfailbench.experiments.replay import parse_edge, run_replays

    exp = _load(config, backend)
    try:
        summary = asyncio.run(
            run_replays(exp, condition, parse_edge(edge), replays_per_source=reps, limit=limit)
        )
    except (ExperimentError, ValueError) as e:
        typer.echo(f"REPLAY ERROR: {e}", err=True)
        raise typer.Exit(1) from None
    _echo(summary)


def _load_injection(config: Path, backend: str | None):
    from multiagentfailbench.experiments.injection import load_injection
    from multiagentfailbench.experiments.injection_v2 import is_v2_config, load_injection_v2

    if backend not in (None, "mock"):
        raise typer.BadParameter("--backend supports only 'mock'")
    loader = load_injection_v2 if is_v2_config(config) else load_injection
    try:
        return loader(config, backend)  # type: ignore[arg-type]
    except (ConfigError, ExperimentError, ValueError) as e:
        typer.echo(f"INJECTION CONFIG ERROR: {e}", err=True)
        raise typer.Exit(2) from None


@experiment_app.command("inject")
def experiment_inject(
    config: Annotated[Path, typer.Option("--config", "-c", help="Injection YAML")],
    backend: BackendOpt = None,
    dry_run: Annotated[
        bool, typer.Option("--dry-run", help="Plan + estimates only; no model calls")
    ] = False,
    limit: Annotated[int | None, typer.Option(help="Execute at most N pending branches")] = None,
) -> None:
    """Fault-injection branches over frozen source traces (protocol v1 or v2, from the config)."""
    from multiagentfailbench.experiments.injection import run_injection
    from multiagentfailbench.experiments.injection_v2 import is_v2_config, run_injection_v2

    v2 = is_v2_config(config)
    inj, src, model = _load_injection(config, backend)
    run = run_injection_v2 if v2 else run_injection
    try:
        summary = asyncio.run(run(inj, src, model, limit=limit, dry=dry_run))
    except ExperimentError as e:
        typer.echo(f"INJECTION ERROR: {e}", err=True)
        raise typer.Exit(1) from None
    _echo(summary)


@experiment_app.command("inject-audit")
def experiment_inject_audit(
    config: Annotated[Path, typer.Option("--config", "-c", help="Injection YAML")],
    backend: BackendOpt = None,
) -> None:
    """Lineage, immutability, determinism and label-isolation audit of an injection namespace."""
    from multiagentfailbench.canonical import canonical_json
    from multiagentfailbench.experiments.injection import audit_injection
    from multiagentfailbench.experiments.injection_v2 import audit_injection_v2, is_v2_config

    inj, src, _ = _load_injection(config, backend)
    report = (audit_injection_v2 if is_v2_config(config) else audit_injection)(inj, src)
    (inj.namespace_dir / "audit_report.json").write_text(canonical_json(report), encoding="utf-8")
    _echo(report)
    if not report["ok"]:
        raise typer.Exit(1)


@experiment_app.command("reevaluate")
def experiment_reevaluate(config: ConfigOpt, backend: BackendOpt = None) -> None:
    """Score runs that hit an evaluator infrastructure error. Traces are never modified."""
    exp = _load(config, backend)
    try:
        summary = asyncio.run(reevaluate(exp))
    except ExperimentError as e:
        typer.echo(f"EXPERIMENT ERROR: {e}", err=True)
        raise typer.Exit(1) from None
    _echo(summary)
    if summary["still_failing"]:
        raise typer.Exit(1)


@experiment_app.command("metrics")
def experiment_metrics(
    config: ConfigOpt,
    backend: BackendOpt = None,
    qualify_condition: Annotated[
        str | None, typer.Option(help="Condition defining the clean-qualified subset")
    ] = None,
    subset: Annotated[
        str | None, typer.Option(help="Only tasks of this subset of --subset-manifest")
    ] = None,
    subset_manifest: Annotated[Path, typer.Option(help="Task-subsets manifest")] = Path(
        "data/manifests/pilot_prompt_dev_split.json"
    ),
) -> None:
    """Write metrics.json and evaluation_results.parquet into the namespace."""
    from multiagentfailbench.experiments.metrics import compute_metrics

    exp = _load(config, backend)
    try:
        report = compute_metrics(
            exp,
            qualify_condition=qualify_condition,
            task_subset=(subset_manifest, subset) if subset else None,
        )
    except ValueError as e:
        typer.echo(f"METRICS ERROR: {e}", err=True)
        raise typer.Exit(2) from None
    _echo(report)


@experiment_app.command("output-format")
def experiment_output_format(config: ConfigOpt, backend: BackendOpt = None) -> None:
    """Per-call parse / schema / empty / truncation rates from the traces (output_format.json)."""
    from multiagentfailbench.experiments.output_format import output_format_report

    exp = _load(config, backend)
    _echo(output_format_report(exp))


@app.command()
def audit(config: ConfigOpt, backend: BackendOpt = None) -> None:
    """Check a namespace's integrity invariants and write audit_report.json."""
    exp = _load(config, backend)
    report = audit_namespace(exp)
    _echo(report)
    if not report["ok"]:
        raise typer.Exit(1)


DatasetOpt = Annotated[str | None, typer.Option("--dataset", "-d", help="One dataset only")]


def _names(dataset: str | None, controlled_only: bool = False) -> list[str]:
    from multiagentfailbench.datasets.sources import list_sources

    names = [s.name for s in list_sources() if not controlled_only or s.role == "controlled"]
    if dataset is not None:
        if dataset not in names:
            raise typer.BadParameter(f"unknown dataset {dataset!r}; known: {names}")
        return [dataset]
    return names


@datasets_app.command("fetch")
def datasets_fetch(dataset: DatasetOpt = None) -> None:
    """Download pinned raw files into data/raw/ and verify sha256 (network)."""
    from multiagentfailbench.datasets.sources import fetch, load_source

    _echo({n: fetch(load_source(n)) for n in _names(dataset)})


@datasets_app.command("verify")
def datasets_verify(dataset: DatasetOpt = None) -> None:
    """Verify raw files against pinned checksums (offline)."""
    from multiagentfailbench.datasets.sources import load_source, verify_raw

    _echo({n: verify_raw(load_source(n)) for n in _names(dataset)})


@datasets_app.command("inspect")
def datasets_inspect(dataset: Annotated[str, typer.Option("--dataset", "-d")]) -> None:
    """Show provenance and, if normalized, the normalization report."""
    from multiagentfailbench.datasets.prepare import NORMALIZED_ROOT
    from multiagentfailbench.datasets.sources import load_source

    out: dict = {"source": load_source(dataset).model_dump(mode="json")}
    rp = NORMALIZED_ROOT / dataset / "report.json"
    if rp.exists():
        report = json.loads(rp.read_text())
        report.pop("excluded_task_ids", None)
        out["normalization"] = report
    _echo(out)


@datasets_app.command("normalize")
def datasets_normalize(dataset: DatasetOpt = None) -> None:
    """Normalize raw records into Task / Reference files (data/normalized/)."""
    from multiagentfailbench.datasets.prepare import normalize

    reports = {n: normalize(n) for n in _names(dataset, controlled_only=True)}
    for r in reports.values():
        r.pop("excluded_task_ids", None)
    _echo(reports)


@datasets_app.command("sample")
def datasets_sample(seed: Annotated[int, typer.Option(help="Sampling seed")] = 42) -> None:
    """Deterministic pilot / main-candidate selection; writes data/manifests/*.json."""
    from multiagentfailbench.datasets.prepare import sample

    m = sample(seed=seed)
    _echo(
        {
            k: {
                "total": v["total"],
                "per_dataset": {d: e["n_selected"] for d, e in v["datasets"].items()},
            }
            for k, v in m.items()
        }
    )


@datasets_app.command("build-split")
def datasets_build_split(
    split: Annotated[str, typer.Option(help="pilot | main_candidate")],
) -> None:
    """Materialize a split's tasks/references files from its manifest (checksum-verified)."""
    from multiagentfailbench.datasets.prepare import build_split

    _echo(build_split(split))


@datasets_app.command("prompt-dev-split")
def datasets_prompt_dev_split(
    seed: Annotated[int, typer.Option(help="Split seed")] = 42,
) -> None:
    """Split the pilot into prompt-dev / held-out subsets (writes a committed manifest)."""
    from multiagentfailbench.datasets.prepare import prompt_dev_split

    _echo(prompt_dev_split(seed=seed)["per_dataset"])


@datasets_app.command("mast-summary")
def datasets_mast_summary(
    out: Path = Path("results/tables/mast_summary.json"),
) -> None:
    """Observational MAST statistics (descriptive only)."""
    from multiagentfailbench.observational.mast import summarize

    s = summarize()
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(s, indent=2, sort_keys=True) + "\n")
    _echo({"written": str(out), "traces": s["full_dataset"]["traces"]})


@evaluators_app.command("validate-humaneval")
def evaluators_validate_humaneval(
    workers: Annotated[int, typer.Option(help="Parallel sandbox runs")] = 4,
    out: Path = Path("results/tables/humaneval_reference_validation.json"),
) -> None:
    """Run every canonical solution (positive control) and a 'pass' stub (negative control)
    through the sandbox. Needs Docker; executes only reference code."""
    from multiagentfailbench.evaluators.validation import validate_humaneval

    report = validate_humaneval(workers=workers)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(report, indent=2, sort_keys=True) + "\n")
    _echo({k: v for k, v in report.items() if k != "per_task"})
    if report["canonical"]["passed"] != report["n_tasks"]:
        raise typer.Exit(1)


if __name__ == "__main__":
    app()
