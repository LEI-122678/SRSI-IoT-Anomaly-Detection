# Limitações e validade das conclusões

[← Resultados](README.md) · [Experiência V2-B](../experiments/v2b.md) · [Experiência V2-C](../experiments/v2c.md)

## 1. Sobreposição entre origens na V2-B

A validação V2-B partilhava todos os seus 15 IPs com o treino. A distribuição das etiquetas estava segregada por IP: um baseline que atribuía a classe maioritária de treino a cada IP obtinha F1 perfeito. Os modelos não recebiam o identificador IP diretamente, mas podiam beneficiar de padrões correlacionados com a origem. Por isso, os valores de validação V2-B próximos de 1 não provam generalização para IPs novos.

## 2. Seleção dos IPs reservados na V2-C

Os três IPs da avaliação final foram selecionados deliberadamente após observar distribuições de dados, e não amostrados aleatoriamente. A avaliação é separada do treino e da validação interna, mas **não é uma amostra inteiramente cega nem representativa de todos os ambientes IoT**.

## 3. IP de origem não equivale a dispositivo físico

A partição por `src_ip` testa generalização entre identificadores de origem observados. Tradução de endereços, IPs partilhados, dinâmicos ou outras particularidades da rede impedem concluir que cada IP equivale a um dispositivo independente.

## 4. Janelas temporalmente sobrepostas

As amostras são sequências deslizantes de cinco minutos. Janelas adjacentes partilham observações e não podem ser tratadas como medições estatisticamente independentes. Desvios-padrão entre apenas três seeds refletem variabilidade das execuções, **não** intervalos de confiança para novas redes ou novos IPs.

## 5. Desempenho agregado pode ser enganador

Um dos IPs reservados contém exclusivamente ataques (1 528 janelas). O F1 global da GRU federada é 0,9314, enquanto nos dois IPs com tráfego normal e malicioso é 0,4212. Estes valores não são contraditórios: mudam a composição e a prevalência das classes. Deve apresentar-se também a precisão, o recall, a FPR e as matrizes de confusão por IP.

A FPR é indefinida para IPs sem exemplos normais e não deve ser representada artificialmente como zero.

## 6. Ataques raros e falsos positivos

O IP `.195` contém 28 ataques em 1 581 janelas. Mesmo modelos com recall elevado a nível global podem apresentar precisão muito baixa em origens onde as anomalias são raras. Estes erros são especialmente relevantes para um possível sistema real de alertas.

## 7. Validade temporal e externa

A V2-C testa exclusivamente a separação por IP dentro do período de dados utilizado. **Não demonstra generalização para datas futuras**, redes diferentes, novos tipos de ataque ou sistemas em produção. A experiência V2-B usa divisão temporal, mas tem os fatores de confusão já referidos.

## 8. Segurança e privacidade no FedAvg

FedAvg permite treinar sem centralizar diretamente os exemplos brutos em cada ronda, mas as atualizações do modelo podem revelar informação. A simulação não demonstra, por si só, segurança, confidencialidade, resistência a ataques adversariais ou garantias formais de privacidade.

### 8.1. Limitações da experiência de model poisoning

Foi realizada uma experiência complementar de segurança
com Flower e FedAvg, envolvendo cinco clientes lógicos,
dos quais um adulterou sistematicamente as atualizações
do modelo GRU.

Na ronda 20, o cenário benigno apresentou um F1-score
de 0,8705, enquanto o cenário adversarial apresentou
um F1-score de 0,0000. A taxa de falsos positivos
aumentou de 0,0619 para 0,2575.

A verificação independente do checkpoint malicioso
confirmou que nenhuma das 1 911 janelas de ataque
foi corretamente identificada e que ocorreram
811 falsos positivos.

Estes resultados demonstram uma degradação grave
do desempenho na configuração experimental analisada.
Contudo, devem ser considerados os seguintes limites:

- Foi utilizada apenas a arquitetura GRU.
- A experiência foi executada com a semente 42.
- O ataque envolveu um cliente malicioso entre cinco.
- O fator de adulteração foi fixado em -10.
- O ataque esteve ativo desde a primeira ronda.
- Não foram avaliadas diferentes intensidades de ataque.
- Não foram implementados mecanismos de defesa,
  como agregação robusta ou filtragem de atualizações.
