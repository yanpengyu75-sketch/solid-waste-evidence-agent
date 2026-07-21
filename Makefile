PYTHON ?= python3
NODE ?= node

.PHONY: test test-source-only reproduce-paper verify-paper-release audit-paper-release chat compile-task-metal audit-task-metal audit-task-thermal compare-task-audits retrieve-task-thermal-pilot compile-task-thermal-pilot compile-task-thermal-pilot-llm audit-task-thermal-pilot run-task-agent prepare-before-human import-human-workbook audit-automatic-artifacts benchmark-fixed validate-corpus validate-tracks plan-sample-sizes run-formal-generic score-formal-generic build-generic-gold discover-corpus download-open-corpus recover-open-corpus screen-fulltexts build-screening-reference score-screening-validation freeze-cementitious-development freeze-formal-cementitious run-formal-cementitious assemble-formal-cementitious cementitious-learning-curve freeze-cementitious-adaptation-v2 run-cementitious-adaptation-v2 freeze-cementitious-unseen-v2 run-cementitious-unseen-v2 assemble-cementitious-unseen-v2 cementitious-unseen-v2-learning-curve audit-cementitious-unseen-v2-learning discover-cementitious-checkpoint-v3 recover-cementitious-checkpoint-v3 freeze-cementitious-checkpoint-v3 run-cementitious-checkpoint-v3 assemble-cementitious-checkpoint-v3 cementitious-checkpoint-v3-learning-curve freeze-cementitious-checkpoint-v4 run-cementitious-checkpoint-v4 assemble-cementitious-checkpoint-v4 cementitious-checkpoint-v4-learning-curve audit-cementitious-machine-stop freeze-cementitious-gold-sample cementitious-extract cementitious-development-batch assemble-cementitious-development audit-cementitious-development generic-ablation audit-readiness generic-copper generic-membrane copper-slag copper-slag-render graphite-membrane graphite-membrane-render graphite-membrane-llm-render

test:
	PYTHONPATH=.:src $(PYTHON) -m pytest -q

test-source-only:
	PYTHONPATH=.:src $(PYTHON) -m pytest -q \
		tests/test_claim_agent.py \
		tests/test_claim_validation.py \
		tests/test_process_graph.py \
		tests/test_task_compiler.py \
		tests/test_chat_service.py \
		tests/test_llm_client.py \
		tests/test_reported_reconstruction.py \
		tests/test_decision_robustness.py

reproduce-paper:
	PYTHONPATH=.:src $(PYTHON) scripts/reproduce_paper_release.py --python $(PYTHON) --node $(NODE)

verify-paper-release:
	PYTHONPATH=.:src $(PYTHON) scripts/reproduce_paper_release.py --python $(PYTHON) --node $(NODE) --full-tests

audit-paper-release:
	PYTHONPATH=.:src $(PYTHON) scripts/audit_manuscript_release_consistency_v1.py

chat:
	PYTHONPATH=src $(PYTHON) app/chat_server.py

compile-task-metal:
	PYTHONPATH=src $(PYTHON) scripts/compile_task_spec.py --task configs/task_specs/metal_recovery_yield_v1.json --output results/task_compiler/metal_recovery_yield_v1.json

audit-task-metal:
	PYTHONPATH=src $(PYTHON) scripts/audit_task_corpus_availability.py --task configs/task_specs/metal_recovery_yield_v1.json --output-dir data/corpus/discovery/open_world_tasks/metal_recovery_yield_v1

audit-task-thermal:
	PYTHONPATH=src $(PYTHON) scripts/audit_task_corpus_availability.py --task configs/task_specs/thermochemical_product_yield_v1.json --output-dir data/corpus/discovery/open_world_tasks/thermochemical_product_yield_v1

compare-task-audits:
	PYTHONPATH=src $(PYTHON) scripts/compare_task_availability.py --audit data/corpus/discovery/open_world_tasks/metal_recovery_yield_v1/availability_audit.json --audit data/corpus/discovery/open_world_tasks/thermochemical_product_yield_v1/availability_audit.json --output data/corpus/discovery/open_world_tasks/task_selection_audit_v1.json

retrieve-task-thermal-pilot:
	PYTHONPATH=src $(PYTHON) scripts/retrieve_task_pilot.py --config configs/task_pilots/thermochemical_development_v1.json --output-dir data/corpus/fulltext/open_world_tasks/thermochemical_product_yield_v1/development

compile-task-thermal-pilot:
	PYTHONPATH=src $(PYTHON) scripts/compile_task_spec.py --task configs/task_specs/thermochemical_product_yield_v1.json --corpus data/corpus/fulltext/open_world_tasks/thermochemical_product_yield_v1/development --output data/corpus/discovery/open_world_tasks/thermochemical_product_yield_development_v1/compiled_task_pilot.json

