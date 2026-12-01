# Experiências SRSI

[← Documentação](../README.md) · [Metodologia](../methodology.md) · [Resultados](../results/README.md)

O projeto contém vários estudos exploratórios, além de dois protocolos relevantes para a comparação centralizada/federada.

## V2-B — Divisão temporal

[Documentação da experiência V2-B](v2b.md)

As janelas são separadas por datas de treino, validação e teste. O desenho permite observar comportamento em dias distintos, mas **não isola IPs de origem**: parte dos IPs da validação também ocorre no treino. Por isso, valores elevados de F1 nessa validação não demonstram generalização para dispositivos/IPs novos.

## V2-C — Separação por IP de origem

[Documentação da experiência V2-C](v2c.md)

A validação interna utiliza IPs diferentes dos do treino interno. Depois de congeladas as durações, os modelos finais são treinados com 37 IPs e avaliados uma única vez em três IPs reservados.

**Nota:** os três IPs reservados foram escolhidos deliberadamente após análise das distribuições; não são uma amostra aleatória. IP de origem não é necessariamente um dispositivo físico.

## Experiência complementar — Segurança do treino federado

[Documentação da demonstração Flower e do ataque de model poisoning](../federated-security-demo.md)

Foi executada uma experiência complementar com uma
arquitetura GRU, cinco clientes lógicos e 20 rondas
federadas através de Flower/FedAvg.

Foram comparados dois cenários:

- **Benigno:** cinco clientes enviam atualizações legítimas.
- **Adversarial:** o cliente 4 adultera as atualizações
  dos parâmetros, aplicando um fator de -10.

A experiência permite analisar o impacto de um cliente
malicioso na aprendizagem federada, sem implementar
mecanismos de defesa.

Foram utilizadas 15 951 janelas de treino interno e
5 060 janelas de validação interna.

Os três IPs reservados para a avaliação final V2-C
não foram utilizados. Por isso, esta experiência
não altera os 18 resultados finais V2-C.

## Infraestrutura experimental de segurança — Fase 1A

O [protocolo da Fase 1A](security-protocol.md) usa exclusivamente o treino e a validação internos da V2-C. O runner benigno executa os cinco clientes em sequência com agregação Flower in-process. Esta execução tem resultados próprios em `results/security/`, separados da V2-C Final e da demonstração histórica Flower/Ray. A telemetria mede bytes dos tensores serializados. O tráfego real de rede exige uma medição no transporte.

## Fase 1B — Comparação emparelhada e integridade

O [encerramento científico](phase-1b-summary.md) reúne a reprodução GRU seed 42, o controlo de atrasos programados e a bateria sintética de validação das contribuições. Os resultados da Fase 1A continuam a ser as referências benignas.

## Fase 2 — Agregação robusta

- [Síntese científica](phase-2-summary.md)
- [Fase 2A · Correção matemática](phase-2a-aggregation-validation.md)
- [Fase 2B · Utilidade benigna](phase-2b-aggregation-utility.md)
- [Fase 2C · Sensibilidade sintética](phase-2c-aggregation-robustness.md)

## Leitura recomendada

Começa por [metodologia](../methodology.md), segue para [V2-B](v2b.md) e [V2-C](v2c.md) e termina em [comparação centralizada/federada](../results/centralized-vs-federated.md) e [limitações](../results/limitations.md).

## Fase 3 · Privacidade

- [Síntese científica](phase-3-summary.md)
- [Fase 3A · Protocolo DP](phase-3a-privacy-protocol.md) · [Ambiente seguro](phase-3a-secure-runtime.md) · [Matriz e composição](phase-3a2b-privacy-utility.md)
- [Fase 3B · Indicadores de pertença](phase-3b-membership-privacy-evaluation.md)
- [Fase 3C · Padrões artificiais conhecidos](phase-3c-reconstruction-privacy-evaluation.md)
- [Proposta de divulgação académica](phase-3a-academic-release-plan.md)

## Fase 4 · Comunicações e agregação segura

- [Síntese científica](phase-4-summary.md) · [Compatibilidade das defesas](security-mechanism-compatibility.md)
- [Conformidade 4A.1](phase-4a1-communication-validation.md) · [Comunicação multiprocesso e matriz Windows parcial](phase-4a2-multiprocess-communication-evaluation.md)
- [Diagnóstico e recuperação](phase-4a2r-communication-recovery.md) · [Estabilidade e matriz WSL2 definitiva](phase-4a2r2-communication-stability.md)
- [Conformidade SecAgg+](phase-4b1-secure-aggregation-validation.md) · [Comparação FedAvg e SecAgg+](phase-4b2-secure-aggregation-evaluation.md)
- [Proposta da Fase 5](phase-5-evaluation-plan.md)
