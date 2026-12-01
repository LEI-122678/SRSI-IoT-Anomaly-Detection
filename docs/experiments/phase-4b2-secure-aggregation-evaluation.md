# Fase 4B.2 · Avaliação comparativa de FedAvg e SecAgg+

## Fundamentos, ambiente e fronteira de confiança

SecAgg+ procura limitar a informação que o agregador obtém sobre cada vetor sob o modelo de ameaça e as hipóteses do protocolo. Esta avaliação mede a correção, disponibilidade e custos de uma implementação concreta segundo o protocolo 4B.1. Usa o workflow e o módulo de cliente oficiais do Flower 1.44.0, sem alterações às bibliotecas criptográficas. No modo convencional, um workflow multiprocesso recebe mensagens `FitRes` com os arrays em claro e usa a função de agregação ponderada do Flower. O modo SecAgg+ transporta as mensagens previstas pelo workflow oficial, incluindo metadados públicos e vetores mascarados. O adaptador verifica a presença dos arrays esperados em FedAvg e a ausência de arrays em claro nas respostas SecAgg+. [Protocolo e hipóteses](phase-4b-secure-aggregation-protocol.md) · [Flower 1.44](https://flower.ai/docs/framework/1.44/en/explanation-ref-secure-aggregation-protocols.html) · [Bell et al.](https://eprint.iacr.org/2020/704).

Um servidor e cinco clientes independentes são criados por `spawn` em ambos os métodos. Usam pipes locais e serialização protobuf de mensagens Flower. O auditor cria os workers, mede a execução e gera a referência por uma via independente após o fecho dos trabalhadores. O servidor recebe apenas os contratos, pesos públicos e o calendário de disponibilidade através da configuração. A seed de geração de contribuições vai apenas aos clientes e ao auditor. Os worker pipes do servidor SecAgg+ não têm uma via auxiliar para receber os tensores originais. A execução é sintética, com operador local na fronteira de confiança. A evidência da interface é distinta das garantias criptográficas condicionais do protocolo. A bateria não avalia adversários ativos, colusão ou compromissos de memória.

Usou-se o ambiente validado em WSL2 Ubuntu, Python 3.12.3, Flower 1.44.0, NumPy 2.5.5, PyTorch 2.15.0+cpu, cryptography 50.0.2, PyCryptodome 3.24.1, protobuf 6.33.6 e psutil 7.2.2. O módulo `ssl` usa OpenSSL 3.0.13 e o backend da biblioteca cryptography usa OpenSSL 4.0.3. As sessões decorreram em sequência, com uma thread numérica por trabalhador e sem GPU. A cópia experimental não continha um diretório de dados. [Versões](../../results/security/secagg-phase-4b2-v1/runtime.json).

## Desenho experimental e piloto

Os contratos públicos foram confirmados com as definições históricas em dispositivo `meta`. GRU usa 3 873 parâmetros e 6 tensores, LSTM 5 153 e 6, Transformer 9 025 e 19. Todos são f32 e sem buffers persistentes. Nomes, formas, ordem e tamanhos coincidem com os contratos aprovados da Fase 4A. Nenhum peso aprendido foi carregado. Os vetores da matriz são artificiais, finitos e gerados no intervalo [−1, 1].

A matriz tem três arquiteturas, dois métodos, três cenários e três repetições, totalizando **54 sessões de uma agregação**. As seeds públicas 42, 123 e 2026 fixam apenas os valores artificiais. A seed 6029 fixou a ordem aleatorizada dentro dos blocos de repetição. As chaves e a aleatoriedade criptográfica foram produzidas pelos componentes oficiais. O piloto separado completou seis sessões GRU com seed 3079, cruzando os três cenários e ambos os métodos. Validou conjuntos de contribuintes, limites numéricos, contagem de bytes, memória e fecho dos processos.

- **D0.** Todos os cinco clientes enviam contribuições e respondem na etapa final de SecAgg+.
- **D1.** Os clientes artificiais 4 e 5 ficam indisponíveis antes do envio. Ambos os métodos agregam os clientes 1–3. O SecAgg+ recebe três respostas na etapa final.
- **D2.** Todos os cinco enviam contribuições. Os clientes 4 e 5 ficam indisponíveis na etapa final de SecAgg+. O agregado continua a incluir os cinco vetores. FedAvg termina após receber as contribuições, sem uma etapa equiparável ao desmascaramento.

Usaram-se cinco shares, limiar 3, peso máximo 32, clipping 1, Q = 65 536, módulo 2³² e timeout de 12 s. Os pesos são 8, 12, 16, 20 e 24. A referência float64 calcula soma, soma ponderada, soma de pesos, média convencional e média pós-clipping. Como Q é potência de dois, todos os pesos normalizados por 32 são exatos na grelha. A soma de até cinco códigos por coordenada e a soma dos códigos de peso estão abaixo de 5Q, longe do módulo sob os limites fixados. A tolerância absoluta do SecAgg+ depende dos contribuintes e é `n × (2/Q + 4 ε₃₂) / Σrᵢ + 10⁻¹²`, com rᵢ = pesoᵢ/32 e ε₃₂ a precisão de máquina de float32. Para o FedAvg convencional, o limite absoluto fixado é 16 ε₃₂ com as entradas artificiais deste estudo. Estes limites dependem da representação e das entradas especificadas. [Configuração](../../results/security/secagg-phase-4b2-v1/configuration.json) · [Contratos](../../results/security/secagg-phase-4b2-v1/contracts.json).

## Correção, quantização e abandono

As **54/54 sessões** concluíram e houve **27 pares**, com correspondência por arquitetura, cenário, seed, referência e volume lógico. Cada método recebeu 117 contribuições ao longo de 27 sessões, perfazendo **234**. Na matriz, houve **zero coordenadas com clipping**. O maior erro absoluto observado face ao oracle convencional foi **9,93 × 10⁻⁸** no FedAvg e **6,81 × 10⁻⁵** no SecAgg+. O arredondamento estocástico explica a tolerância diferente, sem aproximação de pesos nesta configuração. O RMSE médio por célula do SecAgg+ foi aproximadamente 1,11–1,13 × 10⁻⁵ em D0/D2 e 1,89–1,93 × 10⁻⁵ em D1. Cada célula tem três sessões independentes.

Os dois testes separados abaixo do limiar foram recusados: dois vetores enviados e, num segundo caso, cinco vetores enviados com apenas duas respostas finais. Em ambos os casos o servidor preservou o estado e não libertou agregado. O ensaio complementar de saturação afetou dez coordenadas ponderadas. O desvio máximo de clipping face à média convencional foi **0,05**. O erro máximo do SecAgg+ face à referência pós-clipping foi **2,98 × 10⁻⁹** no mesmo caso. A matriz e o caso de saturação têm propósitos distintos.

## Tempos, comunicação e memória

A medição usa relógios monotónicos. O arranque vai desde o lançamento até os seis trabalhadores sinalizarem prontidão. O tempo de geração local mede a criação de cada tensor artificial no processo cliente. O workflow vai da entrada no método servidor ao agregado ou recusa. Inclui IPC, espera e a lógica protocolar exercitada. Em SecAgg+, as etapas incluem despacho oficial, mensagens e processamento local. O indicador de agregação no servidor soma o tempo não atribuído a `send_and_receive` em recolha e desmascaramento, incluindo processamento de máscaras e adaptação ao workflow legado. Em FedAvg, mede a chamada de agregação ponderada. A espera final de encerramento começa após o auditor receber o resultado e termina após a recolha dos workers. A mensagem de fim pode preceder esse instante. O tempo total inclui arranque e fecho. A geração do oracle, a consolidação e as figuras ficam fora das medições do workflow e sessão. Não se somam medianas.

As razões são calculadas primeiro dentro de cada par. A tabela mostra a mediana das três durações de workflow por método e a média ± desvio-padrão amostral das três razões de volume dentro dos pares.

| Arquitetura | Cenário | FedAvg (ms) | SecAgg+ (ms) | Fator de volume protobuf |
| --- | --- | ---: | ---: | ---: |
| GRU | D0 | 8,21 | 48,03 | 1,732 ± 0,000 |
| GRU | D1 | 6,90 | 67,21 | 1,863 ± 0,000 |
| GRU | D2 | 8,07 | 42,04 | 1,726 ± 0,000 |
| LSTM | D0 | 8,44 | 51,43 | 1,677 ± 0,000 |
| LSTM | D1 | 7,01 | 70,87 | 1,777 ± 0,000 |
| LSTM | D2 | 8,06 | 41,58 | 1,673 ± 0,000 |
| TRANSFORMER | D0 | 11,26 | 57,00 | 1,568 ± 0,000 |
| TRANSFORMER | D1 | 8,88 | 74,12 | 1,623 ± 0,000 |
| TRANSFORMER | D2 | 11,19 | 48,79 | 1,566 ± 0,000 |

Em média por célula, o fator de tempo **SecAgg+/FedAvg foi 4,29–9,97× para o workflow** e **1,06–1,27× para a sessão completa**. D1 foi o cenário SecAgg+ mais demorado nas três arquiteturas neste ensaio. A mediana do desmascaramento foi cerca de 42–46 ms em D1 e 17–19 ms em D2. Estas diferenças descrevem os percursos com três repetições, sem inferência de superioridade estatística. A média do volume protobuf bidirecional acrescentado foi de **85 677 a 222 670 bytes** entre células. As contagens foram reconciliadas por etapa, participante, direção e sessão. Incluem protobuf para as mensagens efetivamente usadas. Cabeçalhos IPC, TCP e TLS e tráfego de rede ficam fora da contagem. Os bytes medidos na Fase 4A pertencem a outra camada.

O RSS foi amostrado a cada 10 ms e incluiu uma medição explícita com os seis trabalhadores prontos. Guardam-se o RSS por trabalhador pronto, pico amostrado por trabalhador, pico simultâneo somado e RSS do auditor pronto em campo separado. Os picos simultâneos médios por célula foram **351,8–357,9 MiB** em FedAvg e **366,7–374,8 MiB** em SecAgg+. O intervalo não captura necessariamente picos breves. Páginas partilhadas podem ser contadas mais de uma vez. [Resumo e pares](../../results/security/secagg-phase-4b2-v1/summary.json) · [Manifesto](../../results/security/secagg-phase-4b2-v1/manifest.json).

## Síntese preliminar da Fase 4

- **4A.1.** Conformidade criptográfica local com mTLS, identidade, assinaturas e aceitação única.
- **4A.2.** Medições multiprocesso e matriz WSL2 concluída. A estabilidade da execução Windows permanece em aberto.
- **4B.1.** Conformidade funcional do SecAgg+ oficial, tolerância numérica e recusas abaixo do limiar.
- **4B.2.** Comparação emparelhada dos dois workflows, com correção, disponibilidade e sobrecarga quantificadas em IPC local.

Os objetivos cumpridos são a conformidade local, a correção dos agregados e a comparação sintética. A aplicação a uma rede distribuída, a resistência a adversários ativos, a generalização e a combinação de mecanismos continuam por avaliar. A inspeção estrutural da Fase 1B é exercitável diretamente no FedAvg e no cliente, mas fica limitada no servidor seguro. Mediana coordenada e média aparada exigem informação de ordenação que uma soma segura, por si só, não disponibiliza. Differential Privacy exige clipping, ruído, adjacência e accountant próprios. TLS e as assinaturas protegem propriedades do transporte e da identidade, distintas da visibilidade das contribuições pelo agregador. Não foi medido impacto na classificação real.

A diferença de latência TLS entre GRU/LSTM e Transformer, a comparabilidade de IPC e TCP, os custos de mecanismos usados separadamente, a integração integral das defesas e as limitações locais ficam registados para a Fase 5. **A evidência está pronta para a revisão de encerramento da Fase 4.** O encerramento formal, a publicação, a Fase 4C e a Fase 5 ficam por iniciar.
