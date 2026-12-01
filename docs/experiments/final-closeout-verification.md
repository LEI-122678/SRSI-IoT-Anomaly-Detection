# Verificação final e preservação

## Arquivos e protocolo

- SHA-256 conferido para os 344 ficheiros históricos protegidos, 80 ficheiros de dados e partições e 60 checkpoints históricos. A avaliação V2-C reservada foi preservada sem nova utilização. Os inventários e referências congeladas das Fases 1 a 4 foram preservados.
- Manifestos e bytes confrontados com os ZIPs de revisão das Fases 5A a 5D.2. A 5D.2 mantém 51 entradas, 50 hashes de revisão, 12 fontes Python com sintaxe válida e correspondência dos oito hashes de fontes e 30 artefactos do benchmark. Os testes recalcularam os percentis a partir das medições já arquivadas. São 18 processos, 1 800 passagens e 29 700 janelas artificiais. O aquecimento fica fora.
- Arquivo DP em WSL2 verificado com 327 ficheiros, 72 checkpoints reais, cópia e recuperação verificadas, sem reservas pendentes. Diretório com acesso restrito e ficheiros com modo 0600. A síntese restrita da 5A tem 13 ficheiros, incluindo o manifesto.
- Arquivo 5D.2 em Windows reconciliado com o manifesto e os denominadores, incluindo 108 checkpoints novos. ACL verificadas em 292 caminhos. O catálogo confirmou as 19 entradas administrativas dos dois arquivos.
- Git em `goncalo`, no commit e tag de referência da Fase 4, staging vazio. Apenas README e rastreabilidade modificados entre os ficheiros rastreados. Os novos ficheiros Phase 5 continuam locais. A verificação de exclusões confirmou dados, checkpoints, ambiente Windows, caches, credenciais e os quatro arquivos locais de resultados de segurança Phase 5. [Plano GitHub](final-github-publication-plan.md).

## Resultados dos testes finais

| Suite executada neste fecho | Aprovados | Ignorados | Falhados | Fora da seleção |
| --- | ---: | ---: | ---: | ---: |
| Windows · 5A, 5B, 5C, 5D.1 e 5D.2, incluindo verificação privada local | 50 | 2 | 0 | — |
| WSL2 · comunicação e SecAgg+ | 29 | 0 | 0 | 12 |
| WSL2 · DP, seleção estática e contabilização | 26 | 0 | 0 | 10 |
| WSL2 · regressões unitárias e arquivo da demonstração integrada | 15 | 0 | 0 | — |

Os dois testes ignorados no Windows requerem uma extração de revisão. Os manifestos dos ZIPs foram verificados separadamente. A primeira seleção DP obteve 29 aprovações, com 7 testes fora da seleção. Incluía fixtures unitárias com passos de otimização artificiais em memória. A seleção final excluiu esses testes e confirma a validação de contratos, accountant, guardas do runtime e consolidação. Nenhum modelo científico foi treinado ou avaliado. Sem nova inferência de benchmark, sessões científicas, entrada reservada ou orçamento DP real. As suites têm sobreposição e os totais mantêm-se separados.

`pip check` passou nos ambientes Windows, WSL2 de comunicações e WSL2 seguro DP. A suite completa arquivada registava 251 testes Windows aprovados e oito ignorados, 41 de comunicação/SecAgg+, 59 de DP e 15 específicos de 5C, que se mantêm como referência histórica. Foram observados avisos de depreciação do Typer.

## Entrega incremental

O ZIP final inclui documentação de fecho, rastreabilidade, inventários administrativos, configurações e testes selecionados e um conjunto reduzido de resultados e figuras autorizados. Os manifestos dos protocolos completos continuam nos ZIPs de cada fase. O ZIP final tem manifesto SHA-256 próprio. Prazos, audiências, conteúdo de saídas reais e visibilidade ficam sujeitos a decisão. GitHub e Overleaf permanecem no estado inicial desta etapa.
