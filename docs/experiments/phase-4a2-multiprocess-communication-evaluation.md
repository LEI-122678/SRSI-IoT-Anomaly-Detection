# Fase 4A.2 · Comunicações seguras entre processos independentes

**Estado: avaliação parcial.** A matriz foi interrompida após 14 das 27 sessões previstas. A evidência confirma a correção funcional das sessões concluídas. A estabilidade da matriz de carga permanece por demonstrar.

## Arquitetura, ameaça e identidades

O laboratório usa um coordenador, um processo servidor e cinco processos clientes com PIDs distintos. Os seis trabalhadores sincronizam o início de cada ronda numa barreira. O servidor recebe as cinco ligações com um executor limitado a cinco atendimentos concorrentes. Só usa endereços IPv4 `127.0.0.1`, porta efémera, uma ligação por contribuição, deadline de cinco segundos no transporte e prazos explícitos na coordenação. São fechados os sockets e aguardados os processos. O laboratório funciona em CPU. Nenhum trabalhador recebe dados, índices ou checkpoints reais.

O coordenador atua como autoridade experimental e envia as credenciais por pipes locais herdados. O servidor conhece apenas a sua própria chave de transporte, a raiz pública, as impressões digitais dos clientes e as chaves públicas Ed25519. Cada cliente recebe apenas as suas credenciais privadas e a referência pública do servidor. A autoridade não é distribuída. As chaves TLS são carregadas em ficheiros transitórios protegidos que o construtor de contexto da 4A.1 elimina após carregamento. Os processos 4A.2 têm papéis separados. O administrador local ou um utilizador com privilégios suficientes continua dentro da fronteira de confiança do computador.

