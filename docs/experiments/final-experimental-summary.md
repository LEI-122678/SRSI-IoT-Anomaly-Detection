# Síntese experimental final

A componente experimental está concluída no âmbito validado. A entrega compara aprendizagem e mecanismos de proteção por protocolo. Os agregados reais autorizados dos Grupos A e B estão publicados. A06 e B07 permanecem restritas; B03 tem a granularidade minimizada descrita no registo. [Decisões por saída](final-release-register.md).

## Dados e aprendizagem real

O ToN_IoT de rede foi agregado em janelas deslizantes de cinco minutos, com seis características e rótulo definido pelo último minuto. O escalonador foi ajustado no treino. A separação da V2-C Final foi feita por IP de origem (30 treino, sete validação, três reservados). As janelas sobrepostas partilham registos. GRU e LSTM usam estados recorrentes e o Transformer atenção. Os três contratos têm entrada de 5 × 6 e 3 873, 5 153 e 9 025 parâmetros respetivamente. [Dataset](../dataset.md) · [Protocolo V2-C](v2c.md).

A avaliação reservada histórica abrange 18 modelos centralizados e federados. O F1 federado global foi 93,14% (GRU), 77,05% (LSTM) e 81,05% (Transformer). Para os dois IPs mistos foi 42,12%, 14,71% e 18,87%, respetivamente. Um IP reservado contém apenas ataques e a seleção foi retrospetiva. O resultado de validação interna das fases seguintes tem uma população diferente. [Global](../../results/tables/v2c_final_evaluation_summary.csv) · [IPs mistos](../../results/tables/v2c_final_mixed_ips_summary.csv).

A 1A arquivou nove trajetórias FedAvg, 180 rondas, 900 treinos locais executados a partir de estados globais, 189 avaliações incluindo inicialização e 18 checkpoints (estado selecionado por BCE e estado final por execução). A deterioração benigna ao longo das rondas é uma observação experimental. Três seeds suportam análise descritiva. 2B tem 18 candidatos benignos e reutiliza as nove trajetórias 1A. As alternativas alteram estimador e ponderação. 5D.2 acrescenta 45 treinadores isolados por cliente e nove centralizados com as mesmas exposições por janela e reutiliza novamente as mesmas nove trajetórias FedAvg. Clientes ficam aninhados na seed; a macro dá peso igual a cada métrica definida por cliente. Resultados finais e por menor BCE são estimandos separados e o estado local selecionado pode ocorrer em épocas diferentes. Otimizadores, topologia de atualizações e amostras locais condicionam a interpretação. [1A](phase-1a-baselines.md) · [2B](phase-2b-aggregation-utility.md) · [5D.2](phase-5d2-learning-strategies-evaluation.md).

## Segurança, privacidade e protótipo

