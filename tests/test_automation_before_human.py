from __future__ import annotations

from scripts.prepare_all_before_human import STEPS, selected_steps


def test_automatic_pipeline_contains_no_human_annotation_step() -> None:
    names = [step["name"] for step in STEPS]
    assert all("human" not in name for name in names)
    assert names[-1] == "prepublication_readiness"


def test_model_runs_can_be_skipped_for_audit_only_resume() -> None:
    steps = selected_steps(skip_model_runs=True)
    assert steps
    assert not any(step["model_run"] for step in steps)
