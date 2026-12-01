# Fase 4A.2R2 · Diagnóstico e estabilização das comunicações

## Preservação e regra de decisão

A matriz Windows original conserva as **15 sessões válidas**, 300 rondas e 1 500 contribuições. Os dois ZIPs anteriores, os registos de três interrupções e todos os hashes dos artefactos anteriores foram preservados. Os novos ensaios são exclusivamente sintéticos, em IPv4 `127.0.0.1`, com cinco clientes, cinco workers, uma ligação por contribuição, timeouts originais e duas rondas de aquecimento. Cada sessão é executada antes de iniciar a seguinte. A Fase 4B continua por iniciar.

O plano fixado antes da execução prevê duas sessões Transformer C0 no perfil exato da sessão 16 (seed 123, fila 5, 20 rondas). Depois compara 5, 16, 32 e 64 em três blocos de ordem aleatorizada, 12 rondas medidas por sessão, sempre Transformer C0 e seed 123. A menor fila sem falhas observadas passa à verificação curta LSTM C0 e GRU C1, seguida da bateria de estabilidade sem a instrumentação detalhada. Esta exige **18/18 sessões**, duas seeds de diagnóstico, 20 rondas por sessão e cobertura das nove combinações. Uma falha interrompe a bateria. A escolha usa conformidade e conclusão, sem otimizar tempos a partir de uma amostra pequena.

## Instrumentação, fila e falha no Windows

