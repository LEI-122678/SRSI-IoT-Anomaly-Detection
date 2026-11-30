# Fase 1B · Protocolo proposto de robustez emparelhada

## Objetivo e âmbito

Quantificar a sensibilidade de GRU, LSTM e Transformer a condições sintéticas de qualidade das atualizações em simulação federada local. A variável de interesse é a diferença face à referência benigna emparelhada. Esta etapa prepara um comparador de resultados concluídos. A Fase 1B.1 fixa um controlo benigno GRU seed 42 e um piloto de atrasos de arranque em simulação local com a mesma arquitetura, seed e 20 rondas. A matriz completa fica fora desta etapa.

O modelo de ameaça conceptual assume que atualizações de um participante lógico podem ser anómalas e que o servidor agrega as contribuições recebidas. A anomalia pode ter origem em falhas ou em comportamento intencional. Os dados, o servidor, o esquema de partições e os restantes componentes são fixos. O âmbito abrange apenas a simulação CPU em processo único. Serviços externos, clientes reais e o transporte distribuído ficam fora do desenho.

## Hipóteses e matriz proposta

- **Hipótese de referência.** Com o mesmo modelo, estado inicial, dados, partições e configuração, as métricas na ronda zero devem coincidir.
- **Hipótese de sensibilidade.** Uma condição sintética pode alterar a trajetória da BCE, do F1, do recall, da accuracy ou da FPR face à referência na mesma ronda. A direção e o tamanho das diferenças são resultados empíricos.
- **Hipótese de variabilidade.** A magnitude da diferença pode depender da arquitetura, da seed e do momento da observação. O estudo descreve a dispersão observada nas três seeds.

A referência B0 reúne as nove execuções da Fase 1A. Para cada condição sintética cujo protocolo seja aprovado, a matriz proposta contém nove pares, cruzando GRU, LSTM e Transformer com as seeds 42, 123 e 2026. A unidade de análise é o par arquitetura–seed e, na trajetória, a observação emparelhada por ronda. Cada par fixa o treino interno e a validação interna V2-C, as cinco partições, 20 rondas, uma época local, batch 32, Adam a 0,001, clipping a 1,0, BCE com logits, FedAvg, CPU, uma thread e limiar 0,5. Os três IPs reservados ficam fora deste protocolo.

A variável independente é a identidade da condição sintética, com arquitetura, seed e ronda como fatores de comparação. As variáveis dependentes são BCE, F1, recall, FPR, accuracy, tempo total e bytes dos tensores serializados em cada direção. Mantêm-se o horizonte e o critério de seleção registados na Fase 1A.

## Condições fixadas antes da execução

As condições constam de [phase_1b_conditions.json](../../configs/phase_1b_conditions.json). A referência B0 é a GRU seed 42 arquivada. O controlo benigno percorre o mesmo runner do piloto, com zero eventos de arranque. O piloto usa apenas `transient-startup-failure`. Cinco dos 100 arranques lógicos incluem uma chamada `sleep` de 25 ms antes da única execução normal do treino local. Os cinco clientes contribuem em todas as rondas. O campo `attempts=2` é uma contagem lógica do cenário de indisponibilidade. Uma tentativa real de execução ou uma retoma após falha precisaria de ser observada à parte.

A condição `startup-latency` define uma perturbação não direcionada no tempo de arranque, de 10 ms em 20 posições, sem indisponibilidade. Foi fixada no mesmo ficheiro para permitir testes de configuração, sem integrar o piloto. Ambas as condições usam uma sequência pseudoaleatória independente de seed de treino, com seed de agenda 1030. As posições são amostradas sem reposição entre os pares ronda–cliente e são independentes da classe, das métricas e dos dados. Nenhuma condição altera os tensores, a ordem de agregação ou o protocolo de aprendizagem. Estas condições medem atrasos de arranque programados. Recuperação efetiva de uma falha, ausência de uma contribuição, integridade das atualizações e transporte real ficam fora do piloto.

O protocolo foi registado antes do controlo e do piloto. As condições, os parâmetros fixos e a escolha do piloto são independentes dos resultados observados.

## Comparação e critérios de validade

O comparador usa um run ID benigno explícito e verifica a sua presença no [manifesto da Fase 1A](../../results/security/baseline-matrix-v1/baseline_manifest.json). Cada entrada candidata tem de conter os sete artefactos do formato experimental e uma declaração adicional no respetivo `manifest.json`:

- `comparison.schema_version` com o valor `1`.
- `comparison.baseline_run_id` com o ID explícito do run benigno.
- `comparison.baseline_manifest_sha256` com o hash do manifesto individual desse run.
- `comparison.condition_id` com um identificador curto em minúsculas, com letras ASCII, dígitos, hífen ou sublinhado.
- `comparison.condition_protocol_sha256` com o SHA-256 do protocolo próprio da condição aprovada.

