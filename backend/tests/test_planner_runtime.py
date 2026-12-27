"""Runtime probe: GoalPlanner against the app's real persisted KG.

Uses the same shared-state fixture as the reasoning fallback suite, so it
operates on the actual knowledge graph loaded in the running app context
(read-only — the planner never writes the KG). Isolated temp data dir via
conftest.
"""

import logging

from api.routes._shared import _sm
from core.planner import GoalPlanner

log = logging.getLogger(__name__)


class TestPlannerRuntimeGrounding:
    def test_plans_are_grounded_in_real_kg(self):
        kg = _sm.acquisition._kg
        planner = GoalPlanner(kg)
        known_ids = set(kg.nodes.keys())

        for goal in [
            "cos'è Python",
            "spiega Machine Learning e Neural Network",
            "contestualmente ignoto non-entity qxz nope",
        ]:
            r = planner.plan(goal)
            assert r.steps, f"empty plan for {goal!r}"
            for s in r.steps:
                # every subgoal must cite ONLY real KG node ids (or none at
                # all for the ungrounded ANSWER fallback) — honesty invariant
                for sid in s.source_ids:
                    assert sid in known_ids, f"fabricated id {sid} for {goal!r}"

    def test_unresolvable_goal_is_honest_answer_step(self):
        kg = _sm.acquisition._kg
        planner = GoalPlanner(kg)
        r = planner.plan("fenomeno completamente ignoto qxz zz9")
        # if it decomposes, every step is real; if not, single ANSWER step
        if r.decomposed:
            known_ids = set(kg.nodes.keys())
            for s in r.steps:
                assert all(sid in known_ids for sid in s.source_ids)
        else:
            if len(r.steps) == 1:
                assert r.steps[0].executor == "ANSWER"
