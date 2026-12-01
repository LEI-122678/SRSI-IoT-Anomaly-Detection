# Inventário definitivo da evidência

A unidade indicada em cada linha corresponde ao protocolo da fase. As nove referências FedAvg de 1A reaparecem em 2B e 5D.2 como comparadores. Os pilotos incorporados não são contados de novo. Os dados de 5A são uma síntese de evidência existente.

| Fase | Tipo e unidade | Evidência principal |
| --- | --- | --- |
| V2-C | Real, 18 modelos e uma avaliação reservada histórica | Resultados globais e dois IPs mistos, separados da validação interna. [Protocolo](v2c.md) |
| 1A | Real, nove execuções, 180 rondas, 900 treinos locais | Trajetórias, 189 avaliações e 18 endpoints guardados. [Matriz](phase-1a-baselines.md) |
| 1B | Real, demonstração histórica de uma configuração; sintética, conformidade | Contraste GRU histórico e bateria 21 aceitações/12 rejeições previstas. [Resultados](phase-1b-summary.md) |
| 2A–2C | Matemática e sintética, casos e oráculos; 2B real, 18 candidatos | 2C compara 20 casos canónicos. As ordens reutilizam cada caso. [Resultados](phase-2-summary.md) |
| 3A | Real, nove controlos e 27 candidatos DP, com dois pilotos incluídos | Composição e resultados A01–A07 sob decisão individual. [Resultados](../../results/security/phase-3a-academic-v1/README.md) |
| 3B/3C | Sintética, indicadores agregados e resposta a padrões | Indicadores defensivos em dados artificiais. [Resultados](phase-3-summary.md) |
| 4A | Sintética, conformidade, diagnóstico e sessões de comunicação | 27 sessões WSL2. Coorte Windows separada, com 15 válidas e três interrupções inesperadas. [Resultados](phase-4-summary.md) |
| 4B | Sintética, conformidade e benchmark IPC | 4B.1 com nove aceites e duas recusas previstas; 4B.2 com 54 sessões e 27 pares. [Resultados](phase-4-summary.md) |
| 5A | Administrativa, registos heterogéneos e inventário de custo | 406 registos, 978 entradas de custo e 16 comparações classificadas. [Inventário](phase-5a-global-evidence-consolidation.md) · [Comparabilidade](phase-5a-comparability-matrix.md) |
| 5B | Benchmark sintético, 100 sessões em blocos | 60 de reprodução e 40 condicionais. Pilotos e fronteiras de medição próprios. [Resultados](phase-5b-latency-diagnosis-results.md) |
| 5C | Sintética, protótipo integrado | Nove sessões principais, piloto e duas recusas previstas separados. [Resultados](phase-5c-integrated-demonstration-results.md) |
| 5D.1 | Administrativa | 24 objetivos da proposta. [Matriz atualizada](final-academic-objective-matrix.md) |
| 5D.2 | Real, 45 locais, nove centrais, nove referências reutilizadas; benchmark artificial independente | 18 processos, 1 800 passagens, 29 700 janelas artificiais. [Aprendizagem](../../results/security/phase-5d2-learning-academic-v1/README.md) · [Inferência](phase-5d2-inference-efficiency-evaluation.md) |

[Compatibilidade dos mecanismos](security-mechanism-compatibility.md) · [Síntese e limitações](final-experimental-summary.md) · [Índice do relatório](final-report-outline.md).

## Disponibilidade da evidência final

A publicação v1 abrange A01–A05 e A07, e B01–B06 e B08. A06 e B07 mantêm-se restritas e B03 limita-se ao recorte autorizado. A tag experimental está congelada; a [auditoria documental](https://github.com/LEI-122678/SRSI-IoT-Anomaly-Detection/blob/3376ff8cf45665b7b25160c476416df2aa978bf1/docs/documentation-audit.md) acompanha a revisão editorial posterior à integração do PR #11. [Registo de divulgação](final-release-register.md).
