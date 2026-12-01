# Inventário técnico do código

[← Índice da documentação](README.md)

Este inventário identifica os scripts Python do projeto **SRSI — Deteção de Anomalias em Redes IoT**, agrupados pela estrutura real do repositório. As descrições sintetizam a finalidade de cada módulo; os nomes dos ficheiros, os imports e os caminhos de dados/resultados permanecem inalterados.

## Percurso experimental

| Fase | Módulos de referência |
|---|---|
| Exploração e preparação V2 | `src/preprocessing/create_v2_minute_features.py` |
| V2-B — treino e simulação | `src/training/train_v2.py`, `src/federated/run_flower_simulation.py` |
| V2-C — separação e validação interna | `src/preprocessing/prepare_v2_ip_generalization.py`, `src/preprocessing/prepare_v2c_internal_validation.py`, `src/training/train_v2c.py`, `src/federated/run_flower_simulation_v2c.py` |
| V2-C — treino final | `src/training/train_v2c_final.py`, `src/federated/run_flower_simulation_v2c_final.py` |
| V2-C — avaliação final (já realizada) | `src/evaluation/evaluate_v2c_final.py` |
| Demonstração histórica de segurança — Flower/Ray e model poisoning | `src/federated/demo_20rounds_benign.py`, `src/federated/demo_20rounds_malicious.py`, `src/federated/demo_malicious_client.py` |
| Fase 1A — referência benigna Flower in-process | `src/federated/run_experiment.py`, `configs/security_experiments.json` |
| Fase 2A — correção matemática | `src/federated/robust_aggregation.py`, `src/evaluation/evaluate_robust_aggregation.py` |
| Fase 2B — utilidade benigna | `src/federated/run_aggregation_experiment.py`, `src/evaluation/consolidate_aggregation_utility.py` |
| Fase 2C — sensibilidade sintética | `src/evaluation/evaluate_aggregation_robustness.py` |

Os scripts exploratórios e as experiências anteriores continuam arquivados por razões de rastreabilidade. **Não voltar a executar o teste final V2-C** nem utilizar os seus resultados para selecionar modelos.

## `src/models/`

| Script | Responsabilidade |
|---|---|
| [`gru.py`](../src/models/gru.py) | Definição do modelo GRU. |
| [`lstm.py`](../src/models/lstm.py) | Definição do modelo LSTM. |
| [`transformer.py`](../src/models/transformer.py) | Definição do modelo Transformer. |

O módulo [`factory.py`](../src/models/factory.py) instancia as arquiteturas da Fase 1A com os parâmetros históricos e calcula hashes dos estados dos modelos.

## `src/preprocessing/`

| Script | Responsabilidade |
|---|---|
| [`analyze_all_datasets.py`](../src/preprocessing/analyze_all_datasets.py) | Análise exploratória dos conjuntos de dados. |
| [`analyze_attack_timeline.py`](../src/preprocessing/analyze_attack_timeline.py) | Análise temporal das ocorrências de ataque. |
| [`analyze_distribution_shift.py`](../src/preprocessing/analyze_distribution_shift.py) | Análise de diferenças de distribuição entre conjuntos. |
| [`analyze_hourly.py`](../src/preprocessing/analyze_hourly.py) | Análise exploratória por hora. |
| [`analyze_ip_shift.py`](../src/preprocessing/analyze_ip_shift.py) | Análise de alterações de distribuição por IP. |
| [`analyze_temporal.py`](../src/preprocessing/analyze_temporal.py) | Análise exploratória temporal. |
| [`analyze_v2_attack_hours.py`](../src/preprocessing/analyze_v2_attack_hours.py) | Análise das horas associadas a ataques V2. |
| [`analyze_v2_attack_runs.py`](../src/preprocessing/analyze_v2_attack_runs.py) | Análise de sequências consecutivas de ataques V2. |
| [`analyze_v2b_distribution_shift.py`](../src/preprocessing/analyze_v2b_distribution_shift.py) | Análise da mudança de distribuição na V2-B. |
| [`audit_raw_features.py`](../src/preprocessing/audit_raw_features.py) | Auditoria das características dos dados brutos. |
| [`create_pilot_dataset.py`](../src/preprocessing/create_pilot_dataset.py) | Construção do conjunto piloto inicial. |
| [`create_temporal_features.py`](../src/preprocessing/create_temporal_features.py) | Construção de características temporais exploratórias. |
| [`create_v2_minute_features.py`](../src/preprocessing/create_v2_minute_features.py) | Agregação das características V2 por minuto e IP. |
| [`evaluate_temporal_splits.py`](../src/preprocessing/evaluate_temporal_splits.py) | Análise de alternativas de divisão temporal. |
| [`evaluate_v2_windows.py`](../src/preprocessing/evaluate_v2_windows.py) | Avaliação exploratória das janelas da V2. |
| [`evaluate_window_sizes.py`](../src/preprocessing/evaluate_window_sizes.py) | Análise de diferentes tamanhos de janela. |
| [`explore_dataset.py`](../src/preprocessing/explore_dataset.py) | Exploração inicial do dataset. |
| [`fix_pilot_dataset.py`](../src/preprocessing/fix_pilot_dataset.py) | Correções na preparação do dataset piloto. |
| [`prepare_model_data.py`](../src/preprocessing/prepare_model_data.py) | Preparação de dados para modelos da fase inicial. |
| [`prepare_v2_ip_generalization.py`](../src/preprocessing/prepare_v2_ip_generalization.py) | Preparação do protocolo V2-C com separação por IP. |
| [`prepare_v2_temporal_data.py`](../src/preprocessing/prepare_v2_temporal_data.py) | Preparação da divisão temporal da V2-B. |
| [`prepare_v2c_internal_validation.py`](../src/preprocessing/prepare_v2c_internal_validation.py) | Preparação do treino/validação internos com IPs disjuntos. |
| [`validate_pilot_dataset.py`](../src/preprocessing/validate_pilot_dataset.py) | Verificações sobre o dataset piloto. |

