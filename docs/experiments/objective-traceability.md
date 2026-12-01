# Rastreabilidade dos objetivos científicos

A matriz cruza os objetivos registados no pedido de auditoria inicial com a documentação disponível no repositório, em especial a metodologia, os resultados, as limitações e os protocolos das fases 1A e 1B. A proposta formal e a revisão sistemática integral não foram localizadas na árvore do projeto. Assim, a redação dos objetivos é uma reconstrução documentada e deve ser conferida com esses textos quando estiverem disponíveis.

| Objetivo original | Componente implementada | Evidência experimental | Limitações | Componente ainda necessária |
|---|---|---|---|---|
| Robustez das atualizações federadas | Matriz benigna emparelhável, comparador, piloto de atrasos e validador estrutural independente | Fase 1B.2 detetou 12/12 incumprimentos e aceitou 21/21 contribuições conformes no conjunto sintético | Casos fixos de conformidade e modelo de ensaio local. Uma contribuição atípica conforme é elegível | Validar a integração num contrato autenticado e estudar a robustez além da validação benigna interna e dos cenários sintéticos já avaliados |
| Demonstração histórica de Model Poisoning | Demonstração Flower/Ray com GRU e verificação do checkpoint final | Validação interna histórica na ronda 20 com F1 benigno de 0,8705 e F1 adversarial de 0,0000 | Um modelo, uma seed e um cenário. Backend e desenho distintos da matriz 1A | Enquadrar o ensaio como evidência histórica. Generalizações exigem desenho controlado independente |
| Agregação robusta | FedAvg, mediana por coordenada e média aparada com validação e quórum | Fase 2A verificou a matemática. Fase 2B completou 18 candidatos emparelhados em condições benignas, com 360 rondas e 1 800 treinos locais aceites. A Fase 2C comparou a sensibilidade a dispersão, ponderação, valores atípicos, ordem e quórum em tensores sintéticos | A operação e a ponderação mudam em conjunto. Validação interna e três seeds. A tolerância bizantina fica por avaliar | Avaliar integração com autenticação e condições mais representativas. A evidência atual cobre correção, utilidade interna e sensibilidade sintética |
| Differential Privacy | DP-SGD Opacus com amostragem Poisson, clipping por amostra, RNG seguro e accountant RDP por cliente, integrado em FedAvg | A Fase 3A.2b completou e auditou 36 execuções na V2-C interna, incluindo 27 mecanismos DP sob o teto experimental de composição. | Garantia condicional a uma janela processada. As três seeds sustentam análise descritiva. Os controlos e a exposição histórica ficam fora da garantia. | Auditar qualquer futura divulgação, incluindo composição e privacidade da validação. A proteção de ponta a ponta e a generalização para IPs reservados ficam por demonstrar. |
| Membership Inference | Protocolo defensivo, métricas agregadas e referência aleatória em grupos artificiais | A Fase 3B concluiu 30 execuções e mediu TV agregada de perdas, generalização e utilidade | A evidência é sintética e black-box. Nenhum mecanismo classifica pertença de participantes reais | Manter a distinção entre avaliação agregada e garantia matemática. Uma avaliação real exigiria autorização e protocolo próprios |
| Model Inversion | Avaliação defensiva de resposta agregada a padrões públicos artificiais | A Fase 3C concluiu 15 execuções GRU com controlo e dois níveis DP, três eixos conhecidos e referências matemáticas independentes | Evidência sintética black-box sobre padrões e características agregadas. Reconstrução individual, inversão de dados reais e acesso a representações internas mantêm-se por avaliar | Manter a distinção entre sensibilidade a padrões, recuperação individual e garantia DP |
| Segurança das comunicações e assinaturas | TCP com mTLS 1.3, X.509, Ed25519, aceitação atómica e validação 1B | 4A.1 confirmou 29 casos sintéticos. 4A.2R2 completou 27 sessões, 540 rondas e 2 700 contribuições em loopback WSL2 | O servidor termina TLS e vê os vetores. A estabilidade Windows, a retoma persistente e o transporte interno do Flower ficam por avaliar | Avaliar a diferença de latência TLS e uma integração sintética sob protocolo revisto |
| Agregação segura | Flower SecAgg+ 1.44.0 com cinco clientes, limiar 3 e auditor separado | 4B.1 validou conformidade e 4B.2 concluiu 54 sessões, com 27 comparações emparelhadas de correção, disponibilidade e custos em IPC | Garantias condicionais. Colusão, adversários ativos e integração de TLS, DP e agregação robusta ficam por avaliar | Rever a evidência local da Fase 4 e definir a avaliação integrada |
| Custos computacionais e de comunicação | Tempos, parâmetros, RSS, volume lógico e codificação de tensores | Matriz 1A, piloto 1B.1, baterias 1B.2 e 2A e instrumentação por etapa da matriz benigna 2B e medições sintéticas da Fase 2C | RSS partilhado. Custos de codificação e fronteiras de medição diferem. O volume exclui transporte real | Repetições com carga controlada, medição por processo e instrumentação de transporte |
| Arquitetura IoT segura e eventual V2-D | Desenho experimental e documentação de fronteiras | V2-C Final avaliada e Fase 1A preservada | A simulação fica no domínio do protótipo local | Especificar a arquitetura de segurança. Justificar uma V2-D apenas se uma nova pergunta exigir protocolo próprio |