A política vincula identidade, sessão, ronda e unicidade antes do registo atómico da contribuição validada. A sessão nova é gerada localmente, sem retoma do estado de aceitação. O servidor termina TLS e vê as contribuições. Ficam fora do âmbito a confidencialidade perante o servidor, compromissos de endpoints, colusão, DoS, canais laterais, redes geograficamente distribuídas e uma integração direta com o transporte histórico do Flower. [Protocolo 4A.1](phase-4a-communication-security-protocol.md) · [TLS 1.3](https://www.rfc-editor.org/rfc/rfc8446.html) · [Ed25519](https://www.rfc-editor.org/rfc/rfc8032.html).

## Contratos, limites e condições

Os metadados provêm do `state_dict` das definições históricas em dispositivo `meta`, sem alocar ou usar pesos. Todas as entradas são parâmetros f32 e os três contratos não incluem buffers persistentes. As contribuições são geradas a partir de seeds públicas, em valores múltiplos de 1/16. Os cinco clientes têm pesos fixos 8, 12, 16, 20 e 24.

| Contrato | Parâmetros | Tensores | Bytes lógicos | Cabeçalho C0/C1 máximo | Cabeçalho C2 máximo |
| --- | ---: | ---: | ---: | ---: | ---: |
| GRU | 3 873 | 6 | 15 492 | 554 | 773 |
| LSTM | 5 153 | 6 | 20 612 | 563 | 782 |
| Transformer | 9 025 | 19 | 36 100 | 1 562 | 1 781 |

O v2 usa cabeçalho canónico, identificador de protocolo e prefixo de domínio próprios. O Transformer excede os limites v1 de payload e número de tensores. Os limites v2 são 8 192 bytes de cabeçalho, 65 536 de payload e 32 tensores, com teste nos valores de fronteira. Antes de ler o payload, os metadados têm de coincidir com o contrato de nomes, formas, tipos, ordem e tamanho exato. A 4A.1 e os seus hashes foram preservados. [Contratos](../../results/security/communication-phase-4a2-partial-v1/contracts.json).

- **C0.** TCP simples de laboratório, escolhido explicitamente ao criar a sessão. A identidade é declarada e não autenticada. Conserva sessão, ronda, IDs únicos e validação estrutural.
- **C1.** TLS 1.3 mútuo e registo X.509, com identidade declarada vinculada ao certificado autenticado. O frame é o mesmo de C0.
- **C2.** C1 acrescida de digest SHA-256 e assinatura Ed25519 sobre o cabeçalho canónico protegido, incluindo o digest. O cabeçalho inclui mais 219 bytes de digest e assinatura. Os três modos usam a mesma carga lógica e a mesma política de aceitação das contribuições conformes. O transporte TLS não converte falhas em ligações C0.

## Protocolo e critérios de medição

O plano fixou três seeds (42, 123, 2026), três arquiteturas, três modos, três repetições, 20 rondas medidas e duas de aquecimento por sessão. A ordem foi pré-aleatorizada na seed 4813 dentro de cada bloco de repetição. As sessões foram executadas em sequência. O piloto Transformer cobriu C0, C1 e C2, com duas rondas medidas por modo e 30 contribuições aceites. Numa comparação separada fixou-se Transformer C2 com cinco rondas medidas por configuração, um ou cinco atendimentos no servidor e cinco clientes em ambos os casos.

Os relógios são monotónicos. Os tempos por contribuição são medidos no processo que executa cada etapa. A latência no cliente vai de antes da ligação TCP à receção da confirmação. Exclui preparação, serialização, assinatura e encerramento TLS. A receção no servidor inclui espera pelo frame e validação do cabeçalho. A verificação C2 inclui digest e Ed25519. O campo de aceitação inclui preparação para o contrato, espera pelo lock e decisão, descontando o tempo da validação estrutural. As etapas do cliente e do servidor podem sobrepor-se. A duração da ronda no servidor vai da libertação da barreira ao final da validação do agregado. O tempo ativo inclui atendimento e fecho do transporte. O tempo total inclui arranque, aquecimento e encerramento. Os três denominadores são conservados nos resultados. As medianas de etapas são independentes da mediana ponta a ponta.

Um contador por socket soma os bytes entregues por `recv` ou enviados com sucesso por `sendall`. Em TLS, `SSLObject` e `MemoryBIO` permitem contar abaixo da cifragem, incluindo o handshake e o fecho TLS. Os dois extremos de cada ligação concluída reconciliam a contagem em ambas as direções. O frame inclui o prefixo de quatro bytes, o cabeçalho e o payload. A resposta de aplicação é um byte. As medições distinguem bytes lógicos, bytes do frame e bytes do fluxo TCP, incluindo registos TLS quando aplicável. Cabeçalhos IP/TCP, retransmissões e pacotes não foram medidos. [Python ssl, suporte Memory BIO](https://docs.python.org/3.14/library/ssl.html#memory-bio-support).

A execução usou Windows, Python 3.14.3, OpenSSL 3.0.18 em `ssl`, cryptography 50.0.2 com OpenSSL 4.0.3, NumPy 2.5.5, PyTorch 2.15.0+cpu, Flower 1.44.0, psutil 7.2.2 e Matplotlib 3.11.2. Limitou-se a uma thread numérica por processo. O RSS foi amostrado a cada 20 ms, com picos por trabalhador e soma de uma amostra em que os seis estavam vivos. A soma de RSS pode contar páginas partilhadas mais de uma vez. [Configuração](../../results/security/communication-phase-4a2-partial-v1/configuration.json) · [Versões](../../results/security/communication-phase-4a2-partial-v1/runtime.json).

## Interrupções e integridade funcional

Na sessão 10 (GRU C1, repetição 2) o servidor e um cliente registaram timeout em `accept` e `connect`. O coordenador observou EOF quando o servidor terminou. Foram preservadas as nove sessões válidas. A retoma explícita, com a mesma configuração, completou a sessão 10 e as quatro seguintes. Na sessão 15 (LSTM C0, repetição 2) a mesma fronteira apresentou novo timeout, também antes de qualquer negociação TLS. A matriz parou sem nova retoma. A causa permanece por confirmar. As duas tentativas incompletas foram excluídas de todas as medições, e 12 sessões ficaram por executar.

Nas **14 sessões completas**, houve **280 rondas medidas e 1 400 contribuições aceites**. Todas as contribuições tiveram igualdade byte a byte com a geração sintética esperada, incluindo verificação de nomes, tipos e formas. Cada FedAvg foi comparado com uma referência independente que calcula a soma ponderada em inteiros na grelha de 1/16 antes de converter para f32. A tolerância absoluta pré-fixada de 5 × 10⁻⁷ cobre arredondamento na multiplicação e soma em f32. O erro máximo observado foi **1,1921 × 10⁻⁷**. As rondas de aquecimento passaram pela mesma validação e estão excluídas das medições.

A bateria separada do receptor v2 confirmou sete casos. Dois envios concorrentes do mesmo frame produziram uma aceitação e uma rejeição. Repetição, identidade inconsistente, sessão incorreta, ronda incorreta e cabeçalho acima do limite deixaram o estado igual. A contribuição válida da ronda seguinte foi aceite. Esta bateria usa threads e sockets no laboratório, enquanto a matriz multiprocesso confirma as rondas conformes. Os testes cobrem ainda timeout de um frame incompleto, rejeição de texto simples pelo canal TLS, limpeza de credenciais transitórias e validação em seis processos. [Interrupções](../../results/security/communication-phase-4a2-partial-v1/matrix/halt.json) · [Conformidade](../../results/security/communication-phase-4a2-partial-v1/conformance.json).

## Resultados parciais

Médias de estatísticas calculadas primeiro por sessão. `n` é o número de repetições completas da condição, não o de contribuições. O desvio-padrão amostral está definido apenas para `n = 2` neste subconjunto. As comparações emparelham apenas repetições comuns. As figuras assinalam o caráter parcial dos resultados e a distribuição acumulada é descritiva.

| Arquitetura | Condição | n | Mediana média (ms) | P95 médio (ms) | Contribuições/s |
| --- | --- | ---: | ---: | ---: | ---: |
| GRU | C0 | 2 | 4,83 | 22,50 | 169,1 |
| GRU | C1 | 2 | 7,79 | 22,01 | 185,3 |
| GRU | C2 | 2 | 8,61 | 24,44 | 190,3 |
| LSTM | C0 | 1 | 4,08 | 24,28 | 190,0 |
| LSTM | C1 | 1 | 8,23 | 23,93 | 198,8 |
| LSTM | C2 | 2 | 8,36 | 26,00 | 188,1 |
| Transformer | C0 | 1 | 5,27 | 26,01 | 126,7 |
| Transformer | C1 | 1 | 9,34 | 18,59 | 140,1 |
| Transformer | C2 | 2 | 10,41 | 23,90 | 134,3 |

O throughput mostrado usa a soma das durações das rondas medidas. O resumo inclui rondas/s e bytes lógicos e de fluxo/s, além de valores por tempo ativo e total por repetição. A comparação de concorrência Transformer C2 mediu **40,12 ms e 55,7 contribuições/s** com um atendimento e **17,58 ms e 80,6 contribuições/s** com cinco. Cada par vem de apenas uma sessão curta. Não se estabelece superioridade estatística.

Nas comparações emparelhadas, C1 acrescentou cerca de 2 752–2 800 bytes de fluxo bidirecional por contribuição face a C0. C2 acrescentou cerca de 218–221 bytes face a C1. O total C2–C0 foi cerca de 2 972–3 018 bytes, dependendo da arquitetura. O custo combinado mediano de digest, assinatura e verificação C2 variou em média entre 417 e 510 µs por arquitetura. As sessões completas tiveram pico RSS de 233,0–245,7 MiB no servidor e 44,8–50,1 MiB nos clientes. O pico simultâneo somado situou-se entre 458,7 e 493,9 MiB. A duração total por sessão completa foi 3,62–4,00 s. [Resumo](../../results/security/communication-phase-4a2-partial-v1/summary.json) · [Repetições](../../results/security/communication-phase-4a2-partial-v1/replications.json) · [Comparação curta](../../results/security/communication-phase-4a2-partial-v1/comparison-summary.json).

## Proposta para Secure Aggregation

A Fase 4B deve partir de uma bateria sintética do `SecAggPlusWorkflow` no servidor com `secaggplus_mod` nos clientes, na versão instalada do Flower. Fixar antecipadamente o modelo de confiança, o limiar de partilha e recuperação e o número mínimo de sobreviventes. Validar o agregado face à referência, incluindo quantização, clipping, pesos, overflow modular e comportamento em abandono em cada etapa. Registar o conjunto sobrevivente e diferenciar abortos seguros de agregados publicados. Testar a colusão apenas como hipótese delimitada e com casos sintéticos, sem extrapolar resultados de implantações maiores para cinco participantes. [Flower 1.44](https://flower.ai/docs/framework/1.44/en/explanation-ref-secure-aggregation-protocols.html) · [Bonawitz et al.](https://research.google/pubs/practical-secure-aggregation-for-privacy-preserving-machine-learning/) · [Bell et al.](https://eprint.iacr.org/2020/704).

FedAvg ponderado admite somas de numerador e denominador com pesos limitados e política de divulgação apropriada. Mediana coordenada e trimmed mean exigem estatísticas de ordem. Uma soma segura comum é insuficiente e um mecanismo que as implemente precisaria de outro protocolo e análise de confiança. A verificação estrutural em claro da Fase 1B também exige reconsideração se o servidor só observar o agregado. A DP mantém a sua própria unidade, adjacência e accountant. Se forem combinadas, fixar onde ocorre clipping e ruído, a visão do servidor, o efeito do abandono e a composição das saídas.

**Decisão:** a evidência funcional e a infraestrutura foram entregues, com a **Fase 4A ainda por encerrar**. Investigar a disponibilidade do transporte local e fixar um critério de estabilidade antes de completar a matriz. A proposta da Fase 4B está documentada e a implementação fica por iniciar.
