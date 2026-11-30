# Fase 1A.1 · Consolidação e validação experimental

## Pergunta e protocolo

A experiência verifica se a infraestrutura de referência produz uma execução benigna completa e auditável, com seleção de checkpoint verificável. Foi executada uma GRU com seed 42, Adam, learning rate 0,001, batch 32, uma época local por cliente, cinco clientes lógicos, 20 rondas fixas e limiar 0,5. O backend Flower in-process agrega por FedAvg em CPU, com uma thread PyTorch. A perda de validação é BCE com logits. A ronda 0 mede a inicialização. O melhor checkpoint é a primeira ronda de treino com perda mínima, e o último corresponde à ronda 20. A execução utilizou a configuração preexistente e correu até ao fim da duração fixa.

Foram usadas as 15 951 janelas de treino interno da V2-C (30 IPs) e as 5 060 de validação interna (7 IPs). A validação contém 3 149 janelas normais e 1 911 de ataque. As cinco partições cobrem o treino exatamente uma vez, com 3 413, 3 311, 3 076, 3 076 e 3 075 janelas. Os três IPs reservados estão ausentes. As janelas têm cinco passos e seis características. Existem janelas sobrepostas e os clientes têm distribuições diferentes.

## Verificações e proveniência

A suite recolheu 41 testes, todos aprovados, e o `pip check` passou. Os testes sintéticos confirmaram igualdade do histórico de validação, das métricas determinísticas e dos hashes de estados entre duas execuções com configuração e seed idênticas. O scaler interno tem seis médias e seis escalas finitas e positivas no caso das escalas. A chave `(src_ip, end_minute)` é única. A análise verificou os rótulos e a igualdade dos quatro passos partilhados de pares consecutivos por IP. Os ficheiros NPZ contêm apenas `X` e `y`, o que limita a verificação de identidade para janelas isoladas ou numericamente idênticas.

O manifesto identifica o commit `3e2db52816e431f4b3b204e90dfd764ce695b094` da branch `goncalo`, a árvore de trabalho dirty e a lista de alterações locais. Regista SHA-256 de 13 ficheiros Python, dos documentos de protocolo em Markdown e JSON, de `requirements.txt`, da configuração efetiva, de 10 ficheiros de entrada e dos estados do modelo. Todos os hashes de entrada e de código foram conferidos após a execução. Os 344 ficheiros protegidos comparados antes e depois conservaram os mesmos hashes, incluindo os 18 checkpoints finais e os 57 artefactos de dados processados. A avaliação reservada V2-C permanece a avaliação histórica.

## Execução benigna GRU, seed 42

Artefactos locais em [`results/security/gru-s42-5ec61e30b91343e2bbe2876dc939177f/`](../../results/security/gru-s42-5ec61e30b91343e2bbe2876dc939177f/). O manifesto está em estado `completed`. Foram auditadas as 21 avaliações, incluindo a ronda zero. As matrizes de confusão e as métricas derivadas são coerentes. Todos os valores de validação são finitos. Os dois checkpoints carregaram com `strict=True` e reproduziram as métricas guardadas na validação interna.

| Ronda | BCE | F1 (%) | Accuracy (%) | Precision (%) | Recall (%) | FPR (%) | VN / FP / FN / VP |
|---:|---:|---:|---:|---:|---:|---:|---:|
| 0 | 0,726001 | 0,10 | 62,23 | 50,00 | 0,05 | 0,03 | 3148 / 1 / 1910 / 1 |
| 17 | 0,182634 | 90,53 | 92,91 | 91,32 | 89,74 | 5,18 | 2986 / 163 / 196 / 1715 |
| 20 | 0,291368 | 84,58 | 88,58 | 86,28 | 82,94 | 8,00 | 2897 / 252 / 326 / 1585 |

A ronda 17 teve a menor perda de validação entre as rondas de treino. O F1 observado na ronda 20 foi 5,95 pontos percentuais inferior ao da ronda selecionada. Esta comparação usa o mesmo conjunto de validação que selecionou o melhor checkpoint. A demonstração histórica de segurança usou Flower/Ray e constitui outra experiência.

## Custos observados

A GRU tem 3 873 parâmetros. A execução mediu 19,946 s no total, com mediana de 0,908 s por ronda e 0,174 s por ciclo de treino local. A telemetria contém 100 linhas de cliente, 20 de ronda e uma global. A memória residente do processo partilhado passou de 323,9 MiB para 435,8 MiB. Estes valores são amostras RSS e incluem o processo inteiro.

O servidor contabilizou 1 626 000 bytes de tensores serializados em cada direção, com correspondência exata com os totais dos clientes ronda a ronda. A direção cliente e a direção servidor representam os mesmos payloads observados dos dois lados. O tráfego real de rede, a memória isolada de cada cliente e o custo de escalonamento distribuído ficam fora deste ensaio in-process.

## Interpretação e prontidão

A referência GRU seed 42 completa o percurso de validação com dados internos reais. Os testes para LSTM e Transformer exercitam o percurso sintético. A suite, a auditoria de artefactos e a preservação da V2-C sustentam executar, numa fase posterior, as oito combinações benignas restantes com o protocolo fixo. Uma única execução real valida o percurso e fornece uma observação de desempenho. A variabilidade por seed e por arquitetura só poderá ser estimada com as execuções previstas.
