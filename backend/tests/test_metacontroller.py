"""Metacontroller tests: real outcome classification, real policy drift on
measured failures, and evidence-gated switch requests (no fabrication)."""

import tempfile

from core.behavioral_adaptation import (
    DEFAULT_STRATEGY_ORDER,
    ReasoningPolicyStore,
)
from core.metacontroller import Metacontroller, OutcomeClassification, SwitchDecision


def _fresh_policy() -> ReasoningPolicyStore:
    tmp = tempfile.mkdtemp(prefix="mc_policy_")
    return ReasoningPolicyStore(data_dir=tmp)


class TestClassification:
    def test_no_knowledge_low_conf_is_failure(self):
        mc = Metacontroller()
        c = mc.classify("REASONING_ENGINE", "no_knowledge", 0.05)
        assert isinstance(c, OutcomeClassification)
        assert c.grounded is True
        assert c.sign == "failure"
        assert c.quality == 0.15
        assert c.evidence_strength == 1.0

    def test_high_confidence_is_success(self):
        mc = Metacontroller()
        c = mc.classify("MEMORY_DEDUCTION", "high_confidence", 0.85)
        assert c.grounded is True
        assert c.sign == "success"
        assert c.quality == 0.85

    def test_unmeasurable_mode_is_never_guessed(self):
        mc = Metacontroller()
        for mode, conf in [("exploratory", 0.10), ("low_confidence", 0.20),
                           ("medium_confidence", 0.50)]:
            c = mc.classify("REASONING_ENGINE", mode, conf)
            assert c.grounded is False, mode
            assert c.sign is None, mode
            assert c.quality == 0.0, mode
            assert c.evidence_strength == 0.0, mode

    def test_no_knowledge_above_low_is_unmeasurable(self):
        mc = Metacontroller()
        # no_knowledge at confidence 0.3 > low 0.15 → not a measured failure
        c = mc.classify("REASONING_ENGINE", "no_knowledge", 0.30)
        assert c.grounded is False
        assert c.sign is None

    def test_domain_is_strategy_agnostic(self):
        mc = Metacontroller()
        c = mc.classify("MEMORY_DEDUCTION", "no_knowledge", 0.02)
        assert c.strategy == "MEMORY_DEDUCTION"
        assert c.sign == "failure"


class TestPolicyDrift:
    def test_default_order_without_evidence(self):
        policy = _fresh_policy()
        _mc = Metacontroller(policy=policy)
        assert policy.preferred_order("d1") == list(DEFAULT_STRATEGY_ORDER)

    def test_failures_drive_real_reorder(self):
        policy = _fresh_policy()
        # true isolated-before-evidence check: a context not yet observed by
        # metacontroller must NOT reorder while NO general evidence exists yet
        assert policy.preferred_order("untouched_ctx") == list(DEFAULT_STRATEGY_ORDER)

        mc = Metacontroller(policy=policy)
        ctx = "context_fail"
        # measured failures depress the default-first strategy's preference
        for _ in range(5):
            mc.observe(ctx, "REASONING_ENGINE", "no_knowledge", 0.05)
        # successful outcomes give an alternative a real preference gap
        for _ in range(5):
            mc.observe(ctx, "MEMORY_DEDUCTION", "high_confidence", 0.85)
        order = policy.preferred_order(ctx)
        assert order != list(DEFAULT_STRATEGY_ORDER), (
            "strategy reorder must be real on measured preference gap")
        # the failed strategy must lose its pole position
        assert order[0] != "REASONING_ENGINE"
        assert order[0] == "MEMORY_DEDUCTION"

    def test_reorder_needs_min_evidence(self):
        policy = _fresh_policy()
        mc = Metacontroller(policy=policy)
        ctx = "ctx_low"
        for _ in range(1):
            mc.observe(ctx, "REASONING_ENGINE", "no_knowledge", 0.05)
        # one use < MIN_EVIDENCE_USES (2) → no reorder yet
        assert policy.preferred_order(ctx) == list(DEFAULT_STRATEGY_ORDER)

    def test_unmeasurable_outcomes_do_not_move_preference(self):
        policy = _fresh_policy()
        mc = Metacontroller(policy=policy)
        ctx = "ctx_neutral"
        for _ in range(10):
            mc.observe(ctx, "REASONING_ENGINE", "low_confidence", 0.30)
        assert policy.preferred_order(ctx) == list(DEFAULT_STRATEGY_ORDER)


