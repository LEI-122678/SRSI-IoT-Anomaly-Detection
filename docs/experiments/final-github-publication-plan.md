# Preparação da publicação no GitHub

Em 1 de dezembro de 2026, a API do GitHub confirmou visibilidade pública e `main` como branch predefinida. A proposta original previa um repositório privado. A branch local `goncalo`, a referência local de acompanhamento e a branch remota apontam para `d1b36ca0d8bc0ce964fc49617681f3dff36e6d62`. A `main` remota está em `cfffd23fd68786e770dee55fda1f2ce52ed93f5a`. [Metadados oficiais](https://api.github.com/repos/LEI-122678/SRSI-IoT-Anomaly-Detection).

| Tag anotada remota | Commit |
| --- | --- |
| `phase-1a-baselines-v1` | `30004fe762c6d223b134c6f5ff90619fb19d17fc` |
| `phase-1b-integrity-v1` | `65ff66e9b1a356e5e0aaa74262878e210110a4a3` |
| `phase-2-robust-aggregation-v1` | `607d6fdd00462632329f1a69e4c9b30e51fe15a2` |
| `phase-3-privacy-v1` | `176a9aca674cf383c40529ebf4a75cc9ed51e79e` |
| `phase-4-communication-secagg-v1` | `d1b36ca0d8bc0ce964fc49617681f3dff36e6d62` |

A categoria «Autorizado para publicação» identifica a lista técnica de ficheiros aptos com base nos materiais de revisão já autorizados e na revisão estática do encerramento. Publicar, versionar ou mudar a visibilidade continua sujeito a instrução explícita do responsável. [Inventário por ficheiro](final-publication-inventory.csv) · [Lista explícita](final-publication-allowlist.txt).

Os diretórios restritos permanecem fora do repositório. O catálogo de divulgação identifica apenas fontes administrativas e permissões. Manter as regras atuais de exclusão de dados, índices, pesos, segredos, ambientes e temporários. Os quatro diretórios Phase 5 de resultados estão cobertos pela exclusão geral de resultados de segurança. Uma publicação futura dos ficheiros científicos aprovados exige preparar exclusivamente os caminhos da lista, incluindo seleção explícita dos ignorados, e rever os bytes no índice contra as fontes antes de criar um commit. Preservar os manifestos e os ficheiros históricos referenciados. Nenhuma operação de staging ou publicação foi executada.

O responsável pode manter a vertente pública com uma entrega académica autenticada à parte, ou aprovar futuramente um repositório privado com acessos nominativos. A decisão deve indicar quem controla a visibilidade, quem recebe acesso e as regras da instituição. A decisão sobre o GitHub é independente da autorização dos Grupos A e B. [Plano académico](final-academic-release-decision.md).

## Execução autorizada · 1 de dezembro de 2026

O responsável decidiu manter a visibilidade pública e autorizou publicação em `goncalo` dos caminhos revistos e dos agregados v1. O inventário inclui as novas saídas e o registo da decisão. As condições, granularidade e exclusões constam do [registo por saída](final-release-register.md). A edição de `main` e das tags anteriores fica fora desta publicação.

## Estado após o PR #11

O plano acima regista a situação antes da publicação. A tag científica anotada `phase-5-final-evaluation-v1` aponta para `31baff64f2768252343e1869b5c5b2bec86328ae`. O merge de `main` em `goncalo` produziu `81947a7ba67b418d9e9764911ccbf3e210d628c4`. O PR #11 integrou a avaliação em `main` a 1 de dezembro de 2026, no commit `e78023e384f3b7fd721b281f900a88900e4c819f`. O repositório continua público e `main` é a branch predefinida. A revisão documental parte da árvore publicada, mantendo a tag experimental congelada. [PR integrado](https://github.com/LEI-122678/SRSI-IoT-Anomaly-Detection/pull/11).
