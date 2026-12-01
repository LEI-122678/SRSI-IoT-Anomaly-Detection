# Protocolo experimental de segurança · Fase 1A

A referência benigna usa GRU, LSTM ou Transformer com as seeds 42, 123 e 2026, cinco clientes FedAvg, 20 rondas, uma época local por ronda, Adam a 0,001, batch 32 e CPU. O limiar da classe positiva é 0,5. A configuração é explícita e partilhada pelo cliente e pelo servidor. Os modelos recebem cinco passos com seis características e têm dimensão oculta 32, uma camada e dropout 0,2. O Transformer usa quatro cabeças, posição aprendida para cinco passos, feed-forward de dimensão 64 e GELU. Nos modelos recorrentes, o dropout é aplicado na cabeça de classificação. O mesmo número de rondas aproxima o orçamento de interação federada. O custo computacional varia com a arquitetura.

A V2-C Final designa a avaliação reservada dos 18 modelos definitivos. A [demonstração histórica de segurança](../federated-security-demo.md) usou simulação Flower/Ray. A Fase 1A define uma referência benigna com resultados próprios e backend Flower in-process.

## Dados e avaliação

O runner abre exclusivamente os ficheiros `internal_train.npz` (15 951 janelas, 30 IPs) e `internal_validation.npz` (5 060 janelas, 7 IPs), os respetivos metadados, o scaler interno e os cinco índices `federated_internal/client_*_indices.npy`. Valida a forma e os rótulos, a ausência de IPs reservados ou partilhados entre conjuntos e a cobertura integral do treino por partições disjuntas por IP. Os ficheiros estão em `data/processed/ton_iot_v2/ip_generalization/`. A avaliação V2-C Final permanece reservada. A normalização arquivada foi ajustada apenas no treino interno. O scaler é validado quanto à ordem das seis características e à dimensão e finitude das médias e escalas. As escalas têm de ser positivas. A chave de uma janela é o par `(src_ip, end_minute)`, com a data UTC confirmada. A ordem é verificada pela igualdade dos rótulos e pela igualdade dos quatro passos partilhados entre janelas consecutivas do mesmo IP. As janelas sobrepostas com minutos finais distintos são válidas. Como o NPZ guarda apenas `X` e `y`, a identidade de uma janela isolada ou de janelas numericamente idênticas não pode ser verificada de forma independente. Os clientes têm distribuições diferentes.

Validação centralizada no conjunto interno na ronda 0 e após cada ronda. São registados BCE com logits, F1 da classe positiva, accuracy, precision, recall, FPR, e os quatro valores da matriz de confusão (VN, FP, FN, VP). A decisão positiva usa `sigmoid(logit) >= threshold`. Quando não existem predições positivas, a precision é zero. Os dois rótulos têm de estar presentes no conjunto de validação.

`model_best.pt` guarda a primeira ronda de treino com a menor perda de validação observada. A ronda 0 serve de referência. `model_last.pt` guarda sempre o estado da última ronda executada num ensaio completo. Ambos incluem a ronda, as métricas, a configuração e o hash da inicialização. A duração é fixa.

## Execução e reprodutibilidade

O backend inicial executa os cinco clientes em sequência, por ordem de ID, e reutiliza a agregação ponderada de `ArrayRecord` do Flower. O cliente e o servidor usam a mesma configuração imutável. A implementação usa uma thread PyTorch e solicita algoritmos determinísticos. A inicialização é independente da ordem das execuções, usa a seed do ensaio e é identificada por SHA-256. A seed de treino local é `seed + 100 × ronda + ID do cliente`. Compare o hash inicial para validar pares na mesma arquitetura. Hashes diferentes entre arquiteturas são esperados.

Os resultados ainda dependem da versão do PyTorch, das bibliotecas nativas e da plataforma. A ordem de acumulação em ponto flutuante influencia FedAvg. Com execução distribuída, a amostragem de clientes no Flower, a chegada das respostas, a colocação dos workers e o escalonamento do Ray também podem variar. O backend desta fase usa a agregação do Flower e executa no processo principal. Essas fontes externas de variação e os custos de transporte ficam por medir num backend distribuído.

Cada execução reserva atomicamente um novo diretório em `results/security/` com arquitetura, seed e UUID. O manifesto inclui estado, timestamps UTC, configuração efetiva, versões, commit, indicador dirty e lista de alterações locais. Regista SHA-256 do código Python em disco no início da execução, do protocolo em Markdown e JSON, de `requirements.txt`, da configuração efetiva e dos ficheiros de entrada. Um checkout com alterações locais pode executar. Os caminhos registados são relativos ao repositório. Uma configuração externa é identificada pelo hash, com caminho omitido. O manifesto, o relatório e os checkpoints permitem conferir os hashes dos estados inicial, selecionado e final. Os estados são `running`, `completed`, `error` e `interrupted`. Após um encerramento abrupto do processo, o manifesto pode ficar em `running` e os ficheiros parciais devem ser tratados como tal. Os resultados de execução estão excluídos do Git por defeito.

## Telemetria

`telemetry.csv` tem uma linha para cada cliente, ronda e execução. A duração local mede o ciclo de otimização. A duração da ronda inclui preparação das mensagens em memória, treino, agregação e validação. O total inclui a validação de dados, a inicialização e a escrita dos checkpoints, até ao fim do trabalho medido. O relatório guarda a contagem de parâmetros.

RSS é a memória residente do processo indicado pelo PID antes e depois do intervalo. Os clientes desta fase partilham o PID do runner. As amostras RSS incluem a memória de todo esse processo e não representam picos ou valores exclusivos por cliente. Os números de comunicação contam os bytes dos tensores serializados nos `ArrayRecord`, incluindo os cabeçalhos dos tensores, sem contar a mensagem completa, o protocolo de transporte ou retransmissões. As direções por cliente e por servidor são duas vistas dos mesmos bytes. O campo `network_traffic_bytes` fica vazio até existir medição de rede.

## Verificações sem treino de desenvolvimento

A partir da raiz do repositório, com o ambiente virtual local:

```powershell
.\.venv\Scripts\python.exe -B -m pytest -p no:cacheprovider -q
.\.venv\Scripts\python.exe -B -m src.federated.run_experiment --model gru --seed 42 --check-only
```

A opção `--check-only` valida as entradas de desenvolvimento e termina antes de criar um diretório de execução. Os testes de integração incluem uma ronda benigna por arquitetura, repetições sintéticas com a mesma seed e verificação da seleção de checkpoints em várias rondas. Os artefactos dos testes são temporários.
