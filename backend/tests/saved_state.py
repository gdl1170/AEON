# The owner's saved state (backend/state.json) is never published, so on CI the
# tests that start from a copy of it cannot run. Anywhere else a missing state
# is still an error: there it would mean the state was lost.
NEEDS_SAVED_STATE = (
    "tests/experimental/test_experimental_answer_mode.py",
    "tests/experimental/test_experimental_benchmark.py",
    "tests/experimental/test_g1_evidence_relation.py::test_g3_evidence_relation_uses_aliases",
    "tests/experimental/test_g1_semantic_integrity.py::test_semantic_integrity_unanchored_bare_tokens_not_promoted",
    "tests/experimental/test_g2_chain.py",
    "tests/test_anchored_neurons_follow_kg.py",
    "tests/test_b3_encoder_degraded.py::test_blob_with_other_dimension_degrades_ask_health_and_trace",
    "tests/test_definition_proof.py",
    "tests/test_m8_artifact_isolation.py::test_f_certification_registry_is_consistent",
    "tests/test_multi_source_pipeline_contract.py",
    "tests/test_p1_processing_path_source.py::test_measurement_was_taken_on_an_isolated_canonical",
    "tests/test_p1_processing_path_source.py::test_processing_path_is_never_persisted",
    "tests/test_p1_processing_path_source.py::test_restored_boot_reproduces_the_certified_p1_contract",
    "tests/test_p1_processing_path_source.py::test_the_value_is_derived_per_request_not_a_snapshot",
    "tests/test_rc7_upload_path_contract.py",
    "tests/test_rc8_f_answer_path_battery.py",
    "tests/test_rc_c_primary_attribution_waterfall.py::test_attribution_projection_is_deterministic_across_processes",
)


def cannot_run_on_ci(nodeid: str, *, ci: bool, state_exists: bool) -> bool:
    return ci and not state_exists and nodeid.split("[")[0].startswith(NEEDS_SAVED_STATE)
