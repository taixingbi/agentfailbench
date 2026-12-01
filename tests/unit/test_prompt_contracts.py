"""Prompt-contract tests (O12): offline, structural only. They say nothing about effectiveness."""

import json
import re
from pathlib import Path
from typing import get_args

import pytest

from multiagentfailbench.agents.base import (
    _OUTPUT_MODELS,
    ANSWER_FORMAT_SLOT,
    OUTPUT_KEY_ORDER,
    PROMPT_SETS,
    AgentSpec,
    ParseFailure,
    default_agents,
)
from multiagentfailbench.canonical import canonical_json, sha256_hex
from multiagentfailbench.schemas.message import Message, PlanContent
from multiagentfailbench.schemas.task import Domain, Task

V1 = "v1-draft.1"
PROMPTS_DIR = Path("src/multiagentfailbench/agents/prompts")
V1_SPECS = list(PROMPT_SETS[V1].specs.items())
DOMAINS = get_args(Domain)

# P1/P2 prompt hashes. They pin v0 and therefore every existing namespace.
V0_HASHES = {
    "planner": "planner_v0.txt",
    "executor": "executor_v0.txt",
    "verifier": "verifier_v0.txt",
    "single": "single_v0.txt",
}


def _task(domain: str, text: str = "What is 2 + 2?", tid: str = "fixture_000001") -> Task:
    return Task(
        task_id=tid,
        dataset="fixture",
        dataset_revision="v0",
        domain=domain,
        split="test",
        input=text,
        evaluator_type="exact_match",
        reference_id=f"ref_{tid}",
    )


def _schema_keys(spec: AgentSpec) -> set[str]:
    return set(_OUTPUT_MODELS[spec.output_type].model_fields) - {"kind"}


def test_v1_draft_is_labelled_unqualified_and_v0_is_default():
    assert PROMPT_SETS[V1].status == "unqualified"
    assert PROMPT_SETS["v0"].status == "skeleton"
    assert default_agents() == default_agents("v0")
    assert PROMPT_SETS["v1-draft.2"].status == "unqualified"
    # v1 exists only as the G07-B02 promotion of v1-draft.2 (D-035); unknown sets still fail.
    assert PROMPT_SETS["v1"].status == "qualified"
    with pytest.raises(KeyError):
        default_agents("v2")


def test_v0_prompt_hashes_unchanged():
    import hashlib

    for role, fname in V0_HASHES.items():
        expected = hashlib.sha256((PROMPTS_DIR / fname).read_bytes()).hexdigest()
        assert default_agents("v0")[role].prompt_hash == f"sha256:{expected}"


def test_visibility_protocol_identical_across_sets():
    v0, v1 = default_agents("v0"), default_agents(V1)
    for role in v0:
        assert v1[role].visible_message_types == v0[role].visible_message_types
        assert v1[role].output_type == v0[role].output_type
    assert PROMPT_SETS[V1].specs["self_refine"].visible_message_types == ("candidate",)


@pytest.mark.parametrize(("key", "spec"), V1_SPECS)
def test_template_names_every_output_key_in_contract_order(key, spec):
    t = spec.prompt_template
    order = OUTPUT_KEY_ORDER[spec.output_type]
    assert set(order) == _schema_keys(spec)
    positions = [t.index(f'"{k}":') for k in order]
    assert positions == sorted(positions), f"{key}: keys not in contract order"
    assert "exactly one JSON object" in t
    assert "{" not in t.replace("{}", ""), "templates must not contain format-string braces"


@pytest.mark.parametrize(("key", "spec"), V1_SPECS)
def test_answer_format_slot_filled_for_every_domain(key, spec):
    has_slot = ANSWER_FORMAT_SLOT in spec.prompt_template
    assert has_slot == (spec.answer_formats_name is not None)
    if not has_slot:
        return
    assert set(spec.answer_formats) == set(DOMAINS)
    for d in DOMAINS:
        sp = spec.system_prompt(_task(d))
        assert ANSWER_FORMAT_SLOT not in sp and spec.answer_formats[d] in sp


def test_planner_has_no_answer_format_and_does_not_solve():
    planner = PROMPT_SETS[V1].specs["planner"]
    assert planner.answer_formats_name is None
    assert "Do not solve the task" in planner.prompt_template
    # B2 has no verifier, so the shared planner prompt must not promise one.
    assert "Verifier" not in planner.prompt_template


def test_executor_prompt_neither_trusts_nor_audits_the_plan():
    # Detection must not be induced by the baseline prompt (CHANGELOG: no audit instruction).
    t = PROMPT_SETS[V1].specs["executor"].prompt_template.lower()
    for word in ("verify the plan", "check the plan", "trust", "contradict", "error"):
        assert word not in t


