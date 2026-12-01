# Fase 4A.2R · Diagnóstico e recuperação da matriz de comunicações

## Estado

A retoma preservou as 14 sessões válidas da Fase 4A.2 e completou a sessão 15 (LSTM C0, repetição 2). A sessão 16 (Transformer C0, repetição 2) foi interrompida perante novo timeout TCP em loopback. O conjunto elegível contém **15/27 sessões, 300 rondas e 1 500 contribuições aceites**. A sessão 16 ficou incompleta e as sessões 17–27 ficaram por tentar. A matriz não foi consolidada como completa. O ZIP parcial, os artefactos antigos e as tentativas interrompidas permanecem disponíveis.

## O que os tracebacks demonstram

- **Sessão 10, GRU C1, repetição 2.** A transcrição original mostra um `TimeoutError` no `accept()` do servidor e num `connect()` de cliente. Outros clientes estavam na barreira quando ela foi abortada. O coordenador recebeu EOF em `Pipe.recv()` depois de o servidor sair sem enviar o resultado.
- **Sessão 15, LSTM C0, repetição 2, tentativa original.** A transcrição mostra o mesmo timeout em `accept()` e dois clientes com timeout em `connect()`. O coordenador voltou a observar EOF. O modo C0 não usa TLS.
- **Sessão 16, Transformer C0, repetição 2.** O traceback sanitizado recolhido nesta retoma mostra timeout em `accept()` e três clientes com timeout em `connect()`. Os outros dois reportaram a barreira abortada. O coordenador recebeu EOF do pipe e a retoma parou.

O EOF é uma consequência da perda do produtor do resultado. A ordem das linhas intercaladas dos processos não permite recuperar qual timeout real ocorreu primeiro. Os códigos de saída dos processos nas ocorrências reais não ficaram retidos. Os códigos produzidos pela limpeza forçada num ensaio controlado são observações distintas de códigos naturais de saída.

## Diagnóstico experimental

Os ensaios preservaram o transporte, os workers e a configuração da matriz publicada no ZIP parcial. A instrumentação existiu apenas nos processos de diagnóstico. Registou PID, operação, ronda, estado, classe da exceção, prazos, porta TCP local efémera, fila pedida e contagem de aceitações naquele momento. O coordenador registou a limpeza e os códigos de saída. Os relógios `perf_counter_ns()` usaram o contador monotónico comum da plataforma Windows. O diagnóstico apresenta a primeira exceção observada e o último estado observado de cada trabalhador nesse instante. A instrumentação não regista payloads, chaves nem dados de handshake. [Python 3.14, relógios monotónicos](https://docs.python.org/3.14/library/time.html#time.perf_counter_ns).

A injeção controlada de um timeout em `accept()` fez o coordenador receber `EOFError`. O primeiro erro de operação registado foi o `TimeoutError` do servidor na primeira ronda, depois do arranque da ronda na barreira. O coordenador recolheu a saída dos seis processos. A injeção demonstra a cadeia de propagação e deixa por determinar o mecanismo que produziu o timeout real.

Quatro sondas, duas GRU C1 e duas LSTM C0, completaram **40 rondas medidas** e oito de aquecimento. Cada sonda usou um servidor e cinco clientes. Todos os 24 processos das sondas saíram com código 0. O tempo máximo observado de ligação TCP foi cerca de **33,0 ms**. As sondas mais curtas e instrumentadas não reproduziram a falha espontânea. Os seus dados estão separados da matriz.

## Avaliação da causa

O servidor vincula `127.0.0.1:0` e chama `listen(5)` antes de enviar a porta aos clientes. Os seis trabalhadores sincronizam a ronda numa barreira de 35 s. O servidor admite cinco ligações por ronda e usa cinco threads de atendimento. Cada chamada de ligação ou aceitação tem timeout de cinco segundos. Os sockets usam gestores de contexto e a limpeza do coordenador terminou sem trabalhadores órfãos. Estas propriedades reduzem a plausibilidade de um arranque sem listener, mas não determinam a ordem de escalonamento durante a falha.

A fila pedida iguala o número de clientes da ronda. A capacidade efetiva da fila, a carga e o escalonamento no instante das ocorrências não foram medidos. Também não se observou o estado dos TCP incompletos nem a ocupação da gama de portas naquele instante. A inspeção posterior mostrou uma gama dinâmica IPv4 de 64 511 portas, com exclusões configuradas, e cerca de 4,0–4,4 GB de memória disponível nos diagnósticos. Estes valores não são retroativos. A fila efetiva, a contenção temporal e o estado local da pilha TCP continuam hipóteses por testar. A documentação de Winsock descreve a fila como capacidade pedida ao fornecedor do transporte. [Winsock listen](https://learn.microsoft.com/en-us/windows/win32/api/winsock2/nf-winsock2-listen).

Foram consultados os seis canais Windows indicados no artefacto de eventos, em janelas de ±120 s em torno dos registos de falha. Os dois intervalos históricos não devolveram eventos. No intervalo da sessão 16 apareceram oito eventos de Hyper-V VmSwitch e sete do canal da firewall, todos às 10:30:03 UTC, cerca de 93 s depois do registo de falha. Não há evidência que ligue esses eventos à falha em loopback ou à interrupção de Internet relatada. A firewall e o antivírus não foram alterados.

## Correções, comparabilidade e decisão

A deficiência confirmada foi de observabilidade: o registo histórico guardava apenas o erro final do coordenador. Foram acrescentados um instrumento de diagnóstico com eventos por trabalhador e um controlador de recuperação que valida os hashes e escreve eventos separados de tentativa e desfecho. A nova tentativa reteve também o traceback da sessão 16. Os limites, timeouts, lançadores dos trabalhadores, formato de mensagens, contagem de bytes, ordem e denominadores científicos mantiveram-se. O controlador usou a configuração inicial e a mesma combinação de versões. Nenhuma sessão válida foi repetida, nenhum timeout foi ampliado e não houve repetição automática.

A sessão 15 completou 20 rondas medidas e 100 contribuições. Os dois extremos de cada ligação reconciliaram os contadores. O maior erro absoluto do agregado foi 1,1921 × 10⁻⁷, abaixo do limite de 5 × 10⁻⁷. A sessão 16 não contribui amostras para o estudo. A situação continua insuficiente para autorizar uma nova retoma. Um próximo diagnóstico pode comparar a fila de aceitação em ensaio isolado e medições temporais no sistema operativo, conservando um controlo com a fila original. Alterar a fila, a política de conexão ou a plataforma exigiria demonstrar comparabilidade antes de combinar medições.

A regressão de comunicação aprovou 17 testes, com zero falhas, e `pip check` passou. Foram preservados os resultados da Fase 4A.1, os ficheiros históricos, os dados, os checkpoints e o arquivo restrito. A Fase 4B permanece por iniciar.
