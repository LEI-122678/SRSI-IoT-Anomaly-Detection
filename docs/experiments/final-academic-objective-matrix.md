# Matriz final de objetivos académicos

A matriz atualiza os 24 objetivos da [auditoria da proposta original](phase-5d-academic-objective-audit.md). As prioridades 5D.1 foram executadas em 5D.2. A entrega vence a 7 de dezembro de 2026. A parte prática distribui os 20 valores por implementação (8), testes e comparativos (6), validação do protótipo (4) e relatório e vídeo (2). O vídeo tem até 15 minutos e inclui os cinco elementos.

| Objetivo | Estado | Evidência ou reserva |
| --- | --- | --- |
| Comparar GRU, LSTM e Transformer | Cumprido no âmbito experimental definido | V2-C histórica, 1A emparelhada e 5D.2 interna. |
| Usar ToN_IoT público | Cumprido no âmbito experimental definido | Partição por IP, seis características e cinco passos. |
| Avaliar precision, recall, F1, accuracy e FPR | Cumprido no âmbito experimental definido | V2-C, 1A e 5D.2. Denominadores e conjuntos explicitados. |
| Comparar treino local, centralizado e federado | Cumprido no âmbito experimental definido | 5D.2, horizonte de exposições comum e diferenças de otimizador. |
| Medir latência e throughput de inferência | Cumprido no âmbito experimental definido | 5D.2 sintética, lote 1 e 32, num computador. |
| Medir RAM | Cumprido no âmbito experimental definido | RSS do processo, com base e pico. |
| Medir utilização CPU | Parcialmente cumprido | Medida por núcleo equivalente. Resolução do relógio limita interpretação. |
| Medir tempos de treino | Cumprido no âmbito experimental definido | 5A e 5D.2, custos por fronteira. |
| Avaliar viabilidade Edge, Gateway e Cloud | Parcialmente cumprido | Critérios de admissão e perfil num anfitrião. |
| Avaliar aprendizagem federada | Cumprido no âmbito experimental definido | V2-C, 1A, 2B e referência reutilizada em 5D.2. |
| Avaliar DP | Cumprido no âmbito experimental definido | Protocolo real 3A, condicionado a pré-processamento e composição. |
| Estudar Membership Inference | Parcialmente cumprido | Indicadores agregados artificiais 3B. |
| Estudar Model Inversion | Parcialmente cumprido | Resposta a padrões artificiais 3C. |
| Estudar Model Poisoning | Parcialmente cumprido | Demonstração histórica de uma configuração e estudos matemáticos/sintéticos separados. |
| Estudar interceção de updates | Parcialmente cumprido | Conformidade de canal perante terceiros, sem ensaio operacional de interceção. |
| Avaliar agregação robusta | Cumprido no âmbito experimental definido | 2A–2C, matemática, benigno e casos artificiais. |
| Avaliar agregação segura | Cumprido no âmbito experimental definido | 4B e 5C, quórum, oráculo e tolerância a faltas programadas. |
| Usar assinaturas digitais | Cumprido no âmbito experimental definido | Ed25519 com contexto em 4A e 5C. |
| Usar TLS e autenticação de clientes | Cumprido no âmbito experimental definido | TLS 1.3 mútuo em loopback. Fiabilidade Windows parcial. |
| Produzir comparação reprodutível de compromissos | Parcialmente cumprido | Manifestos e protocolos verificados. Igualdade binária entre plataformas e revisão pública integral das matrizes restritas ficam fora do âmbito demonstrado. |
| Propor arquitetura IoT distribuída | Cumprido no âmbito experimental definido | Proposta lógica e diagrama existente. |
| Validar operação em dispositivos e rede distribuída | Não avaliado | O benchmark usa um computador e o protótipo multiprocesso usa loopback. |
| Divulgar métricas reais restritas para avaliação académica | Dependente de autorização de divulgação | Dois grupos de saídas com proveniência e riscos próprios. |
| Repositório privado previsto na proposta | Parcialmente cumprido | O repositório está público. A decisão de acesso cabe ao responsável. |

A fase reservada histórica sustenta a discussão de generalização, com a composição por IP explicitada. O benchmark de recursos, o protótipo local e a proposta IoT correspondem a três fronteiras de evidência. [Síntese e fontes](final-experimental-summary.md) · [Divulgação](final-academic-release-decision.md) · [Visibilidade](https://github.com/LEI-122678/SRSI-IoT-Anomaly-Detection/blob/3376ff8cf45665b7b25160c476416df2aa978bf1/docs/experiments/final-github-publication-plan.md).

## Atualização de divulgação

O objetivo de divulgação de métricas reais passa a **parcialmente cumprido**. Os agregados v1 autorizados cobrem as duas principais perguntas científicas; A06, B07 e estatísticas com granularidade insuficiente permanecem sob acesso local. O repositório público é agora uma decisão explícita do responsável. A discrepância com a proposta original mantém valor de rastreabilidade. [Registo por saída](final-release-register.md).