## `src/training/`

| Script | Responsabilidade |
|---|---|
| [`train_gru.py`](../src/training/train_gru.py) | Treino da GRU na fase inicial. |
| [`train_lstm.py`](../src/training/train_lstm.py) | Treino da LSTM na fase inicial. |
| [`train_transformer.py`](../src/training/train_transformer.py) | Treino do Transformer na fase inicial. |
| [`train_v2.py`](../src/training/train_v2.py) | Treino centralizado V2-B. |
| [`train_v2c.py`](../src/training/train_v2c.py) | Treino centralizado da validação interna V2-C. |
| [`train_v2c_final.py`](../src/training/train_v2c_final.py) | Treino centralizado final V2-C, segundo o protocolo congelado. |

## `src/federated/`

Na Fase 1A, [`experiment_data.py`](../src/federated/experiment_data.py) valida os artefactos internos, [`local_training.py`](../src/federated/local_training.py) executa o treino benigno, [`run_experiment.py`](../src/federated/run_experiment.py) gere rondas e proveniência e [`telemetry.py`](../src/federated/telemetry.py) regista tempos, RSS e bytes dos tensores serializados. O runner in-process usa o mesmo processo para os cinco clientes. Os lançadores históricos de Flower/Ray correspondem aos percursos de simulação distribuída e a medição de tráfego real requer instrumentação de transporte.