- Os clientes foram simulados, não correspondendo
  a dispositivos IoT físicos.
- Os resultados foram obtidos exclusivamente com dados
  de desenvolvimento e validação interna.

A experiência não permite concluir que todos os
sistemas federados sejam vulneráveis da mesma forma,
nem que qualquer cliente malicioso consiga sempre
comprometer o modelo global.

O ensaio incidiu sobre a integridade da aprendizagem,
não sobre a confidencialidade dos dados. Não foram
realizados testes de membership inference, inversão
de modelos ou proteção criptográfica das atualizações.

Os três IPs reservados para a avaliação final V2-C
não foram utilizados nesta experiência. Assim,
os resultados adversariais não devem ser confundidos
com as métricas das 18 avaliações finais.

Para a configuração, execução e resultados detalhados,
consultar [Demonstração federada e segurança](../federated-security-demo.md).

## 9. Comparação e seleção experimental

As durações finais foram selecionadas por validação interna e congeladas antes da avaliação. As abordagens possuem dinâmicas de otimização distintas (épocas centralizadas vs. rondas federadas), pelo que o estudo compara **configurações experimentais específicas**, e não custos computacionais ou orçamentos de otimização perfeitamente equivalentes.

## 10. Utilização responsável dos resultados

Os resultados reservados já foram consultados e devem permanecer finais. Uma extensão experimental que procure melhorar a precisão ou reduzir falsos positivos exige um **novo conjunto externo ou novo protocolo pré-registado**, sem reutilizar os três IPs reservados para escolher hiperparâmetros.

[← Documentação](../README.md)

## Limitações finais por âmbito

- **Utilidade.** Três seeds dão uma leitura descritiva. Usar a validação interna para selecionar a primeira menor BCE torna a leitura selecionada dependente da própria validação. Adam mantém estado no treino local/centralizado e reinicia por cliente/ronda FedAvg. A macro local agrega métricas definidas de clientes heterogéneos aninhados na seed. A avaliação reservada histórica incluiu um IP só com ataques e não houve teste prospetivo independente adicional. [5D.2](../experiments/phase-5d2-learning-strategies-evaluation.md)
- **Privacidade.** A adjacência DP refere-se a uma janela processada de treino sob as hipóteses do protocolo. A sobreposição de janelas impede transferir a interpretação para eventos originais, IP ou dispositivo. A composição cobre os candidatos contabilizados. Controlos sem ruído, validação real, seleção e custos têm dependências próprias. Os indicadores 3B/3C usam dados artificiais para estudar pertença e resposta a padrões. Ataques completos a exemplos reais ficaram por avaliar. [Fase 3](../experiments/phase-3-summary.md) · [Divulgação](../experiments/final-release-register.md)
- **Integridade e robustez.** Conformidade estrutural verifica um contrato. Mediana e média aparada foram avaliadas em configurações benignas e casos artificiais específicos. A resposta observada a extremos depende de pesos, heterogeneidade e número de clientes. [Fase 2](../experiments/phase-2-summary.md)
- **Comunicações e integração.** A coorte Windows 4A sofreu interrupções. O contraste TLS respondeu a `TCP_NODELAY` na bancada 5B, com causa específica indeterminada na pilha TCP. O protótipo 5C usa loopback WSL2 e indisponibilidade programada. Conluio, adversários ativos, administrador do anfitrião, retoma persistente e implantação física distribuída ficaram por avaliar. DP-SGD e agregação robusta continuam fora do protótipo integrado. [Fase 4](../experiments/phase-4-summary.md) · [Latência 5B](../experiments/phase-5b-latency-diagnosis-results.md) · [5C](../experiments/phase-5c-integrated-demonstration-results.md)
- **Eficiência.** O RSS é memória residente do processo Python/PyTorch e inclui o runtime. A granularidade da medição de CPU limita a leitura de execuções curtas. A topologia IoT é uma proposta e os orçamentos têm de ser confirmados no dispositivo-alvo. [Benchmark 5D.2](../experiments/phase-5d2-inference-efficiency-evaluation.md) · [Proposta IoT](../experiments/final-iot-architecture-proposal.md).