| Evidência | Unidade e observação | Limite |
| --- | --- | --- |
| Real, demonstração histórica de poisoning | Um cenário GRU seed 42 comparado com a referência benigna. F1 na ronda 20 de 0,8705 e 0 na condição histórica adulterada. | Ablação de um desenho. A queda isolada de F1 também ocorre em treino benigno. [Histórico](../federated-security-demo.md) |
| Sintética, conformidade estrutural | 1B.2 aceitou 21/21 contribuições válidas e rejeitou 12/12 violações de contrato. | Integridade de formato, contexto e estado. [1B](phase-1b-summary.md) |
| Matemática e sintética, robustez | 2A valida os estimadores. 2C compara FedAvg, mediana coordenada e média aparada em 20 casos canónicos, com 5 160 observações de permutações aninhadas. | As ordens reutilizam vetores por caso. Oráculos e casos fixos delimitam o resultado. [2C](phase-2c-aggregation-robustness.md) |
| Real, DP-SGD com agregados públicos | Nove controlos sem ruído e 27 candidatos DP, incluindo dois pilotos já contabilizados. Clipping, ruído, amostragem e composição RDP por cliente. | Unidade de privacidade é uma janela processada sob hipóteses fixas. A dependência das janelas impede interpretar o orçamento como garantia por IP. [Fase 3](phase-3-summary.md) |
| Sintética, exposição | 3B estuda indicadores agregados de TV de perdas e referências aleatórias. 3C mede resposta agregada a padrões públicos artificiais. | Indicadores defensivos. Ataques completos de pertença e reconstrução individual ficaram por avaliar. [3B](phase-3b-membership-privacy-evaluation.md) · [3C](phase-3c-reconstruction-privacy-evaluation.md) |
| Sintética, canal | 4A.1 aceitou 6/6 e rejeitou 23/23 casos previstos. A matriz WSL2 tem 27 sessões, 540 rondas e 2 700 contribuições; coorte Windows separada com 15 sessões válidas e três interrupções. | TLS 1.3 mútuo e assinatura Ed25519 em loopback. Aquecimento e coortes separados. 5B replica um contraste de latência dependente da configuração do socket. [4A](phase-4-summary.md) · [5B](phase-5b-latency-diagnosis-results.md) |
| Sintética, agregação segura | 4B.1 validou nove agregações e duas recusas. 4B.2 arquivou 54 sessões, 27 pares. 5C integrou o transporte autenticado com SecAgg+ e FedAvg ponderado em nove sessões principais, duas recusas à parte. | TCP e IPC são camadas de custo distintas. Oráculo, limiar e auditor separado delimitam a validação. DP-SGD e robustez foram estudadas separadamente. [4B](phase-4-summary.md) · [5C](phase-5c-integrated-demonstration-results.md) |
| Administrativa | 5A documenta origem e comparabilidade; 5D.1 e 5D.2 documentam auditorias, autorizações e preservação. | Inventários e atestados descrevem evidência existente. [Fase 5](phase-5-summary.md) |

## Eficiência e arquitetura IoT

Benchmark artificial 5D.2 no mesmo computador, cada valor por modelo e lote, três processos. P95 em ms por forward do lote. Throughput em janelas/s. RSS pico do processo em MiB.

| Arquitetura | Pesos float32 (B) | P95 lote 1 / 32 | Throughput lote 1 / 32 | RSS lote 1 / 32 |
| --- | ---: | ---: | ---: | ---: |
| GRU | 15 492 | 0,261 / 0,364 | 4 852 / 112 256 | 303,18 / 303,46 |
| LSTM | 20 612 | 0,243 / 0,458 | 5 757 / 114 332 | 304,62 / 304,65 |
| Transformer | 36 100 | 0,380 / 0,719 | 3 659 / 55 288 | 303,89 / 305,30 |

O relógio de CPU teve granularidade empírica de 15,625 ms perante períodos acumulados de 16,5–61,1 ms. A ocupação equivalente de um núcleo é descritiva. O perfil V2-B mede latência amortizada numa partição e num runtime diferentes. [5D.2 inferência](phase-5d2-inference-efficiency-evaluation.md).

No **Edge**, manter amostras na origem e perfilar GRU e LSTM primeiro pelo menor estado e pelos perfis unitários observados. No **Gateway**, colocar inferência em lote ou treino local se a capacidade e o domínio de confiança permitirem, incluindo pré-processamento, concorrência e retenção no orçamento. No **Cloud**, coordenar participação e quórum, publicar estados e verificar identidade e metadados; proteger tráfego com mTLS e vincular o contexto com Ed25519. SecAgg+ limita o que o agregador observa na fronteira defendida. A escolha de mecanismos robustos que precisam de valores individuais e a garantia DP requerem protocolos e políticas próprios. Registar orçamentos de p95, RAM, CPU, throughput, comunicação por ronda, disponibilidade e qualidade de deteção em cada alvo. Os custos loopback ajudam a dimensionar ensaios, e não medem a implantação. A escolha do modelo fica condicionada à utilidade e FPR autorizadas e ao perfil do dispositivo-alvo. [Diagrama vetorial existente](figures/final-iot-architecture.pdf) · [Fronteiras de confiança](final-iot-architecture-proposal.md).

