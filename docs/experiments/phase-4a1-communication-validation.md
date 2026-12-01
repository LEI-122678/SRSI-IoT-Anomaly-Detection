# Fase 4A.1 · Validação das comunicações em loopback

## Montagem experimental

O ensaio registado usa um servidor, cinco identidades e sockets reais exclusivamente em `127.0.0.1`. O cliente e o servidor cooperaram em threads do mesmo processo Windows, com um caso de cada vez. Cada contribuição conforme usa dois tensores artificiais, `weights` com 2 × 2 valores f32 e `bias` com dois valores f64, e uma contagem declarada de oito exemplos. Nenhum peso aprendido foi carregado. Usei Python 3.14.3, OpenSSL 3.0.18 no módulo `ssl`, cryptography 50.0.2 com OpenSSL 4.0.3, NumPy 2.5.5, PyTorch 2.15.0+cpu e Flower 1.44.0, todos já disponíveis. A execução limitou a uma thread as bibliotecas numéricas. O benchmark 3B dizia respeito a experiências independentes e não foi usado para paralelizar casos com estado partilhado. [Protocolo](phase-4a-communication-security-protocol.md) · [Configuração](../../configs/phase_4a1_communication.json) · [Versões](../../results/security/communication-phase-4a1-v1/runtime.json).

## Conformidade

Estabeleceram-se **24/24 canais de clientes registados**, todos TLS 1.3. **5/5 casos de canal não autorizado** foram recusados: cliente sem certificado, certificado emitido por outra raiz, certificado expirado, folha válida mas fora do registo e servidor com SAN incorreto. Neste último caso a decisão de identidade pertence ao cliente. O lado servidor pode observar o alerta TLS ou a ligação terminada antes de receber o frame.

Foram aceites **6/6 contribuições conformes** (cinco na ronda 1 e uma na ronda 2) e recusados **23/23 casos não conformes**, incluindo os cinco de canal. Houve **0/6 falsas rejeições**, **0/23 falsas aceitações** e **23/23 preservações do estado** perante rejeição. Em **20/21** casos que chegaram a uma declaração de identidade analisável, a identidade declarada coincidiu com a autenticada. O caso divergente foi recusado. Os restantes oito casos ficaram aquém dessa fronteira: cinco recusas no canal, dois cabeçalhos fora do formato ou dos limites e um frame interrompido.

Entre as rejeições de aplicação observaram-se a repetição do mesmo frame, segunda contribuição com outro ID, assinatura com chave diferente, conteúdo ou metadados alterados, sessão e destinatário incorretos, ronda anterior ou futura, reutilização de ID numa ronda nova, forma e valor inválidos, arquitetura e contagem incompatíveis. A aceitação do cliente seguinte após rejeições confirma a continuidade da ronda. A bateria mede conformidade com os cenários fixados. A cobertura de vulnerabilidades fica limitada aos casos e às versões estudados. [Casos](../../results/security/communication-phase-4a1-v1/cases.json) · [Resumo](../../results/security/communication-phase-4a1-v1/summary.json).

## Custos observados

Medições das **seis contribuições aceites**, apresentadas como mediana e intervalo mínimo–máximo.

- **Ligação até à validação do servidor no cliente:** 28,02 ms [5,48–29,69]. Inclui ligação TCP, handshake e comparação do certificado, antes de enviar o frame.
- **Assinatura Ed25519:** 48,25 µs [47,40–98,10], com bytes canónicos já preparados.
- **Verificação do envelope no servidor:** 314,95 µs [302,40–341,40]. Inclui digest do payload, reconstrução dos bytes assinados e verificação Ed25519. Exclui leitura do frame e descodificação dos tensores.
- **Validação estrutural 1B:** 485,85 µs [319,20–1 864,40]. Inicia após descodificar os tensores.
- **Tamanho:** 32 bytes de payload lógico e 562 bytes do frame de aplicação em cada caso aceite. Os tamanhos excluem cabeçalhos e tráfego TCP/TLS, handshake, resposta e retransmissões.

A medição é descritiva, sequencial e num único processo. O intervalo inclui efeitos de arranque e escalonamento que a bateria não isolou. [Telemetria](../../results/security/communication-phase-4a1-v1/telemetry.json) · [Manifesto](../../results/security/communication-phase-4a1-v1/manifest.json).

## Proposta para a Fase 4A.2

Executar um processo servidor e cinco clientes independentes em loopback, com tensores gerados localmente a partir de contratos de nomes, formas e tipos equivalentes às arquiteturas GRU, LSTM e Transformer. Manter pesos treinados e checkpoints fora dos processos. Fixar hardware, versões, threads, tamanho, seeds artificiais, número de repetições, protocolo de aquecimento e fronteiras de medição.

Medir estabelecimento frio e reutilização apenas se o protocolo futuro a declarar. Registar latência ponta a ponta e por etapa, throughput por ronda, bytes efetivamente transmitidos em ambas as direções numa camada explicitada, tempos de handshake, assinatura e verificação, e RSS por processo. Comparar configurações equivalentes com e sem as camadas defensivas num controlo de laboratório separado, sob o mesmo contrato e carga, distinguindo custo do canal, envelope e validador. O controlo local fica separado do transporte implementado, que exige autenticação. Documentar limitações de loopback, concorrência, diferença entre volumes lógicos, TLS e rede e eventual compatibilidade com transporte Flower.

A referência 4A.1 está pronta para planear e executar a avaliação entre processos independentes. A capacidade concorrente, throughput, tráfego e isolamento de memória permanecem por medir.
