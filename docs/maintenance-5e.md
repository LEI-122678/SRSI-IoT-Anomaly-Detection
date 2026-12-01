# Manutenção 5E e reprodução

A [tag científica 5](https://github.com/LEI-122678/SRSI-IoT-Anomaly-Detection/tree/phase-5-final-evaluation-v1) identifica o código experimental arquivado. A manutenção 5E preserva protocolos, dados, métricas e resultados. Os pontos de entrada que mudaram são descritos abaixo. [Inventário do código](code-inventory.md) · [Metodologia](methodology.md) · [Limitações](results/limitations.md)

## Ambientes

| Âmbito | Instalação | Observações |
| --- | --- | --- |
| Windows · modelos, treino e validação | Python 3.14.3 e `python -m pip install -r requirements-windows.txt` | Mantém os pins históricos de `requirements.txt` e inclui cryptography. A instalação de manutenção é um ambiente distinto. Os dados obtêm-se da fonte oficial em reprodução separada. |
| WSL2 · demonstração e comunicação | Python 3.12.3 e `python -m pip install -r requirements-communication.txt` | Flower 1.44.0, NumPy 2.5.5 e cryptography 50.0.2. A suite de conformidade 4A também usa PyTorch CPU. Instalar `torch==2.15.0+cpu` do índice CPU oficial para essa suite. |
| WSL2 · privacidade diferencial | Python 3.12.3, `torch==2.15.0+cpu` e `python -m pip install -r requirements-privacy-wsl.txt` | Compilar e instalar torchcsprng a partir da revisão oficial registada para esse PyTorch. Opacus convencional em Windows permite alguns ensaios artificiais e não fornece o runtime seguro validado. [Reconstrução segura](experiments/phase-3a-secure-runtime.md). |

As dependências de primeiro nível incluem PyTorch, NumPy, pandas, scikit-learn, matplotlib, Flower, Ray, cryptography e psutil conforme o ambiente. Os pins históricos também preservam dependências indiretas do Windows. Não executar scripts de treino ou avaliação reservada para instalar ou verificar uma distribuição.

## Suites e demonstração

Executar da raiz com o ambiente adequado. `pytest.ini` restringe a recolha por omissão a `tests/`. A marca `private` identifica a reconciliação local com arquivo restrito. A marca `review_zip` identifica verificações que exigem manifesto de um ZIP de revisão original.

```text
python -B -m pytest -q -p no:cacheprovider -m "public and fast"
python -B -m pytest -q -p no:cacheprovider -m "public and not dp_runtime"
python -B -m pytest -q -p no:cacheprovider -m "historical and public"
python -B -m pytest -q -p no:cacheprovider -m maintenance
```

A seleção pública rápida pressupõe Python 3.14.3 e requirements-windows.txt. O README e o workflow público usam o mesmo comando e os mesmos requisitos. Em ambientes especializados, indicar os ficheiros explicitamente. A opção -m filtra testes depois da recolha e não evita imports de outros módulos. Um erro de recolha indica uma dependência indisponível ou incompatível.

```text
python -B -m pytest -q -p no:cacheprovider tests/test_communication_stability.py tests/test_multiprocess_communication.py tests/test_phase_5b_latency.py tests/test_phase_5c_integrated.py tests/test_secagg_conformance.py tests/test_secagg_matrix.py tests/test_secure_communication.py
python -B -m pytest -q -p no:cacheprovider --require-dp-runtime tests/test_privacy_matrix.py tests/test_privacy_matrix_consolidation.py tests/test_privacy_pilot.py tests/test_record_privacy.py tests/test_synthetic_membership.py tests/test_synthetic_pattern_audit.py
```

O perfil leve de comunicações executa tests/test_phase_5c_integrated.py. A suite de comunicações acima inclui a conformidade 4A e precisa também do PyTorch CPU. A seleção DP estrita falha logo se a extensão segura da revisão esperada faltar. Para a reconciliação privada, o operador autorizado define `SRSI_5D2_PRIVATE_VERIFY` para o arquivo local e executa `python -B -m pytest -q -m private tests/test_phase_5d2_evaluation.py`. A seleção lê os resultados e verifica os bytes dos pesos, sem abrir modelos. [Demonstração pública](experiments/phase-5c-demonstration-README.md)

## Saídas e integridade

Os dois comparadores V2-B leem checkpoints tensor-only em CPU e validam a estrutura esperada. Usar `--output-dir` com um destino de reprodução novo. A recusa de substituir CSV histórico acontece antes da leitura da validação. Os pesos reais continuam fora da entrega.

O runner real da 5D.2 exige Windows, um diretório existente e vazio dentro de LocalAppData, visualizado pelo caminho absoluto direto e fora de árvores Git. A ACL deve ter herança desativada e acesso limitado à conta proprietária e, opcionalmente, a SYSTEM. A conta deve ter controlo total herdável pelas novas saídas. A reserva exclusiva precede a leitura de dados e persiste em caso de falha. As permissões e os controlos Git são camadas distintas. Os runners DP conservam os seus contratos Linux nativos. Esta revisão não revalida um cenário em que o titular autorizado ou um administrador altera o destino durante a execução.

A [política de representação da 5A](../configs/phase_5a_source_representations.json) lista pares LF/CRLF com SHA-256 comprovados e quatro cópias de consolidação que passaram a resolver por um ficheiro canónico byte a byte. A configuração nunca altera o manifesto histórico. A validação exige coincidência exata em binários e nos demais ficheiros. As cópias originais existem no [snapshot científico](https://github.com/LEI-122678/SRSI-IoT-Anomaly-Detection/tree/phase-5-final-evaluation-v1/results/security/phase-5a-evidence-v1).

| Fase | Referência científica principal |
| --- | --- |
| V2-C Final | [Commit aebb592](https://github.com/LEI-122678/SRSI-IoT-Anomaly-Detection/commit/aebb592) e protocolo congelado |
| 1A | [phase-1a-baselines-v1](https://github.com/LEI-122678/SRSI-IoT-Anomaly-Detection/tree/phase-1a-baselines-v1) |
| 1B | [phase-1b-integrity-v1](https://github.com/LEI-122678/SRSI-IoT-Anomaly-Detection/tree/phase-1b-integrity-v1). Duas referências ao runner do piloto verificam-se no ZIP independente 1B.1, fora do clone público. |
| 2 | [phase-2-robust-aggregation-v1](https://github.com/LEI-122678/SRSI-IoT-Anomaly-Detection/tree/phase-2-robust-aggregation-v1) |
| 3 | [phase-3-privacy-v1](https://github.com/LEI-122678/SRSI-IoT-Anomaly-Detection/tree/phase-3-privacy-v1). Os arquivos reais mantêm acesso local autorizado. |
| 4 | [phase-4-communication-secagg-v1](https://github.com/LEI-122678/SRSI-IoT-Anomaly-Detection/tree/phase-4-communication-secagg-v1) |
| 5A–5D.2 | [phase-5-final-evaluation-v1](https://github.com/LEI-122678/SRSI-IoT-Anomaly-Detection/tree/phase-5-final-evaluation-v1), manifestos e os recortes públicos dos Grupos A e B |
| Documentação anterior | [main auditada antes da 5E](https://github.com/LEI-122678/SRSI-IoT-Anomaly-Detection/tree/3376ff8cf45665b7b25160c476416df2aa978bf1), incluindo auditoria editorial e listas de staging arquivadas |

A [política suplementar](../configs/phase_5a_sanitized_sources.json) regista as representações públicas de 18 relatórios V2-C e dois documentos 3A. Nos JSON, `<CHECKPOINT_DIR>` representa a pasta original não distribuída e o nome do ficheiro é preservado. Nos documentos 3A, `<PRIVATE_RUN_DIR>` representa a raiz da execução em WSL2. A verificação de manutenção usou os originais do commit `8eacf55680ff60d0ec3f0d56e80e53b2bb1f9055` e comparou bytes exceto o campo autorizado e a normalização LF. Os manifestos científicos guardam os hashes históricos.

`python -B -m src.evaluation.consolidate_phase_5a --check` verifica as fontes congeladas, os aliases e os artefactos e compara os resultados recalculados sem escrita. Um ZIP público sem Git confirma o SHA-256 das representações autorizadas, mas precisa dos originais para repetir a comparação campo a campo. O verificador distingue igualdade exata, equivalência LF/CRLF, alias canónico ou sanitização autorizada. Uma fonte esperada ausente ou divergente faz falhar a verificação. Um artefacto deliberadamente não distribuído só pode ser classificado assim com registo explícito de exclusão.

As substituições afetam a árvore pública atual. Commits, tags, forks, clones e ZIPs já distribuídos podem conservar os valores históricos. A06 e B07 ficam sob acesso local e B03 mantém o recorte aprovado. [Registo científico de divulgação](experiments/final-release-register.md)
