# Dataset Investigation — P0

Licenses and revisions were checked on 2026-11-27 with the GitHub API and the Hugging Face API. Nothing has been downloaded into the repo yet. The HF revision SHAs below are the current `main` heads and are **candidates for pinning in P2**. They are not frozen yet.

## Summary

| Dataset | Size / splits | License | Candidate source + revision | Evaluation | Use |
|---|---|---|---|---|---|
| GSM8K | 8.5K problems, 7,473 train / 1,319 test | MIT (repo LICENSE verified; HF tag `license:mit`) | GitHub `openai/grade-school-math` (**archived**); HF `openai/gsm8k` @ `740312add88f781978c0658806c59bc2815b9866` | Numeric exact match on the final answer after `####` | Core (controlled) |
| HumanEval | 164 problems, single `test` split | MIT (repo + HF tag) | GitHub `openai/human-eval`; HF `openai/openai_humaneval` @ `7dce6050a7d6d172f3cc5c32aa97f52fa1a2e544` | pass@1 by executing hidden `test` + `check(entry_point)` in a sandbox | Core (controlled), sandbox-gated |
| HotpotQA (distractor) | 90,447 train / 7,405 validation (HF); test labels not public | **CC BY-SA 4.0** (data); Apache-2.0 (code) | HF `hotpotqa/hotpot_qa` @ `1908d6afbbead072334abe2965f91bd2709910ab`, config `distractor`; or `hotpot_dev_distractor_v1.json` | Answer EM / token F1 (official script); supporting-fact EM/F1 available | Core (controlled), supplied-context |
| MAST-Data | >1,600 annotated traces, 7 frameworks (v3, per search) | CC-BY-4.0 (HF `mcemri/MAST-Data`); GitHub repo has **no LICENSE file** | HF `mcemri/MAST-Data`; GitHub `multi-agent-systems-failure-taxonomy/MAST` | Human / LLM-judge failure-mode labels | **Observational only.** Taxonomy mapping and realism checks; never mixed with controlled samples |
| MARBLE / MultiAgentBench | Multiple scenarios (research, coding, games, …) [ABS] | MIT | GitHub `ulab-uiuc/MARBLE` | Milestone KPIs, task scores | Later external validation (post-P8) |

## Per-dataset notes

### GSM8K
- **Format:** JSONL with `question` and `answer`. The answer has a rationale with `<<calc>>` annotations, ending in `#### <number>`.
- **Evaluation split:** `test` (1,319). Sampling 20 pilot + 100 main is feasible, with disjoint sets drawn by seed 42.
- **Injection suitability: high.**
  - Numeric facts are easy to locate and replace deterministically (F2).
  - Given quantities can be dropped (F1).
  - The reference answer lets us check that a corrupted quantity is genuinely inconsistent: recompute from the problem text and confirm the value changed.
- **Propagation measurement: high.** A fault signature exists: the corrupted value v′, or a quantity derived from it, appearing in the executor's work.
- **Risk:** contamination. GSM8K is likely in the Qwen2.5 and Mistral training data. The clean ceiling may be high, which squeezes injected-vs-clean deltas. Check in the pilot.

### HumanEval
- **Format:**
  - Agent-visible: `task_id`, `prompt` (signature + docstring), `entry_point`.
  - Hidden: `canonical_solution`, `test`.
- **Evaluation:** run the completion plus `test` plus `check(entry_point)` with a timeout. Uses the official `human-eval` harness, whose `exec` is commented out by default for safety.
- **Injection suitability: medium.**
  - F2 can change docstring example values or constraints inside the *plan message*. The plan is agent-generated text, not the task.
  - F1 can drop an edge-case requirement from the plan.
  - Semantic validity requires that the dropped or changed item is actually tested by the hidden tests. This is checkable against the tests, offline, by the validator only.
- **Propagation:** medium. The signature is the generated code implementing the corrupted constraint. It is detectable by running a fault-specific probe test alongside the hidden tests.
- **Gate:** execution only inside a Docker sandbox: `--network none`, read-only root, tmpfs workdir, non-root user, CPU/memory/pids limits, timeout, no GPU, no host mounts. Docker Desktop 29.3.0 is available on this host. The sandbox must pass its own escape and limit tests in P2, otherwise HumanEval stays blocked.
- **Size:** only 164 tasks, so 20 pilot + 100 main uses 73% of the set. Note this in the limitations.

### HotpotQA (supplied-context)
- **Format:** `question`, `answer`, `type` (bridge/comparison), `level`, `supporting_facts` (title, sentence id), `context` (10 paragraphs: 2 gold + 8 distractors).
- **Protocol:**
  - Use the validation split, which has public labels.
  - Supply the fixed 10-paragraph context in the original order. Pin the order and the formatting.
  - No retrieval. Report the setting as supplied-context QA (plan §7.3).
- **Injection suitability: high.**
  - `supporting_facts` gives ground-truth evidence units.
  - F1 = drop a gold-evidence sentence from the planner's `facts`.
  - F2 = substitute the bridge entity.
  - Semantic validity is checked against the supporting-facts annotation.
- **Propagation:** high. The signature is the substituted entity, or the absence of the dropped bridge, in downstream reasoning or the answer.
- **Caveats:**
  - The executor also receives the original task and context, so it can re-derive the facts. This is a designed visibility variable (plan §8.3) and **must** be reported.
  - CC BY-SA 4.0 is share-alike. Do not redistribute normalized HotpotQA text inside a released artifact without the same license. Release manifests, IDs and checksums instead.

### MAST
- Use for: (1) mapping our operators to observed failure modes, and (2) checking whether natural failure frequencies resemble our injected categories.
- **Do not** treat MAST traces as experimental units.

### MARBLE
- Native multi-agent tasks, useful for external validity after Chain/Star/Graph are validated.
- Not used in P1–P7.

## Task-difficulty characteristics we can measure without inventing labels
- **All:** input length in tokenizer tokens (tokenizer revision recorded) and clean success frequency (from E0).
- **GSM8K:** number of `<<…>>` calculator annotations in the reference rationale. This is a proxy for step count; it lives in the hidden reference and is used only for analysis.
- **HumanEval:** number of hidden test assertions, cyclomatic complexity of `canonical_solution` (hidden, analysis only), and prompt length.
- **HotpotQA:** `type`, `level` (both official annotations), and number of supporting facts.
