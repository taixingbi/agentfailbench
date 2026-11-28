from __future__ import annotations

import asyncio
import json
import os
import shutil
from pathlib import Path
from typing import Annotated

import httpx
import typer

from agentfailbench.config import ConfigError, load_experiment, load_model_config
from agentfailbench.experiments.audit import audit_namespace
from agentfailbench.experiments.environment import capture_environment
from agentfailbench.experiments.manifest import dry_run_summary, plan_runs
from agentfailbench.experiments.runner import ExperimentError, run_experiment

app = typer.Typer(no_args_is_help=True, add_completion=False, help="AgentFailBench CLI")
manifest_app = typer.Typer(no_args_is_help=True, help="Experiment manifests")
experiment_app = typer.Typer(no_args_is_help=True, help="Run experiments")
app.add_typer(manifest_app, name="manifest")
app.add_typer(experiment_app, name="experiment")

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


@app.command()
def audit(config: ConfigOpt, backend: BackendOpt = None) -> None:
    """Check a namespace's integrity invariants and write audit_report.json."""
    exp = _load(config, backend)
    report = audit_namespace(exp)
    _echo(report)
    if not report["ok"]:
        raise typer.Exit(1)


if __name__ == "__main__":
    app()
