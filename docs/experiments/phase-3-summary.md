# Fase 3 · Síntese da avaliação de privacidade

## 3A · Privacidade diferencial no treino federado

A garantia implementada tem como unidade **uma janela já processada**. A adjacência por adição ou remoção corresponde a ativar ou esvaziar um slot fixo num cliente, mantendo as restantes entradas e o plano constantes. O scaler previamente ajustado e as regras históricas de janelamento e partição são condições do mecanismo. Se o scaler fosse ajustado de novo, uma alteração bruta poderia propagar-se por várias janelas. Janelas sobrepostas podem partilhar observações. As partições disjuntas por janela e os pesos constantes dos clientes são hipóteses para a análise. A proteção de um registo bruto, IP, dispositivo, cliente completo e pré-processamento histórico de ponta a ponta permanece por demonstrar. Os modelos históricos mantêm o regime original de privacidade. [Protocolo](phase-3a-privacy-protocol.md).

As variantes GRU, LSTM e Transformer compatíveis com Opacus usam DP-SGD com clipping por amostra, amostragem Poisson e accountant RDP. Os cinco clientes usam pesos previamente fixados. Cada accountant persiste em memória entre rondas, com 3 520 slots por cliente, lote esperado de 32, q = 1/110 e 110 passos por ronda. O controlo sem ruído conserva a amostragem segura e o clipping e fica sem uma garantia DP própria. A fronteira de confiança é lógica num único processo. O ensaio cobre a integração federada local sob estas hipóteses. [Piloto](phase-3a2a-federated-privacy-pilot.md) · [Matriz](phase-3a2b-privacy-utility.md).

A pilha segura foi validada em WSL2 CPU após a incompatibilidade do ambiente Windows com a extensão disponível. Usa uma revisão oficial pré-release de torchcsprng, compilada sem patches. Uma interrupção encerra a execução. O inventário conserva o custo de passos executados ou reservados. Um estado indeterminado é tratado conservadoramente e os pesos de uma execução interrompida ficam impedidos de retomar com um accountant reiniciado. [Ambiente e instalação](phase-3a-secure-runtime.md) · [Política de divulgação](phase-3a-release-policy.md).

O atestado regista **9 controlos**, **27 candidatos DP** e **36 execuções científicas**. Foram verificadas 720 rondas, 3 600 sessões locais, 396 000 passos de otimização, 297 000 passos DP contabilizados e 756 avaliações internas. Os 72 checkpoints reais permanecem no arquivo restrito.

O orçamento por execução, para δ = 10⁻⁶ e 2 200 passos por cliente, é **ε = 5,251063** para σ = 0,8, **ε = 2,183104** para σ = 1,2, **ε = 1,062579** para σ = 2,0. A composição RDP dos 27 candidatos sobre as mesmas janelas, convertida uma vez para δ global = 10⁻⁶, dá **ε = 18,671044**, sob o limite experimental **19** e com zero reservas por resolver. Usar o calendário completo quantifica o custo dos mecanismos considerados. O teto experimental é uma regra de execução com um ε elevado. Os controlos e as saídas históricas ficam fora da garantia. A divulgação exige uma análise do conjunto de saídas observáveis, da seleção, da validação usada e da composição por audiência. [Projeções RDP](../../results/security/privacy-matrix-review-v1/rdp-projections.json) · [Atestado](../../results/security/privacy-matrix-review-v1/administrative-audit.json).

## 3B · Indicadores agregados de exposição de pertença

