"""Planned-run manifest and dry-run summary. Nothing here touches a model client."""

from __future__ import annotations

import random
from collections import Counter

from multiagentfailbench.canonical import derive_seed, sha256_hex
from multiagentfailbench.config import ResolvedExperiment
from multiagentfailbench.schemas.common import FrozenModel


class PlannedRun(FrozenModel):
    run_id: str
    task_id: str
    condition_id: str
    repetition: int
    run_seed: int | None


class RunManifest(FrozenModel):
    experiment: str
    config_hash: str
    order_seed: int
    planned: tuple[PlannedRun, ...]  # in execution order


def run_id_for(config_hash: str, task_id: str, condition_id: str, repetition: int) -> str:
    return "run_" + sha256_hex(f"{config_hash}|{task_id}|{condition_id}|{repetition}")[:16]


def plan_runs(exp: ResolvedExperiment) -> RunManifest:
    cfg = exp.config
    planned: list[PlannedRun] = []
    for task in exp.tasks:
        for cond in cfg.conditions:
            for rep in range(cfg.repetitions):
                # The run seed depends on (task, repetition) only, not on the condition, so
                # conditions in the same (task, rep) cell get matched generation seeds.
                run_seed = (
                    derive_seed(cfg.sampling.seed, cfg.seed, task.task_id, rep)
                    if cfg.sampling.seed is not None
                    else None
                )
                planned.append(
                    PlannedRun(
                        run_id=run_id_for(exp.config_hash, task.task_id, cond.id, rep),
                        task_id=task.task_id,
                        condition_id=cond.id,
                        repetition=rep,
                        run_seed=run_seed,
                    )
                )
    ids = [p.run_id for p in planned]
    if len(ids) != len(set(ids)):
        raise RuntimeError("run_id collision in manifest")
    # Randomize execution order with a recorded seed so conditions are not confounded with time.
    random.Random(cfg.seed).shuffle(planned)
    return RunManifest(
        experiment=cfg.name,
        config_hash=exp.config_hash,
        order_seed=cfg.seed,
        planned=tuple(planned),
    )


def dry_run_summary(exp: ResolvedExperiment) -> dict:
    manifest = plan_runs(exp)
    cfg = exp.config
    agents_per_cond = {c.id: c.max_calls for c in cfg.conditions}
    est_calls = sum(agents_per_cond[p.condition_id] for p in manifest.planned)
    domain_of = {t.task_id: t.domain for t in exp.tasks}
    cond_by_id = {c.id: c for c in cfg.conditions}
    by_condition = Counter(p.condition_id for p in manifest.planned)
    by_domain = Counter(domain_of[p.task_id] for p in manifest.planned)
    wall_clock = None
    if cfg.estimate.seconds_per_call is not None:
        # Calls within a run are sequential; runs proceed max_concurrency at a time.
        wall_clock = {
            "label": "ESTIMATE (config.estimate.seconds_per_call assumption, not measured)",
            "seconds_per_call": cfg.estimate.seconds_per_call,
            "max_concurrency": cfg.max_concurrency,
            "hours": round(
                est_calls * cfg.estimate.seconds_per_call / cfg.max_concurrency / 3600, 2
            ),
        }
    return {
        "experiment": cfg.name,
        "config_hash": exp.config_hash,
        "draft": cfg.draft,
        "real_model_execution_authorized": not cfg.draft and not cfg.requires_execution_approval,
        "requires_execution_approval": cfg.requires_execution_approval,
        "prompt_set": cfg.prompt_set,
        "output_policy": cfg.output_policy,
        "tasks": len(exp.tasks),
        "conditions": [c.id for c in cfg.conditions],
        "repetitions": cfg.repetitions,
        "planned_runs": len(manifest.planned),
        "planned_runs_by_condition": dict(sorted(by_condition.items())),
        "planned_runs_by_domain": dict(sorted(by_domain.items())),
        "estimated_agent_calls_max": est_calls,
        # Final answer, plus the pre-verdict candidate in verifier conditions (D-023).
        "estimated_sandbox_executions_max": sum(
            1 + ("verifier" in cond_by_id[p.condition_id].agents)
            for p in manifest.planned
            if domain_of[p.task_id] == "code"
        ),
        "estimated_wall_clock": wall_clock,
        "estimated_tokens": {
            "label": "ESTIMATE (config.estimate assumptions, not measured)",
            "input": est_calls * cfg.estimate.input_tokens_per_call,
            "output": est_calls * cfg.estimate.output_tokens_per_call,
        },
        "model": {
            "backend": exp.model.backend,
            "model_id": exp.model.model_id,
            "model_revision": exp.model.model_revision,
            "endpoint_env_var": exp.model.base_url_env,
        },
        "output_dir": str(exp.namespace_dir),
    }