O contrato exige a mesma arquitetura, seed, hash da inicialização, configuração efetiva, número e sequência de rondas 0–20, limiar, hashes de dados e partições, ambiente, protocolo de treino e código comum. A condição pode identificar código próprio adicional. São rejeitados IDs já arquivados, pares duplicados, declarações de condição inconsistentes e discrepâncias na ronda zero. O comparador requer resultados completos, métricas finitas e coerentes com as matrizes de confusão, seleção coerente, hashes verificados e carregamento estrito dos checkpoints. Nos perfis de arranque, o comparador exige `condition.json` e `condition_events.csv` e valida os SHA-256, a identidade, a configuração, a agenda, a unicidade dos eventos e a contagem do relatório. Os artefactos da Fase 1B.1 continuam a usar o esquema histórico. O runner passa a declarar o esquema de artefactos 2 em execuções futuras, com caminho relativo e SHA-256 da configuração de origem, e uma cópia em `condition_source.json`. O comparador verifica a cópia e a sua correspondência com o perfil efetivo. A declaração de condição continua a documentar um cenário de simulação.

Cada comparação cria um diretório novo em `results/security/paired-…`, com um manifesto e três CSV. O manifesto liga os pares aos hashes dos artefactos. As entradas ficam em leitura. O comparador verifica resultados concluídos e não inicia treino.

Os motivos de exclusão são técnicos. Incluem artefactos em falta ou corrompidos, métricas não finitas, protocolo incompatível, diferenças determinísticas materiais no controlo, execução incompleta ou eventos que não correspondam à agenda fixa. Um desempenho reduzido permanece um resultado válido. Para o controlo benigno, comparar o histórico completo, os estados inicial, selecionado e final e a configuração. Tempo, RSS, UUID e timestamps ficam fora da equivalência determinística.

## Métricas e agregação

Para cada métrica, a diferença assinada é Δ = candidato − referência e a magnitude absoluta é |Δ|.

- Para F1, recall, FPR e accuracy em escala 0–1, multiplicar Δ por 100 para obter **pontos percentuais**. São guardados o valor de cada execução, a diferença assinada e a magnitude absoluta.
- Para BCE, calcular a diferença na escala original. Uma diferença positiva indica maior perda. Para FPR, uma diferença positiva indica mais falsos positivos em proporção.
- Para tempo total e volume serializado, calcular as diferenças em segundos e em bytes, separando o envio da receção do ponto de vista do servidor.
- A variabilidade é descrita por condição, arquitetura, modalidade e métrica. Reportar média assinada, média da magnitude, mínimos e máximos de Δ, número de seeds e desvios-padrão amostrais com denominador n − 1. Com uma seed, o desvio-padrão fica ausente.

A **comparação primária** é a ronda 20 emparelhada. A **análise complementar** acompanha todas as rondas 0–20. A **comparação secundária** usa os checkpoints selecionados independentemente, com a primeira ronda de treino de menor BCE para cada execução. As duas rondas selecionadas são identificadas no CSV. Cada modalidade mantém agregação separada. Na futura matriz de três seeds, usar sempre o desvio-padrão amostral.

Hipótese do piloto de atraso. Com todas as contribuições recebidas na ordem habitual, a espera anterior ao único treino local deve preservar as métricas e os estados do modelo sob determinismo. A espera pertence ao tempo da ronda e ao tempo total. Uma execução por condição fornece uma diferença de tempo observacional, sujeita à variação do processo e da máquina.

## Evidência histórica e limitações

A [demonstração histórica de segurança](../federated-security-demo.md) dá contexto a uma experiência anterior de GRU com seed 42 e Flower/Ray. O seu desenho, backend e artefactos pertencem àquele ensaio. A matriz benigna auditada da Fase 1A fornece a referência emparelhada deste protocolo.

Mesmo na [matriz benigna](phase-1a-baselines.md), o F1 médio caiu entre a seleção pela menor BCE e a ronda 20 em 14,33 pontos percentuais na GRU, 39,73 na LSTM e 42,38 no Transformer. Uma queda de F1 isolada é insuficiente como evidência de comportamento malicioso. As comparações emparelhadas permitem separar diferenças observadas sob uma condição da trajetória benigna na mesma ronda.

A validação interna foi também usada para selecionar checkpoints e mede o desempenho nesses dados. A generalização para IPs desconhecidos exigiria uma avaliação independente. As janelas sobrepostas e as distribuições de cliente distintas limitam a interpretação inferencial. Três seeds permitem descrição de dispersão. Os tempos in-process são observacionais, incluindo a ressalva do Transformer seed 2026 sobre concorrência parcial com testes. Os volumes referem-se a tensores serializados e o tráfego de rede fica por medir.

A revisão sistemática situa este protocolo entre estudos de integridade do treino federado. A referência emparelhada permite avaliar utilidade e custos em condições comparáveis e reportar separadamente efeitos finais e trajetórias.

## Gatilho do piloto e extensão da matriz

Executar o piloto apenas após a suite completa e a equivalência determinística do controlo benigno. Preservar os resultados de cada tentativa e interromper se o controlo revelar uma diferença material. Uma expansão exige critérios e endpoints ajustados ao objetivo da condição. Para estudar disponibilidade, é preciso distinguir espera transitória, ausência de uma contribuição e falha da ronda. As três seeds previstas permitem descrever dispersão. O piloto usa uma seed para validar o percurso.
