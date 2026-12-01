# Fase 2C — robustez da agregação em tensores sintéticos

## Protocolo fixado antes da execução

A avaliação usa apenas a [configuração da Fase 2C](../../configs/phase_2c_aggregation_robustness.json), a implementação existente de agregação e o contrato de contribuições da Fase 1B.2. Cada contribuição contém uma matriz 2 × 2 e um vetor de dimensão 2, com seis coordenadas no total. Cada coordenada é um múltiplo fixo de um escalar de entrada. O contrato declara cinco clientes, pesos inteiros positivos e quórum operacional de três. O FedAvg usa esses pesos. A mediana por coordenada e a média aparada com \(b=1\) dão o mesmo peso a cada cliente. Com três contribuições aceites, ambas devolvem a coordenada central. A bateria é explícita, sem amostragem ou seed.

| Família | Casos | Referência científica e hipótese |
|---|---|---|
| Consenso | H01–H02 | Estado comum, incluindo zero. As três estratégias devem coincidir com o consenso até à precisão observada. |
| Dispersão | D01–D02 | Centro de simetria constante, com duas amplitudes. As contribuições são legítimas nos dois casos. |
| Heterogeneidade | L01–L02 | Média da população declarada. Os mesmos grupos com dois centros são observados primeiro com pesos iguais por cliente e depois com igual massa total por grupo. Um estimador não ponderado pode representar um centro diferente. |
| Ponderação | W01–W02 | Média ponderada do mesmo suporte com dois vetores de pesos. Só o FedAvg deve mudar de estimador exato. |
| Valores atípicos | T01–T02 | Centro do controlo T01. T02 altera uma observação escalar e mantém os restantes elementos do desenho. O envelope passa a validação estrutural. |
| Quórum | Q00–Q06 | Média dos clientes aceites com quórum. Abaixo de três, a referência é o estado anterior e qualquer tentativa deve recusar preservando o estado. Q06 inclui um envelope com ronda diferente da declarada. |
| Precisão | N01–N03 | Média racional exata dos escalares representados. N01 e N02 estudam cancelamento nas duas precisões. N03 usa valores contíguos em precisão simples perto de 1. |

Um oráculo independente calcula os estimadores exatos, por coordenada, como razões de inteiros obtidas dos valores binários efetivamente representados. O FedAvg usa a soma ponderada dividida pela soma dos pesos aceites. A mediana usa a posição central ou a média das duas posições centrais. A média aparada retira a primeira e a última posições e divide a soma restante pelo número restante. O erro de implementação é avaliado face ao estimador próprio da estratégia. A verificação usa o limite por coordenada de oito vezes o épsilon do tipo multiplicado pela maior magnitude de entrada conformante naquela coordenada. O limite é zero para entradas nulas e é deliberadamente proporcional à escala no cancelamento. A margem serve de critério operacional para esta bateria e os erros absolutos são publicados mesmo quando passam.

A referência científica é comum às estratégias dentro de cada caso. Mede a distância ao centro sintético pré-fixado, distinta do erro face ao estimador. Com pesos desiguais, essa referência privilegia explicitamente o centro ponderado. As distâncias não constituem prova sobre a origem de uma contribuição. O desvio da média aparada ou da mediana no caso com dois grupos pode refletir a perda de representatividade de um grupo legítimo.

A distância absoluta é a média de seis erros absolutos por coordenada. A distância relativa divide a soma desses erros pela soma das magnitudes da referência e fica indefinida se esta soma for zero. O erro quadrático médio divide por seis a soma dos erros ao quadrado. As recusas têm verificação de estado anterior e métricas de distância em falta. A conformidade de forma e tipo e a finitude são verificadas em cada resultado. O ensaio visita todas as permutações dos envelopes fornecidos, incluindo uma ordem vazia. A primeira ordem é a ordem canónica. Para cada outra ordem, apresenta-se a maior diferença absoluta por coordenada e a igualdade binária em relação à ordem canónica. Permutações são repetições da mesma configuração determinística, sem independência estatística.

