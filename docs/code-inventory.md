# Inventário do código

[Documentação](README.md) · [Reprodutibilidade](reproducibility.md)

A árvore auditada contém **163 ficheiros Python em src/**, dos quais **152 módulos funcionais** e **11 inicializadores**. A pasta de testes tem **31 ficheiros Python**. Estes números contam ficheiros, com os casos pytest, parametrizações e seleções registados separadamente.

## Pré-processamento e análise de dados

- [src/preprocessing/analyze_all_datasets.py](../src/preprocessing/analyze_all_datasets.py)
- [src/preprocessing/analyze_attack_timeline.py](../src/preprocessing/analyze_attack_timeline.py)
- [src/preprocessing/analyze_distribution_shift.py](../src/preprocessing/analyze_distribution_shift.py)
- [src/preprocessing/analyze_hourly.py](../src/preprocessing/analyze_hourly.py)
- [src/preprocessing/analyze_ip_shift.py](../src/preprocessing/analyze_ip_shift.py)
- [src/preprocessing/analyze_temporal.py](../src/preprocessing/analyze_temporal.py)
- [src/preprocessing/analyze_v2_attack_hours.py](../src/preprocessing/analyze_v2_attack_hours.py)
- [src/preprocessing/analyze_v2_attack_runs.py](../src/preprocessing/analyze_v2_attack_runs.py)
- [src/preprocessing/analyze_v2b_distribution_shift.py](../src/preprocessing/analyze_v2b_distribution_shift.py)
- [src/preprocessing/audit_raw_features.py](../src/preprocessing/audit_raw_features.py)
- [src/preprocessing/create_pilot_dataset.py](../src/preprocessing/create_pilot_dataset.py)
- [src/preprocessing/create_temporal_features.py](../src/preprocessing/create_temporal_features.py)
- [src/preprocessing/create_v2_minute_features.py](../src/preprocessing/create_v2_minute_features.py)
- [src/preprocessing/evaluate_temporal_splits.py](../src/preprocessing/evaluate_temporal_splits.py)
- [src/preprocessing/evaluate_v2_windows.py](../src/preprocessing/evaluate_v2_windows.py)
- [src/preprocessing/evaluate_window_sizes.py](../src/preprocessing/evaluate_window_sizes.py)
- [src/preprocessing/explore_dataset.py](../src/preprocessing/explore_dataset.py)
- [src/preprocessing/fix_pilot_dataset.py](../src/preprocessing/fix_pilot_dataset.py)
- [src/preprocessing/prepare_model_data.py](../src/preprocessing/prepare_model_data.py)
- [src/preprocessing/prepare_v2_ip_generalization.py](../src/preprocessing/prepare_v2_ip_generalization.py)
- [src/preprocessing/prepare_v2_temporal_data.py](../src/preprocessing/prepare_v2_temporal_data.py)
- [src/preprocessing/prepare_v2c_internal_validation.py](../src/preprocessing/prepare_v2c_internal_validation.py)
- [src/preprocessing/validate_pilot_dataset.py](../src/preprocessing/validate_pilot_dataset.py)

## Modelos sequenciais

- [src/models/factory.py](../src/models/factory.py)
- [src/models/gru.py](../src/models/gru.py)
- [src/models/lstm.py](../src/models/lstm.py)
- [src/models/privacy_variants.py](../src/models/privacy_variants.py)
- [src/models/transformer.py](../src/models/transformer.py)

## Treino centralizado

- [src/training/train_gru.py](../src/training/train_gru.py)
- [src/training/train_lstm.py](../src/training/train_lstm.py)
- [src/training/train_transformer.py](../src/training/train_transformer.py)
- [src/training/train_v2.py](../src/training/train_v2.py)
- [src/training/train_v2c.py](../src/training/train_v2c.py)
- [src/training/train_v2c_final.py](../src/training/train_v2c_final.py)

## Aprendizagem federada e demonstrações históricas

- [src/federated/check_aggregation_order.py](../src/federated/check_aggregation_order.py)
- [src/federated/check_fedavg_aggregation.py](../src/federated/check_fedavg_aggregation.py)
- [src/federated/check_fedavg_equivalence.py](../src/federated/check_fedavg_equivalence.py)
- [src/federated/check_flower_serialization.py](../src/federated/check_flower_serialization.py)
- [src/federated/check_reproducibility.py](../src/federated/check_reproducibility.py)
- [src/federated/compare_local_updates.py](../src/federated/compare_local_updates.py)
- [src/federated/create_client_partitions.py](../src/federated/create_client_partitions.py)
- [src/federated/create_v2c_client_partitions.py](../src/federated/create_v2c_client_partitions.py)
- [src/federated/create_v2c_final_client_partitions.py](../src/federated/create_v2c_final_client_partitions.py)
- [src/federated/demo_20rounds_benign.py](../src/federated/demo_20rounds_benign.py)
- [src/federated/demo_20rounds_benign_server.py](../src/federated/demo_20rounds_benign_server.py)
- [src/federated/demo_20rounds_malicious.py](../src/federated/demo_20rounds_malicious.py)
- [src/federated/demo_20rounds_malicious_server.py](../src/federated/demo_20rounds_malicious_server.py)
- [src/federated/demo_compare.py](../src/federated/demo_compare.py)
- [src/federated/demo_flower.py](../src/federated/demo_flower.py)
- [src/federated/demo_flower_client.py](../src/federated/demo_flower_client.py)
- [src/federated/demo_flower_server.py](../src/federated/demo_flower_server.py)
- [src/federated/demo_malicious.py](../src/federated/demo_malicious.py)
- [src/federated/demo_malicious_client.py](../src/federated/demo_malicious_client.py)
- [src/federated/demo_malicious_server.py](../src/federated/demo_malicious_server.py)
- [src/federated/demo_predict.py](../src/federated/demo_predict.py)
- [src/federated/experiment_data.py](../src/federated/experiment_data.py)
- [src/federated/flower_client.py](../src/federated/flower_client.py)
- [src/federated/flower_client_v2c.py](../src/federated/flower_client_v2c.py)
- [src/federated/flower_client_v2c_final.py](../src/federated/flower_client_v2c_final.py)
- [src/federated/flower_server.py](../src/federated/flower_server.py)
- [src/federated/flower_server_v2c.py](../src/federated/flower_server_v2c.py)
- [src/federated/flower_server_v2c_final.py](../src/federated/flower_server_v2c_final.py)
- [src/federated/local_training.py](../src/federated/local_training.py)
- [src/federated/run_experiment.py](../src/federated/run_experiment.py)
- [src/federated/run_flower_simulation.py](../src/federated/run_flower_simulation.py)
- [src/federated/run_flower_simulation_v2c.py](../src/federated/run_flower_simulation_v2c.py)
- [src/federated/run_flower_simulation_v2c_final.py](../src/federated/run_flower_simulation_v2c_final.py)
- [src/federated/telemetry.py](../src/federated/telemetry.py)
- [src/federated/train_fedavg_gru.py](../src/federated/train_fedavg_gru.py)

## Integridade, referências e agregação robusta

- [src/evaluation/audit_aggregation_experiment.py](../src/evaluation/audit_aggregation_experiment.py)
- [src/evaluation/compare_security_robustness.py](../src/evaluation/compare_security_robustness.py)
- [src/evaluation/consolidate_aggregation_utility.py](../src/evaluation/consolidate_aggregation_utility.py)
- [src/evaluation/consolidate_security_baselines.py](../src/evaluation/consolidate_security_baselines.py)
- [src/evaluation/evaluate_aggregation_robustness.py](../src/evaluation/evaluate_aggregation_robustness.py)
- [src/evaluation/evaluate_contribution_integrity.py](../src/evaluation/evaluate_contribution_integrity.py)
- [src/evaluation/evaluate_robust_aggregation.py](../src/evaluation/evaluate_robust_aggregation.py)
- [src/evaluation/plot_aggregation_robustness.py](../src/evaluation/plot_aggregation_robustness.py)
- [src/evaluation/plot_aggregation_utility.py](../src/evaluation/plot_aggregation_utility.py)
- [src/evaluation/plot_security_baselines.py](../src/evaluation/plot_security_baselines.py)
- [src/federated/contribution_validation.py](../src/federated/contribution_validation.py)
- [src/federated/robust_aggregation.py](../src/federated/robust_aggregation.py)
- [src/federated/run_aggregation_experiment.py](../src/federated/run_aggregation_experiment.py)
- [src/federated/run_robustness_pilot.py](../src/federated/run_robustness_pilot.py)
- [src/federated/startup_conditions.py](../src/federated/startup_conditions.py)

## Privacidade diferencial e indicadores sintéticos

- [src/evaluation/audit_privacy_pilot.py](../src/evaluation/audit_privacy_pilot.py)
- [src/evaluation/build_privacy_matrix_review.py](../src/evaluation/build_privacy_matrix_review.py)
- [src/evaluation/build_privacy_pilot_review.py](../src/evaluation/build_privacy_pilot_review.py)
- [src/evaluation/consolidate_privacy_matrix.py](../src/evaluation/consolidate_privacy_matrix.py)
- [src/evaluation/evaluate_record_privacy.py](../src/evaluation/evaluate_record_privacy.py)
- [src/evaluation/plot_privacy_matrix.py](../src/evaluation/plot_privacy_matrix.py)
- [src/evaluation/plot_synthetic_membership.py](../src/evaluation/plot_synthetic_membership.py)
- [src/evaluation/plot_synthetic_patterns.py](../src/evaluation/plot_synthetic_patterns.py)
- [src/evaluation/run_synthetic_membership.py](../src/evaluation/run_synthetic_membership.py)
- [src/evaluation/run_synthetic_pattern_audit.py](../src/evaluation/run_synthetic_pattern_audit.py)
- [src/evaluation/synthetic_membership_privacy.py](../src/evaluation/synthetic_membership_privacy.py)
- [src/evaluation/synthetic_pattern_evaluation.py](../src/evaluation/synthetic_pattern_evaluation.py)
- [src/evaluation/synthetic_pattern_inputs.py](../src/evaluation/synthetic_pattern_inputs.py)
- [src/evaluation/validate_secure_privacy.py](../src/evaluation/validate_secure_privacy.py)
- [src/federated/privacy_pilot_client.py](../src/federated/privacy_pilot_client.py)
- [src/federated/record_privacy.py](../src/federated/record_privacy.py)
- [src/federated/run_privacy_matrix.py](../src/federated/run_privacy_matrix.py)
- [src/federated/run_privacy_pilot.py](../src/federated/run_privacy_pilot.py)

## Identidade, envelope e conformidade de comunicação

- [src/evaluation/run_communication_conformance.py](../src/evaluation/run_communication_conformance.py)
- [src/federated/communication_envelope.py](../src/federated/communication_envelope.py)
- [src/federated/communication_identity.py](../src/federated/communication_identity.py)
- [src/federated/secure_loopback.py](../src/federated/secure_loopback.py)

## Comunicação multiprocesso e enquadramento

- [src/evaluation/communication_lab/analysis.py](../src/evaluation/communication_lab/analysis.py)
- [src/evaluation/communication_lab/conformance.py](../src/evaluation/communication_lab/conformance.py)
- [src/evaluation/communication_lab/consolidate.py](../src/evaluation/communication_lab/consolidate.py)
- [src/evaluation/communication_lab/contracts.py](../src/evaluation/communication_lab/contracts.py)
- [src/evaluation/communication_lab/figures.py](../src/evaluation/communication_lab/figures.py)
- [src/evaluation/communication_lab/resume_matrix.py](../src/evaluation/communication_lab/resume_matrix.py)
- [src/evaluation/communication_lab/runner.py](../src/evaluation/communication_lab/runner.py)
- [src/evaluation/communication_lab/trust.py](../src/evaluation/communication_lab/trust.py)
- [src/evaluation/communication_lab/wire.py](../src/evaluation/communication_lab/wire.py)
- [src/evaluation/communication_lab/workers.py](../src/evaluation/communication_lab/workers.py)

## Diagnóstico e recuperação de comunicação

- [src/evaluation/communication_recovery/diagnostic.py](../src/evaluation/communication_recovery/diagnostic.py)
- [src/evaluation/communication_recovery/recover.py](../src/evaluation/communication_recovery/recover.py)

## Estabilidade e consolidação de comunicação

- [src/evaluation/communication_stability/consolidation.py](../src/evaluation/communication_stability/consolidation.py)
- [src/evaluation/communication_stability/experiment.py](../src/evaluation/communication_stability/experiment.py)
- [src/evaluation/communication_stability/extension.py](../src/evaluation/communication_stability/extension.py)

## SecAgg+ e conformidade

- [src/evaluation/secagg_conformance/reference.py](../src/evaluation/secagg_conformance/reference.py)
- [src/evaluation/secagg_conformance/runner.py](../src/evaluation/secagg_conformance/runner.py)
- [src/evaluation/secagg_conformance/transport.py](../src/evaluation/secagg_conformance/transport.py)

## SecAgg+ e benchmark emparelhado

- [src/evaluation/secagg_matrix/analysis.py](../src/evaluation/secagg_matrix/analysis.py)
- [src/evaluation/secagg_matrix/consolidate.py](../src/evaluation/secagg_matrix/consolidate.py)
- [src/evaluation/secagg_matrix/figures.py](../src/evaluation/secagg_matrix/figures.py)
- [src/evaluation/secagg_matrix/protocol.py](../src/evaluation/secagg_matrix/protocol.py)
- [src/evaluation/secagg_matrix/runner.py](../src/evaluation/secagg_matrix/runner.py)
- [src/evaluation/secagg_matrix/workers.py](../src/evaluation/secagg_matrix/workers.py)

## Avaliação histórica e eficiência

- [src/evaluation/benchmark_v2_models.py](../src/evaluation/benchmark_v2_models.py)
- [src/evaluation/compare_centralized_federated_gru.py](../src/evaluation/compare_centralized_federated_gru.py)
- [src/evaluation/compare_centralized_federated_models.py](../src/evaluation/compare_centralized_federated_models.py)
- [src/evaluation/compare_models.py](../src/evaluation/compare_models.py)
- [src/evaluation/evaluate_v2_baselines.py](../src/evaluation/evaluate_v2_baselines.py)
- [src/evaluation/evaluate_v2_test.py](../src/evaluation/evaluate_v2_test.py)
- [src/evaluation/evaluate_v2c_final.py](../src/evaluation/evaluate_v2c_final.py)
- [src/evaluation/evaluate_v2c_mixed_ips.py](../src/evaluation/evaluate_v2c_mixed_ips.py)

## Consolidação científica e divulgação

- [src/evaluation/consolidate_phase_5a.py](../src/evaluation/consolidate_phase_5a.py)
- [src/evaluation/export_academic_results.py](../src/evaluation/export_academic_results.py)
- [src/evaluation/plot_academic_results.py](../src/evaluation/plot_academic_results.py)

## Diagnóstico de latência · Fase 5B

- [src/evaluation/phase_5b_analysis.py](../src/evaluation/phase_5b_analysis.py)
- [src/evaluation/phase_5b_latency.py](../src/evaluation/phase_5b_latency.py)

## Protótipo integrado · Fase 5C

- [src/evaluation/phase_5c_integrated.py](../src/evaluation/phase_5c_integrated.py)
- [src/evaluation/phase_5c_transport.py](../src/evaluation/phase_5c_transport.py)

## Estratégias de aprendizagem e inferência · Fase 5D.2

- [src/evaluation/phase_5d2_analysis.py](../src/evaluation/phase_5d2_analysis.py)
- [src/evaluation/phase_5d2_design.py](../src/evaluation/phase_5d2_design.py)
- [src/evaluation/phase_5d2_inference.py](../src/evaluation/phase_5d2_inference.py)
- [src/evaluation/phase_5d2_learning.py](../src/evaluation/phase_5d2_learning.py)

## Inicializadores de pacotes

- [src/__init__.py](../src/__init__.py)
- [src/evaluation/__init__.py](../src/evaluation/__init__.py)
- [src/evaluation/communication_lab/__init__.py](../src/evaluation/communication_lab/__init__.py)
- [src/evaluation/communication_recovery/__init__.py](../src/evaluation/communication_recovery/__init__.py)
- [src/evaluation/communication_stability/__init__.py](../src/evaluation/communication_stability/__init__.py)
- [src/evaluation/secagg_conformance/__init__.py](../src/evaluation/secagg_conformance/__init__.py)
- [src/evaluation/secagg_matrix/__init__.py](../src/evaluation/secagg_matrix/__init__.py)
- [src/federated/__init__.py](../src/federated/__init__.py)
- [src/models/__init__.py](../src/models/__init__.py)
- [src/preprocessing/__init__.py](../src/preprocessing/__init__.py)
- [src/training/__init__.py](../src/training/__init__.py)

## Ficheiros de testes

A disponibilidade de dados, arquivos e dependências depende da seleção. [Guia de execução](reproducibility.md).

- [tests/test_aggregation_experiment.py](../tests/test_aggregation_experiment.py)
- [tests/test_aggregation_robustness.py](../tests/test_aggregation_robustness.py)
- [tests/test_aggregation_utility.py](../tests/test_aggregation_utility.py)
- [tests/test_communication_stability.py](../tests/test_communication_stability.py)
- [tests/test_condition_artifacts.py](../tests/test_condition_artifacts.py)
- [tests/test_contribution_validation.py](../tests/test_contribution_validation.py)
- [tests/test_environment.py](../tests/test_environment.py)
- [tests/test_fedavg.py](../tests/test_fedavg.py)
- [tests/test_models.py](../tests/test_models.py)
- [tests/test_multiprocess_communication.py](../tests/test_multiprocess_communication.py)
- [tests/test_phase_5a_consolidation.py](../tests/test_phase_5a_consolidation.py)
- [tests/test_phase_5b_latency.py](../tests/test_phase_5b_latency.py)
- [tests/test_phase_5c_integrated.py](../tests/test_phase_5c_integrated.py)
- [tests/test_phase_5d1_review.py](../tests/test_phase_5d1_review.py)
- [tests/test_phase_5d2_evaluation.py](../tests/test_phase_5d2_evaluation.py)
- [tests/test_privacy_matrix.py](../tests/test_privacy_matrix.py)
- [tests/test_privacy_matrix_consolidation.py](../tests/test_privacy_matrix_consolidation.py)
- [tests/test_privacy_pilot.py](../tests/test_privacy_pilot.py)
- [tests/test_record_privacy.py](../tests/test_record_privacy.py)
- [tests/test_robust_aggregation.py](../tests/test_robust_aggregation.py)
- [tests/test_robustness_pilot.py](../tests/test_robustness_pilot.py)
- [tests/test_secagg_conformance.py](../tests/test_secagg_conformance.py)
- [tests/test_secagg_matrix.py](../tests/test_secagg_matrix.py)
- [tests/test_secure_communication.py](../tests/test_secure_communication.py)
- [tests/test_security_baselines.py](../tests/test_security_baselines.py)
- [tests/test_security_experiment.py](../tests/test_security_experiment.py)
- [tests/test_security_robustness.py](../tests/test_security_robustness.py)
- [tests/test_synthetic_membership.py](../tests/test_synthetic_membership.py)
- [tests/test_synthetic_pattern_audit.py](../tests/test_synthetic_pattern_audit.py)

## Segurança e integridade de manutenção

- [Carregamento de checkpoints tensor-only](../src/evaluation/checkpoints.py)
- [Verificação de integridade histórica](../src/evaluation/historical_integrity.py)
- [Validação de diretórios privados](../src/evaluation/private_output.py)
- [Seleção de testes](../tests/conftest.py)
- [Regressões 5E](../tests/test_phase_5e_safety.py)
