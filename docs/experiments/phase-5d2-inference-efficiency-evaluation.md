# Fase 5D.2 · Eficiência de inferência artificial

O [protocolo definitivo](../../configs/phase_5d2_definitive.json) usa GRU, LSTM e Transformer em CPU, com pesos inicializados em memória e entradas float32 artificiais `batch × 5 × 6`. A ordem dos **18 processos independentes** foi sorteada antecipadamente. Cada célula cruzou arquitetura e lote, com três repetições, uma thread numérica e uma de interop. Cada processo executou dez forwards de aquecimento e 100 medidos em modo `eval` e `torch.inference_mode()`. Nenhum processo de benchmark carregou checkpoints ou consultou os dados internos. [Plano e manifesto](../../results/security/phase-5d2-inference-v1/manifest.json).

## Ambiente e fronteiras

Windows 11 (10.0.26300), 12th Gen Intel(R) Core(TM) i7-12700H, 14 núcleos físicos, 20 lógicos, 15,72 GiB de RAM, Python 3.14.3 e PyTorch 2.15.0.

A medição de latência individual envolve chamadas de forward após aquecimento. A latência amortizada por janela usa o tempo de parede das cem chamadas dividido pelo número de janelas. Throughput usa o denominador recíproco. A latência em lote 32 tem outra unidade operacional que o p95 de uma inferência unitária. O tempo de parede e o tempo de CPU abrangem o mesmo bloco de 100 forwards, com leituras adjacentes dos dois relógios. Excluem importação, inicialização dos pesos, alocação da entrada, aquecimento e persistência. A fronteira do bloco contém o ciclo e a instrumentação por chamada. As medições de arranque e carga de fundo ficaram registadas separadamente.

A percentagem de CPU é `100 × Δ tempo de CPU do processo / Δ tempo de parede` e representa um núcleo equivalente, não a ocupação do computador. As resoluções nominais registadas foram 100 ns para parede e 100 ns para CPU. A granularidade efetiva de contabilização no Windows e a duração curta dos blocos limitam a interpretação das diferenças pequenas. O RSS antes e depois do modelo é uma leitura pontual. O pico é o máximo de working set do processo registado pelo Windows, desde o arranque até à medição. O incremento após inicializar é a diferença de leituras. O pico acima do RSS pré-modelo é uma diferença de fronteiras e pode incluir runtime, alocações e inicializações tardias. A memória residente total não é a dimensão do modelo.

Nos 18 processos, todos os deltas de CPU observados foram múltiplos de 15,625 ms, perante blocos de parede entre 16,5 e 61,1 ms. Esta granularidade observada é material para o quociente, que ultrapassou 100% em alguns processos. Os valores brutos foram conservados. A amostra serve como caracterização descritiva com baixa resolução efetiva e não permite ordenar as arquiteturas por ocupação de CPU.

## Resultados autorizados

As entradas são médias das três medições de processo por célula. Os desvios-padrão amostrais e as 100 observações de cada processo constam do arquivo autorizado. [Tabela por célula](../../results/security/phase-5d2-inference-v1/summary.csv) · [Inventário suplementar](../../results/security/phase-5d2-inference-v1/cost-inventory-supplement.csv).

| Modelo | Lote | Parâmetros | Mediana por lote (ms) | p95 por lote (ms) | Janelas/s | CPU (% de um núcleo) | Pico RSS (MiB) | Δ RSS após inicializar (MiB) |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| GRU | 1 | 3 873 | 0,183 | 0,261 | 4 852 | 75,8 | 303,18 | 0,73 |
| GRU | 32 | 3 873 | 0,264 | 0,364 | 112 256 | 73,3 | 303,46 | 0,73 |
| LSTM | 1 | 5 153 | 0,158 | 0,243 | 5 757 | 120,7 | 304,62 | 0,73 |
| LSTM | 32 | 5 153 | 0,245 | 0,458 | 114 332 | 106,7 | 304,65 | 0,73 |
| TRANSFORMER | 1 | 9 025 | 0,245 | 0,380 | 3 659 | 73,8 | 303,89 | 1,16 |
| TRANSFORMER | 32 | 9 025 | 0,552 | 0,719 | 55 288 | 98,8 | 305,30 | 1,20 |

Na bancada ensaiada, a **LSTM** apresentou o menor p95 médio no lote 1 e o maior throughput médio no lote 32. A **GRU** teve o menor p95 médio no lote 32. As diferenças de throughput entre GRU e LSTM devem ser lidas à luz da dispersão dos três processos. Os tamanhos teóricos dos parâmetros float32 são GRU 15 492 B, LSTM 20 612 B e Transformer 36 100 B. A carga global amostrada antes e depois dos processos teve mediana de 6,5%. Estas leituras são de contexto e incluem atividade do sistema.

As figuras distinguem latência, throughput, CPU e RSS. As barras representam a dispersão observada em três processos, sem inferência estatística. [Latência e throughput](../../results/security/phase-5d2-inference-v1/figures/latencia-throughput.pdf) · [CPU e memória](../../results/security/phase-5d2-inference-v1/figures/cpu-memoria.pdf).

## Aplicação ao Edge, Gateway e Cloud

O lote 1 é o ponto de partida para verificar uma restrição de p95 no Edge. A tabela de parâmetros é útil para comparar tamanho teórico, enquanto o RSS observado oferece contexto para a bancada Python/PyTorch. No Gateway, o lote 32 pode ser considerado se o atraso de acumulação, a pressão de RAM e o trabalho concorrente couberem no orçamento. O Cloud continua como coordenador de agregação, gestão de identidades e auditoria. As evidências de transporte 4A/5B e do protótipo 5C delimitam a arquitetura de segurança, com fronteiras de custos próprias. A seleção de modelo exige utilidade e FPR adequadas ao alvo. O benchmark artificial não avalia eficácia de classificação, hardware físico Edge/Gateway/Cloud, energia ou rede distribuída. [Proposta lógica](final-iot-architecture-proposal.md) · [Complemento académico](phase-5d2-academic-closeout.md).

