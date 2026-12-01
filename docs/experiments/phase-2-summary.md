# Fase 2 · Síntese científica da agregação robusta

A Fase 2 reuniu três avaliações complementares. A Fase 2A verificou a correção matemática e o comportamento em caso de recusa. A Fase 2B comparou a utilidade em validação benigna interna. A Fase 2C mediu a sensibilidade a condições sintéticas fixas. A demonstração histórica de *Model Poisoning* permanece uma linha de evidência separada, com uma arquitetura, uma seed e um desenho experimental próprios.

## Fase 2A · Correção matemática

O **FedAvg** calcula a média de cada coordenada ponderada pelo número de exemplos aceites. A **mediana por coordenada** usa o valor central ou a média dos dois centrais quando o número de clientes é par. A **média aparada** ordena cada coordenada, retira um valor em cada extremidade (`b = 1`) e calcula a média dos restantes. Os dois últimos métodos atribuem o mesmo peso a cada cliente. Requerem coordenadas alinhadas e comparáveis. A média aparada exige pelo menos três contribuições para `b = 1`.

O contrato fixa cliente, ronda, arquitetura, peso autorizado e nomes, ordem, dimensões, tipos e finitude dos tensores. Cada cliente conta uma vez. O quórum operacional é de três contribuições conformes em todas as estratégias. Uma recusa preserva o estado anterior e deixa a decisão auditável. Com exatamente três entradas aceites, a mediana e a média aparada devolvem o valor central.

O oráculo independente em aritmética racional verificou o resultado por coordenada em escalares, vetores e matrizes sintéticos `float32`. O protocolo fixou tolerância relativa de `1e-5` e absoluta de `1e-7`. Os **oito casos** produziram **22 avaliações**, com **18 agregações válidas e quatro recusas previstas**. A evidência cobre os invariantes e o domínio ensaiado. A validade estrutural de uma contribuição atípica permite que ela participe na agregação. A avaliação deixa em aberto representatividade em populações heterogéneas, confidencialidade e comportamento em sistemas distribuídos. [Protocolo](phase-2-aggregation-protocol.md) · [Relatório e manifesto](phase-2a-aggregation-validation.md).

## Fase 2B · Utilidade benigna

A matriz cruzou GRU, LSTM e Transformer com as seeds 42, 123 e 2026. Usou **nove referências FedAvg**, **18 candidatos** e **18 pares** formados por arquitetura e seed. Os candidatos completaram **360 rondas, 1 800 treinos locais aceites, 378 avaliações e 36 checkpoints**. O controlo adicional GRU seed 42 reproduziu o histórico FedAvg e os hashes dos estados inicial, selecionado e final. O controlo ficou separado da matriz.

A comparação primária é na mesma ronda, a **ronda 20**. A análise secundária usa o primeiro checkpoint de menor BCE interna em cada execução. Essas escolhas podem ocorrer em rondas diferentes. As diferenças são calculadas primeiro dentro de cada par. As médias e o desvio-padrão amostral descrevem três seeds. A substituição do FedAvg pelas operações coordenadas muda a operação e a ponderação dos clientes em simultâneo. O desenho identifica a diferença entre estratégias completas.

### Resultados individuais

Cada célula apresenta F1 selecionado, com a ronda entre parênteses, e F1 na ronda 20. As referências FedAvg são as da Fase 1A.