[Metodologia](../methodology.md) · [Demonstração histórica](../federated-security-demo.md) · [Limitações](../results/limitations.md) · [Matriz 1A](phase-1a-baselines.md) · [Auditoria 1B.1](phase-1b-audit.md) · [Bateria de integridade 1B.2](phase-1b-integrity.md) · [Validação matemática 2A](phase-2a-aggregation-validation.md) · [Utilidade benigna 2B](phase-2b-aggregation-utility.md) · [Sensibilidade sintética 2C](phase-2c-aggregation-robustness.md) · [Síntese da Fase 2](phase-2-summary.md) · [Validação sintética de Differential Privacy](phase-3a1-privacy-validation.md) · [Piloto federado DP](phase-3a2a-federated-privacy-pilot.md) · [Matriz de privacidade e utilidade](phase-3a2b-privacy-utility.md) · [Avaliação defensiva de pertença](phase-3b-membership-privacy-evaluation.md) · [Exposição de padrões sintéticos](phase-3c-reconstruction-privacy-evaluation.md)

A robustez das atualizações, a agregação robusta, os custos e a arquitetura IoT segura continuam parcialmente cumpridos. A avaliação é local e separa conformidade estrutural, utilidade benigna e sensibilidade matemática. A segurança autenticada das comunicações e as assinaturas têm evidência local na [Fase 4A.1](phase-4a1-communication-validation.md). A [Fase 4A.2R2](phase-4a2r2-communication-stability.md) completou a matriz WSL2 e preservou separadamente a matriz Windows parcial e as interrupções. A [Fase 4B.1](phase-4b1-secure-aggregation-validation.md) validou a agregação segura em casos sintéticos com processos separados. A [Fase 4B.2](phase-4b2-secure-aggregation-evaluation.md) comparou esse workflow com FedAvg em 27 pares, com correspondência dos contribuintes, correção ponderada e custos de IPC separados da comunicação TCP. A avaliação conceptual de Model Inversion tem evidência parcial sobre a resposta a padrões artificiais conhecidos. A avaliação defensiva de pertença tem evidência sintética agregada, sem avaliação real. A Differential Privacy está parcialmente cumprida. A matriz de validação interna foi concluída e auditada. A proteção de ponta a ponta e a divulgação pública permanecem em aberto.

A [síntese da Fase 3](phase-3-summary.md) fecha o âmbito experimental. A proteção por dispositivo ou cliente, a validação de ponta a ponta e a divulgação académica dos resultados reais permanecem pendentes.

[Síntese da Fase 4](phase-4-summary.md) · [Compatibilidade dos mecanismos](security-mechanism-compatibility.md) · [Proposta da Fase 5](phase-5-evaluation-plan.md).


## Confronto documental na Fase 5A

As cópias locais do planeamento da proposta e revisão em Parsifal incluem PICOC, seis perguntas, critérios de seleção e de qualidade, e campos de extração. Identificam eficácia, custo, topologia edge/gateway/cloud, riscos de privacidade e segurança, plataformas estudadas e evolução bibliográfica. Há um rascunho do resumo com a seleção de 21 estudos e existem exportações de screening e extração. A versão final integral, a síntese comparativa aprovada dos 21 estudos e a versão institucional assinada da proposta continuam por confirmar.

A folha local «Critérios de avaliação projeto teórico e prático» distingue relatório, comparação do estado da arte, documentação no repositório, formulação matemática, tabelas, figuras, referências e formatação, de implementação, testes, comparações, validação do protótipo e relatório/vídeo da prática. O guião local para apresentação descreve a execução histórica e tem estatuto de material de estudo. O plano experimental original aprovado, as instruções específicas do docente para este projeto, o âmbito pretendido para a validação e a eventual entrega do vídeo carecem de confirmação.

A evidência existente cobre eficácia observada destas três arquiteturas, custo local e propriedades isoladas. Implantação edge/gateway/cloud, distribuição das plataformas na literatura e evolução por ano e base exigem a revisão bibliográfica final. A validação distribuída e a demonstração integrada ficam por avaliar. A apreciação formal dos critérios compete ao docente.

Questões pendentes

- Qual é a versão de referência da proposta, das perguntas, da síntese bibliográfica e do plano experimental inicial?
- Qual é o âmbito de validação do protótipo e quais são as condições de aceitação da demonstração?
- Que elementos do vídeo, do relatório e do repositório devem ser submetidos?
- Que autorização se aplica aos resultados restritos da Fase 3A e à eventual avaliação reservada?

