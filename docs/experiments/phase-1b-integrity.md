# Fase 1B.2 · Integridade das contribuições federadas

## Objetivo e hipóteses

Avaliar, em memória e com tensores sintéticos pequenos, se a camada defensiva aceita contribuições conformes, identifica violações explícitas do contrato e preserva o FedAvg ponderado nas rondas com quórum. A hipótese operacional é que uma ronda com menos de três clientes distintos aceites conserva o estado global anterior. A bateria foi fixada antes da execução em [phase_1b_integrity.json](../../configs/phase_1b_integrity.json), sem recurso a checkpoints reais, exemplos de treino ou dados de validação.

## Contrato de contribuição

O servidor fornece os cinco identificadores esperados, os respetivos números de exemplos, o ID da ronda, a arquitetura e a lista ordenada de especificações de tensores. A validação verifica:

- Identificador declarado num conjunto previsto, ronda inteira esperada e arquitetura esperada.
- Número inteiro positivo de exemplos e correspondência com a contagem prevista pelo servidor.
- Mapeamento de parâmetros com nomes, número e ordem exatos, dimensões e tipos coincidentes, tensores densos em CPU e valores finitos. O contrato suporta float32 e float64. A bateria usa float32.
- Uma única contribuição aceite por cliente e ronda. A primeira contribuição conforme ocupa o lugar do cliente. Um registo anterior rejeitado não o ocupa. As repetições posteriores são recusadas.

O registo de decisão contém os metadados declarados e os códigos de recusa, opcionalmente ligados ao nome do tensor. O validador mantém os tensores recebidos intactos. Uma contribuição que cumpra o contrato é elegível mesmo com valores atípicos.

## Política de ronda

O quórum operacional é de **três clientes distintos entre os cinco previstos**. Com quórum, são serializadas as contribuições aceites e é chamado o FedAvg Flower existente. Para cada parâmetro, a referência é a soma ponderada pelas contagens de exemplos aceites, dividida pela soma dessas contagens. Sem quórum, o estado é `insufficient_quorum` e o mesmo estado global anterior é devolvido sem chamar o FedAvg. Caso a saída do FedAvg viole o contrato de tensores, o estado anterior também é preservado com decisão `invalid_aggregate`. O quórum escolhido é um requisito operacional desta experiência.

## Bateria e métricas

Cada caso usa o mesmo estado anterior sintético e tem decisões e estado de ronda esperados. A referência numérica é calculada separadamente com soma ponderada em float64 e apenas com as contribuições que a bateria pré-classificou como válidas. A comparação usa **rtol = 1e-5** e **atol = 1e-7**.

| Caso | Válidas aceites / apresentadas | Inválidas rejeitadas / apresentadas | Resultado da ronda |
|---|---:|---:|---|
| Todas conformes | 5 / 5 | 0 / 0 | Concluída |
| Metadados incompatíveis | 1 / 1 | 4 / 4 | Sem quórum |
| Estrutura incompatível | 1 / 1 | 4 / 4 | Sem quórum |
| Valores não finitos | 3 / 3 | 2 / 2 | Concluída |
| Duplicados | 4 / 4 | 2 / 2 | Concluída |
| Contribuição atípica conforme | 5 / 5 | 0 / 0 | Concluída |
| Dois clientes | 2 / 2 | 0 / 0 | Sem quórum |
| Ronda vazia | 0 / 0 | 0 / 0 | Sem quórum |

As **21 contribuições válidas foram aceites** e as **12 inválidas foram rejeitadas**. Houve zero válidas rejeitadas e zero inválidas aceites. A taxa de deteção de entradas tecnicamente inválidas foi **12/12 = 100%**. A taxa de falsa rejeição foi **0/21 = 0%**. Taxas por caso com denominador nulo são não aplicáveis, representadas por `null` quando calculadas.

As quatro rondas agregadas coincidiram com a referência numérica dentro da tolerância. As quatro rondas sem quórum reutilizaram o estado anterior. O maior erro absoluto foi aproximadamente **9,11 × 10⁻⁴** no caso com a contribuição conforme atípica. O valor agregado nessa componente tinha magnitude da ordem de 10⁴ e ficou dentro da tolerância relativa pré-fixada. As oito verificações numéricas passaram.

## Custos observados

A validação das contribuições consumiu **0,935 ms** no total, com mediana de **0,141 ms por caso**. A medição exclui verificação do estado anterior, serialização e agregação. Os **4 556 bytes** correspondem aos tensores aceites serializados para o FedAvg nas quatro rondas concluídas. Nas rondas sem quórum, esta etapa serializou zero bytes. Os valores descrevem esta bateria em memória e são insuficientes para estimar custos de transporte ou desempenho com modelos reais.

## Alcance e próxima fase

| Propriedade | O que demonstra esta fase |
|---|---|
| Validação estrutural | Conformidade com um contrato local de metadados, unicidade, tensores e finitude |
| Autenticação de identidade | O identificador é declarado. A vinculação a uma identidade autenticada exige um mecanismo de autenticação |
| Integridade criptográfica | A origem e a integridade em trânsito exigem autenticação da mensagem ou assinatura, com um esquema próprio de chaves |
| Confidencialidade | O validador e o FedAvg operam sobre contribuições visíveis ao servidor. A confidencialidade exige um protocolo próprio |
| Robustez de agregação | O agregador existente aplica a média ponderada. A robustez perante entradas conformes atípicas é uma questão experimental separada |

A taxa medida refere-se à deteção de violações técnicas conhecidas nesta bateria. A contribuição conforme atípica foi aceite, conforme ao contrato. A futura Fase 2 dispõe de uma base para verificar invariantes e comparar mecanismos defensivos separadamente. A avaliação exige protocolo próprio, casos e métricas pré-registados e distinção entre validação estrutural e robustez da agregação. A proposta inicial formal e a revisão sistemática integral continuam por consultar. A rastreabilidade mantém caráter provisório.

[Manifesto e hashes](../../results/security/integrity-5066eaa042504e819f9f909dda8a17c9/manifest.json) · [Decisões por entrada](../../results/security/integrity-5066eaa042504e819f9f909dda8a17c9/decisions.jsonl) · [Verificações numéricas](../../results/security/integrity-5066eaa042504e819f9f909dda8a17c9/aggregation.json) · [Rastreabilidade](objective-traceability.md)
