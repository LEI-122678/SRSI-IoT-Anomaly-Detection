# Evidência autorizada da Fase 5A

As tabelas preservam a ligação às fontes e as unidades de medição originais. Os resultados de avaliação histórica V2-C e benignos 1A/2B já autorizados são distintos da saída restrita 3A. O inventário 3A inclui exclusivamente metadados administrativos. Os valores da síntese restrita mantêm-se no WSL2.

- `experimental-inventory.csv` identifica unidades, categorias, plataformas e fontes. Uma linha pode representar um caso ou uma bateria. Consulte a unidade e as repetições.
- Os ficheiros `v2c-*`, `classification-*`, `*-trajectories` e `aggregation-*` contêm as tabelas derivadas e mantêm os endpoints separados. Δ das métricas proporcionais está em pontos percentuais, as métricas base em fração e BCE em escala original.
- `synthetic-*`, `tcp-*` e `secagg-*` preservam as condições autorizadas. A matriz TCP Windows tem 14 sessões originais e uma recuperada. O conjunto WSL2 constitui a matriz principal. IPC refere-se a protobuf.
- `cost-inventory.csv` regista âmbito, unidade, denominador e número de repetições. Um campo de dispersão vazio indica indisponibilidade ou apenas uma observação. Não há custo integrado calculado por soma.
- `comparability.csv`, `security-properties.csv`, `report-tables.csv`, `report-figures.csv` e `traceability.csv` organizam o material do relatório.

A partir da raiz do repositório, `python -B -m src.evaluation.consolidate_phase_5a --check` verifica os resultados a partir dos originais. O manifesto inclui hashes dos ficheiros de origem e saída. O ZIP de revisão pode omitir fontes que incluam hashes de pesos ou índices privados. A suite de revisão verifica os resultados incluídos e usa as fontes integrais quando presentes. Os ficheiros originais ficam preservados localmente.

