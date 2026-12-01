# Fase 2B · Utilidade benigna das estratégias de agregação

## Protocolo e controlo

A matriz compara FedAvg ponderado pelo número de exemplos com a mediana por coordenada e a média aparada não ponderadas. A média aparada usa b = 1. Cada alternativa tem nove candidatos, cruzando GRU, LSTM e Transformer com as seeds 42, 123 e 2026. A referência contém os nove runs FedAvg da Fase 1A. As alternativas alteram em simultâneo a operação e a ponderação relativa dos clientes.

O [plano fixo](../../configs/phase_2b_aggregation_utility.json) referencia a matriz histórica pelo hash e lista os nove IDs benignos. Os três estados completos são compatíveis com o contrato sem conversões. Foram usadas 20 rondas, cinco clientes, uma época local, batch 32, Adam a 0,001, BCE com logits, clipping com norma máxima 1,0, limiar 0,5, CPU e uma thread PyTorch. As partições de treino têm 15 951 janelas e a validação tem 5 060. O runner escreve o protocolo comum original em `config.json` e a única variação de agregação em `strategy.json`.

A comparação primária é a ronda 20. As análises complementares usam a trajetória 0–20 e os checkpoints selecionados pela primeira menor BCE, separando as rondas selecionadas de cada run. O comparador exige dados, partições, estado inicial, ambiente e configuração em comum e valida a proveniência do código. As contribuições passaram pelo validador estrutural. Uma rejeição inesperada, falta de quórum ou erro de agregação interromperia o run e preservaria o estado anterior e o registo da ronda.

O controlo adicional FedAvg foi executado isoladamente com GRU seed 42. A auditoria reproduziu as 21 avaliações, os hashes dos estados inicial, selecionado e final, a ordem de clientes e as métricas dos dois checkpoints por inferência. As 20 rondas aceitaram as cinco contribuições. O tempo total foi 19,785 s, face a 19,946 s na referência, em percursos com instrumentação diferente. O controlo consta separadamente da matriz científica.

## Resultados individuais

Os 18 candidatos passaram a auditoria imediatamente após cada execução. A matriz candidata contém 360 rondas, 1 800 treinos locais aceites, 378 avaliações e 36 checkpoints válidos. Os ensaios medidos e as auditorias entre ensaios decorreram sequencialmente, sem testes ou outros treinos do projeto em paralelo.

| Estratégia | Modelo | Seed | Ronda selecionada | F1 selecionado (%) | F1 ronda 20 (%) | Δ F1 ronda 20 (pp) |
|---|---|---:|---:|---:|---:|---:|
| Mediana | GRU | 42 | 13 | 90,70 | 64,08 | −20,50 |
| Mediana | GRU | 123 | 19 | 90,90 | 89,40 | +4,18 |
| Mediana | GRU | 2026 | 12 | 88,75 | 66,67 | +12,35 |
| Mediana | LSTM | 42 | 5 | 67,45 | 43,28 | −0,92 |
| Mediana | LSTM | 123 | 6 | 84,67 | 44,56 | −6,27 |
| Mediana | LSTM | 2026 | 6 | 84,42 | 44,99 | +1,00 |
| Mediana | Transformer | 42 | 2 | 90,47 | 45,41 | +0,07 |
| Mediana | Transformer | 123 | 3 | 84,70 | 44,74 | +0,12 |
| Mediana | Transformer | 2026 | 2 | 73,27 | 44,94 | +0,12 |
| Média aparada | GRU | 42 | 7 | 89,13 | 62,74 | −21,84 |
| Média aparada | GRU | 123 | 6 | 87,54 | 83,88 | −1,34 |
| Média aparada | GRU | 2026 | 12 | 89,16 | 55,71 | +1,39 |
| Média aparada | LSTM | 42 | 5 | 81,63 | 44,50 | +0,30 |
| Média aparada | LSTM | 123 | 4 | 82,78 | 47,94 | −2,89 |
| Média aparada | LSTM | 2026 | 6 | 83,77 | 44,49 | +0,50 |
| Média aparada | Transformer | 42 | 2 | 90,60 | 45,49 | +0,15 |
| Média aparada | Transformer | 123 | 3 | 85,29 | 44,57 | −0,05 |
| Média aparada | Transformer | 2026 | 2 | 84,15 | 44,98 | +0,16 |