compile-task-thermal-pilot-llm:
	PYTHONPATH=src $(PYTHON) scripts/compile_task_spec.py --task configs/task_specs/thermochemical_product_yield_v1.json --corpus data/corpus/fulltext/open_world_tasks/thermochemical_product_yield_v1/development --induce-fields-with-model --model gpt-5.6-terra --reasoning-effort low --timeout 120 --induction-document-attempts 1 --induction-chars-per-document 6000 --claim-cache-dir data/corpus/discovery/open_world_tasks/thermochemical_product_yield_development_v1/compiled_task_pilot_llm.claims --output data/corpus/discovery/open_world_tasks/thermochemical_product_yield_development_v1/compiled_task_pilot_llm.json

audit-task-thermal-pilot:
	PYTHONPATH=src $(PYTHON) scripts/audit_task_pilot_runs.py --pilot-config configs/task_pilots/thermochemical_development_v1.json --compiled-task data/corpus/discovery/open_world_tasks/thermochemical_product_yield_development_v1/compiled_task_pilot_llm.json --runs-root results/task_runs/thermochemical_product_yield_development_v1 --output data/corpus/discovery/open_world_tasks/thermochemical_product_yield_development_v1/development_run_audit.json

run-task-agent:
	PYTHONPATH=src $(PYTHON) scripts/run_task_conditioned_agent.py --input $(INPUT) --task $(TASK) --output-dir $(OUTPUT) $(foreach corpus,$(CORPUS),--development-corpus $(corpus))

prepare-before-human:
	PYTHONPATH=src $(PYTHON) scripts/prepare_all_before_human.py

import-human-workbook:
	PYTHONPATH=src $(PYTHON) scripts/import_final_human_workbook.py --apply

audit-automatic-artifacts:
	PYTHONPATH=src $(PYTHON) scripts/audit_automatic_artifacts.py

benchmark-fixed:
	PYTHONPATH=src $(PYTHON) scripts/run_fixed_paper_benchmark.py

validate-corpus:
	PYTHONPATH=src $(PYTHON) scripts/validate_corpus_study.py

validate-tracks:
	PYTHONPATH=src $(PYTHON) scripts/validate_study_tracks.py

plan-sample-sizes:
	PYTHONPATH=src $(PYTHON) scripts/plan_sample_sizes.py

run-formal-generic:
	PYTHONPATH=src $(PYTHON) scripts/run_formal_generic_candidate_benchmark.py

score-formal-generic:
	PYTHONPATH=src $(PYTHON) scripts/score_formal_generic_evaluation.py

build-generic-gold:
	PYTHONPATH=src $(PYTHON) scripts/build_generic_gold_packet.py

discover-corpus:
	PYTHONPATH=src $(PYTHON) scripts/discover_cementitious_corpus.py

download-open-corpus:
	PYTHONPATH=src $(PYTHON) scripts/download_open_corpus_pdfs.py

recover-open-corpus:
	PYTHONPATH=src $(PYTHON) scripts/recover_open_corpus_pdfs.py

screen-fulltexts:
	PYTHONPATH=src $(PYTHON) scripts/screen_cementitious_fulltexts.py

build-screening-reference:
	PYTHONPATH=src $(PYTHON) scripts/build_screening_human_reference_packet.py

score-screening-validation:
	PYTHONPATH=src $(PYTHON) scripts/score_screening_validation.py

freeze-cementitious-development:
	PYTHONPATH=src $(PYTHON) scripts/freeze_cementitious_extraction_development.py

freeze-formal-cementitious:
	PYTHONPATH=src $(PYTHON) scripts/freeze_formal_cementitious_candidates.py

run-formal-cementitious:
	PYTHONPATH=src $(PYTHON) scripts/run_formal_cementitious_candidate_batch.py

assemble-formal-cementitious:
	PYTHONPATH=src $(PYTHON) scripts/assemble_formal_cementitious_candidates.py

cementitious-learning-curve:
	PYTHONPATH=src $(PYTHON) scripts/run_exploratory_cementitious_learning_curve.py

freeze-cementitious-adaptation-v2:
	PYTHONPATH=src $(PYTHON) scripts/freeze_cementitious_adaptation_v2.py

run-cementitious-adaptation-v2:
	PYTHONPATH=src $(PYTHON) scripts/run_cementitious_adaptation_v2.py --workers 2

freeze-cementitious-unseen-v2:
	PYTHONPATH=src $(PYTHON) scripts/freeze_cementitious_unseen_v2.py

run-cementitious-unseen-v2:
	PYTHONPATH=src $(PYTHON) scripts/run_cementitious_unseen_v2.py --workers 2

assemble-cementitious-unseen-v2:
	PYTHONPATH=src $(PYTHON) scripts/assemble_cementitious_unseen_v2.py

