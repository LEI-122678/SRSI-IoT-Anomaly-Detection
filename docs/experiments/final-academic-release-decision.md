# Decisão de divulgação académica

**Decisão vigente.** Os agregados v1 estão publicados nos termos do [registo final](final-release-register.md). A proposta anterior abaixo documenta a avaliação prévia à autorização por saída e audiência. O catálogo administrativo lista os ficheiros de origem já existentes. Aprovar os campos e a agregação mínima requer identificar dependências e o canal antes de qualquer exportação. [Catálogo](final-academic-artifact-catalog.csv).

## Grupo A · Fase 3A

A DP-SGD protege uma janela processada sob adjacência, pré-processamento fixo, clipping, amostragem, ruído e implementações estimadas pelo accountant. A sobreposição entre janelas e a origem comum limitam inferências de proteção por evento, dispositivo ou IP. O teto administrativo observado da composição por cliente para os candidatos foi ε de 18,671044 com δ de 10⁻⁶ sob o protocolo auditado. O valor por candidato difere do acumulado. Pós-processamento baseado apenas nas saídas DP consideradas herda a garantia aplicável à composição. Controlos sem ruído, validação real, seleção por BCE, históricos e custos têm dependências que precisam de exame independente. [Plano 3A](phase-3a-academic-release-plan.md) · [Síntese 3](phase-3-summary.md).

| ID e saída mínima | Origem e unidade | Dependências, composição e risco residual |
| --- | --- | --- |
| A01 · protocolo e orçamento | `privacy-summary.csv`, uma linha por configuração arquitetura × sigma. Reportar ε por candidato ou intervalo e δ explícito; declarar composição da divulgação. | Usa accountant RDP dos candidatos, sem depender de métricas de validação, controlos ou resultados históricos. Relatórios detalhados por cliente revelam metadados dispensáveis. Confirmar conjunto cumulativo de candidatos e hipóteses antes de publicar o orçamento. |
| A02 · utilidade final | `endpoint-summary.csv`; 27 candidatos DP e nove controlos sem ruído, média/dispersão amostral e n por arquitetura × sigma no estado final. F1, precision, recall, FPR, accuracy e BCE. | Deriva de treino real e avaliação comum. Os controlos podem ser apresentados como grupo separado. As métricas da validação real e controlos têm risco de exposição adicional. Incluir histórico externo apenas numa análise secundária explicitamente aprovada. |
| A03 · utilidade selecionada | Mesma tabela, estado selecionado por BCE; resumo por arquitetura × sigma. | Acrescenta dependência do histórico de validação para selecionar estados. Auditoria deve aprovar essa dependência separadamente de A02 e incluir candidatos atingidos pela saída. |
| A04 · diferenças emparelhadas | `paired-summary.csv`, diferenças de cada seed em relação ao controlo sem ruído, resumidas por arquitetura × sigma e endpoint. | Depende dos controlos, validação e candidatos; emparelhar por partição, seed e condição. Qualquer contraste adicional com referências históricas requer aprovação separada das fontes. Diferenças podem permitir recompor valores quando combinadas com outras tabelas. |
| A05 · figura de privacidade-utilidade | `epsilon-f1-tradeoff.pdf` com pontos agregados de A01/A02 e dispersão, sem identificadores de cliente. Trajetórias A06 em anexo, se aprovadas. | Herdam as dependências de cada ponto, e o cruzamento de tabelas pode revelar contrastes. A06 usa métricas de validação ao longo de rondas do estado e pode revelar tendência além das tabelas finais. |
| A07 · custos | `cost-summary.csv`, por arquitetura × sigma e fronteira, n e dispersão. | Tempo, memória e execução podem revelar características ou condições de execução. O accountant DP-SGD não cobre automaticamente estes custos. Aprovar o resumo à parte. |

A validação pode incluir insumos de treino, validação e pré-processamento na análise de dependências. Registar, para cada audiência, a união dos resultados anteriores e propostos e os candidatos envolvidos. Recompor a contabilização dos candidatos que suportam as saídas autorizadas com o registo RDP existente, sem executar treino ou nova consulta. Documentar separadamente o risco das saídas dependentes de validação ou controlo. A publicação de múltiplas agregações sobre a mesma saída DP exige análise de dependências conjuntas; deduplicar as mesmas saídas já contabilizadas. Manter as séries por cliente no arquivo.

