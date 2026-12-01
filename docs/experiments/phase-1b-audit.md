# Auditoria de encerramento da Fase 1B.1

## Resultado confirmado

A revisão externa aprovou a Fase 1B.1 como validação da infraestrutura e controlo de atrasos sintéticos. A auditoria local comparou os 86 ficheiros da Fase 1A e os 22 da Fase 1B.1 com o ZIP revisto. Confirmou que os quatro checkpoints do controlo e do piloto são idênticos, byte a byte, aos checkpoints correspondentes da referência GRU seed 42. Os dois históricos de validação são igualmente idênticos ao da referência, e as 230 diferenças emparelhadas de métricas são zero. Os hashes dos dados e das partições coincidem. Os 344 ficheiros históricos protegidos mantiveram-se intactos.

O piloto programou cinco esperas de 25 ms antes do treino. A implementação chama `sleep` e executa depois um único treino local normal. A indisponibilidade foi uma condição lógica, e o campo histórico `attempts` conta tentativas lógicas. Uma tentativa real implicaria invocar o processo ou serviço. A recuperação efetiva exigiria uma falha observada e uma retoma medível. A ausência de contribuição implicaria uma alteração esperada que o servidor nunca recebeu. A integridade diz respeito à validade ou autenticidade do conteúdo recebido. Todos os clientes contribuíram na ordem habitual, pelo que a igualdade de estados e métricas era esperada sob determinismo. Os resultados sustentam apenas o cenário de atraso programado.

## Proveniência das condições

O comparador verifica a presença e o SHA-256 de `condition.json` e `condition_events.csv` para condições de arranque. Confere o identificador, a versão, a configuração efetiva, a agenda reconstruída, os campos do CSV, a ausência de duplicados e a contagem do relatório. Os registos históricos continuam legíveis no esquema 1, sem alterações. O checksum do ficheiro de origem constitui informação adicional no esquema 2 para futuras execuções. O runner passa a registar o caminho relativo, o SHA-256 e uma cópia em `condition_source.json`. O comparador confere a cópia e o perfil efetivo. A declaração de caminho identifica a proveniência declarada, cuja autenticidade externa requer revisão.

## Proposta para a avaliação local de integridade

**Questões.** Um validador consegue distinguir contribuições conformes de entradas que violam o contrato? Que fração de contribuições conformes é recusada? Qual é o custo de validação e em que condições o servidor deve recusar a ronda inteira?

**Hipóteses.** Durante os testes sintéticos, um validador deve reconhecer violações explícitas do contrato e aceitar as entradas conformes. Para contribuições aceites, o resultado de referência do FedAvg sobre a mesma coleção deve manter-se dentro da tolerância pré-registada. Em janelas de carga ou tempos comparáveis, a validação tem um custo próprio mensurável.

**Referências e condições.**

1. Começar com tensores pequenos, rótulos de conformidade fixados previamente e um resultado de agregação verificável por cálculo independente. A condição de referência contém apenas entradas conformes. A condição negativa contém exemplos estáticos que violam o contrato de representação, como forma incompatível, valor não finito ou identificador repetido, sem ligação a qualquer sistema externo.
2. Verificar os invariantes em separado, incluindo esquema, forma, tipo, finitude, cliente único e pertença à ronda. Definir o comportamento para zero entradas elegíveis ou quórum insuficiente. Conservar estados, razões de recusa e contagens para auditoria.
3. Avaliar o validador em condições locais emparelhadas com as mesmas entradas sintéticas e decisões previamente registadas. Se for aprovada uma avaliação posterior da utilidade, usar apenas dados internos, emparelhar arquitetura, seed e ronda e reservar um relatório separado para o checkpoint selecionado e para a ronda final.

**Métricas primárias.** Taxa de deteção = entradas inválidas recusadas / entradas inválidas. Falsa rejeição = entradas válidas recusadas / entradas válidas. As contagens absolutas e os denominadores acompanham as taxas. Uma taxa com denominador zero fica ausente. Medir também a conclusão explícita da ronda, a coerência da agregação aceite com a referência, o tempo de validação e os bytes serializados. Em eventual avaliação de utilidade, reportar diferenças de F1, recall e FPR em pontos percentuais, além de BCE na escala original.

**Validade e limites.** Fixar casos e critérios antes da análise, separar construção de exemplos e avaliação, registar hashes e manter os resultados em diretórios próprios. A bateria mede a validade das entradas no âmbito definido. Entradas estruturalmente válidas podem levantar questões de robustez estatística, que ficam para uma futura comparação entre FedAvg e agregação robusta. A demonstração histórica de Model Poisoning fornece contexto de uma degradação observada num cenário GRU específico. A Fase 1B.1 fornece um controlo de infraestrutura com entradas e contribuições preservadas. Nenhum destes ensaios demonstra integridade de comunicações em produção ou generalização para IPs reservados.

**Decisões antes da execução.** Aprovar o contrato de contribuição, a bateria sintética, os critérios de quórum e recusa, a tolerância numérica, os denominadores e as métricas primárias. Fixar também a ordem de comparação, os critérios de exclusão técnica e a política para entradas válidas atípicas. A execução fica fora deste encerramento.

## Referências internas

[Validação da Fase 1B.1](phase-1b-validation.md) · [Protocolo da Fase 1B](phase-1b-robustness-protocol.md) · [Rastreabilidade dos objetivos](objective-traceability.md) · [Limitações científicas](../results/limitations.md)
