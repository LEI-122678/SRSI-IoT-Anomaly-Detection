# Deteção de Anomalias em Séries Temporais para IoT: Avaliação de Modelos Sequenciais e Mecanismos de Privacidade e Segurança

[![GitHub Actions](https://github.com/LEI-122678/SRSI-IoT-Anomaly-Detection/actions/workflows/public-checks.yml/badge.svg?branch=main)](https://github.com/LEI-122678/SRSI-IoT-Anomaly-Detection/actions/workflows/public-checks.yml)

Projeto académico SRSI. A componente experimental está concluída. O projeto compara GRU, LSTM e Transformer na deteção de anomalias em janelas de tráfego ToN_IoT, com aprendizagem exclusivamente local, centralizada e federada. Avalia integridade de contribuições, agregação robusta, privacidade diferencial (DP), indicadores sintéticos de exposição, autenticação mútua em TLS (mTLS), assinaturas Ed25519 e agregação segura (SecAgg+).

A demonstração integrada usa mTLS, Ed25519, validação pública de envelopes, SecAgg+ e FedAvg ponderado em processos locais. O benchmark de inferência mede latência, throughput e memória de processo num computador. A topologia Edge/Gateway/Cloud é uma proposta.

| Evidência | Resultado autorizado | Âmbito |
| --- | --- | --- |
| V2-C histórica | F1 federado GRU de 0,9314 global e 0,4212 no subconjunto misto | Avaliação reservada única. Um IP do conjunto global contém apenas ataques. |
| 5D.2 | F1 final local / centralizado / FedAvg para GRU de 0,439 / 0,517 / 0,747 | Validação interna comum e três seeds. O FedAvg superou o local nas três arquiteturas. O centralizado obteve maior F1 médio nos estados selecionados nas três. |
| 3A | ε de 5,251063 / 2,183104 / 1,062579 para σ de 0,8 / 1,2 / 2,0, a δ = 10⁻⁶ | Orçamento por candidato, por janela processada e sob hipóteses. 27 candidatos, nove controlos sem ruído e utilidade em validação interna. |
| 5C | Nove sessões principais, 39 vetores agregados e duas recusas esperadas separadas | Vetores artificiais e comunicação em loopback. |

## Documentação e artefactos

A [versão científica congelada](https://github.com/LEI-122678/SRSI-IoT-Anomaly-Detection/tree/phase-5-final-evaluation-v1) identifica o código das experiências originais. A manutenção 5E verifica a proveniência sem atribuir resultados anteriores ao código revisto. [Guia de manutenção e evidência](docs/maintenance-5e.md).

[Documentação geral](docs/README.md) · [Síntese experimental](docs/experiments/final-experimental-summary.md) · [24 objetivos](docs/experiments/final-academic-objective-matrix.md) · [Inventário experimental](docs/experiments/final-evidence-index.md) · [Limitações](docs/results/limitations.md)

[Grupo A · DP](results/security/phase-3a-academic-v1/README.md) · [Grupo B · Aprendizagem](results/security/phase-5d2-learning-academic-v1/README.md) · [Demonstração](docs/experiments/phase-5c-demonstration-README.md) · [Proposta IoT](docs/experiments/final-iot-architecture-proposal.md) · [Registo de divulgação](docs/experiments/final-release-register.md)

O código em `src/` usa PyTorch, Flower e cryptography. [`configs/`](configs/README.md) contém os desenhos experimentais, `tests/` contém as suites e `results/` contém a evidência publicada. Obter os dados da UNSW e seguir as condições de uso académico e as oito referências exigidas. [ToN_IoT oficial](https://research.unsw.edu.au/projects/toniot-datasets) · [Atribuição e condições](docs/experiments/final-dataset-terms.md)

## Windows · preparar um ambiente novo

A versão experimental foi Python 3.14.3. Executar na raiz do repositório.

```powershell
py -3.14 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-windows.txt
.\.venv\Scripts\python.exe -m pip check
.\.venv\Scripts\python.exe -m compileall -q src tests
.\.venv\Scripts\python.exe -B -m pytest -q -p no:cacheprovider -m "public and fast"
.\.venv\Scripts\python.exe -B -m src.evaluation.consolidate_phase_5a --check
```

A seleção rápida usa fixtures e artefactos públicos. Os testes privados e os dos ZIP históricos têm seleções próprias. A suite 5B também pode verificar o ZIP histórico da Fase 5A quando fornecido. A reprodução sobre dados originais e a verificação de checkpoints excluídos requerem acesso local autorizado. [Matriz de execução](docs/reproducibility.md)

## WSL2 · demonstração sintética

Criar um ambiente nativo com Python 3.12. O runtime seguro de DP é separado.

```bash
python3.12 -m venv ~/.venvs/srsi-comm
source ~/.venvs/srsi-comm/bin/activate
python -m pip install -r requirements-communication.txt
python -m pip check
python -B -m pytest -q -p no:cacheprovider tests/test_phase_5c_integrated.py
unset SSLKEYLOGFILE
export OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 NUMEXPR_NUM_THREADS=1
python -B -m src.evaluation.phase_5c_integrated --mode demo --output "$(mktemp -d)/demo"
```

O último comando executa uma demonstração artificial opcional em loopback. A revisão estática pode usar a saída publicada, a configuração e o oráculo documentado. [Guia 5C](docs/experiments/phase-5c-demonstration-README.md)

A versão científica congelada está na [tag phase-5-final-evaluation-v1](https://github.com/LEI-122678/SRSI-IoT-Anomaly-Detection/tree/phase-5-final-evaluation-v1). O [PR #11](https://github.com/LEI-122678/SRSI-IoT-Anomaly-Detection/pull/11) integrou-a em `main`.

## Identificação académica

Projeto do Mestrado em Engenharia Informática do Iscte — Instituto Universitário de Lisboa, na unidade curricular de [Segurança em Redes e Sistemas de Informação](https://fenix-mais.iscte-iul.pt/degrees/mestrado-engenharia-informatica/curriculo), ano letivo 2026/2027. Docente: Valderi Leithardt.

**Autores** — Daniel Filipe Rita Gutierrez, Diogo Alves Figueira, Eduardo David Rivas Correia, Gonçalo Costa Rua e Tiago Filipe Soares Horta Nogueira.
