# Fase 1A.2 · Matriz de referências benignas

## Objetivo e desenho

A matriz estabelece uma referência benigna para estudar integridade, privacidade e custos em aprendizagem federada para deteção de anomalias IoT. As nove combinações cruzam GRU, LSTM e Transformer com as seeds 42, 123 e 2026. Usar três seeds previamente definidas permite observar sensibilidade à inicialização e ao treino estocástico sem selecionar seeds pelo desempenho. Três observações por arquitetura permitem uma descrição da variabilidade.

O [protocolo](security-protocol.md) fixa 20 rondas, cinco clientes lógicos, uma época local, batch 32, Adam a 0,001, BCE com logits, clipping com norma máxima 1,0, limiar 0,5 e FedAvg em CPU com uma thread PyTorch e backend Flower in-process. As 20 rondas comuns igualam o número de oportunidades de treino e agregação e permitem observar a trajetória após a seleção por BCE. Os custos por ronda continuam a depender da arquitetura. A execução original GRU seed 42 foi reutilizada.

Foram usadas as 15 951 janelas e os 30 IPs do treino interno V2-C, as 5 060 janelas e os 7 IPs da validação interna, e as cinco partições existentes. Os três IPs reservados permaneceram excluídos. A V2-C Final constitui a avaliação histórica reservada e os resultados abaixo descrevem a validação interna usada para seleção e acompanhamento.

## Resultados individuais

A ronda selecionada é a primeira entre 1 e 20 com menor BCE na validação. A ronda 0 mede a inicialização. O checkpoint final corresponde à ronda 20. Os valores completos, matrizes de confusão, tempos, hashes e identificadores dos checkpoints estão em [baseline_runs.csv](../../results/security/baseline-matrix-v1/baseline_runs.csv).

| Modelo | Seed | F1 inicial | Ronda selecionada | BCE selecionada | F1 selecionado | BCE ronda 20 | F1 ronda 20 | Total (s) |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| GRU | 42 | 0,0010 | 17 | 0,1826 | 0,9053 | 0,2914 | 0,8458 | 19,946 |
| GRU | 123 | 0,4619 | 6 | 0,2061 | 0,8784 | 0,2920 | 0,8522 | 20,064 |
| GRU | 2026 | 0,3229 | 15 | 0,2171 | 0,8875 | 0,4938 | 0,5432 | 19,578 |
| LSTM | 42 | 0,4700 | 5 | 0,2684 | 0,8594 | 1,7466 | 0,4420 | 16,674 |
| LSTM | 123 | 0,0000 | 4 | 0,2203 | 0,8685 | 1,3249 | 0,5083 | 16,795 |
| LSTM | 2026 | 0,5551 | 5 | 0,2608 | 0,8541 | 1,8707 | 0,4399 | 16,668 |
| Transformer | 42 | 0,0145 | 2 | 0,2171 | 0,9048 | 2,9825 | 0,4534 | 33,681 |
| Transformer | 123 | 0,8353 | 3 | 0,2764 | 0,8789 | 2,9902 | 0,4462 | 33,408 |
| Transformer | 2026 | 0,1360 | 2 | 0,3350 | 0,8354 | 2,6345 | 0,4482 | 34,338 |

## Resultados agregados e trajetórias

Média ± desvio-padrão amostral (`ddof=1`), com três seeds por grupo. Os mínimos, máximos e contagens estão no [resumo consolidado](../../results/security/baseline-matrix-v1/baseline_summary.csv). As curvas descrevem a média por ronda e uma banda de ±1 desvio-padrão amostral, limitada ao domínio da métrica. A banda descreve a dispersão observada entre seeds.

| Modelo | Checkpoint | BCE | F1 | Accuracy | Precision | Recall | FPR |
|---|---|---:|---:|---:|---:|---:|---:|
| GRU | Selecionado | 0,2020 ± 0,0176 | 0,8904 ± 0,0137 | 0,9163 ± 0,0123 | 0,8830 ± 0,0337 | 0,8987 ± 0,0134 | 0,0730 ± 0,0248 |
| GRU | Ronda 20 | 0,3590 ± 0,1167 | 0,7471 ± 0,1766 | 0,8024 ± 0,1501 | 0,7517 ± 0,2116 | 0,7452 ± 0,1396 | 0,1629 ± 0,1567 |
| LSTM | Selecionado | 0,2498 ± 0,0258 | 0,8607 ± 0,0073 | 0,8889 ± 0,0070 | 0,8177 ± 0,0147 | 0,9086 ± 0,0026 | 0,1231 ± 0,0124 |
| LSTM | Ronda 20 | 1,6474 ± 0,2861 | 0,4634 ± 0,0389 | 0,4844 ± 0,0770 | 0,3859 ± 0,0555 | 0,5845 ± 0,0005 | 0,5764 ± 0,1241 |
| Transformer | Selecionado | 0,2762 ± 0,0590 | 0,8730 ± 0,0351 | 0,9074 ± 0,0231 | 0,9017 ± 0,0270 | 0,8475 ± 0,0579 | 0,0563 ± 0,0178 |
| Transformer | Ronda 20 | 2,8691 ± 0,2032 | 0,4493 ± 0,0037 | 0,4625 ± 0,0087 | 0,3665 ± 0,0053 | 0,5805 ± 0,0021 | 0,6092 ± 0,0147 |

