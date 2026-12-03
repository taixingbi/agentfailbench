# P12 Gate G12 (integrity and completion)

Written for the project owner and reviewers. Times are ET; machine logs stay in UTC. Every number is rendered from result files by `scripts/p12_reports.py`.

G12 does not depend on positive findings.

| Criterion | Result |
|---|---|
| Protocol frozen before the first Bedrock call (D-073) | FROZEN v1, sha256 `64c72676644ea04c…` |
| Dev freeze write-once before eval metrics (`frozen_p12.json`) | sha256 `605535fb7b3b5502…` |
| Bedrock SV jobs accounted for (logged or classified failure) | True |
| Verifier failures (D-076) | {'gpt_oss_120b/eval': 1, 'gpt_oss_120b/inj': 5} |
| Ledger: usage present on every successful attempt | True |
| Generation namespaces audit | {'deepseek_v32': True, 'gpt_oss_120b': True, 'mistral_large_3': True} |
| Local Mistral-7B: calls within the 572 approval; traffic clean | 572 calls; clean = True |
| Job inputs agent-visible only (no references or fault labels sent) | True |
| Secret / account-identifier / private-endpoint scan of files to commit | clean = True (80 files) |
| Historical integrity (P6–P11 checksums, frozen namespaces, no diff vs p11-g11-pass, tags) | {'frozen_namespaces': '13/13', 'historical_diff_files': [], 'ok': True, 'p10': '54/54', 'p11': '46/46', 'p6': '37/37', 'p7': '9/9', 'p8': '13/13', 'tags': 11} |
| Analysis rerun identical | True |
| Tests | 345 passed in 11.95s |
| Lint | clean |
| Deliverables | 10/10 reports/tables, 10 figures |

**Gate G12: PASS.**

Deviations: D-072 (root credentials and no ceiling, owner-authorized), D-075 (metric clarification), D-076 (verifier failures), D-077 (prompt-only JSON sensitivity; debug-run disclosure).