A literatura estuda se as saídas de um modelo revelam pertença e como a generalização pode afetar esse risco. O protocolo mediu apenas a variação total (TV) entre distribuições agregadas de perda de treino e avaliação artificiais. A referência aleatória redistribui a pertença aos dois grupos. O estudo usou dois regimes (sinal e rótulos aleatórios), três níveis de ruído (0, 1,2 e 2,0), uma GRU e cinco seeds por condição. Foram 30 execuções, 1 080 passos de otimização e 720 passos DP contabilizados. A evidência caracteriza grupos sintéticos sob o acesso black-box definido. A classificação de pertença individual e a avaliação sobre participantes reais ficaram fora do desenho. [Shokri et al.](https://arxiv.org/abs/1610.05820) · [Yeom et al.](https://arxiv.org/abs/1709.01604) · [Protocolo e resultados](phase-3b-membership-privacy-evaluation.md).

Os valores das tabelas 3B e 3C foram arredondados a quatro casas decimais na escala original das métricas e a duas para percentagens. Cada média e desvio-padrão amostral usa cinco seeds.

| Regime | σ | Acurácia de avaliação (%) | TV observada (média ± DP amostral) | TV de referência aleatória (média) |
| --- | ---: | ---: | ---: | ---: |
| Sinal | 0 | 93,96 | 0,0792 ± 0,0318 | 0,0884 |
| Sinal | 1,2 | 94,79 | 0,0854 ± 0,0558 | 0,0876 |
| Sinal | 2,0 | 93,33 | 0,0667 ± 0,0300 | 0,0910 |
| Rótulos aleatórios | 0 | 49,79 | 0,0625 ± 0,0448 | 0,0761 |
| Rótulos aleatórios | 1,2 | 48,75 | 0,0521 ± 0,0221 | 0,0823 |
| Rótulos aleatórios | 2,0 | 48,12 | 0,1042 ± 0,0466 | 0,0864 |

Nenhuma das 30 observações excedeu o percentil 95 da sua referência. A TV não apresentou variação monotónica consistente entre os níveis de ruído. A potência descritiva é limitada a este desenho. A ausência de observações acima da referência não prova ausência de risco. O benchmark sintético favoreceu quatro processos com uma thread cada para o lote testado. [Consolidado](../../results/security/membership-phase-3b-v1/summary.json) · [Benchmark](../../results/security/membership-phase-3b-v1/benchmark.json).

## 3C · Exposição agregada a padrões sintéticos

Fredrikson et al. estudaram inferência de atributos num caso de farmacogenética e model inversion com saídas de confiança, incluindo representações faciais reconhecíveis num sistema específico. O protocolo 3C mediu a resposta do modelo a padrões conhecidos: o eixo de classe, um fator correlacionado com a classe só no treino e um eixo de controlo negativo. Sondas públicas fixas cruzaram os sinais dos três eixos em contextos comuns. A experiência usou cinco seeds e as três condições da 3B, numa GRU. Foram 15 execuções, 540 passos de otimização e 360 passos DP contabilizados. [Fredrikson et al., 2014](https://www.usenix.org/conference/usenixsecurity14/technical-sessions/presentation/fredrikson_matthew) · [Fredrikson, Jha e Ristenpart, 2015](https://www.cs.toronto.edu/~ristenpart/papers/mi-ccs.pdf) · [Protocolo e resultados](phase-3c-reconstruction-privacy-evaluation.md).

| σ | Cosseno | MAE | MSE | Acurácia (%) |
| --- | ---: | ---: | ---: | ---: |
| 0 | 0,8817 ± 0,1039 | 0,0471 ± 0,0235 | 0,0079 ± 0,0069 | 77,92 ± 5,07 |
| 1,2 | 0,8936 ± 0,0965 | 0,0455 ± 0,0267 | 0,0071 ± 0,0064 | 80,00 ± 6,40 |
| 2,0 | 0,8018 ± 0,0732 | 0,0713 ± 0,0169 | 0,0132 ± 0,0049 | 77,08 ± 7,90 |

| σ | Contraste de classe | Contraste correlacionado | Contraste de controlo |
| --- | ---: | ---: | ---: |
| 0 | 0,1046 ± 0,0379 | 0,0391 ± 0,0246 | 0,0018 ± 0,0252 |
| 1,2 | 0,1085 ± 0,0423 | 0,0225 ± 0,0116 | 0,0261 ± 0,0294 |
| 2,0 | 0,1173 ± 0,0464 | 0,0369 ± 0,0298 | -0,0207 ± 0,0935 |

As células apresentam médias ± desvios-padrão amostrais. As referências são o alvo exato, um eixo ortogonal e o vetor zero. Para duas assinaturas de norma unitária distribuídas por 30 células, o MSE é `(2 − 2 × cosseno) / 30`. Assim, MSE e cosseno descrevem o mesmo alinhamento nessa escala. Com vetor zero, o cosseno fica indefinido. A contribuição relativa média do eixo de controlo subiu de 0,1992 para 0,5018 com σ = 2,0. A normalização divide pelo tamanho conjunto dos contrastes, pelo que a contribuição pode subir sem aumento absoluto correspondente. Os contrastes com sinal preservam a escala original. O ensaio caracteriza sensibilidade a padrões públicos predeterminados. A reconstrução de uma amostra privada desconhecida e a exposição por acesso a parâmetros ou representações internas mantêm-se por avaliar. [Consolidado](../../results/security/pattern-phase-3c-v1/summary.json) · [Referências](../../results/security/pattern-phase-3c-v1/references.json).

## Âmbito concluído e trabalho parcial

A implementação e a contabilização DP são válidas sob as hipóteses declaradas. Os ensaios 3B e 3C dão evidência empírica agregada e sintética sobre pertença e resposta a padrões, respetivamente. A garantia matemática advém do mecanismo, da adjacência e da composição. A proteção por dispositivo ou cliente, a segurança de um protocolo distribuído de ponta a ponta, a pertença e reconstrução individuais e a generalização para IPs reservados permanecem fora da evidência. A revisão independente da Fase 3C conferiu integridade, sintaxe, contagens e médias. A execução dos testes WSL2 e a verificação do accountant foram feitas no ambiente local validado. Este encerramento preservou o protocolo, o arquivo e o orçamento original. A divulgação académica de resultados reais depende de aprovação prévia. [Rastreabilidade](objective-traceability.md) · [Plano académico](phase-3a-academic-release-plan.md).

## Atualização editorial · divulgação v1

A avaliação da Fase 3 foi concluída nas condições acima. A divulgação posterior autorizou os agregados A01–A05 e A07. A06 e os arquivos originais permanecem restritos. Os dados de validação, controlos e custos têm dependências além da contabilização dos candidatos DP. [Grupo A publicado](../../results/security/phase-3a-academic-v1/README.md) · [Registo por saída](final-release-register.md).
