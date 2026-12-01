# Fase 3A · Ambiente para aleatoriedade segura

## Bloqueio e compatibilidade

O Windows AMD64 conserva o Python 3.14.3 e o PyTorch 2.15.0 da `.venv` histórica. O ambiente experimental Windows acrescenta Opacus 1.6.0 e opt-einsum 3.4.0 num diretório separado. Nesta combinação, a inicialização segura falhou por falta de `torchcsprng`. O PyPI oferece wheels Windows de `torchcsprng` 0.2.1 até CPython 3.9. A documentação da série antiga associa as suas versões binárias ao PyTorch 1.x. A distribuição instalada do Opacus 1.6.0 exige PyTorch ≥ 2.6.0. O cruzamento de tabelas exclui a pilha legada como substituta direta, e essa combinação não foi instalada ou testada. [PrivacyEngine](https://opacus.ai/api/privacy_engine.html) · [FAQ oficial do Opacus](https://opacus.ai/docs/faq) · [Versões do Opacus](https://github.com/meta-pytorch/opacus/releases) · [Distribuições PyPI](https://pypi.org/project/torchcsprng/).

O Windows expôs Python 3.14 no inventário de instalações e não revelou um toolchain nativo utilizável no PATH ou no inventário Visual Studio consultado. O Ubuntu já estava instalado em **WSL2**, em x86_64, com versão 24.04.4 LTS, kernel `6.6.87.2-microsoft-standard-WSL2`, Python 3.12.3, GCC e G++ 13.3.0, GNU Make 4.3 e `/dev/urandom`. Não havia CMake, Clang ou Ninja no PATH inicial. O Python disponibilizava `venv` sem `ensurepip`. O ambiente criado de raiz usou `venv --without-pip` e a opção `pip --python` do Ubuntu para instalar dependências nesse novo venv. Após uma sondagem em `/tmp` eliminada durante a paragem automática do WSL, o ambiente foi criado em `/var/tmp`. A configuração Windows e a distribuição Linux ficaram intactas.

A combinação **efetivamente testada** foi PyTorch **2.15.0+cpu**, Opacus **1.6.0** e **torchcsprng 0.3.0a0+78c1bd0**, compilado do commit oficial `78c1bd0576ce4666be5f611cc1c6733b6c022ccd` de 16 de novembro de 2026. A wheel Linux CPython 3.12 compilou com GCC 13.3.0, setuptools 84.2.1, Ninja 1.13.2 e wheel 0.48.0. A instalação usou as distribuições do índice oficial CPU do PyTorch e do PyPI. O código-fonte veio do repositório oficial, sem patches. A wheel foi compilada com o PyTorch alvo já instalado, `--no-build-isolation --no-deps --no-index`, em dois processos de compilação e com limite de quatro minutos. O SHA-256 da wheel efetivamente instalada é `e1bdb8999136eaa6135d717a3ba8d01f350dae3e37314973c79435021cfd5f71`. É uma compilação de uma revisão oficial pré-release, cuja compatibilidade deve ser novamente verificada se mudar qualquer versão. [Revisão oficial do torchcsprng](https://github.com/meta-pytorch/csprng/commit/78c1bd0576ce4666be5f611cc1c6733b6c022ccd) · [Índice CPU oficial](https://download.pytorch.org/whl/cpu/torch/).

O venv WSL ficou disponível em `/var/tmp (ambiente isolado)`. Para reconstrução, criar um venv vazio em Ubuntu 24.04 x86_64 com Python 3.12, instalar `torch==2.15.0+cpu` do índice CPU e instalar de PyPI `opacus==1.6.0`, `opt-einsum==3.4.0`, `numpy==2.5.5`, `scipy==1.18.1`, `psutil==7.2.2`, `pytest==9.2.0`, `flwr==1.44.0` e as ferramentas nas versões registadas. Compilar a revisão oficial indicada dentro desse ambiente com `MAX_JOBS=2 python -m pip wheel --no-build-isolation --no-index --no-deps`, instalar a wheel local e executar `pip check`. O hash identifica o binário auditado. Uma compilação nova exige registar o respetivo hash e repetir as verificações.

## Verificação do modo seguro

O PyTorch, o Opacus e a extensão importaram e `PrivacyEngine(accountant="rdp", secure_mode=True)` inicializou pelo percurso oficial. A validação verificou que o mesmo gerador seguro fornecido pelo engine é usado pelo sampler Poisson e pelo `DPOptimizer` em cada sessão. A sondagem de ruído oficial com clipping de 1,5 e σ de 1,2 avaliou 8 192 coordenadas contra desvios-padrão e tolerâncias pré-definidos. O arquivo retém o resultado agregado da verificação. A sondagem com dois gradientes ortogonais confirmou o clipping por exemplo.

Duas sessões por arquitetura partiram da mesma inicialização pública e treinaram por duas rondas de seis passos, no total de **12 rondas e 72 passos** em GRU, LSTM e Transformer. Os geradores seguros foram criados separadamente pelo Opacus e os estados produzidos diferiram nas sessões emparelhadas. Os testes não inspecionaram o estado do gerador. A divergência é uma observação do ensaio. A origem independente da aleatoriedade é a inicialização efetuada pela biblioteca. Os parâmetros permaneceram finitos e o ε com σ de 1,2 e δ de 0,001 subiu de **1,9034** para **2,5084** entre 6 e 12 passos. Uma sondagem adicional por arquitetura verificou um passo vazio com ruído e contagem incrementada. Nenhum peso, estado de gerador, seed privada ou valor individual de ruído foi gravado.

O primeiro passe dos testes da Fase 3A.1 teve 24 aprovações e uma falha de metadados. O manifesto do avaliador anterior exige a distribuição Flower, ainda ausente no venv WSL. Após instalar Flower 1.44.0 a partir do PyPI, os **25 testes passaram**, com zero falhas, e `pip check` passou. Os avisos dos hooks PyTorch e do RNG convencional pertencem aos testes históricos em modo sintético. A nova bateria segura usou a configuração oficial. Os oito hashes de código/configuração e os três hashes de resultados foram verificados. O ZIP da Fase 3A.1 manteve-se como referência imutável. [Manifesto do ensaio seguro](../../results/security/privacy-secure-runtime-v1/manifest.json) · [Validador](../../src/evaluation/validate_secure_privacy.py).

## Orçamento planeado para a Fase 3A.2

A instalação WSL inicializou, sem treinar, uma sessão de **3 520 slots por cliente**, lote esperado de **32**, `q = 1/110`, **110 passos por ronda** e **20 rondas**. O accountant começou em zero. Qualquer número menor de passos num teste sintético é um teste distinto. O desenho planeado atinge 2 200 passos por cliente. Os seguintes ε foram calculados com o `RDPAccountant` oficial do Opacus 1.6.0. Cada cálculo usa δ de **10⁻⁶** e considera a mesma taxa fixa em todos os passos. [Conta RDP oficial](https://opacus.ai/api/accounting/rdp.html) · [Configuração registada](../../configs/phase_3a_privacy.json).

| Multiplicador σ | ε por cliente aos 2 200 passos | ε de nove divulgações do mesmo nível sobre as mesmas janelas |
|---:|---:|---:|
| 0,8 | 5,251063 | 15,811739 |
| 1,2 | 2,183104 | 7,062123 |
| 2,0 | 1,062579 | 3,434013 |

Uma divulgação por nível sobre as mesmas janelas dá ε **5,802131** para δ global de 10⁻⁶. A composição das 27 saídas, nove por nível, dá ε **18,671044** ao mesmo δ global, assumindo contribuição em todas as execuções e os calendários completos. A composição soma os custos RDP antes da única conversão para δ global. Estes cenários quantificam o custo teórico e não constituem uma autorização de divulgação.

No âmbito de uma execução, o limite ao nível de uma janela é o maior ε dos clientes para δ comum. Isto exige partições fixas e disjuntas, interações adaptativas cobertas pelos mecanismos declarados, aleatoriedade independente e nenhuma outra consulta privada observável. Com o calendário idêntico em todos os clientes, os limites previstos coincidem. Usar os pesos FedAvg históricos como constantes auxiliares previamente fixadas e sem recomputação sob adjacência. Os controlos emparelhados sem ruído e, se necessário, sem clipping devem reutilizar variantes, amostragem, otimizador, slots e partições. Os checkpoints não privados históricos e as saídas dos controlos ficam fora do orçamento e podem já oferecer informação sobre as mesmas janelas.

## Política proposta de divulgação

- Aprovar, **antes dos ensaios**, um teto global e um inventário de todas as saídas observáveis por audiência. O calendário deve discriminar se o servidor recebe atualizações locais por ronda. Selecionar antecipadamente uma única configuração elegível para publicação. Publicar outras saídas apenas depois de contabilizar a exposição acumulada. A escolha de configuração baseada em resultados privados também integra o transcript.
- Manter os modelos, métricas e artefactos dos controlos não privados dentro de uma fronteira de acesso separada. A divulgação independente desses controlos carece de autorização e impede interpretar a coleção completa como DP. O mesmo limite interpretativo aplica-se à exposição dos modelos históricos.
- Para uma execução elegível, publicar o orçamento agregado, o protocolo e, quando autorizado, o modelo global pré-declarado. Métricas de validação podem ser tratadas como pós-processamento apenas quando calculadas a partir de saídas protegidas e de uma validação fixa, independente da adjacência considerada e autorizada para divulgação. Se a validação tiver a sua própria unidade privada, aplicar autorização ou mecanismo e orçamento próprios.
- Excluir de outputs e telemetria visíveis as perdas de treino, gradientes individuais, cardinalidades de lotes, índices amostrados, ocupação dos slots e aleatoriedade. Especificar o esquema dos outputs e o tratamento de tempos, disponibilidade e falhas antes da primeira execução. Medições internas com dados reais podem revelar informação e requerem uma política de acesso própria.

## Persistência e decisão

O accountant atual vive numa sessão em memória e persiste de uma ronda para a seguinte. Se o processo terminar, a alternativa atual é encerrar o ensaio e registar o orçamento já utilizado ou reservado. Qualquer novo ensaio sobre os mesmos dados deve contabilizar libertações anteriores. Não retomar a partir dos pesos com um accountant reiniciado. Uma retoma futura exige persistência protegida do estado contabilístico por cliente e execução, vínculo aos parâmetros do protocolo, checkpoint correspondente e controlo monotónico contra repetição ou rollback. O ledger deve gravar a reserva do custo antes de cada passo observável e confirmar a sua gravação antes de libertar estados. Em recuperação, tratar passos de estado indeterminado de forma conservadora e obter aleatoriedade segura nova, sem reproduzir sequências anteriores. Definir o comportamento de falhas de forma a evitar sinais dependentes de ocupação ou dados. Os checkpoints devem ser protegidos contra acesso e alterações durante a execução.

**O bloqueio tecnológico original está resolvido no ambiente WSL2 verificado.** A mesma combinação passou o modo seguro ponta a ponta nas três variantes. A preparação da Fase 3A.2 pode continuar com a integração do runner, a revisão da persistência e a aprovação do plano de composição e divulgação. O ensaio com dados reais e a matriz completa permanecem por iniciar. A garantia proposta mantém-se condicional a uma janela processada, com pré-processamento, partição e pesos fixos. [Protocolo de privacidade](phase-3a-privacy-protocol.md).

## Receita de instalação da pilha auditada

Executar num ambiente novo em Ubuntu 24.04.4 LTS x86_64 no WSL2, numa cópia de trabalho separada do Windows, com Python 3.12.3, GCC e G++ 13.3.0, GNU Make 4.3, Git, pip do sistema e acesso a `/dev/urandom`. A receita recompõe a instalação utilizada no ensaio. A wheel gerada localmente fica fora do Git.

```bash
python3 -m venv --without-pip .venv
python3 -m pip --python .venv/bin/python install pip
source .venv/bin/activate
python -m pip install --index-url https://download.pytorch.org/whl/cpu torch==2.15.0+cpu
python -m pip install -r requirements-privacy.txt numpy==2.5.5 scipy==1.18.1 psutil==7.2.2 pytest==9.2.0 flwr==1.44.0 setuptools==84.2.1 ninja==1.13.2 wheel==0.48.0 matplotlib==3.11.2
build_root="$(mktemp -d)"
git clone https://github.com/meta-pytorch/csprng.git "$build_root/csprng"
git -C "$build_root/csprng" checkout --detach 78c1bd0576ce4666be5f611cc1c6733b6c022ccd
test -z "$(git -C "$build_root/csprng" status --porcelain)"
MAX_JOBS=2 python -m pip wheel --no-build-isolation --no-index --no-deps --wheel-dir "$build_root/wheels" "$build_root/csprng"
python -m pip install --no-deps "$build_root"/wheels/torchcsprng-*.whl
python -m pip check
OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 python -B -m pytest -p no:cacheprovider -q tests/test_record_privacy.py tests/test_privacy_pilot.py tests/test_privacy_matrix.py tests/test_privacy_matrix_consolidation.py tests/test_synthetic_membership.py tests/test_synthetic_pattern_audit.py
```

As verificações incluem criação do gerador seguro, clipping, amostragem Poisson compatível com RDP, persistência de contas entre rondas, independência de sessões e ensaios sintéticos. Uma compilação diferente requer nova validação. O suporte observado refere-se ao WSL2 CPU e à combinação de versões registada. A revisão pré-release distribuída como código-fonte exige um toolchain compatível com o PyTorch alvo. [Revisão oficial do torchcsprng](https://github.com/meta-pytorch/csprng/commit/78c1bd0576ce4666be5f611cc1c6733b6c022ccd).
