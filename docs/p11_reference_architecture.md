# P11 reference architecture: Adaptive Multi-Tier Verification (AMTV)

**Status:** a **research reference architecture**, executable, observable, replayable. It is **not** a production-validated system.

**Code:**
- `src/multiagentfailbench/amtv/__init__.py` (interfaces, controller);
- `src/multiagentfailbench/amtv/strong.py` (strong verifiers).

**Tests:** `tests/unit/test_amtv.py`.

## 1. Flow

```
User task
  → CandidateGenerator: Planner→Executor (separate) or single agent (combined) → Candidate A (preserved, immutable)
  → LightVerifier: independent same-model resample → Candidate B (task only; never sees A)
  → DisagreementDetector: answer-key equality (numeric / SQuAD normalization; QA paraphrase flag)
  → RiskEstimator: default rule = disagreement; learned plug-ins evaluated in B09
  → RecoveryController (+ BudgetManager)
       agree                    → RETURN_EXECUTOR
       disagree & budget        → ESCALATE_TO_STRONG_VERIFIER (pairwise, both orders, selection only)
            resolved            → RETURN_EXECUTOR / RETURN_RESAMPLE (an existing candidate)
       unresolved & budget      → REQUEST_THIRD_SAMPLE → CandidateSelector majority (ties → SV preference → A)
       budget exhausted         → REVERT_TO_EXECUTOR
       (variant)                → ABSTAIN
  → STOP → final answer
FailureInjector: mutates message COPIES (L1/L2 via the protocol-v2 engine; L3 strong-verifier copy;
                 L4 control-plane flip, simulation only)
TraceRecorder: hash-chained decision trace
```

## 2. Interfaces

| Interface | Responsibility | Implementations |
|---|---|---|
| `CandidateGenerator` | `generate(task_id, slot) → Candidate` | Replay of logged pools (`p11_*_single`, `p11_*_chain`); live single-agent calls (pilot) |
| `LightVerifier` | Independent resample plus agreement check | Same-model or cross-model generator |
| `DisagreementDetector` | Answer equivalence | Numeric (exact fraction); QA (SQuAD normalization; containment flagged as `possible_paraphrase`, not merged) |
| `StrongVerifier` | `compare(task, first, second) → SVResult` (selection only) | SV1 discrete, SV2 score-token expectation, SV3 multi-criteria |
| `RiskEstimator` | `risk(a, b)` | `RuleRisk` (disagreement); learned models (B09) |
| `BudgetManager` | Hard cap on extra calls; token and latency accounting | Raises on overrun |
| `RecoveryController` | Deterministic policy (`docs/p11_protocol.md` §6) | `RecoveryController` |
| `CandidateSelector` | Majority by key; deterministic tie handling | `majority(prefer=A)` |
| `FailureInjector` | Copy mutation (L3) and control-plane simulation (L4) | Validated deltas from the protocol-v2 manifest |
| `TraceRecorder` | Append-only, hash-chained JSONL | `TraceRecorder` |

## 3. Invariants (enforced in code and tests)

1. **No rewriting.** Verifier outputs are selections (`first`, `second`, `abstain`, `unresolved`). The final answer is always an existing independently generated candidate, or none (abstain).
2. **Preservation.** `Candidate` is a frozen dataclass. L3 corruption acts on a copy passed to the strong verifier, and the preserved A is what gets returned.
3. **Independence.** Resamples are generated from the task alone. They are independent *runs*, not necessarily statistically independent errors.
4. **No oracle inputs.** The controller's signature accepts no ground truth, references, fault labels, severities or outcomes.
5. **Hard budgets.** `BudgetManager.charge` refuses an overrun. The controller checks affordability before every action.
6. **Position counterbalancing.** Every strong-verifier comparison runs in both orders.

## 4. Replay vs live

- **Replay:** all policies, budgets and baselines are evaluated on the **identical logged candidate pools and strong-verifier outputs**. Each policy's cost is the sum of the calls it would have made. This isolates controller behaviour from sampling noise between arms.
- **Live:** the pilot (B06) runs the controller end to end with live calls on dev tasks and reconciles live decisions with replayed ones.

## 5. Supported topologies

| Topology | Candidate A | Resamples |
|---|---|---|
| Separate planner → executor (historical) | Chain executor output (2 calls) | Single-agent samples |
| Combined planner/executor | Single-agent sample S1 (1 call) | S2, S3 |

The original three-role chain (B4) and the strengthened rewriting verifier (B5) remain baselines.
