# Fase 5D.2 · Proposta de avaliação mínima

**Estado.** Proposta sem execução autorizada. As duas avaliações abaixo preenchem objetivos explícitos da proposta. Rever o âmbito antes de executar qualquer uma, manter a distinção entre avaliação interna e teste reservado e congelar as configurações. [Configuração proposta](../../configs/phase_5d2_minimal_plan.json).

## Essencial · três estratégias de aprendizagem

**Lacuna.** Ausência de uma referência exclusivamente local comparável. Há comparações V2-C antigas de centralizado e federado e nove referências 1A controladas. O centralizado da V2-C Final usa outra partição e uma época. O centralizado interno histórico usa o seu protocolo de duração e seleção. É evidência contextual para este desenho. Para uma comparação direta a três braços, ficam previstos nove centralizados novos sob o horizonte comum.

**Desenho.** Reutilizar, sem alterar, as cinco partições de treino da V2-C interna (15 951 janelas, 30 IPs) e a validação interna comum (5 060 janelas, sete IPs). Usar GRU, LSTM e Transformer para as seeds 42, 123 e 2026. Para cada par arquitetura–seed, treinar cinco modelos independentes, cada um sobre uma única partição, sem partilhar estados ou previsões entre clientes. O centralizado usa a união das mesmas cinco partições. O comparador federado usa os nove resultados 1A já arquivados. Estão previstos **45 modelos locais + 9 centralizados** e **9 FedAvg reutilizados**. A política de autorização pode aprovar apenas os 45 locais. Nesse caso, o centralizado histórico conserva a qualificação contextual, sem alegação de uma comparação controlada a três braços.

**Orçamento e seleção.** Uma CPU e uma thread PyTorch no ambiente Windows histórico, mesmos construtores, inicialização por arquitetura/seed verificável, batch 32, Adam a 0,001, clipping por norma 1, BCE com logits, 20 passagens por partição própria no local, 20 épocas pela união no centralizado e 20 rondas de uma época por cliente no FedAvg. A contagem de exposições a cada janela de treino é equiparável. O número de passos, lote residual, trajetória do otimizador e ponto de sincronização podem diferir. Registar passos, exposições e fronteiras para interpretar essas diferenças. Usar seed para inicialização e registar a derivação da ordem dos batches. Não carregar pesos históricos para inicializar. A época/ronda 20 é primária. A primeira menor BCE das épocas/rondas 1–20 é secundária e o estado escolhido por validação pode ocorrer em pontos diferentes.

**Avaliação e consolidação.** Na mesma validação interna comum, medir F1, precision, recall, FPR, accuracy e BCE com limiar 0,5 e contagens de confusão. Guardar denominadores nulos como indefinidos. Medir tempo de treino separado da avaliação, arranque e persistência. Publicar métricas por cliente, macro média dos cinco clientes por seed e diferenças por arquitetura e seed perante os dois braços globais. O cliente é unidade aninhada dentro de cada seed. Não juntar matrizes de confusão de cinco modelos avaliados nas mesmas janelas como se fossem novos exemplos. Não fazer ensemble ou adaptar o limiar. Reportar média e desvio-padrão amostral das três diferenças de seeds e identificar a avaliação no conjunto usado para seleção de estados.

**Dimensão e prazo.** As nove referências 1A demoraram cerca de 19,6–20,1 s por GRU, 16,7–16,8 s por LSTM e 33,4–34,3 s por Transformer. O treino local proposto tem 900 épocas por cliente no total, o mesmo número de sessões de treino local da matriz 1A. O tempo inclui mais validações individuais. Os nove centralizados acrescentam até 180 épocas pela união. Aproximar **8–20 min** de CPU numa execução sequencial de referência, com incerteza de avaliação, hardware e arranque. A estimativa usa as durações 1A e o custo por época histórica de V2-C como ordem de grandeza. Não constitui medição dos novos braços.

