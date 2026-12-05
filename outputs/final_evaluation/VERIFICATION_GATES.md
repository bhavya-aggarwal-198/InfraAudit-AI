# Verification Gates

- `G1`: **PASS** — expected: No benchmark-specific source leakage; actual: No-overfitting test passed; evidence: test_no_benchmark_overfitting_in_production_code
- `G2`: **PASS** — expected: Every audit has terminal status; actual: Enum/API mapping includes AUDITED, PARTIAL, UNSUPPORTED, FAILED; evidence: Live audit returned PARTIAL
- `G3`: **PASS** — expected: Zero false clean-document findings; actual: 68 backend tests passed; evidence: make test-all
- `G4`: **PARTIAL** — expected: >=0.90 injected recall; actual: No independently computed exact numerator/denominator; evidence: Synthetic mutation tests passed; recall not calculated
- `G5`: **PASS** — expected: Metamorphic conclusions stable; actual: Generalization suite passed; evidence: test_g3_metamorphic_invariance_across_transforms
- `G6`: **PASS** — expected: Negative classes unsupported; actual: Negative-class test passed; evidence: test_g5_negative_class_produces_unsupported_and_zero_findings
- `G7`: **PASS** — expected: Three controlled runs identical IDs; actual: Repeated audit proof test passed; evidence: test_repeated_audit_produces_identical_ids_and_no_duplicates
- `G8`: **PASS** — expected: Degraded runs non-clean; actual: Adversarial suite passed; live result PARTIAL; evidence: test_adversarial_and_v4.py
- `G9`: **PASS** — expected: No median/shoulder flood; actual: Focused regression passed; evidence: test_median_and_shoulder_widths_never_enter_variant_outlier_groups
- `G10`: **PARTIAL** — expected: Golden NH-753B fixture; actual: Existing private/golden tests preserved; final private pair script not rerun; evidence: proof-carrying suite
- `G11`: **PASS** — expected: Confirmed findings have evidence; actual: Live source pages and excerpts retained; evidence: v5_live_findings.json
- `G12`: **PASS** — expected: Reflection bounded; actual: LangGraph bounded test passed; evidence: test_langgraph_workflow_runs_bounded_reflection_and_critic
- `G13`: **PASS** — expected: Real model execution; actual: 6/6 HTTP 200 text smoke; evidence: scripts/verify_models.py
- `G14`: **PASS** — expected: Audit terminates safely; actual: 25-page live audit in 6.752 s; evidence: live audit ba66a397
- `G15`: **PARTIAL** — expected: No performance regression; actual: Warm live run measured; controlled cold/warm and optimized Deep comparison incomplete; evidence: historical + live records
- `G16`: **PASS** — expected: Frontend execution integrity; actual: 8 Vitest tests passed; evidence: npm test
- `G17`: **PASS** — expected: Security/isolation; actual: Security tests passed; evidence: test_security.py