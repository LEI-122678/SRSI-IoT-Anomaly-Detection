# Fase 4B.1 · Validação sintética de SecAgg+

## Ambiente e modo de execução

A bateria foi executada em Ubuntu WSL2 com Python 3.12.3, Flower 1.44.0, NumPy 2.5.5, PyTorch 2.15.0+cpu, cryptography 50.0.2, PyCryptodome 3.24.1 e protobuf 6.33.6. O módulo `ssl` liga a OpenSSL 3.0.13 e o backend da biblioteca cryptography usa OpenSSL 4.0.3. Usou-se um venv experimental separado com acesso de leitura a bibliotecas já instaladas, uma thread numérica por processo e sem GPU. O runtime DP e o ambiente Windows foram preservados. [Protocolo](phase-4b-secure-aggregation-protocol.md) · [Versões](../../results/security/secagg-phase-4b1-v1/runtime.json).

O workflow e o módulo de cliente foram inspecionados no código da distribuição oficial instalada. O SHA-256 dos três ficheiros verificou-se contra o `RECORD` local. `secaggplus_workflow.py` corresponde a `af222dc06f78ec2b467f7b6135487572a53ec17f6e0efba171fbd6543b76bde8`. `secaggplus_mod.py` corresponde a `2f2e20f3f0647ae8d176c99361a817b248d491ee52d5a08fb6d5c5f091dc4bfb`. `quantization.py` corresponde a `351fcfc9d1a9244c5dfee622620a7f74f3d512b0d942875a7a5a12538fd8f15c`. [Distribuição de referência](https://pypi.org/project/flwr/1.44.0/).

Foram usados vetores de seis coordenadas, seguidos dos contratos históricos GRU, LSTM e Transformer. Os contratos usam respetivamente 3 873, 5 153 e 9 025 parâmetros f32 e 6, 6 e 19 tensores. Formas, nomes, ordem e tipo foram confirmados com modelos no dispositivo `meta` e com a referência aprovada da Fase 4A. Nenhum checkpoint foi aberto. A execução ocorreu numa cópia sem diretório de dados. [Contratos](../../results/security/secagg-phase-4b1-v1/contracts.json).

## Conformidade e precisão numérica

Havia cinco clientes disponíveis no início de cada caso. Concluíram-se **11/11 casos**. Foram aceites **9/9 agregações previstas** e recusadas corretamente **2/2 agregações abaixo do limiar**. Nas duas recusas o estado global ficou intacto. A bateria abriu e fechou **66 processos trabalhadores**. As respostas verificadas pela fronteira IPC continham zero registos de arrays em claro.

| Caso | Vetores recebidos | Respostas na etapa final | Resultado |
| --- | ---: | ---: | --- |
| Pequeno, todos disponíveis | 5 | 5 | Aceite |
| Pequeno, perto dos limites | 5 | 5 | Aceite |
| Pequeno, clipping propositado | 5 | 5 | Aceite |
| Um cliente ausente antes do vetor | 4 | 4 | Aceite |
| Dois clientes ausentes antes do vetor | 3 | 3 | Aceite |
| Três clientes ausentes antes do vetor | 2 | Etapa não iniciada | Recusado |
| Dois clientes ausentes na etapa final | 5 | 3 | Aceite com os cinco vetores enviados |
| Três clientes ausentes na etapa final | 5 | 2 | Recusado |
| GRU, LSTM e Transformer, um caso por arquitetura | 5 por caso | 5 por caso | Três casos aceites |

O erro absoluto máximo face à referência pós-clipping, entre os aceites, foi **4,1023 × 10⁻⁵**, dentro da tolerância predefinida em cada caso. Nos três contratos completos, o MAE situou-se entre **8,85 e 8,96 × 10⁻⁶** e o RMSE entre **1,10 e 1,11 × 10⁻⁵**. O caso pequeno normal teve soma de pesos 80 e a sua média ponderada diferiu da uniforme em até 0,118. No caso de saturação propositada, dez coordenadas ponderadas sofreram clipping, com afastamento máximo de cerca de **0,05** da referência convencional. O erro máximo após incorporar o clipping na referência foi **2,98 × 10⁻⁹** nesse caso. [Casos e métricas](../../results/security/secagg-phase-4b1-v1/cases.json) · [Referências públicas](../../results/security/secagg-phase-4b1-v1/public_references.json).

## Custos preliminares

A mediana dos 11 workflows foi **61,77 ms**. Incluindo arranque e fecho dos processos, a mediana foi **354,07 ms**. São observações de uma bateria de conformidade, com percursos e tamanhos diferentes. Para os casos GRU, LSTM e Transformer, os volumes protobuf foram respetivamente 108 780/177 985 B, 134 395/229 185 B e 221 940/392 590 B, na ordem servidor→clientes/clientes→servidor. São bytes do payload serializado trocado nos pipes. Cabeçalhos IPC, TCP, TLS e tráfego de rede ficam fora da medição. O orçamento DP real permaneceu intacto. [Resumo](../../results/security/secagg-phase-4b1-v1/summary.json).

## Proposta da Fase 4B.2

Comparar FedAvg convencional e SecAgg+ para cada arquitetura em três calendários: todos disponíveis, dois abandonos antes do envio do vetor e dois abandonos na etapa final. Manter no FedAvg de referência o mesmo conjunto de contribuições elegíveis por condição. Três repetições independentes em cada célula dariam **54 sessões**. O desenho cobre os dois pontos de abandono já exercitados no piloto e permite dispersão por célula. Reservar os casos abaixo do limiar como controlo de conformidade fora das comparações de desempenho. Registar o erro pós-clipping e face ao FedAvg convencional, medianas e dispersão, bytes por etapa, memória por processo, configurações de rede local e fronteiras de confiança. Mediana e média aparada permanecem fora da comparação direta de somas.

O piloto está pronto para informar o protocolo de uma matriz sintética futura. Desempenho em rede, comportamento de adversários ativos e integração de TLS, DP ou defesas robustas continuam por avaliar. A diferença de latência TLS GRU/LSTM–Transformer da Fase 4A e os timeouts Windows permanecem questões em aberto. A investigação de latência fica registada para a Fase 5. A Fase 4B.2 não foi iniciada.
