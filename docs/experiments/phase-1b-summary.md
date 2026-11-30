# Encerramento científico da Fase 1B

A Fase 1B estabeleceu um comparador emparelhado, confirmou a reprodução da referência benigna GRU seed 42 e verificou um contrato defensivo de contribuição com dados sintéticos. A comparação usa as referências da Fase 1A e valida arquitetura, seed, estado inicial, dados, partições e configuração. A ronda 20 constitui a comparação primária. A trajetória 0–20 e os checkpoints selecionados pela menor BCE são apresentados em separado.

## Reprodução e atrasos programados

O controlo benigno reproduziu o histórico de validação e os hashes dos estados inicial, selecionado e final. O piloto programou cinco esperas de 25 ms antes do treino local. Cada cliente treinou uma vez por ronda e todas as contribuições foram recebidas na ordem habitual. O piloto reproduziu os checkpoints e o histórico da referência. As 230 diferenças emparelhadas de métricas foram zero e os bytes serializados mantiveram-se constantes. O campo histórico `attempts` é uma contagem lógica. O ensaio mede atrasos programados e deixa a recuperação de falhas reais por avaliar.

O comparador verifica a configuração efetiva, a identidade, o calendário de eventos, o número de registos e os respetivos SHA-256. Os resultados históricos mantêm o esquema original. O esquema 2 regista adicionalmente o caminho, o SHA-256 e uma cópia da definição de origem para execuções futuras.

## Validação das contribuições

O contrato verifica os metadados declarados, o número esperado de exemplos, a estrutura ordenada dos tensores, os tipos, as dimensões, a finitude e a unicidade por cliente e ronda. Os identificadores declarados precisam de autenticação num sistema real. O quórum experimental é de três clientes distintos entre cinco previstos. Abaixo desse limiar, o estado anterior é preservado. Com quórum, as entradas aceites são agregadas pelo FedAvg existente usando os pesos relativos dos exemplos. A escolha de três clientes é operacional e deixa a tolerância bizantina por avaliar.

Os **oito casos sintéticos são independentes** e partem do mesmo estado inicial artificial. Foram aceites **21/21 contribuições conformes** e rejeitadas **12/12 contribuições tecnicamente inválidas**. As taxas de **100% de deteção** e **0% de falsas rejeições** aplicam-se exclusivamente a esta bateria. A contribuição atípica conforme foi aceite, como previsto. As quatro rondas com quórum coincidiram com a referência numérica pré-fixada. As outras quatro conservaram o estado anterior.

A bateria mede conformidade estrutural. A deteção de Model Poisoning, a autenticação criptográfica e o comportamento perante atualizações estruturalmente válidas continuam a exigir avaliações próprias. O validador permanece independente do treino federado real. Uma integração futura deverá definir tratamento, registo e preservação do estado perante exceções de serialização e agregação.

## Relação com a Fase 2

O contrato, o quórum e a comparação emparelhada fornecem uma base para avaliar agregação robusta com um protocolo próprio. A Fase 1B documenta separadamente as recusas estruturais e o comportamento do FedAvg com os dados aceites. A rastreabilidade mantém caráter provisório até à consulta da proposta académica original e da revisão sistemática integral.

[Protocolo emparelhado](phase-1b-robustness-protocol.md) · [Validação 1B.1](phase-1b-validation.md) · [Auditoria 1B.1](phase-1b-audit.md) · [Integridade 1B.2](phase-1b-integrity.md) · [Rastreabilidade](objective-traceability.md)
