# Fase 5D.1 · Inventário de entrega

Este inventário seleciona o núcleo do relatório a partir do [catálogo 5A](phase-5a-report-artifact-inventory.md), acrescenta os resultados 5B e 5C e inclui a arquitetura recomendada. As tabelas e figuras históricas mantêm os ficheiros e os manifestos originais. A seleção deve ser revalidada depois de qualquer autorização da 5D.2.

## Tabelas essenciais

| ID | Tabela | Fonte e condição |
| --- | --- | --- |
| R1 | Objetivos, evidência, lacunas e conclusão | Matriz académica 5D.1. Apresentar um resumo de uma página. |
| R2 | Dataset, janela, classes, partições e arquitetura | V2-C e inventário 5A. Mostrar contagens agregadas, os sete IPs internos e o conjunto reservado histórico sem divulgar identificadores individuais. |
| R3 | Comparação local, centralizada e federada | V2-C histórica para os dois braços disponíveis. Utilizar protocolo interno compatível se aprovado na 5D.2. Evidenciar a ausência do braço exclusivamente local enquanto estiver pendente. |
| R4 | Avaliação histórica global e IPs mistos | V2-C Final e subconjunto misto. Mostrá-los em painéis distintos, com denominadores e FPR. |
| R5 | Inferência, CPU, RAM e tempo de treino | V2-B eficiência, custos 5A e, se autorizada, saída do microbenchmark 5D.2. Colocar fronteira, plataforma e unidade em cada linha. Usar “por medir” para CPU e RSS de inferência quando faltarem. |
| R6 | Evidência por mecanismo | 1B, 2B/2C, 3A/3B/3C, 4A/4B e 5C. Distinguir âmbito, hipótese, métrica e propriedade. |
| R7 | Comportamento integrado e validação | 5C, D0–D2, recusas, máximo de erro/tolerância e custos por camada. Sintético e autorizado. |
| R8 | Compatibilidade, limitações e recomendações | 5A e proposta final IoT. Manter as fronteiras de confiança e implantação explícitas. |
| R9 | Utilidade e orçamento DP | Rascunho restrito. A versão pública pode usar desenho, projeções autorizadas e resultados sintéticos. Qualquer tabela científica real aguarda decisões de divulgação. |

## Figuras essenciais

| ID | Figura | Fonte e prioridade |
| --- | --- | --- |
| F1 | Uma trajetória benigna por arquitetura | Seleção 1A, curva F1 ou BCE. Assinalar dispersão por seed e separar ronda final e seleção. |
| F2 | Uma figura defensiva de privacidade | TV agregada da 3B ou alinhamento de padrões da 3C. Escolher uma no corpo e remeter a outra para anexo se faltar espaço. |
| F3 | Contraste TLS por bloco e efeito de TCP_NODELAY | 5B. Usar `contrastes-emparelhados.pdf` no corpo e a figura das escritas/ opção se necessária para interpretar a causa indeterminada. |
| F4 | Diagrama do protótipo efetivamente integrado | 5C, `arquitetura-integrada.pdf`, adequado também à demonstração. |
| F5 | Arquitetura IoT recomendada | Nova figura vetorial `figures/final-iot-architecture.pdf`. Manter legendas de evidência e implantação. |
| F6 | Curvas DP de utilidade real | Candidatas para versão restrita, dependentes da autorização de saídas e audiência. Sem reprodução no inventário público. |

## Estrutura compacta do relatório

1. **Objetivos e âmbito.** Confrontar proposta e perguntas. Remeter para a revisão sistemática teórica já entregue.
2. **Métodos e dados.** ToN_IoT, representação, partições, GRU/LSTM/Transformer, estratégias de aprendizagem, oráculos, métricas e fronteiras de medição.
3. **Utilidade e eficiência.** Resultados internos emparelháveis, avaliação V2-C histórica, IPs mistos, parâmetros, tempos e recursos.
4. **Segurança e privacidade.** Demonstrar evidência por mecanismo e expor dependências, cenários e limites. Remeter artefactos restritos para o plano de divulgação.
5. **Validação do protótipo.** Uma figura integrada, tabela de conformidade com recusas, oráculo e roteiro curto.
6. **Arquitetura IoT recomendada, discussão e conclusões.** Condições de admissão por camada, limites experimentais e trabalho futuro.

Reservar para anexos ou repositório detalhes de configuração, logs, históricos completos, resultados por seed, matrizes sintéticas extensas e inventário de hashes. O plano deixa o projeto Overleaf intacto.

