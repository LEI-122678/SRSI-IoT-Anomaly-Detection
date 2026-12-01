# Utilidade benigna das estratégias de agregação · Fase 2B

A matriz científica contém 9 referências FedAvg arquivadas, 9 candidatos mediana
e 9 candidatos média aparada com b = 1. O controlo FedAvg consta separadamente
de control.json. Todos os resultados são da validação interna V2-C.

A ronda 20 é primária. As diferenças são calculadas primeiro por par e depois
resumidas por arquitetura e estratégia. As métricas percentuais têm diferenças
em pontos percentuais, e a BCE permanece na escala original. O desvio-padrão
é amostral. Valores de seleção usam a primeira ronda de menor BCE de cada run.

O volume lógico é calculado a partir da forma e do tipo dos tensores. A
contabilidade Flower equivalente descreve payload por cliente, enquanto a
codificação observada conta as operações do runner 2B, incluindo os arrays
reutilizados apenas uma vez na difusão. A codificação histórica não foi medida
com esta instrumentação. O tráfego de rede fica por medir.
