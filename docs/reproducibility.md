# Reprodutibilidade e execução

[← Índice da documentação](README.md) · [Metodologia](methodology.md)

## Utilização da versão atual

Usar os perfis de dependências e os comandos por ambiente do [guia de manutenção](maintenance-5e.md#ambientes). No Windows, a seleção pública rápida usa Python 3.14.3 e `requirements-windows.txt`, tal como o GitHub Actions. Em WSL2, usar o perfil de comunicação ou de privacidade e selecionar os ficheiros de teste indicados no guia. O filtro `-m` é aplicado depois da recolha e não resolve dependências ausentes.

## Reprodução científica histórica

Os comandos seguintes documentam o procedimento original. Usar a [referência científica da fase](maintenance-5e.md#saídas-e-integridade) numa cópia separada, com os dados e artefactos autorizados e os destinos de escrita independentes. Os comandos históricos de preparação, treino e avaliação não são passos de instalação ou verificação da versão atual.

### Ambiente histórico

Os módulos Python devem ser executados a partir da raiz do repositório com um ambiente virtual e as dependências de `requirements.txt` instaladas.

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
```

## Organização dos artefactos

Os dados de origem ToN_IoT são mantidos em `data/raw/ton_iot/`. Os dados processados situam-se em `data/processed/`. Os relatórios dos treinos estão em `results/models/` e `results/federated/` e as tabelas em `results/tables/`.

Os checkpoints binários `.pt`, os conjuntos `.npz` e os índices `.npy` podem estar excluídos do Git; a disponibilidade desses ficheiros locais deve ser assegurada antes de tentar reproduzir o treino.

## Preparação — referência a scripts

```powershell
python -m src.preprocessing.create_v2_minute_features
python -m src.preprocessing.prepare_v2_temporal_data
python -m src.preprocessing.prepare_v2_ip_generalization
python -m src.preprocessing.prepare_v2c_internal_validation
python -m src.federated.create_v2c_client_partitions
python -m src.federated.create_v2c_final_client_partitions
```

**Atenção:** estes comandos podem gerar ou substituir ficheiros processados. Executá-los apenas num ambiente de reprodução separado, com cópia de segurança; **não** são necessários para consultar os resultados atuais.

## Treino e protocolo

- Treino centralizado V2-B: `src/training/train_v2.py`.
- Treino centralizado interno V2-C: `src/training/train_v2c.py`.
- Simulação federada V2-C interna: `src/federated/run_flower_simulation_v2c.py`.
- Treino centralizado V2-C final: `src/training/train_v2c_final.py`.
- Simulação federada V2-C final: `src/federated/run_flower_simulation_v2c_final.py`.

As simulações finais usam variáveis de ambiente `SRSI_MODEL` (`gru`, `lstm`, `transformer`) e `SRSI_SEED` (42, 123, 2026). O número de rondas é lido do [protocolo congelado](../results/v2c_final_protocol.json).

Os scripts finais têm proteção contra substituir checkpoints e relatórios já existentes. **Não voltar a treinar sobre diretórios finais sem um plano de reprodução independente.**

## Avaliação final: concluída

A avaliação oficial foi executada uma vez através de `src/evaluation/evaluate_v2c_final.py`, com três IPs reservados, threshold 0,5 e 18 checkpoints. **Não repetir para seleção de hiperparâmetros.** Os resultados oficiais são:

- [`v2c_final_evaluation_models.csv`](../results/tables/v2c_final_evaluation_models.csv)
- [`v2c_final_evaluation_summary.csv`](../results/tables/v2c_final_evaluation_summary.csv)
- [`v2c_final_evaluation_per_ip.csv`](../results/tables/v2c_final_evaluation_per_ip.csv)
- [`v2c_final_mixed_ips_summary.csv`](../results/tables/v2c_final_mixed_ips_summary.csv)
- [`v2c_final_results_consolidated.json`](../results/v2c_final_results_consolidated.json)

## Verificações históricas em ambiente local

```powershell
.\.venv\Scripts\python.exe -B -m pytest -p no:cacheprovider -q
.\.venv\Scripts\python.exe -B -m pip check
.\.venv\Scripts\python.exe -B -m src.federated.run_experiment --model gru --seed 42 --check-only
```

A suite completa inclui fixtures sintéticas e verificações com dependências locais. O modo `--check-only` lê os dados internos sem treinar, sem escrever resultados e sem abrir os dados da V2-C Final.

## Referência benigna da Fase 1A

O [runner in-process](experiments/security-protocol.md) usa a agregação ponderada do Flower e clientes sequenciais em CPU. As execuções ficam em `results/security/`. O manifesto regista o commit e o estado local, além dos hashes do código Python, protocolo, configuração, dados e estados dos modelos. Os relatórios anteriores da V2-C Final ficam em `results/models/`, `results/federated/` e `results/tables/`. A demonstração histórica Flower/Ray tem os seus próprios resultados em `results/demonstration/`.

Os bytes registados pelo runner correspondem aos tensores serializados. A distribuição por workers e o tráfego real de rede requerem medições no backend distribuído.

### Reprodutibilidade e portabilidade da Fase 1A

Os nove manifestos registam Windows AMD64, Python 3.14.3, PyTorch 2.15.0, Flower 1.44.0, Ray 2.60.0, NumPy 2.5.5, pandas 3.1.1, scikit-learn 1.9.1 e psutil 7.2.2. O treino de referência usou CPU, uma thread PyTorch, algoritmos determinísticos e ordem fixa de clientes. Ray estava instalado e inativo no backend in-process.

No ambiente original, duas execuções sintéticas com configuração e seed idênticas já tinham produzido os mesmos hashes de estados e as mesmas métricas determinísticas. Na auditoria de encerramento, reconstruíram-se apenas os nove modelos iniciais, sem treino. Os nove SHA-256 dos estados coincidiram com os manifestos. Esta verificação confirma a inicialização local. A matriz real foi preservada sem repetir as nove experiências.

Os 18 checkpoints carregaram com `strict=True` localmente e na revisão externa, e os hashes dos estados guardados coincidiram. O hash do ficheiro `.pt` verifica os bytes do artefacto arquivado. O hash do estado verifica os nomes, tipos, formas e valores binários dos tensores. A reprodução numérica compara saídas ou métricas com uma tolerância explícita. A reprodução bit a bit exige igualdade de bytes e é uma condição mais forte.

A revisão externa obteve hashes de inicialização diferentes ao recriar os modelos no seu ambiente. A causa específica da diferença ficou indeterminada. A igualdade binária de uma nova inicialização ou treino entre versões de PyTorch e Python, sistemas operativos ou plataformas precisa de verificação própria. O carregamento e a integridade dos pesos arquivados são verificações distintas da recriação desses pesos.

### Arquivo científico e controlo de versões

Os manifestos, configurações efetivas, relatórios, históricos e telemetrias das nove execuções, bem como os consolidados e figuras da matriz aprovada, estão explicitamente elegíveis para versionamento em `results/security/`. A política Git preserva os bytes dos artefactos arquivados e os finais de linha originais dos ficheiros de código e protocolo referidos pelos hashes. O ZIP histórico de revisão da matriz incluiu 18 checkpoints; a publicação GitHub preserva a documentação e as referências verificáveis. A presença de hashes no manifesto não implica disponibilidade dos pesos no GitHub. Os dados, índices e restantes binários de treino permanecem excluídos do Git.

## Preservação do histórico

O commit `aebb592` na branch `goncalo` guarda o código V2-C final, os relatórios de treino, as tabelas de avaliação e o JSON consolidado. Os pesos finais permanecem locais e não fazem parte desse commit.

## Testes automáticos e validação técnica

A suite inclui testes de modelos, ambiente e FedAvg, mais testes sintéticos da Fase 1A para validação de dados, reprodutibilidade, métricas, checkpoints, manifestos e telemetria.

Adicionalmente, os 18 checkpoints finais foram carregados
com `strict=True` e os seis artefactos finais JSON/CSV
foram verificados.


Na demonstração histórica foram executadas simulações federadas completas
com Flower/Ray, envolvendo cinco clientes lógicos e 20 rondas
de treino, tanto num cenário benigno como num cenário
com um cliente malicioso.

No cenário adversarial, o cliente 4 adulterou as
atualizações do modelo GRU com um fator de -10.
A verificação independente do checkpoint global
da ronda 20 confirmou um F1-score de 0 e uma
taxa de falsos positivos de aproximadamente 25,75%.

Estas simulações complementam os testes automáticos,
mas não constituem uma bateria exaustiva de testes
automatizados de integração, comunicação ou segurança.

As experiências utilizaram dados de desenvolvimento.
A avaliação final reservada V2-C não foi repetida.
## Execução e verificação da versão publicada

| Modalidade | Requisitos e fronteira |
| --- | --- |
| Windows sem dados originais | Python 3.14.3 no ambiente experimental, NumPy 2.5.5, PyTorch 2.15.0, Flower 1.44.0, cryptography 50.0.2 e pytest 9.2.0. Instalação e seleção pública no [README](../README.md). As verificações arquivísticas 5A e 5D.2 usam os artefactos publicados. Os testes que exigem arquivos privados ou ZIP extraído ignoram a verificação quando o requisito falta. |
| WSL2 de comunicações | Python 3.12.3, Flower 1.44.0, NumPy 2.5.5 e cryptography 50.0.2 no ambiente da 5C. A [demonstração](experiments/phase-5c-demonstration-README.md) e a suite integrada usam vetores artificiais e loopback. A reprodução de latência depende da plataforma e da fronteira. |
| Runtime seguro de privacidade diferencial | Ambiente separado no WSL2 com Opacus, fonte de aleatoriedade criptograficamente segura e versões validadas no [protocolo específico](experiments/phase-3a-secure-runtime.md). Consultar as decisões e a projeção publicada para verificar a contabilização sem repetir a matriz. |
| Reprodução com dados | Obter ToN_IoT na [UNSW](https://research.unsw.edu.au/projects/toniot-datasets), cumprir [condições e referências](experiments/final-dataset-terms.md) e preparar dados numa área separada. A V2-C reservada tem resultados congelados. |
| Arquivos privados | Os manifestos privados e as verificações de treino real ficam com o operador autorizado. O GitHub disponibiliza resumos v1 e manifestos públicos. |

Nos manifestos públicos, resolver cada caminho a partir da base indicada pelo manifesto e verificar SHA-256 sobre os bytes originais. Manifestos de fases antigas podem apontar para revisões históricas de código ou ficheiros deliberadamente locais. Para os outputs académicos usar os [manifestos e tabelas do Grupo A](../results/security/phase-3a-academic-v1/README.md) e [do Grupo B](../results/security/phase-5d2-learning-academic-v1/README.md). Os agregados de origem podem ser conferidos com os CSV já publicados. Recalcular a exportação desde os arquivos exige autorização local.

O módulo [plot_academic_results](../src/evaluation/plot_academic_results.py) gera PDF e PNG a partir dos CSV públicos. Criar cópias de trabalho dos dois diretórios de resultados e usar o comando na raiz do repositório, com o ambiente Windows ou outro ambiente compatível ativo.

```text
python -B -m src.evaluation.plot_academic_results a caminho/para/copia-grupo-a
python -B -m src.evaluation.plot_academic_results b caminho/para/copia-grupo-b
```

As figuras podem variar nos metadados e na renderização entre versões. Para os bytes publicados, usar o manifesto. [Compatibilidade](experiments/security-mechanism-compatibility.md).
