# Fase 5D.2 · Complemento à auditoria e preparação da entrega

Este complemento atualiza a interpretação da [matriz académica 5D.1](phase-5d-academic-objective-audit.md), da [arquitetura lógica](final-iot-architecture-proposal.md), do [inventário de entrega](phase-5d1-report-inventory.md) e da [matriz de comparabilidade 5A](phase-5a-comparability-matrix.md). As versões revistas anteriormente e os artefactos originais 5A permanecem preservados.

## Estado dos objetivos

| Objetivo | Estado após a Fase 5D.2 | Evidência e alcance |
| --- | --- | --- |
| Comparar aprendizagem exclusivamente local, centralizada e federada | Cumprido no âmbito experimental definido | 45 locais, nove centralizados novos e nove FedAvg reutilizados. Avaliação interna, 3 seeds, cliente aninhado. As métricas reais aguardam autorização de divulgação. |
| Medir latência por lote, throughput, RAM e CPU de inferência | Cumprido no âmbito experimental definido | 18 processos, lote 1 e 32, artificial, CPU Windows de referência. A granularidade de CPU observada limita comparações finas. Os recursos e fronteiras dizem respeito ao processo, incluindo os componentes de runtime definidos. |
| Medir treino e comparar compromissos | Cumprido no âmbito experimental definido | Exposições equiparáveis e tempos por operação. Sincronização, estados do Adam, passo residual e limites de tempo histórico permanecem ressalvas. |
| Avaliar eficiência de modelos reais em produção | Parcialmente cumprido | Inferência histórica V2-B e benchmark artificial arquitetural com fronteiras próprias. Sem verificação no dispositivo de destino. |
| Viabilidade física em Edge, Gateway e Cloud | Não avaliado | Proposta lógica apoiada por evidência CPU e protótipo loopback. Admissão requer limites e medição de cada plataforma. |
| Privacidade, segurança e generalização | Mantém os estados da auditoria 5D.1 | Evidência preservada, incluindo V2-C, demonstração histórica de poisoning e protótipo 5C. A implantação física e a combinação universal de defesas continuam fora do âmbito demonstrado. |
| Divulgação de métricas reais 5D.2 e 3A | Dependente de autorização | Dois arquivos com políticas e natureza distintas. Modelos 5D.2 não privados. A 3A mantém as hipóteses e contabilização originais. |
| Visibilidade pública face à proposta de repositório privado | Dependente de decisão do responsável | Mantém-se a situação registada na auditoria 5D.1. Nenhuma operação de gestão de visibilidade foi executada. |

## Complemento de comparabilidade

| Comparação | Classificação | Uso |
| --- | --- | --- |
| Local, centralizado e FedAvg por arquitetura e seed na época/ronda 20 | Comparável com ressalvas | Mesmos dados internos e exposições globais, inicialização, hiperparâmetros, horizonte e protocolo de validação. Estado do otimizador, passos e sincronizações distinguem as estratégias. |
| Local, centralizado e FedAvg nos estados de menor BCE | Comparável com ressalvas | Interpreta o mesmo critério sob épocas/rondas potencialmente diferentes. Análise secundária. |
| Tempos de runner 1A e 5D.2 | Apenas contextual | O FedAvg histórico inclui agregação, carga e serialização próprias. Carga de fundo e instrumentação podem diferir. |
| V2-B histórico e benchmark artificial 5D.2 | Apenas contextual | Arquiteturas coerentes, checkpoints, inputs, fases de medição e repetições diferentes. |
| Latência inferência artificial e custos de rede em 4A/5B/5C | Não comparável | As fronteiras são distintas. Nenhuma soma de custos independentes caracteriza implantação. |

## Inventário atualizado

- **R3 e R9.** Comparação real a três braços, endpoints, distribuição dos clientes e pares estão preparados no arquivo restrito 5D.2. As tabelas da matriz DP da 3A continuam no arquivo próprio. Guardar a proveniência e dependências da decisão de divulgação, separadas por arquivo.
- **R5.** A tabela de inferência sintética inclui mediana/p95 por lote, throughput, CPU, RSS e parâmetros. A tabela suplementar de custos distingue carga, unidade, denominador e fronteira. O custo de treino real 5D.2 encontra-se no arquivo restrito. [Custos suplementares](../../results/security/phase-5d2-inference-v1/cost-inventory-supplement.csv).
- **F1 e novas figuras.** O corpo público pode usar os gráficos de latência/throughput e CPU/RSS da 5D.2, o contraste TLS 5B, o diagrama efetivo 5C e a arquitetura lógica final. As figuras reais F1, precision/recall/FPR, dispersão dos clientes e diferenças emparelhadas aguardam aprovação. A fase pode encerrar com tabelas individuais e manifestos nos anexos.
- **Arquitetura.** No Edge, comparar a LSTM pelo menor p95 observado em lote 1 e a GRU pelo menor número de parâmetros. No Gateway, comparar o p95 em lote 32 da GRU com o throughput médio da LSTM e a dispersão observada. O Cloud gere agregação e identidades. Utilidade e requisitos locais de deteção, latência, CPU, RAM e comunicação condicionam a admissão. [Evidência de inferência](phase-5d2-inference-efficiency-evaluation.md).

## Decisão de encerramento

As duas lacunas experimentais prioritárias ficaram cobertas no âmbito interno e artificial autorizado. A parte prática pode encerrar experimentalmente nesse âmbito, mantendo explícitos os limites de avaliação prospetiva e implantação distribuída. As decisões remanescentes são a aprovação de saídas reais minimizadas e sua audiência, as dependências e retenção, a gestão da visibilidade do GitHub e a seleção editorial para relatório e vídeo. Não está prevista repetição da V2-C reservada nem nova campanha experimental.


## Atualização editorial · divulgação v1

As decisões posteriores permitem apresentar os agregados publicados 3A e 5D.2. A06 e B07 ficam sob acesso local e B03 só circula no recorte aprovado. A visibilidade pública foi confirmada como decisão do responsável. [Registo de divulgação](final-release-register.md) · [Matriz final](final-academic-objective-matrix.md).