cementitious-unseen-v2-learning-curve:
	PYTHONPATH=src $(PYTHON) scripts/run_cementitious_unseen_v2_learning_curve.py

audit-cementitious-unseen-v2-learning:
	PYTHONPATH=src $(PYTHON) scripts/audit_cementitious_unseen_v2_learning_decision.py

discover-cementitious-checkpoint-v3:
	PYTHONPATH=src $(PYTHON) scripts/discover_cementitious_checkpoint_v3.py

recover-cementitious-checkpoint-v3:
	PYTHONPATH=src $(PYTHON) scripts/recover_cementitious_checkpoint_v3.py --workers 3

freeze-cementitious-checkpoint-v3:
	PYTHONPATH=src $(PYTHON) scripts/freeze_cementitious_checkpoint_v3.py --max-candidates 160

run-cementitious-checkpoint-v3:
	PYTHONPATH=src $(PYTHON) scripts/run_cementitious_checkpoint_v3.py --workers 2

assemble-cementitious-checkpoint-v3:
	PYTHONPATH=src $(PYTHON) scripts/assemble_cementitious_checkpoint_v3.py

cementitious-checkpoint-v3-learning-curve:
	PYTHONPATH=src $(PYTHON) scripts/run_cementitious_checkpoint_v3_learning_curve.py

freeze-cementitious-checkpoint-v4:
	PYTHONPATH=src $(PYTHON) scripts/freeze_cementitious_checkpoint_v4.py

run-cementitious-checkpoint-v4:
	PYTHONPATH=src $(PYTHON) scripts/run_cementitious_checkpoint_v3.py --workers 6 --manifest data/corpus/discovery/cementitious_v3_checkpoint/cementitious_checkpoint_v4_manifest.csv --config configs/cementitious_checkpoint_v4.json --output-dir results/cementitious_checkpoint_v4 --pipeline-path scripts/freeze_cementitious_checkpoint_v4.py --pipeline-path configs/cementitious_checkpoint_v4_sources.json --pipeline-path configs/cementitious_checkpoint_v4_learning_curve.json

assemble-cementitious-checkpoint-v4:
	PYTHONPATH=src $(PYTHON) scripts/assemble_cementitious_checkpoint_v3.py --sources-config configs/cementitious_checkpoint_v4_sources.json

cementitious-checkpoint-v4-learning-curve:
	PYTHONWARNINGS=ignore PYTHONPATH=src $(PYTHON) scripts/run_cementitious_checkpoint_v3_learning_curve.py --input results/cementitious_checkpoint_v4/combined_datasets/combined_agent_model_ready_features.csv --output-dir results/cementitious_checkpoint_v4/learning_curve --config configs/cementitious_checkpoint_v4_learning_curve.json

audit-cementitious-machine-stop:
	PYTHONPATH=src $(PYTHON) scripts/audit_cementitious_machine_phase_stop.py

freeze-cementitious-gold-sample:
	PYTHONPATH=src $(PYTHON) scripts/freeze_cementitious_gold_sample.py

cementitious-extract:
	PYTHONPATH=src $(PYTHON) scripts/run_cementitious_extraction.py

cementitious-development-batch:
	PYTHONPATH=src $(PYTHON) scripts/run_cementitious_development_batch.py

assemble-cementitious-development:
	PYTHONPATH=src $(PYTHON) scripts/assemble_cementitious_development_datasets.py

audit-cementitious-development:
	PYTHONPATH=src $(PYTHON) scripts/audit_cementitious_development_runs.py

generic-ablation:
	PYTHONPATH=src $(PYTHON) scripts/run_generic_ablation_study.py

audit-readiness:
	PYTHONPATH=src $(PYTHON) scripts/audit_prepublication_readiness.py

generic-copper:
	PYTHONPATH=src $(PYTHON) scripts/run_generic_agent.py --input data/raw/public_cases/copper_slag_performance_2023/case_text.txt --output-dir results/generic_runs/copper_text_v02

generic-membrane:
	PYTHONPATH=src $(PYTHON) scripts/run_generic_agent.py --input data/raw/public_cases/graphite_tailings_membrane_2026/case_text.txt --output-dir results/generic_runs/membrane_text_v02

copper-slag:
	PYTHONPATH=src $(PYTHON) scripts/reproduce_copper_slag_case.py

copper-slag-render:
	PYTHONPATH=src $(PYTHON) scripts/reproduce_copper_slag_case.py --render

graphite-membrane:
	PYTHONPATH=src $(PYTHON) scripts/reproduce_graphite_membrane_case.py

graphite-membrane-render:
	PYTHONPATH=src $(PYTHON) scripts/reproduce_graphite_membrane_case.py --render

graphite-membrane-llm-render:
	PYTHONPATH=src $(PYTHON) scripts/reproduce_graphite_membrane_case.py --with-llm --render
