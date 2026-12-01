# Fase 5D.2 · Aprendizagem exclusivamente local, centralizada e federada

O [protocolo definitivo](../../configs/phase_5d2_definitive.json) fixa GRU, LSTM e Transformer, seeds 42, 123 e 2026, cinco clientes, 15 951 janelas de treino de 30 IPs e 5 060 janelas de validação interna de sete IPs. O plano proposto na Fase 5D.1 mantém-se arquivado. A validação de dados verificou a disjunção entre treino e validação, a ausência dos três IPs reservados, o scaler histórico, a ordem de metadados e janelas e a união disjunta das cinco partições. Os hashes conferiram com a referência 1A. As contagens de classes por cliente foram calculadas e estão na tabela restrita.

## Protocolo e resultado administrativo

Os cinco modelos exclusivamente locais de cada arquitetura e seed foram inicializados separadamente. Cada modelo viu apenas a sua partição durante o treino. A referência centralizada recebeu a união das mesmas partições. O estado inicial bit a bit coincide com a referência FedAvg histórica por arquitetura e seed. Os modelos locais iniciam do mesmo estado de referência, com modelos, estados do Adam e trajetórias independentes. Todos usam CPU, uma thread, Adam a 0,001, batch 32, BCE com logits, clipping de gradiente de norma 1, limiar 0,5 e vinte épocas por estratégia de aprendizagem nova. Por época usou-se uma ordem de batches derivada da seed, época e ID conceptual do cliente. O centralizado recebeu um ID distinto para esta derivação. As sessões decorreram sequencialmente no Windows histórico.

O piloto GRU local e o piloto GRU centralizado são as duas primeiras células da matriz autorizada e contam uma vez. Foram concluídas e verificadas **45 execuções locais e 9 centralizadas**, com **9 referências FedAvg reutilizadas**, sem repetir os treinos federados. A verificação confirmou os horizontes, os hashes dos artefactos históricos, os parâmetros e hiperparâmetros, as variantes dos construtores, os estados iniciais, a seleção e os denominadores. Os **108 checkpoints novos** dos dois endpoints foram verificados por carregamento estrito em CPU, sem carregar pesos da Fase 3A. O atestado administrativo não contém métricas reais.

## Três estratégias e comparabilidade

Três campos de cada avaliação distinguem a leitura ao estado inicial, época/ronda 20 e primeira menor BCE das épocas/rondas 1–20. A fase primária é a época/ronda 20. Na secundária conservam-se as épocas escolhidas individualmente. As três estratégias expõem cada janela de treino vinte vezes. O local vê as janelas da sua partição e a sua macro média representa cinco modelos independentes. O centralizado percorre a união. O FedAvg histórico agrega cinco estados por ronda, repõe o modelo global nos cinco clientes e cria um novo Adam por cliente e ronda. O local e o centralizado mantêm o Adam durante as vinte épocas. Passos, batch residual, trajetória do modelo, estados do otimizador e sincronizações ficam registados como diferenças inerentes ao desenho.

A unidade comparativa é a seed, com cliente aninhado. Na validação interna comum guardaram-se F1, precision, recall, FPR, accuracy, BCE, TP, TN, FP, FN e denominadores. Uma precisão sem previsões positivas foi marcada indefinida, incluindo nas referências históricas reconstruídas das contagens quando o CSV original usava zero. A macro média usa os valores definidos e conserva o número de clientes contribuintes. As matrizes de confusão individuais permanecem separadas. A consolidação calcula centralizado menos local, FedAvg menos local e FedAvg menos centralizado por arquitetura e seed, e apresenta média e desvio-padrão amostral dos pares definidos. A validação interna foi também usada para a seleção secundária. Isto limita a interpretação quanto à generalização e dispensa qualquer alegação de significância estatística.

Os custos reais distinguem inicialização e preparação do modelo local, treino, avaliação, persistência e tempo do runner. Também se registaram a carga global de CPU antes e depois de cada nova sessão, as versões e o hardware. O tempo histórico FedAvg tem uma fronteira de runner que inclui agregação e serialização em memória. Os resultados de tempo não isolam o efeito causal da estratégia.

## Guarda e autorização

O arquivo local Windows fica fora do repositório, com ACL dedicada para a conta do operador e SYSTEM, e manifesto privado. Inclui checkpoints, históricos, divergências emparelhadas e tabelas de custos e distribuição de classes. As figuras restritas de F1, precision/recall/FPR, dispersão por cliente e diferenças emparelhadas têm PDF vetorial e PNG de 300 dpi. A leitura académica e eventual exportação exigem aprovação separada das saídas e audiência. Os modelos locais e centralizados são **não privados** e ficam fora da garantia e do orçamento da Fase 3A.

A avaliação reservada histórica V2-C e as matrizes anteriores foram preservadas. Não houve treino DP, consulta aos três IPs reservados ou nova avaliação final. [Complemento académico](phase-5d2-academic-closeout.md).


## Atualização editorial · agregados públicos

B01–B06 e B08 foram publicados, com B03 limitado à média emparelhada e ao número de pares. B07 e os ficheiros por modelo ou cliente permanecem sob acesso local. O Grupo B não dispõe de garantia DP. [Tabelas e figuras v1](../../results/security/phase-5d2-learning-academic-v1/README.md) · [Registo final](final-release-register.md).