A configuração fixa CPU com um thread PyTorch e uma execução de preparação por caso e estratégia. A execução roda a ordem dos blocos de estratégias entre casos. A validação da contribuição e do estado anterior é cronometada numa passagem separada pela camada existente. As decisões são verificadas contra a passagem do agregador. A janela de agregação fornecida pela implementação inclui a serialização e descodificação da representação Flower no FedAvg, inclui as operações de agregação coordenada nos outros dois métodos e termina antes da validação de saída. As recusas têm tempo de validação e deixam vazio o tempo de agregação. O RSS é amostrado antes e depois em cada permutação. É uma medida do processo e pode depender da atividade de casos anteriores. O máximo observado nessas amostragens pode ficar abaixo do pico real. Os resumos calculam primeiro a mediana das permutações por caso e depois a mediana dos casos, com o mesmo peso para cada caso. As distâncias resumidas usam a ordem canónica. Os custos são descritivos para seis coordenadas no processo local.

## Resultados do ensaio

Os 20 casos produziram 60 pares caso–estratégia. Para cada estratégia, 16 casos cumpriram o quórum e quatro foram recusados. As permutações somaram 5 160 verificações, com 5 130 agregações e 30 recusas. As 30 recusas conservaram o estado anterior e todas as saídas cumpriram o contrato de tensores e a verificação de finitude. Em Q03, os dois métodos não ponderados coincidiram em todas as ordens. Os resultados completos estão em [observações por permutação](../../results/security/robustness-phase-2c-v1/observations.jsonl), [resultados por caso](../../results/security/robustness-phase-2c-v1/cases.csv), [resumo por família](../../results/security/robustness-phase-2c-v1/summary.csv) e [telemetria](../../results/security/robustness-phase-2c-v1/telemetry.csv).

A tabela apresenta a distância média absoluta na ordem canónica. Um traço indica recusa por quórum.

| Caso | Aceites / fornecidos | Permutações por estratégia | FedAvg | Mediana | Média aparada |
|---|---:|---:|---:|---:|---:|
| H01 | 5/5 | 120 | 0 | 0 | 0 |
| H02 | 5/5 | 120 | 0 | 0 | 0 |
| D01 | 5/5 | 120 | 1,036e-15 | 0 | 0 |
| D02 | 5/5 | 120 | 0 | 0 | 0 |
| L01 | 5/5 | 120 | 2,072e-16 | 3,733 | 0,6222 |
| L02 | 5/5 | 120 | 0 | 4,667 | 1,556 |
| W01 | 5/5 | 120 | 0 | 0 | 0 |
| W02 | 5/5 | 120 | 0 | 2,333 | 2,333 |
| T01 | 5/5 | 120 | 0 | 0 | 0 |
| T02 | 5/5 | 120 | 3,733 | 0 | 0 |
| Q00 | 0/0 | 1 | — | — | — |
| Q01 | 1/1 | 1 | — | — | — |
| Q02 | 2/2 | 2 | — | — | — |
| Q03 | 3/3 | 6 | 0 | 0 | 0 |
| Q04 | 4/4 | 24 | 0 | 0,2917 | 0,2917 |
| Q05 | 5/5 | 120 | 3,109e-16 | 0,9333 | 0,5444 |
| Q06 | 2/3 | 6 | — | — | — |
| N01 | 5/5 | 120 | 0,05833 | 0 | 0,7778 |
| N02 | 5/5 | 120 | 0,2333 | 0 | 0,7778 |
| N03 | 5/5 | 120 | 0 | 0 | 0 |

