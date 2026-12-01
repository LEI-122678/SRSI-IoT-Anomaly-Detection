# Experiências SRSI

[Documentação](../README.md) · [Metodologia](../methodology.md) · [Resultados](../results/README.md)

| Fase | Objetivo | Tipo de evidência | Documento principal | Resultado publicado |
| --- | --- | --- | --- | --- |
| V2-B | Explorar separação temporal | Real | [Protocolo](v2b.md) | [Resumo](../../results/tables/v2b_test_summary.csv) |
| V2-C | Avaliar separação por IP | Real, avaliação reservada histórica | [Protocolo](v2c.md) | [Global](../../results/tables/v2c_final_evaluation_summary.csv) · [IPs mistos](../../results/tables/v2c_final_mixed_ips_summary.csv) |
| 1A | Fixar referências FedAvg | Real, validação interna | [Referências](phase-1a-baselines.md) | [Matriz benigna](../../results/security/baseline-matrix-v1/README.md) |
| 1B | Rever robustez e validar contribuições | Comparação histórica e conformidade sintética | [Síntese](phase-1b-summary.md) | [Leitura da bateria 1B.2](../results/integrity-1b2-readme-utf8.md) |
| 2A–2C | Comparar agregadores | Matemática, real benigna e sintética | [Síntese](phase-2-summary.md) | [Utilidade](../../results/security/utility-phase-2b-v1/README.md) · [Sensibilidade](../../results/security/robustness-phase-2c-v1/README.md) |
| 3A–3C | Medir privacidade e exposição | Matriz DP real e indicadores artificiais | [Síntese](phase-3-summary.md) | [Grupo A](../../results/security/phase-3a-academic-v1/README.md) · [3B](phase-3b-membership-privacy-evaluation.md) · [3C](phase-3c-reconstruction-privacy-evaluation.md) |
| 4A–4B | Validar comunicações e SecAgg+ | Conformidade e benchmarks artificiais | [Síntese](phase-4-summary.md) | [Matriz WSL2](../../results/security/communication-phase-4a2r2-wsl-v1/README.md) · [SecAgg+](../../results/security/secagg-phase-4b2-v1/README.md) |
| 5A | Consolidar a evidência | Inventário e comparabilidade | [Consolidação](phase-5a-global-evidence-consolidation.md) | [Inventário](../../results/security/phase-5a-evidence-v1/README.md) |
| 5B | Diagnosticar latência | Benchmark sintético | [Relatório](phase-5b-latency-diagnosis-results.md) | [Contrastes TLS](../../results/security/phase-5b-latency-v1/size-pair-summary-2.csv) |
| 5C | Validar a integração experimental | Protótipo multiprocesso e oráculo sintético | [Relatório](phase-5c-integrated-demonstration-results.md) | [Resumo de sessões](../../results/security/phase-5c-secagg-v1/summary.csv) |
| 5D.1 | Auditar objetivos e lacunas | Rastreabilidade académica | [Auditoria original](phase-5d-academic-objective-audit.md) | [Matriz final](final-academic-objective-matrix.md) |
| 5D.2 | Comparar três estratégias e medir inferência | Validação interna real e benchmark artificial | [Aprendizagem](phase-5d2-learning-strategies-evaluation.md) · [Inferência](phase-5d2-inference-efficiency-evaluation.md) | [Grupo B](../../results/security/phase-5d2-learning-academic-v1/README.md) · [Benchmark](../../results/security/phase-5d2-inference-v1/summary.csv) |

## Encerramento

A [síntese da Fase 5](phase-5-summary.md), a [síntese experimental final](final-experimental-summary.md) e o [inventário definitivo](final-evidence-index.md) orientam a leitura dos resultados. A [divulgação v1](final-release-register.md) indica as saídas publicadas e as que permanecem restritas. Os [planos da Fase 5](phase-5-evaluation-plan.md), [5B](phase-5b-latency-diagnosis-plan.md), [5C](phase-5c-integrated-demonstration-plan.md) e [5D.2](phase-5d2-minimal-evaluation-plan.md) registam as decisões antes da execução.
