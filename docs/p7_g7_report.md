# Gate G7 report: confirmatory main study `main-study-v1`

Date: 2026-12-02 (UTC). **Decision: G7 PASS.**

G7 assesses integrity, completeness and adherence to the frozen protocol. It does **not** depend on whether the hypotheses are supported. Results are in `docs/p7_results.md`.

| # | Criterion | Evidence | Status |
|---|---|---|---|
| G7.1 | Execution authorized and gated | Approval records bound to the frozen hashes (`approvals/execution/`), created after preflight under the overnight authorization; gate D-049 enforced | PASS |
| G7.2 | Serving unchanged | Preflight: vLLM 0.17.1, model and tokenizer revision a09a3545, `max_model_len` 4096, same serve command, process start 2026-11-21. Re-checked before B05 | PASS |
| G7.3 | No main-study outcomes before authorization | Freeze validator 35/35 at P7 start; counter 212,983 = P5 end | PASS |
| G7.4 | Sources complete | 600/600, audit ok, 0 missing, 0 unscored, invalid output 0.06%, no-op resume | PASS |
| G7.5 | Branches complete | 10,019/10,019 executable branches, 0 unscored. Real plan identical to the mock plan. No-op resume (0 executed, Δ 0) | PASS |
| G7.6 | Integrity | `inject-audit` ok: deterministic re-plan; lineage 10,019; 0 label and 0 reference-canary hits in 15,877 contexts; restricted 1,900 / full 13,977 contexts ok | PASS |
| G7.7 | Traffic | All 4 measured sessions clean; 0 unexplained requests (sources 1,800/1,800; branches 15,877/15,877) | PASS |
| G7.8 | Budget | 17,677 calls ≤ 21,000. Plan-time check (15,878 ≤ 19,959) and run-time check (15,877 ≤ 15,878) passed | PASS |
| G7.9 | Frozen analysis unmodified and reproducible | Frozen package 37/37 checksums OK after execution. A second analysis run was byte-identical | PASS |
| G7.10 | No unauthorized experiments mixed in | P7 namespaces contain only the frozen configs. P8 namespaces at G7 time are mock-only and separate | PASS |
| G7.11 | Historical results unchanged | 13/13 frozen namespace digests unchanged | PASS |
| G7.12 | Results checksummed | `results/tables/p7/p7_checksums.sha256` | PASS |
| G7.13 | Regression | `make test` and lint at commit (see progress) | PASS |

**Hypotheses** (as pre-registered; not reinterpreted):
- **H1** supported: .157 [.112, .202], Holm p = 2e-5.
- **H2** supported: .070 [.031, .109], Holm p = 6.6e-4.
- **Key secondary S1:** interaction .266 [.193, .341].

**Deviations:**
- Network RTT to gpu-node-1 was higher than in earlier phases. This affects wall clock only.
- The source phase used a wrapper (`scripts/p7_run_sources.py`) to add a traffic monitor and serving preflight. It is not a protocol change.
- The dry-run flag `real_model_execution_authorized` ignores approval records. This is cosmetic.

**Local tag:** `p7-g7-pass`. Not pushed.
