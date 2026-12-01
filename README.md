# SRSI · Deteção de anomalias em séries temporais IoT

Avaliação experimental de GRU, LSTM e Transformer no ToN_IoT de rede, com treino local, centralizado e federado. O projeto estuda utilidade, eficiência, integridade, agregação robusta, privacidade diferencial, comunicação autenticada e agregação segura. A demonstração integrada usa vetores artificiais e processos locais.

## Repositório

- `src/` contém pré-processamento, modelos, treino, aprendizagem federada e avaliação.
- `configs/` contém protocolos e parâmetros experimentais. `tests/` contém os testes.
- `docs/` documenta o dataset, arquitetura, reprodução e fases experimentais.
- `results/` contém os resultados versionados e receções locais de resultados de revisão conforme o inventário.
- `data/` destina-se a dados locais. Dados, partições, checkpoints, métricas restritas e material secreto ficam fora da distribuição.

PyTorch executa os modelos, Flower fornece o protocolo federado e SecAgg+, e cryptography fornece as primitivas de identidade, assinatura e certificados. A análise usa NumPy, pandas, scikit-learn e Matplotlib. Consultar a [fonte ToN_IoT da UNSW](https://research.unsw.edu.au/projects/toniot-datasets) e o [pré-processamento](docs/dataset.md).

## Windows · preparar um ambiente novo

A versão observada em Windows foi Python 3.14.3. Usar a partir da raiz de uma cópia com a Fase 5 e os artefactos autorizados.

```powershell
py -3.14 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt cryptography==50.0.2
.\.venv\Scripts\python.exe -m pip check
.\.venv\Scripts\python.exe -B -m pytest -q -p no:cacheprovider tests/test_phase_5a_consolidation.py tests/test_phase_5b_latency.py tests/test_phase_5d1_review.py tests/test_phase_5d2_evaluation.py
```

As verificações de arquivo dependem dos ficheiros de revisão autorizados. Os testes dos arquivos restritos estão disponíveis apenas ao operador autorizado. Usar os manifestos para rever resultados publicados e consultar a [reprodutibilidade](docs/reproducibility.md) para limites de portabilidade.

## WSL2 · demonstração sintética

Criar o ambiente da demonstração num diretório nativo WSL2 com Python 3.12. O runtime seguro DP é separado e está documentado no [protocolo próprio](docs/experiments/phase-3a-secure-runtime.md).

```bash
python3.12 -m venv ~/.venvs/srsi-comm
source ~/.venvs/srsi-comm/bin/activate
python -m pip install flwr==1.44.0 numpy==2.5.5 cryptography==50.0.2 pytest==9.2.0
python -m pip check
python -B -m pytest -q -p no:cacheprovider tests/test_phase_5c_integrated.py
unset SSLKEYLOGFILE
export OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 NUMEXPR_NUM_THREADS=1
python -B -m src.evaluation.phase_5c_integrated --mode demo --output "$(mktemp -d)/demo"
```

O último comando é opcional para demonstração e executa uma sessão artificial em loopback. A revisão estática usa as saídas arquivadas, a configuração e o oráculo documentado. [Guia 5C](docs/experiments/phase-5c-demonstration-README.md).

## Evidência e limites

A avaliação histórica de IPs reservados e a validação interna medem populações distintas. As medições de recursos são de um computador e a validação integrada é local. A arquitetura Edge/Gateway/Cloud é uma proposta. Os indicadores sintéticos de exposição, a DP-SGD e a robustez têm protocolos próprios. Os resultados reais restritos da Fase 3A e da comparação de estratégias 5D.2 exigem autorização por audiência.

[Síntese final](docs/experiments/final-experimental-summary.md) · [Objetivos](docs/experiments/final-academic-objective-matrix.md) · [Plano de divulgação](docs/experiments/final-academic-release-decision.md) · [Visibilidade e inventário](docs/experiments/final-github-publication-plan.md).

## Resultados publicados

A GRU teve o maior F1 federado na V2-C histórica. Na comparação interna 5D.2, FedAvg superou o treino local nas três arquiteturas no endpoint final. Os 27 candidatos DP ilustram um compromisso dependente da arquitetura e do critério, com composição explícita. As tabelas agregadas e a respetiva base de divulgação estão no [registo académico](docs/experiments/final-release-register.md). Usar as [oito referências exigidas pela UNSW](docs/experiments/final-dataset-terms.md) no relatório.