| Script | Responsabilidade |
|---|---|
| [`demo_20rounds_benign.py`](../src/federated/demo_20rounds_benign.py) | Execução da demonstração Flower benigna durante 20 rondas. |
| [`demo_20rounds_benign_server.py`](../src/federated/demo_20rounds_benign_server.py) | Configuração do servidor federado benigno. |
| [`demo_flower_client.py`](../src/federated/demo_flower_client.py) | Cliente legítimo utilizado na demonstração. |
| [`demo_20rounds_malicious.py`](../src/federated/demo_20rounds_malicious.py) | Execução da demonstração com um cliente malicioso. |
| [`demo_20rounds_malicious_server.py`](../src/federated/demo_20rounds_malicious_server.py) | Configuração do servidor no cenário adversarial. |
| [`demo_malicious_client.py`](../src/federated/demo_malicious_client.py) | Cliente que inverte e amplifica a atualização local com fator -10. |
| [`demo_compare.py`](../src/federated/demo_compare.py) | Comparação dos históricos das experiências benignas e adversariais. |
| [`demo_flower.py`](../src/federated/demo_flower.py) | Execução exploratória de uma simulação Flower benigna. |
| [`demo_flower_server.py`](../src/federated/demo_flower_server.py) | Configuração do servidor da demonstração Flower exploratória. |
| [`demo_malicious.py`](../src/federated/demo_malicious.py) | Execução exploratória da simulação com um cliente malicioso. |
| [`demo_malicious_server.py`](../src/federated/demo_malicious_server.py) | Configuração do servidor da demonstração adversarial exploratória. |
| [`demo_predict.py`](../src/federated/demo_predict.py) | Carregamento de um checkpoint GRU federado para realizar previsões na validação interna. |
| [`check_aggregation_order.py`](../src/federated/check_aggregation_order.py) | Verificação da ordem de agregação. |
| [`check_fedavg_aggregation.py`](../src/federated/check_fedavg_aggregation.py) | Verificação da agregação FedAvg. |
| [`check_fedavg_equivalence.py`](../src/federated/check_fedavg_equivalence.py) | Verificação de equivalência de implementações FedAvg. |
| [`check_flower_serialization.py`](../src/federated/check_flower_serialization.py) | Verificação da serialização usada pelo Flower. |
| [`check_reproducibility.py`](../src/federated/check_reproducibility.py) | Verificações de reprodutibilidade. |
| [`compare_local_updates.py`](../src/federated/compare_local_updates.py) | Comparação de atualizações locais. |
| [`create_client_partitions.py`](../src/federated/create_client_partitions.py) | Preparação das partições federadas V2-B. |
| [`create_v2c_client_partitions.py`](../src/federated/create_v2c_client_partitions.py) | Preparação das partições da validação interna V2-C. |
| [`create_v2c_final_client_partitions.py`](../src/federated/create_v2c_final_client_partitions.py) | Preparação das partições federadas finais V2-C. |
| [`flower_client.py`](../src/federated/flower_client.py) | Cliente Flower da experiência V2-B. |
| [`flower_client_v2c.py`](../src/federated/flower_client_v2c.py) | Cliente Flower da validação interna V2-C. |
| [`flower_client_v2c_final.py`](../src/federated/flower_client_v2c_final.py) | Cliente Flower do treino final V2-C. |
| [`flower_server.py`](../src/federated/flower_server.py) | Servidor Flower da experiência V2-B. |
| [`flower_server_v2c.py`](../src/federated/flower_server_v2c.py) | Servidor Flower da validação interna V2-C. |
| [`flower_server_v2c_final.py`](../src/federated/flower_server_v2c_final.py) | Servidor Flower do treino final V2-C. |
| [`run_flower_simulation.py`](../src/federated/run_flower_simulation.py) | Execução da simulação federada V2-B. |
| [`run_flower_simulation_v2c.py`](../src/federated/run_flower_simulation_v2c.py) | Execução da simulação federada interna V2-C. |
| [`run_flower_simulation_v2c_final.py`](../src/federated/run_flower_simulation_v2c_final.py) | Execução da simulação federada final V2-C. |
| [`train_fedavg_gru.py`](../src/federated/train_fedavg_gru.py) | Implementação auxiliar de treino/agregação FedAvg para GRU. |

A Fase 2 reutiliza a validação estrutural de [`contribution_validation.py`](../src/federated/contribution_validation.py). [`robust_aggregation.py`](../src/federated/robust_aggregation.py) implementa as três estratégias e preserva o estado em caso de recusa. [`run_aggregation_experiment.py`](../src/federated/run_aggregation_experiment.py) gere a matriz benigna e regista decisões por ronda, telemetria e proveniência.

## `src/evaluation/`

| Script | Responsabilidade |
|---|---|
| [`benchmark_v2_models.py`](../src/evaluation/benchmark_v2_models.py) | Benchmark dos modelos da experiência V2-B. |
| [`compare_centralized_federated_gru.py`](../src/evaluation/compare_centralized_federated_gru.py) | Comparação centralizado/federado para GRU. |
| [`compare_centralized_federated_models.py`](../src/evaluation/compare_centralized_federated_models.py) | Comparação centralizado/federado para as três arquiteturas. |
| [`compare_models.py`](../src/evaluation/compare_models.py) | Comparação exploratória entre modelos. |
| [`evaluate_v2_baselines.py`](../src/evaluation/evaluate_v2_baselines.py) | Avaliação de baselines da V2. |
| [`evaluate_v2_test.py`](../src/evaluation/evaluate_v2_test.py) | Avaliação do conjunto de teste da V2-B. |
| [`evaluate_v2c_final.py`](../src/evaluation/evaluate_v2c_final.py) | Avaliação final reservada da V2-C; **não repetir nem utilizar para afinação**. |
| [`evaluate_v2c_mixed_ips.py`](../src/evaluation/evaluate_v2c_mixed_ips.py) | Análise interna V2-C dos IPs com classes misturadas. |

### Agregação robusta

- [`evaluate_robust_aggregation.py`](../src/evaluation/evaluate_robust_aggregation.py) compara os resultados da Fase 2A com referências matemáticas.
- [`audit_aggregation_experiment.py`](../src/evaluation/audit_aggregation_experiment.py) verifica a proveniência e os resultados das execuções da Fase 2B.
- [`consolidate_aggregation_utility.py`](../src/evaluation/consolidate_aggregation_utility.py) gera os resumos e as diferenças emparelhadas da Fase 2B.
- [`plot_aggregation_utility.py`](../src/evaluation/plot_aggregation_utility.py) gera as figuras da matriz benigna.
- [`evaluate_aggregation_robustness.py`](../src/evaluation/evaluate_aggregation_robustness.py) avalia os casos sintéticos da Fase 2C.
- [`plot_aggregation_robustness.py`](../src/evaluation/plot_aggregation_robustness.py) representa as distâncias, a sensibilidade à ordem e os custos da Fase 2C.