| Modelo | Seed | FedAvg | Mediana | Média aparada |
|---|---:|---:|---:|---:|
| GRU | 42 | 90,53% (r17) / 84,58% | 90,70% (r13) / 64,08% | 89,13% (r7) / 62,74% |
| GRU | 123 | 87,84% (r6) / 85,22% | 90,90% (r19) / 89,40% | 87,54% (r6) / 83,88% |
| GRU | 2026 | 88,75% (r15) / 54,32% | 88,75% (r12) / 66,67% | 89,16% (r12) / 55,71% |
| LSTM | 42 | 85,94% (r5) / 44,20% | 67,45% (r5) / 43,28% | 81,63% (r5) / 44,50% |
| LSTM | 123 | 86,85% (r4) / 50,83% | 84,67% (r6) / 44,56% | 82,78% (r4) / 47,94% |
| LSTM | 2026 | 85,41% (r5) / 43,99% | 84,42% (r6) / 44,99% | 83,77% (r6) / 44,49% |
| Transformer | 42 | 90,48% (r2) / 45,34% | 90,47% (r2) / 45,41% | 90,60% (r2) / 45,49% |
| Transformer | 123 | 87,89% (r3) / 44,62% | 84,70% (r3) / 44,74% | 85,29% (r3) / 44,57% |
| Transformer | 2026 | 83,54% (r2) / 44,82% | 73,27% (r2) / 44,94% | 84,15% (r2) / 44,98% |

### Resultados agregados e diferenças emparelhadas

F1 em percentagem e diferenças candidato − FedAvg em pontos percentuais, ambos como média ± desvio-padrão amostral. O tempo total está em segundos.

| Modelo | Estratégia | F1 selecionado (%) | F1 ronda 20 (%) | Δ selecionado (pp) | Δ ronda 20 (pp) | Tempo total (s) |
|---|---|---:|---:|---:|---:|---:|
| GRU | FedAvg | 89,04 ± 1,37 | 74,71 ± 17,66 | — | — | 19,86 ± 0,25 |
| GRU | Mediana | 90,12 ± 1,19 | 73,38 ± 13,93 | +1,08 ± 1,73 | −1,32 ± 17,10 | 20,44 ± 1,06 |
| GRU | Média aparada | 88,61 ± 0,93 | 67,44 ± 14,66 | −0,43 ± 0,91 | −7,26 ± 12,70 | 19,96 ± 0,77 |
| LSTM | FedAvg | 86,07 ± 0,73 | 46,34 ± 3,89 | — | — | 16,71 ± 0,07 |
| LSTM | Mediana | 78,85 ± 9,87 | 44,28 ± 0,89 | −7,22 ± 9,77 | −2,06 ± 3,77 | 16,79 ± 0,08 |
| LSTM | Média aparada | 82,73 ± 1,07 | 45,64 ± 1,99 | −3,34 ± 1,48 | −0,69 ± 1,90 | 16,99 ± 0,42 |
| Transformer | FedAvg | 87,30 ± 3,51 | 44,93 ± 0,37 | — | — | 33,81 ± 0,48 |
| Transformer | Mediana | 82,81 ± 8,75 | 45,03 ± 0,34 | −4,49 ± 5,25 | +0,10 ± 0,03 | 34,14 ± 0,32 |
| Transformer | Média aparada | 86,68 ± 3,44 | 45,01 ± 0,46 | −0,63 ± 1,73 | +0,09 ± 0,12 | 33,60 ± 0,25 |

Todos os nove grupos perderam F1 médio do pico à ronda 20. A deterioração persistiu com a mediana e a média aparada. A mediana melhorou o F1 selecionado da GRU em **1,08 ± 1,73 pp**, enquanto na ronda 20 as diferenças emparelhadas tiveram forte dispersão (**−1,32 ± 17,10 pp**, de −20,50 a +12,35 pp). Nenhuma estratégia foi universalmente superior. Três seeds sustentam a leitura descritiva destes ensaios. A generalização das novas estratégias para os IPs reservados ficou fora da avaliação.

O volume lógico por direção foi de **1 549 200 bytes** na GRU, **2 061 200** na LSTM e **3 610 000** no Transformer, igual entre estratégias para cada arquitetura. O volume de codificação observado nos candidatos foi de cerca de **1,95 MB**, **2,57 MB** e **4,62 MB**, respetivamente. A representação Flower em memória acrescenta cabeçalhos aos tensores. O volume lógico e os bytes serializados medem objetos do processo, enquanto o tráfego de rede requer medição no transporte. As janelas de operação e codificação têm granularidade diferente entre a referência histórica e os candidatos. Os tempos são observações locais e não constituem um benchmark distribuído equivalente. [Relatório 2B](phase-2b-aggregation-utility.md) · [Resultados individuais](../../results/security/utility-phase-2b-v1/utility_runs.csv) · [Comparações emparelhadas](../../results/security/utility-phase-2b-v1/paired_summary.csv) · [Custos e volumes](../../results/security/utility-phase-2b-v1/utility_costs.csv).

