# Fase 1B.1 · Validação do percurso de robustez

## Objetivo e desenho

Validar o percurso de avaliação emparelhada com atrasos programados antes do treino local de clientes lógicos. A hipótese fixada antes da execução era que uma espera anterior ao primeiro treino local preservaria os estados do modelo sob determinismo local e acrescentaria tempo ao arranque. O teste pertence a uma simulação científica em memória. Uma avaliação de segurança num sistema real exigiria um ambiente, modelo de ameaça e medições próprios.

A GRU seed 42 manteve o protocolo da Fase 1A com 20 rondas, cinco clientes, uma época local por ronda, FedAvg e limiar 0,5. A referência benigna foi a execução arquivada `gru-s42-5ec61e30b91343e2bbe2876dc939177f`. O controlo usou zero eventos. O piloto usou a condição `transient-startup-failure`, com cinco esperas de 25 ms que representam indisponibilidade apenas no plano lógico. A agenda fixa de seed 1030 selecionou os pares ronda/cliente seguintes: 2/2, 5/0, 11/4, 16/1, 20/3. Os cinco clientes contribuíram em todas as rondas e cada treino local ocorreu uma vez. A condição `startup-latency` ficou disponível para validação de configuração.

Em cada evento, o código chamou `sleep` antes de uma única execução normal do treino local. `attempts=2` representa uma contagem lógica da condição simulada. Uma tentativa real implicaria invocar o processo de treino ou o serviço do cliente. A recuperação efetiva exigiria observar uma falha real seguida da retoma. A ausência de uma contribuição implicaria uma ronda com uma atualização esperada por receber. A integridade diz respeito à validade ou autenticidade do conteúdo recebido. O piloto manteve todas as contribuições e não alterou o conteúdo das atualizações.

## Critérios de validade e resultados

A validade exige o protocolo e a sequência de rondas emparelhados, hashes de dados, partições e estados confirmados, 21 avaliações finitas, 100 treinos locais por execução, estados carregáveis com `strict=True` e correspondência da agenda com o registo de eventos. O controlo benigno tinha de reproduzir as métricas e os hashes históricos antes do piloto. Os tempos, RSS, UUID e timestamps ficam fora da equivalência determinística.

A igualdade era esperada sob determinismo, pois todos os clientes contribuíram na ordem habitual. O controlo passou. O piloto também produziu um histórico de validação idêntico byte a byte ao da referência, bem como hashes idênticos dos estados inicial, selecionado e final. A ronda selecionada pela menor BCE foi a 17 nas três execuções. As métricas apresentadas abaixo são comuns à referência, ao controlo e ao piloto.

| Ronda | BCE | F1 (%) | Accuracy (%) | Recall (%) | FPR (%) | VN / FP / FN / VP |
|---:|---:|---:|---:|---:|---:|---:|
| 0 | 0,726001 | 0,10 | 62,23 | 0,05 | 0,03 | 3148 / 1 / 1910 / 1 |
| 17 | 0,182634 | 90,53 | 92,91 | 89,74 | 5,18 | 2986 / 163 / 196 / 1715 |
| 20 | 0,291368 | 84,58 | 88,58 | 82,94 | 8,00 | 2897 / 252 / 326 / 1585 |

As 21 diferenças emparelhadas de cada métrica foram zero. A comparação primária da ronda 20 e a secundária da ronda selecionada tiveram **0 pp** em F1, accuracy, recall e FPR e **0** em BCE. Cada condição tem uma seed nesta etapa, pelo que o desvio-padrão entre seeds fica ausente.

| Execução | Tempo total (s) | Diferença para a referência (s) | Bytes serializados por direção |
|---|---:|---:|---:|
| Referência histórica | 19,946 | — | 1 626 000 |
| Controlo benigno | 19,581 | −0,366 | 1 626 000 |
| Piloto | 19,969 | +0,023 | 1 626 000 |

O piloto registou 0,127 s de espera acumulada. A diferença piloto menos controlo foi +0,388 s. Estas são medições observacionais de uma execução por condição. O processo e a preparação também influenciam o tempo total. Os bytes medem tensores serializados em memória. O tráfego real, os tempos distribuídos e a memória isolada de clientes ficam fora do ensaio.

## Artefactos e prontidão

- [Manifesto do controlo](../../results/security/gru-s42-be09d35ec21b4f3bb5599d0966a250d7/manifest.json)
- [Manifesto e agenda do piloto](../../results/security/gru-s42-392d44c7824842f69fadf64260bd738f/manifest.json)
- [Eventos observados](../../results/security/gru-s42-392d44c7824842f69fadf64260bd738f/condition_events.csv)
- [Comparação emparelhada e hashes](../../results/security/paired-phase-1b-1-gru42/comparison_manifest.json)

A infraestrutura demonstrou equivalência benigna, reprodução da agenda, isolamento das saídas e compatibilidade com o comparador. Uma matriz desta mesma condição é tecnicamente viável. A pergunta científica continua limitada a esperas transitórias anteriores ao treino. Uma avaliação de perda de contribuições, falha de ronda ou generalização para IPs reservados exige um desenho próprio. A matriz completa ficou por executar. O [relatório de auditoria](phase-1b-audit.md) regista o alcance aprovado e a proposta de avaliação posterior de integridade.
