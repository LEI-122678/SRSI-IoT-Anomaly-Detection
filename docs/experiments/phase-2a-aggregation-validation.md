# Fase 2A · Validação matemática das estratégias de agregação

## Âmbito e desenho

A bateria verificou FedAvg, mediana por coordenada e média aparada em CPU com uma thread PyTorch. Usou tensores sintéticos float32, com escalar, vetor e matriz, cinco clientes previstos com contagens de exemplos distintas e um estado inicial independente por caso. A aceitação, os resultados esperados, o mínimo de três clientes e as tolerâncias rtol = 1e-5 e atol = 1e-7 foram fixados no [protocolo](phase-2-aggregation-protocol.md). O oráculo calculou os valores esperados usando aritmética escalar racional. A avaliação fica no âmbito matemático, sem treino ou métricas de classificação.

## Resultados

Foram avaliadas **22 combinações de oito casos e três estratégias**. Houve **18 agregações válidas**, três recusas por quórum e uma recusa por requisito matemático. Todas as decisões e verificações coincidiram com as expectativas. Nas quatro recusas foi preservado o mesmo estado anterior. Nenhum tensor de entrada foi alterado.

| Estratégia | Avaliações | Agregadas | Recusadas | Verificação numérica | Maior erro absoluto | Maior erro relativo | Mediana de agregação |
|---|---:|---:|---:|---:|---:|---:|---:|
| FedAvg | 7 | 6 | 1 | 7/7 | 2,865e-3 | 2,384e-7 | 1,297 ms |
| Mediana por coordenada | 7 | 6 | 1 | 7/7 | 3,725e-9 | 2,484e-8 | 0,164 ms |
| Média aparada | 8 | 6 | 2 | 8/8 | 7,947e-8 | 3,406e-8 | 0,207 ms |

No caso de cinco contribuições distintas, a primeira coordenada de `weight` recebeu os valores −4, −1, 0, 9 e 7, com contagens de exemplos 10, 20, 30, 40 e 50. O FedAvg tinha como referência 650/150 ≈ 4,3333. A mediana ordenou os valores e escolheu 0. A média aparada com b = 1 usou −1, 0 e 7 e produziu 2. Com quatro clientes e b = 2, a média aparada recusou a ronda por precisar de pelo menos cinco contribuições, embora o quórum de três já estivesse satisfeito.

As **22 repetições com a mesma ordem** preservaram decisões e valores. As 22 inversões da ordem mantiveram os resultados dentro da tolerância. A mediana e a média aparada preservaram os valores observados neste teste de permutação. O FedAvg teve diferença absoluta de até 0,00390625 sob inversão, no caso de maior magnitude. As comparações numéricas usaram a mesma tolerância inicialmente registada.

## Telemetria e limitações

As medianas de tempo usam seis operações efetivas por estratégia. O FedAvg inclui a serialização Flower, enquanto as duas operações por coordenada medem o percurso direto em memória. As amostras RSS ficaram entre cerca de **226,1 e 229,0 MiB**, incluindo o processo inteiro. A bateria é pequena e as medições de uma execução são descritivas. A telemetria não mede pico de memória, transporte real ou custos com modelos e dados reais.

O validador estrutural aceitou a contribuição atípica conforme. Os resultados mostram a correção das operações por coordenada neste conjunto de testes. Não medem utilidade em dados não IID, tolerância bizantina ou confidencialidade. Os clientes legítimos podem ter distribuições diferentes e perder influência com agregação não ponderada. A Fase 2B deve verificar esse compromisso em validação interna, de modo emparelhado e com regras de recusa e proveniência definidas antes do treino.

[Manifesto](../../results/security/aggregation-35a19939b8c1409e96df8ac48a385401/manifest.json) · [Casos individuais](../../results/security/aggregation-35a19939b8c1409e96df8ac48a385401/cases.csv) · [Oráculo e resultados observados](../../results/security/aggregation-35a19939b8c1409e96df8ac48a385401/mathematics.json) · [Telemetria](../../results/security/aggregation-35a19939b8c1409e96df8ac48a385401/telemetry.csv)
