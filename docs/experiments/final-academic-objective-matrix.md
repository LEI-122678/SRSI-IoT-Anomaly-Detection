# Matriz final de objetivos académicos

A matriz atualiza os 24 objetivos da [auditoria da proposta original](phase-5d-academic-objective-audit.md). As prioridades 5D.1 foram executadas em 5D.2.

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
| Divulgar métricas reais restritas para avaliação académica | Parcialmente cumprido | Agregados v1 autorizados dos grupos A e B. A06 e B07 mantêm acesso local e B03 conserva a granularidade aprovada. |
| Repositório privado previsto na proposta | Parcialmente cumprido | O repositório está público. A decisão de acesso cabe ao responsável. |

A fase reservada histórica sustenta a discussão de generalização, com a composição por IP explicitada. O benchmark de recursos, o protótipo local e a proposta IoT correspondem a três fronteiras de evidência. [Síntese e fontes](final-experimental-summary.md) · [Divulgação](final-academic-release-decision.md) · [Visibilidade](https://github.com/LEI-122678/SRSI-IoT-Anomaly-Detection/blob/3376ff8cf45665b7b25160c476416df2aa978bf1/docs/experiments/final-github-publication-plan.md).

## Atualização de divulgação

O estado inicial deste objetivo era dependente de autorização de divulgação. Os agregados v1 autorizados cobrem as duas principais perguntas científicas; A06, B07 e estatísticas com granularidade insuficiente permanecem sob acesso local. O repositório público é agora uma decisão explícita do responsável. A discrepância com a proposta original mantém valor de rastreabilidade. [Registo por saída](final-release-register.md).

## Comparabilidade após a Fase 5D.2

As três estratégias podem ser comparadas com ressalvas, por arquitetura e seed, na época ou ronda 20. Os dados internos, a inicialização, o horizonte de exposições globais, os hiperparâmetros e o protocolo de validação são comuns no desenho. Estados do Adam, passos residuais e sincronização distinguem as estratégias. A comparação por menor BCE é secundária e pode usar estados em épocas ou rondas diferentes.

Os tempos dos runners 1A e 5D.2 e os dois benchmarks de inferência V2-B e 5D.2 dão contexto em fronteiras próprias. A latência de inferência artificial e os custos de rede em 4A, 5B e 5C são medições distintas. A sua soma não caracteriza os custos de uma implantação. [Comparabilidade 5A](phase-5a-comparability-matrix.md) · [Estratégias de aprendizagem](phase-5d2-learning-strategies-evaluation.md) · [Inferência artificial](phase-5d2-inference-efficiency-evaluation.md).