class TestSwitchRequest:
    def test_no_switch_without_evidence(self):
        policy = _fresh_policy()
        mc = Metacontroller(policy=policy)
        mc.observe("s1", "REASONING_ENGINE", "high_confidence", 0.85)
        assert mc.suggest_switch("s1") is None

    def test_switch_emitted_after_measured_failure_run(self):
        policy = _fresh_policy()
        mc = Metacontroller(policy=policy, min_failure_run=2)
        ctx = "sctx"
        # alternative gains real evidence (pref ~0.5) but not yet a reordering
        # gap (>0.6) → the failing default-first strategy stays at pole
        for _ in range(2):
            mc.observe(ctx, "MEMORY_DEDUCTION", "high_confidence", 0.85)
        mc.observe(ctx, "MEMORY_DEDUCTION", "no_knowledge", 0.05)
        # the pole strategy accumulates measured failures
        for _ in range(3):
            mc.observe(ctx, "REASONING_ENGINE", "no_knowledge", 0.05)
        decision = mc.suggest_switch(ctx)
        assert isinstance(decision, SwitchDecision)
        assert decision.context == ctx
        assert decision.current_strategy == "REASONING_ENGINE"
        assert decision.failure_run >= 2
        assert decision.suggested_strategy != "REASONING_ENGINE"
        assert decision.evidence, "switch decision must carry real observation"

    def test_switch_requires_evidenced_alternative(self):
        policy = _fresh_policy()
        mc = Metacontroller(policy=policy, min_failure_run=2)
        ctx = "snone"
        # failures alone (no evidenced alternative) → NO switch
        for _ in range(4):
            mc.observe(ctx, "REASONING_ENGINE", "no_knowledge", 0.05)
        assert mc.suggest_switch(ctx) is None

    def test_switch_only_after_cooldown_run(self):
        policy = _fresh_policy()
        mc = Metacontroller(policy=policy, min_failure_run=2)
        ctx = "schilly"
        for _ in range(2):
            mc.observe(ctx, "MEMORY_DEDUCTION", "high_confidence", 0.85)
        mc.observe(ctx, "MEMORY_DEDUCTION", "no_knowledge", 0.05)
        mc.observe(ctx, "REASONING_ENGINE", "no_knowledge", 0.05)
        assert mc.suggest_switch(ctx) is None

    def test_success_resets_failure_run(self):
        policy = _fresh_policy()
        mc = Metacontroller(policy=policy, min_failure_run=2)
        ctx = "sres"
        for _ in range(2):
            mc.observe(ctx, "MEMORY_DEDUCTION", "high_confidence", 0.85)
        mc.observe(ctx, "MEMORY_DEDUCTION", "no_knowledge", 0.05)
        mc.observe(ctx, "REASONING_ENGINE", "no_knowledge", 0.05)
        mc.observe(ctx, "REASONING_ENGINE", "high_confidence", 0.85)
        assert mc.suggest_switch(ctx) is None


class TestObservability:
    def test_journal_records_real_observations(self):
        mc = Metacontroller()
        mc.observe("j1", "MEMORY_DEDUCTION", "no_knowledge", 0.03)
        entries = mc.journal()
        assert len(entries) == 1
        assert entries[0]["context"] == "j1"
        assert entries[0]["sign"] == "failure"

    def test_serialization(self):
        mc = Metacontroller()
        mc.observe("z1", "REASONING_ENGINE", "no_knowledge", 0.05)
        d = mc.to_dict()
        assert "min_failure_run" in d
        assert d["journal_len"] >= 1
        assert "decisions" in d

    def test_no_policy_records_journal_but_never_fabricates(self):
        mc = Metacontroller(policy=None)
        c = mc.observe("n1", "REASONING_ENGINE", "exploratory", 0.1)
        assert c.grounded is False
        entries = mc.journal()
        assert entries[0]["grounded"] is False
        assert mc.suggest_switch("n1") is None