**Dependências e autorização.** Aprovar novo treino e avaliação exclusivamente interna com dados reais, política de outputs, ambiente, adaptador do runner e partições verificadas por manifesto. A reutilização exige identidade de contrato, seed, partições, horizonte, limiar e métricas. Se falhar uma dessas verificações, reportar a diferença e reclassificar previamente a comparação. Excluir os três IPs reservados. Não integrar DP nem tratar os outputs como privados por defeito.

**Conclusão.** Completar as 45/45 execuções locais e, se aprovado o desenho controlado, 9/9 centralizadas. Validar todas as rondas, métricas e denominadores e emparelhar os nove FedAvg com os IDs arquivados. Quaisquer falhas ficam registadas. A decisão de retoma requer diagnóstico.

## Essencial · eficiência de inferência artificial

**Lacuna.** O histórico V2-B mede throughput e tempo amortizado por janela em lote 32. Faltam latência por lote, latência com batch unitário, RAM e tempo/utilização efetiva de CPU. A proposta mantém os contratos das três arquiteturas e usa modelos inicializados em memória sem carregar checkpoints. Comportamento de execução e recursos podem ser comparados sob uma carga fixa. O benchmark não mede utilidade de classificação.

**Desenho.** Um único CPU e uma plataforma registados, com uma thread numérica e interop fixos, execução sequencial, sem GPU. Usar construtores GRU/LSTM/Transformer do contrato histórico, dimensão oculta 32 e entradas float32 artificiais determinísticas com forma `batch × 5 × 6`. Avaliar lotes 1 e 32. Fazer três processos independentes por célula, total **18 processos**, ordem fixada antes da execução, dez lotes de aquecimento e 100 medidos por processo sob modo de avaliação e `inference_mode`. A alocação da entrada, o arranque e a inicialização ficam separados da fronteira de forward.

**Métricas.** Por processo, mediana e p95 de latência por lote, throughput janelas/s e tempo total. Registar segundos de CPU do processo e utilização equivalente a um núcleo como `100 × Δ CPU / Δ parede` na mesma janela. Registar RSS antes da carga e após carregar o modelo, e máximo durante o processo com método amostral explicitado ou pico do SO com fronteira própria. Distinguir memória dos parâmetros, RSS absoluto e incremento. Medir parâmetros treináveis e tamanho teórico float32. Apresentar média e dispersão entre as três repetições, preservando a unidade do processo.

**Custo e dependências.** Prevê-se **1–5 min**, dominados pelo arranque de 18 processos. A ordem de grandeza do forward decorre dos 0,051–0,105 s por passagem em lote na V2-B, com plataforma, entradas, batch e instrumentação diferentes. Registar o hardware efetivo, SO, versões PyTorch, afinidade disponível, threads e carga de fundo. Aprovar a execução sintética no ambiente definido. Manter as medições num diretório novo. O limite proposto é 10 min antes de suspender para diagnóstico.

**Conclusão.** 18 resultados válidos com fronteiras de wall time, CPU e RSS claras, denominadores verificáveis e bundle leve. O relatório deve apresentar esta evidência como custo arquitetural de referência, com distinção da medição histórica e da viabilidade física.

## Recomendadas, se houver tempo

- Verificar a proveniência e as condições de reprodução dos dois estudos com os manifestos e os outputs já criados. É uma revisão documental, sem repetir sessões.
- Acrescentar ao relatório um quadro conceptual de orçamentos por camada, preenchido apenas se houver limites reais do dispositivo ou requisitos fornecidos. Indicar explicitamente cenários emulados quando usados. A proposta de implantação permanece condicionada à medição física.

## Dispensáveis para a entrega

Nova avaliação dos IPs reservados, novas campanhas de poisoning, interceção ou inferência ofensiva, novas matrizes TLS/SecAgg+, nova contabilidade sobre dados reais, integração de DP/mediana/média aparada em SecAgg+ e implantação física Edge/Gateway/Cloud. A 2C já fornece uma bateria defensiva de contribuições artificiais com referências matemáticas conhecidas. A inscrição de um novo cenário exigiria uma lacuna concreta que a bateria atual não cubra. Nenhum destes ensaios é condição para relatar honestamente o âmbito alcançado.