## Médias e dispersão

Valores em média ± desvio-padrão amostral com três seeds. A seleção usa a menor BCE interna. A tabela consolidada inclui BCE, F1, accuracy, precision, recall e FPR, com os respetivos mínimos e máximos.

| Modelo | Estratégia | F1 selecionado (%) | F1 ronda 20 (%) | FPR ronda 20 (%) |
|---|---|---:|---:|---:|
| GRU | FedAvg | 89,04 ± 1,37 | 74,71 ± 17,66 | 16,29 ± 15,67 |
| GRU | Mediana | 90,12 ± 1,19 | 73,38 ± 13,93 | 19,87 ± 15,96 |
| GRU | Média aparada | 88,61 ± 0,93 | 67,44 ± 14,66 | 16,57 ± 10,68 |
| LSTM | FedAvg | 86,07 ± 0,73 | 46,34 ± 3,89 | 57,64 ± 12,41 |
| LSTM | Mediana | 78,85 ± 9,87 | 44,28 ± 0,89 | 59,41 ± 2,68 |
| LSTM | Média aparada | 82,73 ± 1,07 | 45,64 ± 1,99 | 57,29 ± 5,01 |
| Transformer | FedAvg | 87,30 ± 3,51 | 44,93 ± 0,37 | 60,92 ± 1,47 |
| Transformer | Mediana | 82,81 ± 8,75 | 45,03 ± 0,34 | 60,01 ± 1,80 |
| Transformer | Média aparada | 86,68 ± 3,44 | 45,01 ± 0,46 | 60,40 ± 1,69 |

## Diferenças emparelhadas

As diferenças são calculadas primeiro por par como candidato − FedAvg. As métricas percentuais são expressas em pontos percentuais. Os valores da BCE ficam na escala original.

| Modelo | Estratégia | Δ F1 selecionado (pp) | Δ F1 ronda 20 (pp) | Δ recall ronda 20 (pp) | Δ FPR ronda 20 (pp) | Δ BCE ronda 20 |
|---|---|---:|---:|---:|---:|---:|
| GRU | Mediana | 1,08 ± 1,73 | -1,32 ± 17,10 | 2,11 ± 23,90 | 3,58 ± 3,33 | 0,07 ± 0,15 |
| GRU | Média aparada | -0,43 ± 0,91 | -7,26 ± 12,70 | -10,08 ± 12,39 | 0,28 ± 8,27 | 0,10 ± 0,14 |
| LSTM | Mediana | -7,22 ± 9,77 | -2,06 ± 3,77 | -2,18 ± 1,96 | 1,77 ± 15,01 | 0,61 ± 0,21 |
| LSTM | Média aparada | -3,34 ± 1,48 | -0,69 ± 1,90 | -1,03 ± 0,80 | -0,35 ± 7,41 | 0,50 ± 0,11 |
| Transformer | Mediana | -4,49 ± 5,25 | 0,10 ± 0,03 | -0,26 ± 0,60 | -0,91 ± 1,27 | 0,16 ± 0,22 |
| Transformer | Média aparada | -0,63 ± 1,73 | 0,09 ± 0,12 | -0,10 ± 0,50 | -0,52 ± 0,67 | 0,22 ± 0,09 |

## Trajetórias

As curvas reportam média e uma banda de ±1 desvio-padrão amostral, limitada ao domínio da métrica. A banda descreve a dispersão das três seeds. A ronda de pico da média de F1 pode diferir das rondas selecionadas individualmente pela menor BCE.

| Modelo | Estratégia | Ronda de menor BCE média | Ronda de maior F1 médio | Δ F1 médio do pico à ronda 20 (pp) |
|---|---|---:|---:|---:|
| GRU | FedAvg | 6 | 17 | −13,83 |
| GRU | Mediana | 13 | 17 | −17,29 |
| GRU | Média aparada | 7 | 15 | −20,83 |
| LSTM | FedAvg | 5 | 5 | −38,88 |
| LSTM | Mediana | 6 | 8 | −39,34 |
| LSTM | Média aparada | 5 | 7 | −38,76 |
| Transformer | FedAvg | 3 | 3 | −43,49 |
| Transformer | Mediana | 3 | 3 | −41,66 |
| Transformer | Média aparada | 3 | 3 | −42,36 |