## Fase 2C · Sensibilidade sintética

A bateria fixou **20 casos e 60 combinações caso–estratégia**. Enumerou as permutações dos envelopes para testar a ordem das contribuições. As **5 160 observações** incluíram **5 130 agregações concluídas e 30 recusas por quórum**. Todas as recusas preservaram o estado anterior. As permutações repetem os mesmos dados e não constituem observações estatisticamente independentes.

O centro científico comum foi definido por família: consenso, centro de simetria, média da população declarada, média ponderada, centro do controlo ou média racional dos valores representados. Em caso de recusa, a verificação incidiu no estado anterior. Separadamente, um oráculo racional calculou o estimador próprio de cada estratégia para distinguir o erro numérico do desvio face ao centro comum.

- **T02, valor atípico conforme.** A referência foi o centro do controlo T01. A mediana e a média aparada conservaram esse centro. O FedAvg ficou a uma distância média absoluta de **3,7333**, com distância relativa de **80%**.
- **L02, heterogeneidade legítima.** Dois grupos tinham igual massa total e números de clientes diferentes. Para a referência ponderada, as distâncias médias absolutas foram **0,0000** no FedAvg, **4,6667** na mediana e **1,5556** na média aparada. A mediana reteve o centro do grupo mais numeroso. A robustez perante um valor atípico pode reduzir a representatividade de um grupo legítimo.
- **W02, ponderação.** Para o mesmo suporte, a mudança de pesos deslocou a média ponderada escalar de 6 para 8. Os estimadores sem pesos permaneceram em 6. A alteração caracteriza a ponderação, mesmo com entradas conformes.
- **Ordem e precisão.** O FedAvg divergiu em bytes da ordem canónica em **548 de 1 710** agregações. A mediana e a média aparada mantiveram igualdade binária em todas as ordens ensaiadas. No caso N02, com cancelamento em `float64`, o erro absoluto máximo de **1,0** passou o limite proporcional à escala das entradas. A magnitude do resultado exato ia de 0,5 a 2 consoante a coordenada, pelo que o erro pode ser material relativamente ao resultado pequeno após cancelamento.

As medianas de agregação por caso, em microssegundos, foram **1 006,50** para FedAvg, **53,15** para a mediana e **121,78** para a média aparada. A validação ficou entre **145,58 e 155,25 µs**. O máximo de RSS amostrado ficou entre **294,05 e 298,55 MiB**, partilhado pelo processo. O percurso FedAvg inclui a serialização. Os custos descrevem esta implementação local sobre seis coordenadas. [Protocolo e resultados 2C](phase-2c-aggregation-robustness.md) · [Casos](../../results/security/robustness-phase-2c-v1/cases.csv) · [Observações](../../results/security/robustness-phase-2c-v1/observations.jsonl) · [Manifesto](../../results/security/robustness-phase-2c-v1/manifest.json).

A Fase 2 conclui a validação matemática, a comparação benigna interna e a avaliação sintética dentro do protocolo. A robustez sintética deixa por demonstrar a tolerância bizantina num sistema real. A agregação robusta opera sobre contribuições visíveis e deixa a garantia de confidencialidade por estabelecer. A robustez das atualizações em integração, a arquitetura IoT segura e os custos distribuídos continuam parcialmente avaliados. A proposta formal e a revisão sistemática integral continuam por confrontar com a tabela de rastreabilidade.

A matriz benigna auditada está pronta para servir de referência à definição do protocolo da Fase 3A sobre *Differential Privacy*. Garantias de privacidade exigem uma unidade de proteção, um mecanismo calibrado, contabilidade do orçamento e avaliação própria de utilidade. [Rastreabilidade](objective-traceability.md) · [Demonstração histórica](../federated-security-demo.md).
