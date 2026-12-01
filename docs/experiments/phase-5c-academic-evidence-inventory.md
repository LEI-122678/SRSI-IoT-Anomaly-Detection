# Inventário preliminar para confrontação académica

Esta lista aponta evidência no repositório para os objetivos adicionais identificados pelo responsável. A confrontação formal com a proposta institucional, a revisão e os critérios de avaliação fica para a Fase 5D.

| Objetivo | Evidência disponível | Questão para confrontação |
| --- | --- | --- |
| Aprendizagem local, centralizada e federada | A V2-C compara centralizado e federado e documenta o treino local dentro do FedAvg | Confirmar se existe uma baseline por cliente avaliada isoladamente sob partições e métricas comparáveis |
| Latência de inferência | A tabela histórica V2-B regista latência por janela, throughput e tempos totais num benchmark CPU | Confirmar a fronteira pedida e a comparabilidade com V2-C e com hardware IoT |
| Consumo de RAM e CPU | Telemetria RSS histórica de treino, comunicação e execução sintética; benchmark de processos e threads 3B; RSS por processo 5C | Identificar se existem medições comparáveis de utilização de CPU e orçamento de memória no hardware-alvo |
| Edge, Gateway e Cloud | Arquitetura lógica, cinco clientes e coordenador; bancada local com fronteiras explícitas | Distinguir papéis conceptuais da validação em infraestrutura distribuída |
| Arquitetura recomendada para IoT | Documento de arquitetura, propostas 5C e demonstração funcional em loopback | Confrontar a recomendação final com topologia, ameaças e restrições da proposta original |

[Arquitetura](../architecture.md) · [V2-C](v2c.md) · [Eficiência V2-B](../../results/tables/v2b_efficiency_comparison.csv) · [Benchmark 3B](phase-3b-membership-privacy-evaluation.md) · [Resultados da Fase 5C](phase-5c-integrated-demonstration-results.md).