## Grupo B · Fase 5D.2

Os três braços foram treinados sem garantia DP. A comparação usa 45 treinos locais autónomos, nove centralizados e nove FedAvg reutilizados. As propostas usam apenas agregados. Cada seed tem cinco clientes no braço local. A média macro por métrica usa os clientes com denominador definido e inclui o número definido sobre o total. Calcular dispersão amostral entre seeds, e diferenças em cada seed antes de agregar. A seleção por BCE é secundária e usa a validação interna.

| ID e saída mínima | Origem e unidade | Dependências e risco residual |
| --- | --- | --- |
| B01 · quadro final | `local-and-arm-summary.csv` e `classification-endpoints.csv`. Média, DP amostral, n por arquitetura × estratégia × métrica no fim e denominadores da macro local. | Treinos locais e centralizados reais, FedAvg 1A e validação comum. Agregados pequenos e métricas raramente definidas podem revelar diferenças dos clientes. |
| B02 · quadro selecionado | Mesmas origens por menor BCE, apresentado num quadro distinto e acompanhado de épocas selecionadas apenas agregadas. | Acrescenta historial da validação e seleção independente por cliente. |
| B03 · diferenças | `paired-summary.csv` por arquitetura, par de estratégias, métrica e endpoint. | Inclui diferenças de cada seed no cálculo; `paired-by-seed.csv` permanece para inspeção autorizada local. Cruzamento com B01/B02 deve ser examinado. |
| B04 · custos de treino | `training-costs.csv` como fonte para resumo por braço e fronteira. | Épocas locais e rondas FedAvg têm fronteiras diferentes; a variabilidade dos clientes é informação sensível. Minimizar os tempos e RAM divulgados para o que sustenta o texto. |
| B05–B08 · figuras | F1 das três estratégias e diferenças emparelhadas como essenciais; precision/recall/FPR e variabilidade dos clientes como alternativas de anexo. Usar resumos por arquitetura e endpoint. | Os gráficos herdam as dependências das tabelas. A figura de variabilidade precisa de autorização específica para o nível de detalhe; evitar qualquer identificador de cliente. |

## Audiência, canal e autorização por saída

| Audiência | Canal proposto | Condição para cada ID A01–A07 ou B01–B08 |
| --- | --- | --- |
| Elementos autorizados do grupo | Revisão autenticada nos arquivos locais sob controlo do responsável. | Nomear membros, finalidade, IDs, nível de detalhe e data-limite. Qualquer cópia do agregado exige autorização própria. |
| Docente e avaliadores académicos | Revisão supervisionada ou entrega mínima por canal institucional autenticado, após autorização. | Aprovar destinatários, IDs, campos e dependências, composição A quando aplicável, risco residual, retenção, reencaminhamento e eliminação. Separar relatório principal e anexo controlado. |
| Público geral | O GitHub atual é público. Nesta etapa usa apenas evidência já autorizada para revisão pública ou sintética da lista proposta. | Para cada saída real, exigir decisão explícita independente sobre versão minimizada, licença e política institucional, dependências, composição e efeito de combinação com outros artefactos públicos. |

A decisão deve registar grupo, IDs, versão, unidade e campos aprovados, destinatários, canal, dependências autorizadas, composição cumulativa A, risco residual aceite, retenção e responsável. As exclusões comuns abrangem dados brutos, janelas, índices privados, previsões individuais, gradientes, pesos, checkpoints, hashes de pesos, estados de geradores privados e material criptográfico secreto. Nenhuma saída real foi exportada nesta etapa.

## Decisão do responsável · 1 de dezembro de 2026

A decisão original acima documenta o estado anterior. O responsável autorizou a divulgação académica e pública após verificação de condições e dependências. O [registo por saída A01–A07 e B01–B08](final-release-register.md) fixa a versão, o tratamento, a audiência, o canal, a composição e os riscos residuais. A06 e B07 ficam sob acesso local. As restantes saídas são autorizadas no recorte descrito, incluindo A01 no seu detalhe de protocolo. [Condições e referências do ToN_IoT](final-dataset-terms.md).