## Outros módulos e convenções

- Os ficheiros `__init__.py` não são enumerados nas tabelas por serem inicializadores de pacotes.
- Os scripts dependem de imports como `src.models.*` e de caminhos localizados em `data/` e `results/`. Qualquer alteração de nomes ou diretórios requer nova auditoria.
- Para a metodologia, consultar [metodologia](methodology.md), [experiências](experiments/README.md) e [reprodutibilidade](reproducibility.md).
- O protocolo e os resultados finais estão em `results/v2c_final_protocol.json` e `results/v2c_final_results_consolidated.json`.

**Total:** 91 scripts funcionais e de análise em `src/`, excluindo `__init__.py`.

## Testes automatizados

- [`test_models.py`](../tests/test_models.py) verifica forward e gradientes de GRU, LSTM e Transformer.
- [`test_fedavg.py`](../tests/test_fedavg.py) verifica a agregação ponderada Flower com parâmetros sintéticos.
- [`test_environment.py`](../tests/test_environment.py) verifica a integração básica de pandas, NumPy, scikit-learn e PyTorch.
- [`test_security_experiment.py`](../tests/test_security_experiment.py) verifica o protocolo da Fase 1A, a validação dos dados, a reprodutibilidade, os checkpoints, os manifestos e a telemetria com dados sintéticos.

- [`test_robust_aggregation.py`](../tests/test_robust_aggregation.py) verifica a agregação e as recusas da Fase 2A.
- [`test_aggregation_experiment.py`](../tests/test_aggregation_experiment.py) e [`test_aggregation_utility.py`](../tests/test_aggregation_utility.py) verificam a execução e a comparação emparelhada da Fase 2B.
- [`test_aggregation_robustness.py`](../tests/test_aggregation_robustness.py) verifica referências racionais, métricas e preservação do estado no protocolo 2C.

Executar a partir da raiz com `.\.venv\Scripts\python.exe -B -m pytest -p no:cacheprovider -q`.

## Componentes de privacidade da Fase 3

- `src/models/privacy_variants.py` disponibiliza variantes compatíveis com Opacus. `src/federated/record_privacy.py` implementa os slots fixos, treino por amostra e contabilização.
- `src/federated/privacy_pilot_client.py`, `run_privacy_pilot.py` e `run_privacy_matrix.py` integram e orquestram as sessões locais e a matriz. O runner da matriz guarda os resultados reais sob acesso restrito.
- `src/evaluation/evaluate_record_privacy.py` e `validate_secure_privacy.py` verificam o mecanismo com dados artificiais. `audit_privacy_pilot.py`, `consolidate_privacy_matrix.py` e `plot_privacy_matrix.py` servem a auditoria interna de execução. Os módulos `build_privacy_pilot_review.py` e `build_privacy_matrix_review.py` produzem atestados e projeções autorizados.
- `src/evaluation/synthetic_membership_privacy.py`, `run_synthetic_membership.py` e `plot_synthetic_membership.py` implementam o ensaio sintético de pertença. `synthetic_pattern_inputs.py`, `synthetic_pattern_evaluation.py`, `run_synthetic_pattern_audit.py` e `plot_synthetic_patterns.py` compõem o ensaio de sondas fixas da Fase 3C.
- Os cinco planos `configs/phase_3*.json` definem as condições avaliadas. Os testes de privacidade, matriz, consolidação e ensaios sintéticos estão em `tests/`. [Síntese científica](experiments/phase-3-summary.md).

## Componentes da Fase 4

- \`src/federated/communication_identity.py\`, \`communication_envelope.py\` e \`secure_loopback.py\` implementam identidades experimentais, envelopes versionados e aceitação em loopback. \`src/evaluation/run_communication_conformance.py\` executa a conformidade 4A.1.
- \`src/evaluation/communication_lab/\` contém contratos sintéticos, transporte multiprocesso, contadores, agregação de referência e consolidação. \`communication_recovery/\` reúne diagnóstico e recuperação experimental. \`communication_stability/\` mantém a extensão versionada e a seleção da matriz WSL2.
- \`src/evaluation/secagg_conformance/\` integra o workflow e o módulo de cliente SecAgg+ do Flower. \`secagg_matrix/\` define o desenho emparelhado, o baseline FedAvg, os trabalhadores, os contadores, a consolidação e as figuras.
- As configurações \`configs/phase_4*.json\` e os cinco módulos de testes da Fase 4 acompanham a implementação. [Síntese científica](experiments/phase-4-summary.md).
