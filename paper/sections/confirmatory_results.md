<!-- Values transcribed from results/tables/p7/p7_confirmatory.json via docs/p7_results.md;
     verified against the JSON in P9-B06 (scripts/p9_verify_paper.py). -->

## 8. Experimental Setup

**Confirmatory study (P7, preregistered locally as `main-study-v1`).**
- **Tasks:** 200 tasks (100 GSM8K, 100 HotpotQA) × 3 clean source runs (B3 chain) = 600 sources.
- **Branch grid per source:**

  | Location / context | Cells |
  |---|---|
  | L1, full | identity, P0a/b/c, F1-S1/S2, F2-S1/S2 |
  | L1, restricted | identity, P0a, F1-S1/S2 |
  | L2 | identity, P0a/b/c, F1-S1/S2, F2-S1/S2 |

- **Execution:** 12,000 branches were planned. 10,019 were executable after deterministic applicability and semantic validation; 7,820 invalid candidate mutations were rejected before execution.
- **Calls:** 17,677 in total (600 source runs, 1,800 calls; 10,019 branches, 15,877 calls). 0 outcomes were unscored.
- **Server traffic:** the counter delta equalled our own call count in every session.
- **Analysis:** the frozen plan (§4) uses a task-level sign-flip test (100,000 draws) and a task bootstrap (B = 10,000), with Holm correction over H1 and H2.

## 9. Confirmatory Results

**Table 1. Primary results (P7, confirmatory).** Positive = success lower under the F2 fault.

| | placebo − fault | identity − fault | identity − placebo | Tasks | Holm p |
|---|---|---|---|---:|---:|
| **H1** executor→verifier (L2) | **.157 [.112, .202]** | .150 [.102, .198] | −.007 [−.031, .016] | 182 | 2.0e-5 |
| **H2** planner→executor (L1) | **.070 [.031, .109]** | .067 [.022, .113] | −.007 [−.031, .018] | 164 | 6.6e-4 |

**Both pre-registered hypotheses are supported.** A validated factual corruption of an inter-agent message lowers chain success relative to a meaning-preserving perturbation of the same message:
- by 15.7 points at the executor→verifier handoff;
- by 7.0 points at the planner→executor handoff.

The effects are concentrated in GSM8K:

| Handoff | GSM8K | HotpotQA |
|---|---:|---:|
| L2 | .259 | .032 |
| L1 | .113 | .018 |

These per-domain point estimates are descriptive (no domain-level test was pre-registered).

On sources whose identity branch succeeded, the effects are larger: .306 at L2 and .176 at L1.

**The placebo reference.**
- Whitespace-only perturbations changed correctness in 13.3% [11.5, 15.1] of placebo branches.
- They changed the answer key in 27% (1,137/4,190).
- Yet their net effect on success was zero (identity − placebo ≈ −.007 at both handoffs).

In this study, therefore, the placebo-referenced and identity-referenced fault effects nearly coincide (.157 vs .150; .070 vs .067). The placebo mainly establishes how much outcome churn any message perturbation induces, rather than shifting the estimates.

**Information loss and context redundancy (key secondary, Table 2).**
- Deleting required plan facts (F1) had **no detectable effect** when the executor also saw the full task: −.023 [−.065, .019].
- It lowered success by .248 [.180, .315] when the executor saw only the question.
- The interaction was .266 [.193, .341].
- Restricting the executor's view by itself cost nothing on clean runs: .000 [−.038, .040].

Information loss at a handoff is therefore masked when the receiver has redundant access to the task. This sensitivity difference does not make the restricted system a better measurement.

**Propagation.**
- Among F2 branches, the injected value or entity reappears downstream ("reproduced") in 448/847 branches at L2 and 411/794 at L1.
- Annotation coverage is .978 and .970.
- Verifier-induced degradation without a fault signature is rare (29 and 10 branches).
- Text-signature evidence can miss paraphrased propagation. "No observable propagation" is not evidence of no propagation.

**The verifier as a failure channel.**
- On clean (identity) branches, the rewriting verifier turned 22.7% of correct candidates wrong. It repaired 21 of 213 incorrect candidates.
- When one supporting value in the executor's reasoning was corrupted but the answer was still right (F2-L2-S1), it rewrote 130 of 278 correct answers to wrong ones (.468).
- When the answer itself was corrupted (S2), it repaired 167 of 427 (.39).
