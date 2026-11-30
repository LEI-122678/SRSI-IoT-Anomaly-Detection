# Reprodutibilidade e execução

[← Índice da documentação](README.md) · [Metodologia](methodology.md)

## Ambiente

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

## Verificações locais sem treino nos dados internos

```powershell
.\.venv\Scripts\python.exe -B -m pytest -p no:cacheprovider -q
.\.venv\Scripts\python.exe -B -m pip check
.\.venv\Scripts\python.exe -B -m src.federated.run_experiment --model gru --seed 42 --check-only
```

Os testes usam dados sintéticos nas verificações da infraestrutura. O modo `--check-only` lê os dados internos sem treinar, sem escrever resultados e sem abrir os dados da V2-C Final.

## Referência benigna da Fase 1A

O [runner in-process](experiments/security-protocol.md) usa a agregação ponderada do Flower e clientes sequenciais em CPU. As execuções ficam em `results/security/`. O manifesto regista o commit e o estado local, além dos hashes do código Python, protocolo, configuração, dados e estados dos modelos. Os relatórios anteriores da V2-C Final ficam em `results/models/`, `results/federated/` e `results/tables/`. A demonstração histórica Flower/Ray tem os seus próprios resultados em `results/demonstration/`.

Os bytes registados pelo runner correspondem aos tensores serializados. A distribuição por workers e o tráfego real de rede requerem medições no backend distribuído.

### Reprodutibilidade e portabilidade da Fase 1A

Os nove manifestos registam Windows AMD64, Python 3.14.3, PyTorch 2.15.0, Flower 1.44.0, Ray 2.60.0, NumPy 2.5.5, pandas 3.1.1, scikit-learn 1.9.1 e psutil 7.2.2. O treino de referência usou CPU, uma thread PyTorch, algoritmos determinísticos e ordem fixa de clientes. Ray estava instalado e inativo no backend in-process.

No ambiente original, duas execuções sintéticas com configuração e seed idênticas já tinham produzido os mesmos hashes de estados e as mesmas métricas determinísticas. Na auditoria de encerramento, reconstruíram-se apenas os nove modelos iniciais, sem treino. Os nove SHA-256 dos estados coincidiram com os manifestos. Esta verificação confirma a inicialização local. A matriz real foi preservada sem repetir as nove experiências.

Os 18 checkpoints carregaram com `strict=True` localmente e na revisão externa, e os hashes dos estados guardados coincidiram. O hash do ficheiro `.pt` verifica os bytes do artefacto arquivado. O hash do estado verifica os nomes, tipos, formas e valores binários dos tensores. A reprodução numérica compara saídas ou métricas com uma tolerância explícita. A reprodução bit a bit exige igualdade de bytes e é uma condição mais forte.

A revisão externa obteve hashes de inicialização diferentes ao recriar os modelos no seu ambiente. A causa específica da diferença ficou indeterminada. A igualdade binária de uma nova inicialização ou treino entre versões de PyTorch e Python, sistemas operativos ou plataformas precisa de verificação própria. O carregamento e a integridade dos pesos arquivados são verificações distintas da recriação desses pesos.

### Arquivo científico e controlo de versões

Os manifestos, configurações efetivas, relatórios, históricos e telemetrias das nove execuções, bem como os consolidados e figuras da matriz aprovada, estão explicitamente elegíveis para versionamento em `results/security/`. A política Git preserva os bytes dos artefactos arquivados e os finais de linha originais dos ficheiros de código e protocolo referidos pelos hashes. Os 18 checkpoints ficam no ZIP de revisão, com os SHA-256 dos ficheiros e dos estados no manifesto. Os dados, índices e restantes binários de treino permanecem excluídos do Git.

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