@pytest.mark.parametrize(("key", "spec"), V1_SPECS)
def test_hash_covers_template_and_formats(key, spec):
    template_only = "sha256:" + sha256_hex(spec.prompt_template)
    if spec.answer_formats_name is None:
        assert spec.prompt_hash == template_only
        return
    assert spec.prompt_hash != template_only
    assert spec.prompt_hash == "sha256:" + sha256_hex(
        canonical_json({"template": spec.prompt_template, "answer_formats": spec.answer_formats})
    )
    changed = {**spec.answer_formats, "qa": "x"}
    assert spec.prompt_hash != "sha256:" + sha256_hex(
        canonical_json({"template": spec.prompt_template, "answer_formats": changed})
    )


@pytest.mark.parametrize(("key", "spec"), V1_SPECS)
def test_contract_round_trip(key, spec):
    sample = {
        "plan": {"facts": ["a"], "assumptions": [], "subtasks": ["s"]},
        "candidate": {"reasoning": "r", "intermediate": ["i"], "answer": "4"},
        "verdict": {"rationale": "ok", "decision": "accept", "answer": None},
    }[spec.output_type]
    parsed = spec.parse(json.dumps(sample))
    assert not isinstance(parsed, ParseFailure)
    assert parsed.kind == spec.output_type
    # Strict parsing is unchanged: prose with no JSON fails, and nothing is repaired.
    assert isinstance(spec.parse("The answer is 4."), ParseFailure)
    bad = {**sample, list(sample)[-1]: {"nested": True}}
    assert isinstance(spec.parse(json.dumps(bad)), ParseFailure)


@pytest.mark.parametrize(("key", "spec"), V1_SPECS)
def test_response_format_schema_matches_contract(key, spec):
    rf = spec.response_format()
    assert rf["type"] == "json_schema" and rf["json_schema"]["strict"] is True
    schema = rf["json_schema"]["schema"]
    assert list(schema["properties"]) == list(OUTPUT_KEY_ORDER[spec.output_type])
    assert schema["required"] == list(schema["properties"])
    assert schema["additionalProperties"] is False


def test_system_prompt_depends_only_on_domain_no_task_content():
    """No task-specific or reference content can reach the system prompt."""
    for _, spec in V1_SPECS:
        for d in DOMAINS:
            a = spec.system_prompt(_task(d, "SECRET_TASK_TEXT_1", "fixture_000001"))
            b = spec.system_prompt(_task(d, "OTHER", "fixture_000002"))
            assert a == b and "SECRET_TASK_TEXT_1" not in a


def test_v1_contexts_carry_no_reference_or_metadata():
    refs = Path("tests/fixtures/smoke/references.jsonl").read_text().splitlines()
    lines = Path("tests/fixtures/smoke/tasks.jsonl").read_text().splitlines()
    tasks = [Task.model_validate_json(line) for line in lines if line.strip()]
    executor = default_agents(V1)["executor"]
    plan = Message.create(
        message_id="r.m000",
        run_id="r",
        sender="planner",
        receiver="executor",
        sequence=0,
        content=PlanContent(facts=("f",), subtasks=("s",)),
    )
    for t in tasks:
        text = json.dumps([m.model_dump() for m in executor.build_context(t, [plan])])
        assert t.reference_id not in text and plan.content_hash not in text
        assert "r.m000" not in text
        for r in refs:
            for canary in re.findall(r"AFB_CANARY_\w+", r):
                assert canary not in text


def test_changelog_lists_every_prompt_set():
    log = (PROMPTS_DIR / "CHANGELOG.md").read_text()
    for version, ps in PROMPT_SETS.items():
        assert f"| `{version}` | " in log
        if ps.status == "unqualified":
            assert "**unqualified**" in log


def test_v1_is_byte_identical_to_v1_draft_2():
    """G07-B02 (D-035): v1 is a verbatim promotion of v1-draft.2; only the version id differs."""
    v1, d2 = PROMPT_SETS["v1"], PROMPT_SETS["v1-draft.2"]
    assert v1.status == "qualified" and d2.status == "unqualified"
    assert v1.specs.keys() == d2.specs.keys()
    for role, spec in v1.specs.items():
        other = d2.specs[role]
        assert spec.prompt_template == other.prompt_template
        assert spec.answer_formats == other.answer_formats
        assert spec.prompt_hash == other.prompt_hash
        assert spec.visible_message_types == other.visible_message_types
        assert spec.output_type == other.output_type