No consenso e na dispersão simétrica, todas as estratégias atingiram o centro na ordem canónica até à precisão observada. Em L01 e L02, a mediana ficou no centro do grupo mais numeroso. A média aparada manteve parte da informação do outro grupo e ficou mais próxima da média da população do que a mediana. Em W02, alterar os pesos sem alterar os valores deslocou a referência escalar de 6 para 8. O FedAvg acompanhou a alteração e os estimadores sem pesos permaneceram em 6. Em T02, ambos os estimadores coordenados mantiveram a referência de T01. A distância média absoluta do FedAvg foi 3,7333 (80% de distância relativa). O valor atípico foi aceite pelas três estratégias porque cumpria a estrutura. [Distâncias ao centro sintético](../../results/security/robustness-phase-2c-v1/figures/synthetic_distance.pdf).

A mediana e a média aparada repetiram exatamente os bytes da ordem canónica em todas as permutações desta bateria. O FedAvg divergiu em 548 de 1 710 agregações concluídas. O maior efeito de ordem foi 0,8 numa coordenada de N02, cujo maior erro absoluto face ao estimador exato foi 1,0. A escala das entradas era da ordem de 10¹⁶ e o resultado racional tinha módulo entre 0,5 e 2 conforme a coordenada. Assim, passar um limite proporcional à escala da entrada é compatível com erro material face ao resultado pequeno após cancelamento. Em N03, o máximo erro foi 2,38 × 10⁻⁷. Todos os 5 130 resultados concluídos passaram o limite numérico registado. [Sensibilidade numérica](../../results/security/robustness-phase-2c-v1/figures/numerical_sensitivity.pdf).

## Custos observados

| Estratégia | Validação (µs) | Agregação (µs) | Máximo de RSS amostrado (MiB) |
|---|---:|---:|---:|
| FedAvg | 155,25 | 1006,50 | 298,55 |
| Mediana | 146,05 | 53,15 | 294,05 |
| Média aparada | 145,57 | 121,78 | 294,59 |

A validação resume 20 casos por estratégia, incluindo recusas. A agregação resume 16 casos por estratégia. O FedAvg foi mais demorado nesta execução. O custo medido inclui o caminho Flower e o ensaio fixa uma dimensão muito pequena. Os resultados observados não sustentam uma previsão de custo de treino ou transporte. O RSS é partilhado ao longo do processo e não permite atribuir as diferenças de máximo a uma estratégia. [Comparação dos custos observados](../../results/security/robustness-phase-2c-v1/figures/observed_costs.pdf).

## Síntese da Fase 2

A Fase 2A verificou a matemática e as recusas em casos de referência. A Fase 2B aplicou os mesmos estimadores a 18 candidatos emparelhados sobre dados benignos internos. Na ronda 20 da Fase 2B, as diferenças médias de F1 face ao FedAvg variaram entre −7,26 e +0,10 pontos percentuais, dependendo da arquitetura e do estimador. Estas métricas têm por unidade previsões de classificação. As distâncias da Fase 2C têm por unidade coordenadas sintéticas e ajudam a interpretar o compromisso de ponderação e representatividade, sem explicar causalmente os resultados de classificação. A validação interna da Fase 2B tem três seeds por arquitetura e a generalização para IPs reservados continua por medir neste protocolo. [Utilidade benigna](phase-2b-aggregation-utility.md).

A demonstração histórica de Model Poisoning permanece uma observação separada, com uma configuração experimental e um modelo específicos. Esta bateria é independente dos pesos reais. Os casos são fixos, usam grupos pequenos, coordenadas dependentes e ordens repetidas da mesma configuração. A robustez observada perante T02 diz respeito à referência escolhida daquele caso. A tolerância bizantina num sistema real continua por validar. A futura arquitetura de segurança terá de avaliar de forma integrada a autenticidade do remetente e dos pesos, a integridade do transporte, a confidencialidade das contribuições e a compatibilidade das garantias com a agregação. [Demonstração histórica](../federated-security-demo.md).

A Fase 2 está pronta para encerramento científico no âmbito definido: correção da agregação, comparação emparelhada de utilidade benigna interna e sensibilidade defensiva em condições sintéticas. A robustez das atualizações em integração, a arquitetura IoT segura e a comparação de custos distribuídos continuam parcialmente cumpridas. [Rastreabilidade dos objetivos](objective-traceability.md).
