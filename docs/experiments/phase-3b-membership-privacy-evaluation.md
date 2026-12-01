# Fase 3B · Avaliação defensiva de privacidade e pertença

## Questão e modelo de ameaça

O ensaio pergunta se as distribuições agregadas de perda de treino e de avaliação artificiais se separam, se essa diferença excede a esperada por redistribuição aleatória dos grupos e como varia com ruído e utilidade. Trabalhos anteriores mostram que a exposição de pertença pode ser investigada com outputs black-box e que o sobreajustamento pode ajudar a explicá-la sob hipóteses específicas. Uma diferença média de generalização, isoladamente, não identifica a exposição. [Shokri et al., 2017](https://arxiv.org/abs/1610.05820) · [Yeom et al., 2018](https://arxiv.org/abs/1709.01604).

Neste estudo, black-box significa observar logits de um modelo e conhecer os rótulos artificiais para calcular as perdas. White-box inclui pesos, ativações ou gradientes. Acesso privilegiado abrange dados, artefactos internos, estado do treino e mecanismos de amostragem. O protocolo mede apenas distribuições de perdas black-box de dois grupos artificiais conhecidos pelo avaliador. O acesso às listas sintéticas serve para medir a distribuição por grupo. Não se constrói um classificador de pertença, não se arquiva uma decisão por exemplo e não se avaliam participantes reais.

## Protocolo congelado

Cada execução usa 96 exemplos de treino e 96 de avaliação, com duas amostras disjuntas de vetores gaussianos `5 × 6`. Cada grupo tem rótulos equilibrados, permutados independentemente. Na condição com sinal, o primeiro canal é deslocado por +1 ou −1 segundo a classe em cada posição temporal. Na condição de rótulos aleatórios, as classes são independentes das características. A GRU e o estado inicial são fixados por seed pública. As cinco seeds predefinidas dão 30 execuções para duas condições e três níveis de ruído. Os dois conjuntos são gerados no processo. Os executáveis não recebem caminhos de dados ou checkpoints.

Usaram-se slots fixos, lote esperado 8, `q = 1/12`, três rondas locais e 36 passos, SGD a 0,05, clipping L2 por amostra de norma 1 e multiplicadores σ de 0, 1,2 ou 2,0. A adjacência de DP é presença ou ausência de um exemplo artificial num slot fixo. O controlo σ = 0 usa o mesmo percurso de amostragem e clipping. O ε é não aplicável ao controlo. Os candidatos usam o runtime WSL2 com Opacus, RDP e CSPRNG do projeto, incluindo clipping por exemplo e contabilização de lotes vazios. Cada execução tem um gerador seguro e um accountant próprios. As seeds públicas reproduzem o conjunto artificial, a inicialização e a aleatorização da referência, enquanto a amostragem e o ruído seguros permanecem independentes.

A utilidade é medida por accuracy e BCE do grupo de treino e do grupo separado de avaliação. A diferença de accuracy é treino menos avaliação. A diferença BCE é avaliação menos treino. A exposição descritiva usa a distância de variação total (TV) entre histogramas normalizados das perdas, com limites de bin predefinidos. O valor nulo empírico usa 512 redistribuições hipergeométricas dos totais agrupados, reproduzindo uma alocação aleatória com tamanhos 96/96 fixos no mesmo conjunto de perdas. São reportadas a média e o percentil 95 da referência, com 0,5 como regra aleatória abstrata sob classes equilibradas. A referência empírica é descritiva. Ela não pressupõe que os scores pós-treino sejam permutáveis sob uma hipótese nula sobre o mecanismo de treino.

Os critérios de validade foram fixados no código: fatores e calendário congelados, estados finitos, contas por passo coerentes com RDP, tamanhos e grupos completos, sem arranque quando o diretório de saída existe. Os resumos usam média e desvio-padrão amostral por condição. Não há classificação ou probabilidades individuais de pertença no arquivo.

## Benchmark e configuração computacional

Foram comparados 1×1, 1×2, 1×4 e 4×1 processos × threads CPU no WSL2. Cada lote tem quatro instâncias sintéticas com 12 passos. Cada configuração usa duas repetições, com ordem invertida na segunda. O tempo total inclui arranque e importação. O tempo por trabalho mede a execução dentro do processo, incluindo a avaliação sintética. A memória é o máximo amostrado da soma RSS dos processos trabalhadores. Páginas partilhadas podem contar mais de uma vez. A estabilidade observada refere-se à conclusão dos quatro trabalhos em cada lote. Não se mediu estabilidade térmica com um sensor validado. O protocolo não incluiu oito processos. Nenhuma medição usou GPU ou mudou dependências do runtime seguro.

| Processos × threads | Mediana por lote (s) | Mediana por trabalho (s) | RSS somado máximo (MiB) |
|---|---:|---:|---:|
| 1 × 1 | 6,317 | 0,365 | 395 |
| 1 × 2 | 5,872 | 0,359 | 396 |
| 1 × 4 | 5,927 | 0,377 | 396 |
| 4 × 1 | 4,896 | 0,856 | 1 580 |

A regra predefinida selecionou **4 processos com 1 thread**. A mediana do lote foi cerca de 22,5% inferior a 1 × 1. O trabalho individual demorou mais nessa configuração e o máximo RSS somado foi cerca de quatro vezes superior. A decisão refere-se a este lote pequeno, incluindo o arranque dos processos. Os trabalhadores usaram diretórios distintos, sem partilhar contas ou geradores entre trabalhos. [Benchmark](../../results/security/membership-phase-3b-v1/benchmark.json).

## Resultados sintéticos

Foram concluídas 30 execuções, com 1 080 passos de otimização, dos quais 720 contabilizados nos vinte candidatos DP. Média ± desvio-padrão amostral para a TV. A referência aleatória mostra a média das médias nulas das cinco seeds. As diferenças de accuracy estão em pontos percentuais.

| Regime | σ | Accuracy de avaliação (%) | Diferença treino–avaliação (pp) | TV observada | TV aleatória média |
|---|---:|---:|---:|---:|---:|
| Sinal | 0 | 93,96 | 1,25 | 0,0792 ± 0,0318 | 0,0884 |
| Sinal | 1,2 | 94,79 | 1,88 | 0,0854 ± 0,0558 | 0,0876 |
| Sinal | 2,0 | 93,33 | 0,83 | 0,0667 ± 0,0300 | 0,0910 |
| Rótulos aleatórios | 0 | 49,79 | 3,96 | 0,0625 ± 0,0448 | 0,0761 |
| Rótulos aleatórios | 1,2 | 48,75 | 4,79 | 0,0521 ± 0,0221 | 0,0823 |
| Rótulos aleatórios | 2,0 | 48,13 | 5,83 | 0,1042 ± 0,0466 | 0,0864 |

Nenhuma das 30 TVs excedeu o percentil 95 da sua referência. Em rótulos aleatórios e σ = 2,0, a TV média ficou acima da média nula, dentro da amplitude descritiva observada. O regime aleatório teve diferenças de accuracy maiores, apesar de a TV não crescer uniformemente entre condições. Não há evidência empírica de uma relação monotónica entre o ruído e a TV nestes casos. As comparações partilham as seeds do desenho, com sorteios e ruído independentes.

Os candidatos tiveram ε de **2,564017** para σ = 1,2 e **1,092607** para σ = 2,0, com δ = 10⁻⁴. Cada ε caracteriza a execução artificial com o calendário declarado. Os controlos não têm ε finito atribuído. Os três pares de figuras, em PDF vetorial e PNG de 300 dpi, referem-se exclusivamente ao ensaio sintético. [Resultados agregados](../../results/security/membership-phase-3b-v1/summary.json) · [Manifesto](../../results/security/membership-phase-3b-v1/manifest.json).

## Limites formais e decisão

O RDP do Opacus foi calculado independentemente a partir dos passos, da taxa e do multiplicador antes da comparação com a conta feita pelo treino. δ é de 10⁻⁴ para 96 slots. Em DP simétrica e com hipóteses prévias equilibradas, o limite formal de sucesso de um teste entre **dois datasets adjacentes e as distribuições de saída do mecanismo** é `(exp(ε) + δ)/(1 + exp(ε))`. Decorre da aplicação das duas desigualdades DP às decisões corretas. A TV observada neste estudo compara perdas de dois grupos sob um modelo por execução. Essa TV tem outra unidade experimental e não é um teste formal de conformidade com esse limite. [Abadi et al., 2016](https://arxiv.org/abs/1607.00133) · [Mironov, 2017](https://arxiv.org/abs/1702.07476) · [RDPAccountant do Opacus](https://opacus.ai/api/accounting/rdp.html).

A escolha de bins, tamanhos reduzidos, poucas seeds e amostragem segura independente limitam a interpretação. Uma ausência de separação observada não prova Differential Privacy. Os controlos não têm garantia formal. A distribuição artificial não reproduz o domínio ToN_IoT, a sobreposição temporal real ou o comportamento federado dos cinco clientes. O ensaio não mede pertença de participantes reais, não consome orçamento da matriz anterior e não altera as garantias daquela matriz. [Proposta de divulgação académica](phase-3a-academic-release-plan.md).
