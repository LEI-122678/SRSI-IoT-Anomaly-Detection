# Fase 5 · Proposta de avaliação integrada e síntese final

**Estado: proposta sujeita a revisão.** Esta fase começa pela definição dos critérios e pela revisão dos inventários. Uma nova execução com dados reais ou uma avaliação dos IPs reservados exige decisão explícita anterior à execução.

## Utilidade e resultados de referência

Construir uma seleção rastreável de resultados já autorizados sobre GRU, LSTM e Transformer. Registar partição, janela, limiar de decisão, arquitetura, seed e condição. Usar métricas compatíveis com o desenho, incluindo F1, precision, recall, FPR, acurácia e BCE. Assinalar avaliação interna e avaliação final histórica V2-C. Registar ronda final e checkpoint selecionado em campos distintos. A investigação sintética de segurança tem objetivos e denominadores próprios. Conservar a distinção entre utilidade dos modelos e correção dos agregados.

## Custos e fronteiras de medição

- Inventariar arranque, preparação, treino quando já observado, validação, serialização, criptografia, agregação e encerramento. Para cada valor, guardar ambiente, unidade, camada, janela temporal, carga, concorrência, número de repetições, denominador e incerteza descritiva.
- Manter Windows e WSL2 como coortes distintas. Os resultados de 4A.2R2 medem fluxo TCP em loopback. Os de 4B medem protobuf em IPC. Comparar apenas fronteiras equivalentes ou apresentar os valores lado a lado com as respetivas definições.
- Usar comparação emparelhada onde as condições partilhem arquitetura, seed e carga. Preparar um quadro de custos observados por mecanismo. Uma demonstração integrada precisa de medidas próprias para sobreposição, interação entre etapas e tempo total.

## Diferença de latência TLS

Conduzir, após revisão do plano, um ensaio sintético em WSL2 com tamanho e segmentação lógica da mensagem, número de registos TLS e concorrência pré-definidos. Medir ligação, handshake, receção do frame e confirmação em cada extremo, com comparações de diferenças locais ao relógio. Se for aprovada instrumentação adicional da pilha TCP, usar apenas loopback e recolher exclusivamente metadados autorizados. Usar cargas artificiais equivalentes para testar separadamente hipóteses sobre buffers, coalescência, segmentação e ACK. Manter a atribuição de causa condicionada aos resultados.

## Demonstração sintética integrada

Avaliar, primeiro no desenho, identidade autenticada, mensagens assinadas, validação de estrutura pública e SecAgg+ com FedAvg ponderado. Fixar registo de identidades, sessão, limiar e política de abandono, conjuntos elegíveis, representação, oráculo e regra de divulgação. Uma variante DP exige revisão da unidade, clipping, ponto de introdução de ruído, participação, visão do servidor e composição. Usar exclusivamente entradas artificiais sem pesos aprendidos. A mediana coordenada e a média aparada permanecem em avaliação separada enquanto só estiver disponível uma soma segura.

## Inventário para o relatório final

- Protocolos e versões. Incluir matrizes previstas, seeds públicas, população, limites, configuração e manifestos.
- Resultados por execução e agregados. Incluir medidas de utilidade autorizadas, resultados sintéticos, controles de conformidade, distribuição por repetições e comparações emparelhadas.
- Custo observado e limites. Incluir IPC, TCP, memória, falhas, exclusões de aquecimento, condições da plataforma e critérios de medição.
- Artefactos externos permitidos. Incluir documentação, dados sintéticos e versões minimizadas autorizadas. Registar dependências de candidatos DP, controlos, validação e histórico antes de qualquer proposta de divulgação.
- Decisões científicas. Conservar a rastreabilidade entre evidência, objetivos cumpridos, objetivos parciais e testes que ficaram por realizar.

## Decisões pendentes

- **V2-C e IPs reservados.** Preservar a avaliação final histórica. Uma nova consulta aos IPs reservados requer protocolo aprovado previamente, uso justificado, critérios fixos, política de resultados e comparação com o histórico. Esta proposta mantém essa decisão pendente.
- **Dados reais e privacidade.** Qualquer novo treino, inferência ou avaliação com dados reais exige autorização e revisão do orçamento e da composição. A demonstração proposta é sintética.
- **Divulgação académica.** A definição de destinatário, acesso autenticado do professor, dependências, retenção e composição continua sujeita a aprovação explícita do responsável e, quando aplicável, da instituição. [Plano académico](phase-3a-academic-release-plan.md).
- **Sequência.** Rever e aprovar o desenho antes das execuções. A avaliação Windows histórica conserva o seu estatuto parcial e a matriz científica WSL2 o seu âmbito local. [Síntese da Fase 4](phase-4-summary.md).
