# Fase 4 · Segurança das comunicações e agregação segura

## 4A.1 · Conformidade criptográfica

Um servidor e cinco identidades federadas usaram TCP em loopback, mTLS 1.3, certificados X.509 efémeros e chaves Ed25519 distintas das chaves TLS. Um registo explícito associou o certificado autenticado à identidade declarada e à chave pública de assinatura. O envelope assinou metadados canónicos, destinatário, sessão, ronda e digest do conteúdo. A decisão atómica verificou identidade, limites, assinatura, destinatário, sessão, ronda, unicidade e o contrato estrutural 1B antes de aceitar. O servidor leu as contribuições após terminar TLS. A aceitação única foi testada no âmbito de uma sessão ativa com estado em memória. A retoma persistente após reinício, a implantação distribuída e o transporte interno do Flower ficaram por validar.

A bateria de **29 casos** aceitou **6/6** contribuições conformes e rejeitou **23/23** não conformes. O estado foi preservado nas 23 rejeições. Nos seis casos aceites, as medianas foram **28,02 ms de ligação**, **48,25 µs de assinatura**, **314,95 µs de verificação** e **485,85 µs de validação estrutural**. O payload lógico tinha 32 B e o frame de aplicação 562 B. O ensaio usa threads num processo e mede a aplicação local. [Protocolo](phase-4a-communication-security-protocol.md) · [Conformidade 4A.1](phase-4a1-communication-validation.md).

## 4A.2 · Comunicação multiprocesso

O laboratório passou a um servidor e cinco processos clientes com separação de identidades. O servidor obteve apenas o registo público dos clientes e a sua própria credencial. Cada cliente recebeu as suas credenciais separadamente. A aceitação atómica protegeu o estado partilhado com cinco atendimentos concorrentes. Os contratos f32 tinham 3 873 parâmetros e 6 tensores para GRU, 5 153 e 6 para LSTM, 9 025 e 19 para Transformer. O envelope v2 fixou limites de 8 192 bytes para cabeçalho, 65 536 bytes de payload e 32 tensores. O transporte experimental ficou em IPv4 loopback.

C0 usou TCP simples como controlo de laboratório. C1 adicionou mTLS. C2 adicionou digest e Ed25519 ao envelope protegido. Carga lógica, critérios estruturais e política de aceitação de contribuições conformes foram comuns. Os contadores reconciliaram os dois sentidos e distinguiram payload lógico, frame de aplicação e bytes observados no fluxo TCP, incluindo handshake e registos TLS quando aplicável. Cabeçalhos IP/TCP e retransmissões ficaram fora da medição. O throughput usa a soma das durações das rondas medidas. As medianas de etapas são independentes da latência ponta a ponta.

A matriz Windows ficou com **15 sessões válidas**, após três interrupções na matriz e retomas. A matriz Windows ficou inelegível para nova retoma quando uma bateria de estabilidade também falhou. Os timeouts em `connect()` e `accept()` precederam o encerramento do servidor. O `EOFError` foi observado pelo coordenador ao ler o pipe sem produtor. A ordem das exceções históricas entre processos e a causa raiz dos timeouts continuam por determinar. A comparação instrumentada das filas pedidas de 5, 16, 32 e 64 não distinguiu os tratamentos. Não se estabeleceu uma ligação causal com a falha de Internet relatada. Os resultados Windows e os registos de interrupção e recuperação foram preservados como um conjunto separado. [Matriz Windows parcial](phase-4a2-multiprocess-communication-evaluation.md) · [Recuperação](phase-4a2r-communication-recovery.md) · [Estabilização](phase-4a2r2-communication-stability.md).

O WSL2 concluiu **18 sessões de estabilidade** antes da matriz definitiva, que teve **27 sessões, 540 rondas medidas e 2 700 contribuições aceites**. Excluíram-se 54 rondas de aquecimento. Cada célula tem três repetições. A fila pedida foi 5 e o timeout TCP 5 s. Os agregados coincidiram com a referência independente nos limites previstos. O erro máximo do FedAvg foi **1,19 × 10⁻⁷**, com tolerância absoluta de 5 × 10⁻⁷.

A tabela apresenta a média das medianas de latência por sessão e a média das contribuições/s por célula, calculadas a partir de três sessões.

| Arquitetura | Condição | Latência mediana média (ms) | Contribuições/s |
| --- | --- | ---: | ---: |
| GRU | C0 | 2,74 | 714,5 |
| GRU | C1 | 49,94 | 88,0 |
| GRU | C2 | 51,10 | 87,0 |
| LSTM | C0 | 2,73 | 721,1 |
| LSTM | C1 | 50,13 | 87,5 |
| LSTM | C2 | 51,28 | 87,1 |
| TRANSFORMER | C0 | 3,57 | 392,5 |
| TRANSFORMER | C1 | 6,05 | 318,7 |
| TRANSFORMER | C2 | 6,53 | 307,8 |

Em C2 face a C0, o acréscimo médio emparelhado de fluxo bidirecional foi **2 972–3 016 B** por contribuição. A média das medianas de handshake no cliente em C1/C2 ficou entre **1,92–2,19 ms** e a de digest, assinatura e verificação em C2 entre **516–1287 µs**. As médias do pico simultâneo de RSS por célula ficaram em **489,9–514,2 MiB**, podendo contar páginas partilhadas mais de uma vez. Nos modos TLS, a receção do frame pelo servidor dominou a latência de GRU e LSTM neste arranjo. A diferença para Transformer continua aberta. Os dados não isolam o efeito do algoritmo de Nagle, delayed ACK, fragmentação ou buffers. [Resumo WSL2](../../results/security/communication-phase-4a2r2-wsl-v1/summary.json).

