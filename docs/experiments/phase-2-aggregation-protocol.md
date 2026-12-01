# Protocolo da Fase 2 · Agregação federada

## Pergunta científica

Verificar se FedAvg, mediana por coordenada e média aparada implementam as respetivas definições, preservam o estado anterior quando a ronda é recusada e mantêm decisões determinísticas para uma sequência fixa de contribuições conformes. A Fase 2A considera apenas tensores sintéticos locais. A configuração, as tolerâncias e os resultados esperados são definidos antes da avaliação.

A proposta usa a metodologia, os resultados benignos e a auditoria de integridade do repositório. A bibliografia integral do projeto continua por localizar na árvore de trabalho. As definições são apoiadas pelas referências primárias de McMahan et al. e Yin et al.

## Contrato e etapas

1. **Validação estrutural.** Reutilizar o contrato da Fase 1B.2 para identidade declarada, ronda, arquitetura, número de exemplos, nomes e ordem dos tensores, dimensões, tipos, finitude e unicidade. O estado anterior também é conferido.
2. **Política de quórum.** Exigir pelo menos três clientes conformes dos cinco previstos.
3. **Estratégia.** Separar os requisitos matemáticos do quórum operacional. A estratégia selecionada recebe exclusivamente contribuições aceites, na ordem de submissão. Registar erros de serialização e agregação explicitamente.
4. **Validação da saída.** Conferir a ordem, a forma, o tipo e a finitude do estado proposto. Qualquer recusa ou erro preserva o estado anterior. Uma decisão de recusa permanece associada à estratégia escolhida.

O âmbito é CPU com tensores densos float32 ou float64 previstos no contrato. A avaliação usa float32 e tolerâncias pré-fixadas de rtol = 1e-5 e atol = 1e-7. O manifesto fixa a configuração efetiva, a proveniência do código e os hashes dos artefactos.

## Estratégias

Sejam n o número de contribuições aceites, j uma coordenada, xᵢⱼ o valor dessa coordenada no cliente i e mᵢ a contagem de exemplos validada. Seja x₍ₖ₎ⱼ o k-ésimo valor após ordenar a coordenada, começando em 1.

| Estratégia | Definição | Mínimo matemático e pesos | Número par, ímpar e cinco clientes |
|---|---|---|---|
| FedAvg | Soma de mᵢ xᵢⱼ dividida pela soma de mᵢ | Uma contribuição com peso positivo. Contagens validadas e normalizadas entre os aceites | A definição é a mesma para n par ou ímpar. O quórum operacional restringe a execução a três, quatro ou cinco clientes |
| Mediana por coordenada | Para n ímpar, x₍₍ₙ₊₁₎⁄₂₎ⱼ. Para n par, média de x₍ₙ⁄₂₎ⱼ e x₍ₙ⁄₂₊₁₎ⱼ | Uma contribuição. Operação não ponderada | Nos conjuntos de três ou cinco usa-se o centro único. Com quatro usam-se os dois valores centrais |
| Média aparada por coordenada | Média dos n − 2b valores centrais após remover b de cada extremidade | b inteiro não negativo e n ≥ 2b + 1. Operação não ponderada | Com b = 1, ficam um, dois ou três valores para n = 3, 4 ou 5. Com b = 2, só n = 5 satisfaz o mínimo e sobra a mediana. b = 0 dá a média simples |

O FedAvg reutiliza a agregação ponderada de Flower com a mesma ordem e ponderação do percurso histórico. A soma de ponto flutuante pode variar ligeiramente com uma permutação. Para as operações por coordenada, a redução é feita em float64 e devolvida no tipo esperado pelo contrato. O valor mediano para n par é calculado com uma média que evita overflow intermédio. A média aparada usa uma redução escalada para valores finitos de magnitude elevada.

Para d coordenadas, o trabalho de FedAvg é O(nd), acrescido da serialização, e o das estratégias por coordenada com a ordenação utilizada é O(dn log n). As operações por coordenada mantêm temporariamente os valores ordenados por tensor. Na implementação em memória, também existem buffers de entrada e serialização no FedAvg. Não se mede complexidade de rede.

Em dados não IID, os pesos do FedAvg refletem contagens de exemplos. No trabalho original há resultados empíricos com distribuições não IID e tamanhos desiguais. A mediana e a média aparada atribuem o mesmo estatuto a cada cliente; uma contribuição legítima de um cliente minoritário ou com distribuição distinta pode ter influência diferente da que teria no FedAvg. O estudo de Yin et al. analisa agregação de gradientes sob hipóteses sobre amostragem, objetivo, derivadas e proporção de falhas. A aplicação destas operações a estados de redes treinadas em partições IoT heterogéneas não transfere automaticamente essas garantias. O quórum é operacional. A robustez estatística refere-se ao efeito das contribuições no agregado. A confidencialidade exige um protocolo próprio.

## Bateria pré-registada e métricas

O ficheiro [phase_2_aggregation.json](../../configs/phase_2_aggregation.json) fixa as oito famílias de casos, o parâmetro principal b = 1 e uma prova separada de requisito mínimo com b = 2. A bateria abrange tensores escalares, vetores, matrizes, sinais mistos, pesos diferentes, contribuições idênticas, número par e ímpar de clientes, uma contribuição atípica conforme e uma recusa pelo validador. Cada cenário tem um estado inicial independente. Um oráculo escalar racional calcula o resultado esperado a partir da aceitação pré-declarada. A repetição com a mesma ordem e a inversão da ordem são verificadas em separado.

O relatório guarda decisões, estado esperado, estado observado, erro absoluto e erro relativo quando o denominador é diferente de zero. Para as recusas, verifica-se a reutilização do estado anterior. A telemetria regista tempo do percurso da estratégia quando executado, incluindo a serialização do FedAvg, e RSS do processo partilhado antes e depois. A bateria não produz métricas de classificação.

## Proposta para a Fase 2B

Usar as nove referências FedAvg da Fase 1A e planear nove candidatos por alternativa, uma mediana e uma média aparada com b = 1 para cada combinação de GRU, LSTM ou Transformer com seeds 42, 123 e 2026. A matriz teria **18 candidatos emparelhados**, 20 rondas fixas e validação exclusivamente interna V2-C. Reutilizar estado inicial, partições, ordem, ambiente, protocolo de treino e limiar. A ronda 20 constitui a comparação primária. Reportar também trajetória, seleções independentes pela menor BCE, custos, recusas e dispersão descritiva por seed.

Criar um runner separado com a interface de validação, quórum e agregação. O comparador atual exige igualdade da configuração efetiva. Uma extensão explícita deve autorizar apenas a diferença de estratégia e respetivos parâmetros, preservar o resto da identidade experimental e distinguir o esquema de agregação do esquema de condições de arranque. Definir o comportamento de rondas recusadas antes de usar uma trajetória comparativa. Confirmar primeiro a equivalência do percurso FedAvg com os testes de referência e auditar a validade das entradas reais em modo de leitura. Manter as nove execuções históricas como referência. A Fase 2B fica dependente da aprovação desse protocolo.

## Referências primárias

- McMahan, B. et al. (2017). *Communication-Efficient Learning of Deep Networks from Decentralized Data*. AISTATS, PMLR 54, 1273–1282. [Publicação](https://proceedings.mlr.press/v54/mcmahan17a.html)
- Yin, D., Chen, Y., Kannan, R. e Bartlett, P. (2018). *Byzantine-Robust Distributed Learning: Towards Optimal Statistical Rates*. ICML, PMLR 80, 5650–5659. [Publicação](https://proceedings.mlr.press/v80/yin18a.html)
