# P8 exploratory research plan (written before any P8 model call)

Date: 2026-12-02 (UTC). Status: **fixed before P8 execution** (D-054).

**P8 is exploratory.** Nothing here is confirmatory, and nothing changes the frozen P7 study.

- **Use of P7 data:** P7 confirmatory data may be *re-analysed descriptively* in B01 and B06. Every such result is labelled `EXPLORATORY (P7 data)`.
- **No training on P7:** controllers and predictors are never trained, tuned or thresholded on P7 data.

## 1. Data and splits

| Split | Tasks | Use |
|---|---|---|
| `p8_dev` | 50 GSM8K + 50 HotpotQA | Calibration, thresholds, predictor training and validation (grouped CV by task) |
| `p8_eval` | 50 GSM8K + 50 HotpotQA | Independent evaluation only. Policies are frozen on dev before eval metrics are computed |

- **Source of tasks:** `data/manifests/p8_split.json`, built by `scripts/p8_build_split.py`.
- **Selection rule:** eligible normalized IDs minus every pilot and main-candidate ID, then a seeded sample.
- **Independence:** outcome-independent and disjoint from P7 by construction.
- **Model, prompts and sampling:** the same model, v1 prompts and frozen sampling as E0/P7.

## 2. Data collection (one pass; ≤ 15,000 calls)

| Component | Config | Calls (max) |
|---|---|---:|
| B3 sources, R = 4. Reps 0–1 are the 400 decision states; reps 2–3 are REPLAN draws | `configs/experiments/p8_b3.yaml` | 2,400 |
| Topology: T0 single, SC3 single, T2 single + verifier (R = 2) | `configs/experiments/p8_topology.yaml` | 2,400 |
| Strong single (plan-solve-check prompt), R = 2 | `configs/experiments/p8_strong_single.yaml` | 400 |
| Branches per state, run over B3 reps 0–1 (details below) | `configs/p8/p8_branches.yaml` | 4,800 |
| Signals per state: detection-only verdict + prompted confidence; logprob P(correct) of candidate and of final | `scripts/p8_run.py signals` | 1,200 |
| **Total** | | **≤ 11,200** |

**Branch cells per state:**
- **Recovery actions, fresh seed:** REVERIFY (1 call), RETRY_EXECUTOR (2 calls).
- **Controls, source seed:**
  - identity at L1 / L2;
  - P0a at L1 / L2;
  - P0d (line-break placebo) at L1 / L2.

**Scope-reduction rule (outcome-independent):**
- If the remaining overnight time or call budget cannot fit a component, drop components in reverse priority order: placebo controls (B06), strong single, topology.
- Verifier signals and recovery actions are never dropped before these.
- Every reduction is logged.

## 3. Research questions, baselines, metrics and analysis rules

**All blocks:**
- Units are clustered by task.
- Uncertainty is reported as 95% task-bootstrap CIs (B = 2,000, seed 20261208). Paired differences are task-level.
- No multiplicity-adjusted claims: everything is descriptive and exploratory.

### B01: Verifier failure mechanisms (P7 + P8 traces; no new calls)

**Questions:**
- What are the C→I / I→C transition rates?
- What are false acceptance and false rejection under both denominators?
- How often is a revision unnecessary, i.e. the answer is changed when the candidate was correct?
- What are the rates of recovery-attempted-but-wrong outcomes, propagation versus amplification, and by domain?
- Do observable signals predict harmful verification?

**Definitions:**
- **Detection failure:** a wrong candidate is accepted.
- **Correction failure:** a wrong candidate is flagged (revise or reject), but the final answer is still wrong.
- **Amplification:** the clean candidate is correct, the final is wrong, *and* the faulted candidate or verifier output carries the fault signature.

### B02: Verifier architectures (P8 eval; thresholds from P8 dev)

**Arms** (all on the same frozen executor candidate C0 of each state):

| Arm | Final answer |
|---|---|
| V0 none | C0 |
| V1 rewriting | the B3 final |
| V2 detection-only | C0, with accept/reject recorded |
| V3 continuous | logprob P(correct), thresholded at τ |
| V4 selective revision | the V1 final if P(correct) < τ, else C0 |

- **Thresholds:** τ is chosen on dev to maximise V4 accuracy (ties broken toward the higher τ), and also reported at the Youden point of V3 detection.
- **Metrics:**
  - final accuracy;
  - detection AUROC / AUPRC (incorrect C0 as positive);
  - recovery rate I→C;
  - harmful revision rate C→I;
  - false acceptance / false rejection;
  - calibration (Brier, 10-bin ECE) for logprob P(correct) and for prompted confidence, reported separately;
  - calls, tokens and latency.
- **No novelty claim** for continuous scoring (LLM-as-a-Verifier).

### B03: Topology (P8 eval and dev reported separately; same model)

**Arms:**

| Arm | Composition | Calls |
|---|---|---:|
| T0 | single | 1 |
| T0+ | strong single (plan-solve-check) | 1 |
| T0-SC3 | single, self-consistency | 3 |
| T1 | planner + executor (the B3 candidate) | 2 |
| T2 | single + verifier | 2 |
| T3 | B3 | 3 |