[Objetivos finais](final-academic-objective-matrix.md) · [Plano de divulgação](final-academic-release-decision.md).

## Resultados reais autorizados · versão 1

Na V2-C histórica, a GRU federada obteve o maior F1 das arquiteturas federadas, tanto no agregado reservado (0,9314) como nos dois IPs mistos (0,4212). A diferença em relação aos resultados globais indica sensibilidade à composição por IP. Esta comparação histórica não determina qual arquitetura maximiza utilidade no dispositivo-alvo.

Na 5D.2, o F1 **final** (local / centralizado / FedAvg) foi **0,439 / 0,517 / 0,747** para GRU, **0,384 / 0,499 / 0,463** para LSTM e **0,410 / 0,525 / 0,449** para Transformer. FedAvg ficou acima do local nas três e acima do centralizado apenas para GRU. Nos estados **selecionados por BCE**, centralizado teve o maior F1 médio nas três arquiteturas (0,921, 0,911 e 0,918). O melhor F1 médio do braço local selecionado foi 0,608 no Transformer. FPR, precision, recall, accuracy e BCE estão em tabelas completas. A seleção e as diferenças do Adam condicionam a comparação. São três seeds em validação interna. [Grupo B](../../results/security/phase-5d2-learning-academic-v1/README.md).

Na 3A, o F1 **final** dos controlos foi 0,755, 0,769 e 0,790 para GRU, LSTM e Transformer. Com σ 0,8 / 1,2 / 2,0, o F1 foi 0,756 / 0,759 / 0,752 para GRU, 0,769 / 0,769 / 0,770 para LSTM e 0,763 / 0,758 / 0,810 para Transformer. O maior ruído reduziu o ε por candidato de 5,251063 para 1,062579, sem uma variação monotónica de F1 observada. O Transformer com σ 2,0 teve DP amostral de 0,087. A dispersão e os contrastes emparelhados impedem interpretar o melhor valor isolado como superioridade. A composição de 27 candidatos é ε 18,671044 a δ 10⁻⁶ e cobre a unidade treino definida sob hipóteses. Os controlos e a validação real têm dependências separadas. [Grupo A](../../results/security/phase-3a-academic-v1/README.md).

Na 2C, as medianas por caso foram 1 006,50 µs para o percurso FedAvg com serialização, 53,15 µs para mediana e 121,78 µs para média aparada sobre seis coordenadas. 2B inclui tempo total por estratégia, diferenças de ponderação e variabilidade entre seeds. Em 4A, C2 acrescentou 2 972–3 016 B bidirecionais por contribuição face a C0. O efeito de TCP_NODELAY de 5B é local e depende da condição. Em 4B.2, SecAgg+ tomou 4,29–9,97× o tempo de workflow e 1,06–1,27× o tempo da sessão FedAvg, com 1,57–1,86× o volume protobuf na matriz IPC. A 5C demonstra mTLS, Ed25519, validação pública, SecAgg+ e FedAvg ponderado no mesmo protótipo. [Custos da robustez](phase-2-summary.md) · [Custos da comunicação e SecAgg+](phase-4-summary.md) · [Protótipo](phase-5c-integrated-demonstration-results.md).

No Edge, considerar primeiro GRU e LSTM por dimensão e latência do lote unitário; no Gateway, avaliar as três, dando atenção às medições de lote 32 e ao custo de alojar treino. No Cloud, a recomendação é coordenar rondas, identidades e quórum. Modelos finais dependem de limiares de utilidade, FPR e recursos em hardware. Permanecem parciais CPU, viabilidade física, ameaças operacionais, reprodutibilidade interplataforma e partilha da evidência de granularidade restrita. [Matriz de objetivos](final-academic-objective-matrix.md).