[Síntese global 5A](phase-5a-global-evidence-consolidation.md) · [Comparabilidade](phase-5a-comparability-matrix.md) · [Artefactos para o relatório](phase-5a-report-artifact-inventory.md).


## Diagnóstico complementar na Fase 5B

Em loopback WSL2, a matriz sintética 5B reproduziu o contraste de latência mTLS entre os payloads de 15 492 B e de 36 100 B em todos os cinco blocos. `TCP_NODELAY` aplicado aos dois endpoints reduziu o contraste e a duração de receção nas duas condições de escrita. A fronteira de escrita isolada ficou abaixo do critério. A temporização de segmentos e ACK não foi medida, pelo que o mecanismo causal continua indeterminado. O objetivo de desempenho de comunicação permanece parcial no âmbito distribuído. A matriz 4A, a fiabilidade no Windows e as medições de integração mantêm fronteiras próprias. [Resultados da Fase 5B](phase-5b-latency-diagnosis-results.md).


## Integração funcional na Fase 5C

O adaptador experimental do Flower 1.44.0 transportou os protobuf oficiais SecAgg+ sobre mTLS 1.3, com autenticação Ed25519 dos envelopes e validação de sessão, ronda, etapa, identidade e metadados públicos. As nove sessões sintéticas em loopback confirmaram o FedAvg ponderado perante o oráculo separado. Duas recusas abaixo do limiar conservaram o estado e não libertaram agregado. A evidência cobre o workflow integrado e a disponibilidade programada. A camada de rede oficial Flower, a implantação distribuída, a resistência a conluio e a combinação com DP ou agregação robusta permanecem por avaliar. [Resultados da Fase 5C](phase-5c-integrated-demonstration-results.md) · [Inventário académico preliminar](phase-5c-academic-evidence-inventory.md).


## Auditoria da proposta na Fase 5D.1

A proposta exige comparar aprendizagem exclusivamente local, centralizada e federada, medir latência de inferência, RAM, CPU e tempo, e enquadrar a viabilidade Edge, Gateway e Cloud. A [auditoria académica](phase-5d-academic-objective-audit.md) identificou a ausência de uma baseline exclusivamente local comparável e a cobertura parcial de inferência. O [plano mínimo](phase-5d2-minimal-evaluation-plan.md) especifica duas avaliações sujeitas a autorização. A [arquitetura final](final-iot-architecture-proposal.md) distingue a implantação futura da evidência de protótipo local. Recomenda-se preservar a avaliação V2-C histórica, incluindo os resultados separados dos dois IPs mistos. A visibilidade pública verificada no GitHub diverge da proposta de repositório privado e fica para decisão do responsável. [Inventário do relatório](phase-5d1-report-inventory.md).

## Encerramento experimental na Fase 5D.2

As 45 execuções exclusivamente locais e as nove centralizadas completaram a comparação interna com as nove referências FedAvg 1A preservadas. A época/ronda 20 é primária, a seleção por BCE é secundária e a seed é a unidade do emparelhamento. Os novos resultados reais e os respetivos checkpoints permanecem sob acesso local restrito e não privado. Os 18 processos de inferência artificial acrescentam latência por lote, throughput, CPU e RSS na bancada Windows. O âmbito de implantação Edge, Gateway ou Cloud permanece conceptual. A V2-C reservada e os mecanismos DP originais ficaram preservados. [Aprendizagem](phase-5d2-learning-strategies-evaluation.md) · [Inferência](phase-5d2-inference-efficiency-evaluation.md) · [Auditoria, comparabilidade e inventário suplementares](phase-5d2-academic-closeout.md).

## Encerramento académico

A [matriz final](final-academic-objective-matrix.md) atualiza os objetivos da proposta original com a evidência 5D.2. O [plano de divulgação](final-academic-release-decision.md) regista as decisões pendentes por audiência.

## Divulgação científica · versão 1

A [decisão por saída](final-release-register.md) liga os objetivos da [matriz final](final-academic-objective-matrix.md) aos agregados verificáveis da 3A e 5D.2, com limites de dependência e de audiência.

## Atualização final das fontes académicas

A revisão inicial acima registou as fontes que ainda faltavam nessa data. A auditoria académica posterior teve acesso à proposta institucional original preenchida, à revisão sistemática de 21 estudos, ao relatório teórico de 71 páginas, ao relatório prático anterior e aos critérios oficiais. Estas fontes foram disponibilizadas para a revisão; esta página apenas regista o seu âmbito.

A entrega é a 7 de dezembro de 2026, sem limite formal de páginas. O vídeo dura até 15 minutos e inclui os cinco elementos. Não foi comunicado feedback adicional do professor. A [matriz final dos 24 objetivos](final-academic-objective-matrix.md) incorpora a evidência 5D.2, e o [registo de divulgação](final-release-register.md) fixa as saídas autorizadas.