- **Comparisons:**
  - call-matched: T1 vs T2 (2 calls); T3 vs T0-SC3 (3 calls);
  - token-matched: accuracy vs mean server-reported tokens (frontier).
- **Metrics:** accuracy, tokens, calls, latency, and paired task-level differences with CIs.
- No general superiority claims.

### B04: Budget-constrained selective recovery (P8 eval; policies fixed on dev)

**State:** after a B3 run, the controller knows the plan, candidate C0, verifier decision and final F, plus signals.

**Actions:**

| Action | Cost | Outcome |
|---|---:|---|
| KEEP | 0 | F |
| REVERIFY | 1 | final of a fresh-seed verifier on C0 |
| RETRY_EXECUTOR | 2 | final of a fresh-seed executor + verifier |
| REPLAN | 3 | final of an independent B3 run |
| STOP | 0 | abstain; counts as not successful, and coverage is reported |

Each state has one logged outcome per action, so every single-step policy's value is estimated without bias on the same states.

**Budgets:** additional calls B ∈ {0, 1, 2, 3}.

**Policies:**
- no recovery;
- always-REVERIFY (B ≥ 1);
- always-RETRY (B ≥ 2);
- always-REPLAN (B = 3);
- random feasible action (exact expectation);
- confidence threshold: if logprob P(F correct) < τ, take the best fixed action within B on dev, else KEEP;
- risk-aware selective (B05 model): the action maximising predicted P(improve) − λ·P(damage), subject to cost ≤ B, with λ and the threshold tuned on dev;
- oracle: any action with a correct outcome within B. This is an upper bound on single logged draws, and is optimistic.

**Signal cost:** the logprob score is one extra short call (max_tokens 1). It is reported both as a cost and as free (a sensitivity).

**Metrics:**
- success rate;
- recovery probability P(correct | F wrong);
- degradation probability P(wrong | F correct);
- net gain vs no recovery;
- additional calls, tokens and latency;
- the accuracy–cost Pareto frontier.

**Required baseline (SeVRA lesson):** matched-compute alternatives at each budget. The always-* policies and REPLAN are themselves matched-compute resampling.

### B05: Risk prediction (train/validate on P8 dev with grouped CV by task; test on P8 eval)

**Targets:**
1. C0 incorrect.
2. F incorrect.
3. Action a improves: F wrong → outcome correct.
4. Action a damages: F correct → outcome wrong (a ∈ {REVERIFY, RETRY, REPLAN}).

**Features** (observable at decision time only):
- verifier decision; whether the verifier changed the answer;
- detection-only decision and prompted confidence;
- logprob P(correct) of C0 and of F;
- candidate, reasoning and rationale lengths; number of intermediate items;
- plan fact counts; server-reported tokens per call;
- domain.

**Never used as features:** references, injection labels, or task IDs.

**Models:** logistic regression (standardised, L2), random forest, and XGBoost if importable. Libraries come from an ephemeral environment (`uv run --with`); pinned project dependencies are unchanged.

**Report:**
- AUROC, AUPRC, Brier, reliability curves;
- feature-group ablation;
- cross-domain transfer (train on GSM8K, test on HotpotQA, and the reverse);
- downstream B04 policy value;
- comparison with the single-feature threshold policy.

### B06: Placebo robustness and measurement reliability

**Data:**
- P7 identity vs P0a/b/c at L1 (executor receives) and L2 (verifier receives), labelled EXPLORATORY (P7 data).
- P8: identity vs P0a vs P0d (line break) at L1 and L2.

**Measures:**
- correctness flip rate;
- signed success change;
- variance across transformations;
- identity-replay vs placebo-replay difference;
- sensitivity by receiving role.

**Meaning-preservation checks:**
- **Pooled only:** transformations that pass the validity check (whitespace-collapse equality, hash change).
- **Equivalent JSON serialization is not applicable:** agents receive canonical JSON (`AgentSpec.build_context`), so key order and indentation never reach the model. This is documented, not run.

**Question:** do P7 conclusions change if the placebo reference is replaced by identity, or by any single placebo variant? This is a re-analysis with the frozen code, labelled exploratory.

## 4. Gate G8 acceptance criteria (integrity and completeness, not method performance)

| # | Criterion |
|---|---|
| G8.1 | This plan was committed to the working tree before the first P8 model call. Timestamps are in `block_tracking.jsonl` |
| G8.2 | The P8 split is disjoint from all pilot and main tasks, and outcome-independent |
| G8.3 | Every P8 namespace is complete (or a documented, outcome-independent reduction applies) and audit/traffic clean, with the calls ceiling respected |
| G8.4 | No reference, label or injection metadata is in any controller/predictor feature, verified by code inspection and a feature-name check |
| G8.5 | Policies and thresholds are fixed on dev before eval scoring. Every eval result is computed by a script that reads frozen dev artefacts |
| G8.6 | All P8 analyses are reproducible: re-running gives byte-identical outputs |
| G8.7 | P7 data used in P8 is labelled exploratory. The P7 frozen outputs are unchanged |
| G8.8 | Regression tests and lint pass |
| G8.9 | Reports exist for B01–B06, plus an integrated accuracy–cost analysis and an updated contribution assessment |

A method that fails to beat its baselines does **not** fail G8.
