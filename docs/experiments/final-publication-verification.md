# Auditoria de publicação

Antes da publicação foram conferidos os 344 ficheiros históricos protegidos, 80 ficheiros de dados e partições, 60 checkpoints históricos e a V2-C reservada. A preservação das Fases 1 a 5 foi auditada através de snapshots e manifestos. Foram reconfirmados os 327 ficheiros do arquivo da 3A, incluindo 72 checkpoints reais DP, a síntese restrita da 5A, e os 108 checkpoints da 5D.2. As permissões WSL2 e ACL Windows continuam restritas; a composição não tem reservas pendentes. Não houve treino científico, nova inferência real, reavaliação reservada ou novo consumo de DP real.

| Validação | Aprovados | Ignorados | Falhados | Fora da seleção |
| --- | ---: | ---: | ---: | ---: |
| Windows · Fases 5A, 5B, 5C, 5D.1 e 5D.2 | 50 | 2 | 0 | — |
| WSL2 · comunicação e SecAgg+ | 29 | 0 | 0 | 12 |
| WSL2 · DP e consolidação | 29 | 0 | 0 | 7 |
| WSL2 · demonstração integrada | 15 | 0 | 0 | — |

Os dois testes ignorados no Windows requerem uma extração de revisão. Os manifestos são verificados separadamente. A suite DP inclui fixtures unitárias em memória com dados artificiais. As suites podem sobrepor-se. `pip check` passou nos três ambientes. O operador validou as origens internas e as saídas públicas; a regeneração das figuras autorizadas lê apenas os CSV públicos. [Escopo e decisões](final-release-register.md).

## Verificação posterior ao merge

A auditoria documental confirmou a visibilidade pública, o PR #11 integrado em `main` no commit `e78023e384f3b7fd721b281f900a88900e4c819f` e a referência remota de `goncalo` em `81947a7ba67b418d9e9764911ccbf3e210d628c4`. A tag científica permanece em `31baff64f2768252343e1869b5c5b2bec86328ae`. As contagens de testes acima são as da publicação científica. A nova auditoria é estática. [Auditoria documental](https://github.com/LEI-122678/SRSI-IoT-Anomaly-Detection/blob/3376ff8cf45665b7b25160c476416df2aa978bf1/docs/documentation-audit.md) · [PR #11](https://github.com/LEI-122678/SRSI-IoT-Anomaly-Detection/pull/11).
