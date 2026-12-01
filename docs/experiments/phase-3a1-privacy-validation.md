# Fase 3A.1 · Validação sintética de Differential Privacy

A execução `privacy-phase-3a1-v1` usou nove sessões sintéticas distintas, combinando GRU, LSTM e Transformer com três multiplicadores de ruído. As seeds públicas emparelhadas serviram para verificação. Cada sessão executou três rondas e seis sorteios Poisson por ronda, para 27 rondas e 162 passos no ensaio. A bateria usou apenas tensores artificiais de 12 slots, nove ocupados, com `q = 1/6`, tamanho esperado 2, clipping `C = 1` e `δ = 0,001`. Os clientes de teste mantiveram contabilidades separadas. O teste de persistência restaurou em memória uma cópia do estado RDP num novo accountant e comparou os orçamentos a cada ronda. A implementação usa a mesma sessão entre rondas e não oferece recuperação de um processo terminado.

## Ambiente e compatibilidade

O ambiente original manteve Windows 11 AMD64, build 10.0.26300, Python 3.14.3, PyTorch 2.15.0, Flower 1.44.0, NumPy 2.5.5, SciPy 1.18.1, pandas 3.1.1, scikit-learn 1.9.1 e pytest 9.2.0. O ambiente experimental separado reutiliza as dependências históricas por um caminho de importação e acrescenta Opacus 1.6.0 e opt-einsum 3.4.0 apenas no respetivo site-packages. Usou CPU com uma thread e psutil 7.2.2 para memória. O Opacus importou e executou os mecanismos e a contabilização nesta combinação. O `PrivacyEngine(secure_mode=True)` falhou por falta de `torchcsprng`. O índice PyPI não encontrou uma distribuição para o interpretador usado e a lista pública de wheels Windows da extensão vai até CPython 3.9. A validação em CPU nesta máquina não autoriza um treino privado. [Dependências experimentais](../../requirements-privacy.txt) · [Opacus](https://opacus.ai/api/privacy_engine.html) · [Distribuições de torchcsprng](https://pypi.org/project/torchcsprng/).

| Modelo | Variante experimental | Parâmetros históricos / variante | Chaves históricas / variante | Erro máximo de logits |
|---|---|---:|---:|---:|
| GRU | DPGRU do Opacus | 3 873 / 3 873 | 6 / 10 | 1,49 × 10⁻⁸ |
| LSTM | DPLSTM do Opacus | 5 153 / 5 153 | 6 / 10 | 1,49 × 10⁻⁸ |
| Transformer | Projeções separadas, atenção explícita e embedding posicional | 9 025 / 9 025 | 19 / 23 | 1,79 × 10⁻⁷ |

O `ModuleValidator` rejeitou as três construções históricas e passou as variantes. A GRU e a LSTM reutilizam o conversor e os pesos recorrentes do Opacus. A contagem de chaves reflete referências adicionais no estado, enquanto a contagem de parâmetros únicos permanece igual. O conversor oficial de atenção forneceu as projeções separadas, mas a execução direta de `DPMultiheadAttention` com `batch_first=True` não reproduziu os logits históricos na sondagem. A inspeção da versão 1.6.0 mostrou que o retorno reorganiza um resultado apresentado em ordem cabeça–tempo por uma operação `view`, sem a transposição necessária nesse percurso. A variante usa projeções lineares detetáveis pelos hooks e a atenção escalada do PyTorch com eixos explícitos de batch, cabeça e tempo. O embedding posicional torna os seus gradientes por amostra acessíveis ao sampler. A ordem das normalizações e residuais foi mantida. A equivalência dos logits foi verificada em avaliação sem dropout para a amostra sintética. Os testes compararam ainda os gradientes individuais dos hooks de cada variante com autograd de uma amostra isolada, incluindo uma posição com peso zero. A equivalência numérica observada não implica o mesmo treino, o mesmo formato de checkpoint ou o mesmo percurso de cálculo. [Relatório de arquiteturas](../../results/security/privacy-phase-3a1-v1/architectures.json).

## Resultados

Na verificação de clipping, foram usados dois gradientes ortogonais com normas 3 e 4 e `C = 1,5`. O desvio máximo da soma esperada foi de **5,00 × 10⁻⁷**, consistente com o termo de estabilização do Opacus. Em 8 192 coordenadas de uma atualização sem exemplos, com `σC = 1,8`, a média foi **−0,00876** e o desvio-padrão amostral **1,79863**. Os critérios fixados no código foram seis erros-padrão teóricos para cada momento. A verificação estatística testou o modo público sintético. Um teste separado confirmou que um lote vazio atualiza e contabiliza um passo, seguido da limpeza dos gradientes. A amostragem foi verificada em 4 096 sorteios artificiais com probabilidades previstas de inclusão e de lote vazio. Não foram arquivados gradientes, perdas, checkpoints, estados dos geradores ou realizações de ruído. [Verificações do mecanismo](../../results/security/privacy-phase-3a1-v1/mechanism_checks.json).

Cada arquitetura teve o mesmo ε por multiplicador, porque a taxa, o δ e os passos foram iguais. Os valores seguintes são saídas do accountant para o mecanismo idealizado, usando uma bateria pública e aleatoriedade convencional.

| σ | ε aos 6 passos | ε aos 12 passos | ε aos 18 passos |
|---:|---:|---:|---:|
| 0,8 | 4,1697 | 5,4304 | 6,4472 |
| 1,2 | 1,9034 | 2,5084 | 2,9962 |
| 2,0 | 0,7783 | 1,0709 | 1,3058 |

O orçamento cresceu dentro de cada sessão e diminuiu quando o multiplicador de ruído subiu. As saídas mantiveram parâmetros finitos. Os ensaios de configuração recusaram taxas implícitas incompatíveis, a troca do accountant, ruído inválido, políticas de seed inadequadas e a continuação após o limite de rondas. Os hashes ligam a configuração e o código à execução. A telemetria mede tempos por ronda e duas amostras de RSS de processo em modo sintético. Essas medições não caracterizam custo em dados reais. [Histórico dos orçamentos e telemetria](../../results/security/privacy-phase-3a1-v1/rounds.json) · [Manifesto](../../results/security/privacy-phase-3a1-v1/manifest.json).

A suíte histórica manteve os 170 testes aprovados. Os 25 testes específicos de DP passaram no ambiente experimental. `pip check` passou nos dois ambientes. A suíte histórica omite o módulo experimental quando Opacus não está instalado. Os avisos dos hooks de PyTorch e do modo sintético de aleatoriedade do Opacus são esperados neste ensaio.

## Decisão

A mecânica DP-SGD, o plano de amostragem, a adaptação das arquiteturas e a contabilidade cumulativa estão validados no âmbito sintético. A execução da Fase 3A.2 com dados reais permanece bloqueada pelo modo seguro indisponível nesta instalação. A prontidão requer confirmar um runtime com CSPRNG suportado, testar o percurso seguro ponta a ponta e rever a exposição de métricas, falhas e tempos no runner federado. A unidade condicional e as limitações do scaler mantêm-se, mesmo depois de resolver a aleatoriedade. O estudo de utilidade fica por executar. [Protocolo, ameaça e matriz proposta](phase-3a-privacy-protocol.md) · [Rastreabilidade](objective-traceability.md).