A descida do pico médio até à ronda 20 persistiu nas três estratégias. Na GRU, a mediana obteve 90,12% de F1 no checkpoint selecionado e terminou 1,32 pp abaixo do FedAvg em média emparelhada, com desvio-padrão de 17,10 pp. As diferenças por seed vão de −20,50 a +12,35 pp. A média aparada terminou 7,26 pp abaixo do FedAvg na GRU. Na LSTM, as duas alternativas terminaram abaixo da referência em média. No Transformer, os F1 médios finais diferiram da referência em cerca de 0,1 pp e as curvas continuaram a mostrar aumento tardio da BCE e da FPR.

## Custos e limites

A medição do tempo total abrange a execução do runner. O tempo local mede a chamada completa e regista separadamente a duração das épocas locais. A diferença entre estes tempos inclui preparação e trabalho de serialização do cliente. O percurso do FedAvg mede em conjunto o cálculo do Flower e a codificação da sua saída. As operações por coordenada devolvem tensores diretamente em memória. Os campos de validação, codificação da difusão, descodificação, agregação e avaliação ficam separados quando observáveis. A Fase 1A carece desta granularidade.

| Modelo | Estratégia | Tempo total (s) | Agregação acumulada (ms) | Volume lógico por direção (MB) | Codificação observada (MB) |
|---|---|---:|---:|---:|---:|
| GRU | FedAvg | 19,86 ± 0,25 | — | 1,55 ± 0,00 | — |
| GRU | Mediana | 20,44 ± 1,06 | 14,96 ± 0,76 | 1,55 ± 0,00 | 1,95 ± 0,00 |
| GRU | Média aparada | 19,96 ± 0,77 | 22,22 ± 0,40 | 1,55 ± 0,00 | 1,95 ± 0,00 |
| LSTM | FedAvg | 16,71 ± 0,07 | — | 2,06 ± 0,00 | — |
| LSTM | Mediana | 16,79 ± 0,08 | 17,73 ± 0,31 | 2,06 ± 0,00 | 2,57 ± 0,00 |
| LSTM | Média aparada | 16,99 ± 0,42 | 24,88 ± 0,54 | 2,06 ± 0,00 | 2,57 ± 0,00 |
| Transformer | FedAvg | 33,81 ± 0,48 | — | 3,61 ± 0,00 | — |
| Transformer | Mediana | 34,14 ± 0,32 | 37,89 ± 2,17 | 3,61 ± 0,00 | 4,62 ± 0,00 |
| Transformer | Média aparada | 33,60 ± 0,25 | 56,18 ± 2,17 | 3,61 ± 0,00 | 4,62 ± 0,00 |

O volume lógico usa o número de elementos e o tipo dos tensores para contabilizar todos os destinatários e todas as contribuições. O payload equivalente Flower acrescenta os cabeçalhos dos tensores previstos pela representação em memória. A codificação observada contabiliza os arrays que o runner efetivamente codificou, incluindo uma única codificação da difusão comum e as cinco contribuições por ronda. No controlo FedAvg soma ainda a saída codificada pelo agregador. Nenhuma destas medidas representa tráfego de rede. O RSS amostra o processo partilhado e não mede o pico de memória por cliente.

O emparelhamento reduz a variação do desenho experimental. A composição não IID dos clientes e o tamanho desigual das partições podem afetar o resultado dos agregadores. Com duas alterações simultâneas, operação e ponderação, as diferenças observadas não identificam o efeito causal de uma delas. Três seeds sustentam estatística descritiva. Estes resultados medem utilidade benigna em validação interna. A tolerância bizantina, a robustez em condições não benignas e a generalização para os IPs reservados requerem avaliações próprias.

[Consolidado e manifesto](../../results/security/utility-phase-2b-v1/utility_manifest.json) · [Métricas individuais completas](../../results/security/utility-phase-2b-v1/utility_runs.csv) · [Resumo emparelhado](../../results/security/utility-phase-2b-v1/paired_summary.csv)