A extensão injeta apenas o argumento de `listen()` no servidor original e é executada por um lançador separado. Nas sondas, regista a ronda, PID e relógio monotónico, entrada e saída da barreira, duração observável de `connect()` e `accept()`, os endereços/portas loopback, o progresso das aceitações, os códigos de saída e a origem natural ou forçada da limpeza. Um amostrador regista periodicamente CPU, memória, processos e estados TCP associados à porta local. Os tracebacks são sanitizados sem variáveis locais. A instrumentação detalhada pode afetar o escalonamento, pelo que as sondas não entram na análise científica. A capacidade efetiva da fila do fornecedor não foi medida. [Winsock listen](https://learn.microsoft.com/en-us/windows/win32/api/winsock2/nf-winsock2-listen).

As duas sondas Transformer C0 terminaram. Na comparação da fila, **5, 16, 32 e 64 tiveram 3/3 sessões válidas cada**. A candidata foi a configuração original de **5**, por passar o critério e manter a fila pedida histórica. As duas verificações de transferência terminaram. Nas duas sondas originais Windows, o amostrador observou memória disponível entre 3,14 e 3,61 GB e estados `LISTEN`, `ESTABLISHED`, `CLOSING` e `TIME_WAIT`. Estas medidas são das execuções observadas e não retroativas.

A bateria Windows sem instrumentação detalhada completou duas sessões e parou na terceira (**LSTM C2, fila 5**). Foram registados `TimeoutError` do servidor em `accept()` e do cliente 2 em `connect()`. Os demais clientes registaram a barreira abortada. O EOF ocorreu no pipe do coordenador. O cliente 2 saiu naturalmente com código 1 e os cinco restantes trabalhadores foram recolhidos após limpeza forçada. A resolução do registo permite indicar o primeiro erro capturado, no servidor, sem atribuir causalidade entre as duas operações concorrentes.

Os oito eventos Hyper-V VmSwitch e os sete eventos do canal da firewall no intervalo consultado ocorreram cerca de 52 segundos **depois** do ficheiro de falha. Os demais canais consultados estavam vazios no intervalo. A causa raiz do timeout Windows permanece indeterminada. A fila disponível, o escalonamento e o estado transitório da pilha TCP continuam hipóteses. Nem a fila maior, nem a falha de Internet relatada foram demonstradas como causa ou correção. A firewall, o antivírus e as configurações globais não foram alterados.

## WSL2 e critério de estabilidade

A execução Windows fica inelegível para retoma. O ambiente WSL2 usa uma cópia local separada do código e um venv independente, com dependências existentes disponibilizadas para leitura. O runtime seguro DP foi preservado. Foram usados Ubuntu 24.04.4, Python 3.12.3, OpenSSL 3.0.13 em `ssl`, cryptography 50.0.2, NumPy 2.5.5, PyTorch 2.15.0+cpu, Flower 1.44.0, psutil 7.2.2 e Matplotlib 3.11.2. No Windows, Python 3.14.3 e OpenSSL 3.0.18 constituem diferenças conhecidas. A conformidade de TLS/Ed25519, associação de identidades, aceitação atómica, contratos, FedAvg e contagem de bytes foi exercitada nos dois ambientes.

No WSL2, **20 testes** passaram e as três condições do piloto produziram 30 contribuições em seis rondas medidas. As duas sondas originais, as 12 de fila e as duas de transferência terminaram. A candidata foi a fila **5**, sem alterações aos timeouts, envelopes e concorrência. A bateria sem instrumentação detalhada concluiu **18/18 sessões, 360 rondas, 1 800 contribuições**, cobrindo as três arquiteturas e C0, C1 e C2. Os seis trabalhadores de cada sessão foram recolhidos.

## Matriz científica

A matriz científica foi executada integralmente no WSL2, por ordem original e com as seeds 42, 123 e 2026. **27/27 sessões, 540 rondas medidas e 2 700 contribuições aceites**, sem falhas durante a matriz. Foram excluídas 54 rondas de aquecimento. Cada condição tem três repetições. A plataforma constitui uma alteração material ao protocolo. Os 15 resultados Windows permanecem num arquivo histórico separado.

As contribuições foram validadas byte a byte contra tensores sintéticos de referência, com reconciliação de contadores nos dois sentidos. O erro máximo do FedAvg foi **1,1921 × 10⁻⁷**, inferior à tolerância de 5 × 10⁻⁷. A tabela mostra média ± desvio-padrão amostral das estatísticas por sessão. O throughput divide contribuições aceites pela soma das durações das rondas medidas.

| Arquitetura | Condição | Mediana de latência (ms) | P95 (ms) | Contribuições/s |
| --- | --- | ---: | ---: | ---: |
| GRU | C0 | 2,74 ± 0,23 | 3,24 ± 0,29 | 714,5 ± 43,8 |
| GRU | C1 | 49,94 ± 0,88 | 53,54 ± 0,86 | 88,0 ± 2,6 |
| GRU | C2 | 51,10 ± 0,61 | 55,02 ± 1,17 | 87,0 ± 1,5 |
| LSTM | C0 | 2,73 ± 0,10 | 3,37 ± 0,26 | 721,1 ± 40,7 |
| LSTM | C1 | 50,13 ± 0,89 | 54,55 ± 1,47 | 87,5 ± 1,9 |
| LSTM | C2 | 51,28 ± 0,74 | 54,91 ± 0,45 | 87,1 ± 1,0 |
| TRANSFORMER | C0 | 3,57 ± 0,23 | 4,42 ± 0,22 | 392,5 ± 16,1 |
| TRANSFORMER | C1 | 6,05 ± 0,15 | 7,36 ± 0,18 | 318,7 ± 8,3 |
| TRANSFORMER | C2 | 6,53 ± 0,27 | 8,02 ± 0,51 | 307,8 ± 14,5 |

Para GRU e LSTM em C1/C2, a mediana por sessão da receção do frame no servidor ficou aproximadamente entre 43 e 44 ms, enquanto a do handshake no cliente ficou entre 1,8 e 2,4 ms. Para Transformer, a mediana da receção ficou abaixo de 0,8 ms. A espera foi observada nos limites de medição definidos. Sem isolar recordização, buffers e interação entre a pilha TCP e o transporte, a causa da diferença fica indeterminada.

O custo bidirecional de C2 relativamente a C0 foi **2 972–3 017 B por contribuição**, dependendo da arquitetura. O valor inclui bytes dos registos TLS e exclui cabeçalhos, pacotes e retransmissões. O arquivo contém contagem por direção, volumes lógicos, latência por etapa, custo criptográfico, memória por processo, estimativas emparelhadas e seis figuras vetoriais e PNG 300 dpi.

**Decisão:** a Fase 4A pode encerrar no âmbito da matriz local WSL2. A estabilidade da implementação Windows e a generalização para redes distribuídas permanecem em aberto. A ausência de falhas na matriz WSL2 e na bateria de estabilidade descreve apenas as condições e repetições observadas.


## Auditoria

A regressão de comunicação passou **20 testes no Windows e 20 no WSL2**. `pip check` foi aprovado nos dois ambientes. A análise verificou a preservação dos 344 ficheiros históricos, dos 80 ficheiros de dados e partições, dos 60 checkpoints históricos e dos 327 ficheiros do arquivo restrito (72 checkpoints e zero reservas pendentes). Os testes e ensaios ficaram em loopback, sem utilização de IPs reservados ou do orçamento real.