A BCE média por ronda atingiu o mínimo na ronda 6 para a GRU, na 5 para a LSTM e na 3 para o Transformer. Para a GRU, a seleção por seed variou entre as rondas 6 e 17. O F1 final da seed 2026 foi 0,5432, com 0,8458 e 0,8522 nas outras duas. Esta diferença explica a maior dispersão final da GRU. A LSTM e o Transformer terminaram com BCE média de 1,6474 e 2,8691, e FPR média de 57,64% e 60,92%, respetivamente. A perda mais baixa antes da ronda 20 indica degradação na validação durante as rondas posteriores. A causa exige evidência adicional sobre treino, calibração e comportamento por cliente.

O F1 médio caiu 14,33 pontos percentuais na GRU, 39,73 na LSTM e 42,38 no Transformer, da seleção por BCE até à ronda 20. A seleção usa a mesma validação que fornece as métricas reportadas. Com três seeds e janelas temporais sobrepostas, as diferenças são observações descritivas. Uma conclusão de superioridade estatística exigiria um desenho adicional.

## Custos

O tempo total inclui a preparação, as rondas, as avaliações internas e a gravação dos checkpoints, nos limites definidos pelo runner. As colunas de tempos locais e por ronda mostram a mediana das medianas por seed. Os bytes em cada direção incluem os tensores serializados de todos os clientes durante as 20 rondas. Dentro de cada arquitetura o volume foi constante nas três seeds.

| Modelo | Parâmetros | Total, média ± DP (s) | Ronda mediana (s) | Treino local mediano (s) | Bytes por direção |
|---|---:|---:|---:|---:|---:|
| GRU | 3873 | 19,863 ± 0,253 | 0,901 | 0,174 | 1 626 000 |
| LSTM | 5153 | 16,712 ± 0,071 | 0,748 | 0,142 | 2 138 000 |
| Transformer | 9025 | 33,809 ± 0,478 | 1,581 | 0,303 | 3 853 200 |

A LSTM mediu o menor tempo total e o Transformer o maior. O Transformer teve também o maior payload por direção. Os tempos são observacionais. As oito execuções de referência decorreram em sequência entre si. A suite de preparação correu em paralelo com parte da execução Transformer seed 2026, num processo separado, o que limita a comparação estrita da duração dessa seed. A execução foi preservada e a auditoria confirmou métricas, hashes e checkpoints. RSS é uma amostra do processo partilhado. O custo de trabalhadores distribuídos e o tráfego real de rede requerem medições no transporte.

## Decisões científicas para comparações futuras

A deterioração observada ao longo das rondas em condições benignas é um resultado experimental relevante. Uma diminuição do F1, isoladamente, é insuficiente como evidência de comportamento malicioso. As comparações futuras devem emparelhar **arquitetura, seed e ronda**, usando as mesmas partições, horizonte, limiar e métricas. A comparação por ronda deve incluir a ronda zero quando se verificar a inicialização. A seleção pela menor BCE e a avaliação da última ronda são análises distintas.

As métricas desta matriz provêm da validação interna usada durante o treino. A generalização para os IPs reservados pertence ao protocolo histórico da V2-C Final. Três seeds permitem descrever a dispersão observada e são insuficientes para concluir superioridade estatística entre arquiteturas.

Os tempos são medições observacionais do processo in-process e carecem de controlo experimental para um benchmark distribuído. O Transformer seed 2026 coincidiu parcialmente com a suite de testes sintéticos. A medição dessa seed deve ser interpretada com essa ressalva.

## Auditoria e ligação à revisão sistemática

Foram verificadas nove execuções, 180 rondas de treino, 900 treinos locais, 189 avaliações e 18 checkpoints carregados com `strict=True`. A inferência dos checkpoints selecionado e final reproduziu as métricas internas de cada seed. Os hashes dos dados, das partições, do código experimental e do protocolo coincidem em toda a matriz. O [manifesto consolidado](../../results/security/baseline-matrix-v1/baseline_manifest.json) identifica explicitamente as nove execuções e os hashes dos artefactos. A auditoria dos 344 ficheiros históricos verificou a preservação da V2-C.

A revisão sistemática fornece o enquadramento para comparar robustez, privacidade, utilidade e custo. A matriz fixa uma referência sem intervenção para comparações emparelhadas futuras com a mesma arquitetura, seed, dados, horizonte, limiar e critério de checkpoint. A baseline caracteriza o comportamento do sistema benigno, incluindo a degradação que pode ocorrer mesmo nesse cenário. As fases seguintes podem reportar alterações relativas à referência em métricas e custos, distinguindo seleção e ronda final.