## 4B.1 · Conformidade SecAgg+

SecAgg+ procura permitir que o servidor obtenha o agregado com contribuições individuais ocultas, sob hipóteses sobre autenticação, participação e adversários. Usou-se o workflow e o módulo de cliente oficiais do Flower 1.44.0, com cinco clientes, um servidor e um auditor separado. Os processos usaram pipes locais e protobuf. O servidor observou mensagens e metadados previstos pelo protocolo, incluindo vetores mascarados e pesos públicos. O auditor calculou a referência sintética sem a entregar ao servidor. O limiar de três shares por segredo no grupo de cinco fixa uma condição do protocolo. A sua interpretação como proteção perante o servidor depende do modelo de ameaça. A ausência de arrays em claro na interface é evidência funcional, sem uma prova criptográfica independente ou demonstração experimental de resistência a colusão. [Protocolo 4B](phase-4b-secure-aggregation-protocol.md) · [Flower 1.44](https://flower.ai/docs/framework/1.44/en/explanation-ref-secure-aggregation-protocols.html) · [Bonawitz et al.](https://research.google/pubs/practical-secure-aggregation-for-privacy-preserving-machine-learning/) · [Bell et al.](https://eprint.iacr.org/2020/704).

O peso normalizado por 32 precede o clipping em [−1, 1], a quantização estocástica com Q = 65 536 e o cálculo modular em 2³². Os pesos 8, 12, 16, 20 e 24 são exatos na grelha. A desquantização usa a soma dos pesos dos vetores incluídos, com verificação independente do FedAvg ponderado. No abandono antes do envio contam apenas os vetores recebidos. No abandono na etapa final, os vetores já enviados podem permanecer se o limiar for satisfeito.

Foram executados **11 casos**, com **9 agregações** e **2 recusas** abaixo do limiar, sem alteração do estado. O maior erro absoluto face à referência pós-clipping foi **4,10 × 10⁻⁵**. A mediana do workflow foi **61,77 ms** e a mediana incluindo arranque e fecho foi **354,07 ms**. As medições são de IPC local e não representam tráfego TCP/TLS. [Validação 4B.1](phase-4b1-secure-aggregation-validation.md).

## 4B.2 · Comparação emparelhada com FedAvg

O piloto completou **6 sessões**. A matriz concluiu **54 sessões**, 27 por método, **27 pares** e **234 contribuições aceites**. Cada célula cruza uma arquitetura, um método e um cenário, com três repetições. D0 inclui cinco vetores e cinco respostas finais SecAgg+. D1 perde dois clientes antes do envio e agrega três. D2 perde dois clientes na etapa final SecAgg+ e conserva cinco vetores no agregado. O FedAvg recebe os vetores em claro e termina sem desmascaramento. O oracle float64 permanece no auditor.

O erro absoluto máximo foi **9,93 × 10⁻⁸ em FedAvg** e **6,81 × 10⁻⁵ em SecAgg+**. A matriz principal teve **0 coordenadas com clipping**. Na calibração separada, 10 coordenadas sofreram clipping, com maior desvio **0,05** e erro máximo face à referência pós-clipping **2,98 × 10⁻⁹**. Duas recusas abaixo do limiar preservaram o estado e não libertaram agregado.

A média por célula das razões emparelhadas SecAgg+/FedAvg foi de **4,29–9,97×** para o workflow e **1,06–1,27×** para a sessão completa. O volume protobuf bidirecional foi **1,57–1,86×**, com **85 677–222 670 B** adicionais por sessão, conforme a célula. Os contadores discriminam direção, etapa e participante. O pico simultâneo de RSS médio por célula foi **351,8–357,9 MiB para FedAvg** e **366,7–374,7 MiB para SecAgg+**. Arredondou-se diretamente a uma casa decimal, pelo que o máximo de 374,74609375 MiB é 374,7 MiB. A amostragem de RSS usa intervalos de 10 ms e pode omitir picos breves.

A quantização introduz aproximações e o clipping pode alterar o alvo da agregação. Os custos do IPC não são equivalentes aos do fluxo TCP. Os workflows isolados não medem a duração ou utilidade de treino federado prolongado. [Avaliação 4B.2](phase-4b2-secure-aggregation-evaluation.md) · [Resumo e pares](../../results/security/secagg-phase-4b2-v1/summary.json).

## Conclusão e limites

A Fase 4 demonstrou conformidade criptográfica em loopback, comunicação multiprocesso no WSL2 e correção funcional do SecAgg+ sintético com um auditor separado. TLS protege contribuições em trânsito perante observadores externos ao canal. O servidor TLS tem acesso aos dados recebidos. Ed25519 autentica mensagens e os seus metadados, enquanto a benignidade de uma atualização depende de propriedades distintas. Com SecAgg+, a informação observável pelo servidor depende da implementação, da etapa de abandono, dos limiares e da ameaça considerada. Colusão e adversários ativos não foram avaliados.

Ficam por demonstrar estabilidade no Windows, retoma persistente da aceitação, integração com o transporte histórico do Flower, desempenho em rede distribuída, efeito na classificação real e integração end-to-end de TLS, DP, validação estrutural, agregação robusta e SecAgg+. A avaliação final V2-C, os IPs reservados e o orçamento de privacidade real foram preservados. [Compatibilidade das defesas](security-mechanism-compatibility.md) · [Proposta da Fase 5](phase-5-evaluation-plan.md).
