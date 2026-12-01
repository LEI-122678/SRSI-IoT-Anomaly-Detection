# Fase 5C · Demonstração integrada de segurança

A integração foi viável na fronteira `send_and_receive` do workflow SecAgg+ do Flower 1.44.0. O adaptador implementa essa interface e transporta os protobuf gerados por `message_to_proto` e lidos por `message_from_proto`. O servidor usa `SecAggPlusWorkflow` com `LegacyContext` e a estratégia de observação do agregado da Fase 4B. Os clientes usam `secaggplus_mod` com o contexto oficial e um callback de contribuição artificial. A versão da biblioteca, as operações criptográficas e o conteúdo oficial das mensagens foram preservados. O transporte é experimental e independente dos serviços de rede oficiais do Flower.

## Arquitetura e protocolo

Um servidor, cinco clientes e um auditor ocupam processos distintos. O servidor escuta apenas em `127.0.0.1` e aceita uma ligação persistente por cliente para a sessão. O certificado efémero de cada cliente vincula-se ao ID Flower e à chave pública Ed25519 no registo do servidor. O cliente valida a cadeia, o nome do servidor, o certificado registado e a assinatura. A opção `TCP_NODELAY` está ativa e foi verificada nos dois extremos em todas as ligações. A escolha usa a evidência descritiva da Fase 5B. A comparação 5B utilizava uma ligação por contribuição e tem fronteiras próprias. [Diagrama vetorial](../../results/security/phase-5c-secagg-v1/figures/arquitetura-integrada.pdf) · [Fase 5B](phase-5b-latency-diagnosis-results.md).

O cabeçalho binário de comprimento fixo assinado vincula versão, sessão, ronda, etapa, emissor, destinatário, ID da mensagem, ID do pedido nas respostas, comprimento e digest SHA-256. A assinatura usa Ed25519 da biblioteca `cryptography`. O servidor e os clientes verificam contexto, rota, tamanho, assinatura, digest e metadados protobuf antes de aceitar. Cada ligação tem um único leitor. O identificador entra no estado de unicidade só após as verificações. A sequência permite uma troca por participante em cada uma das quatro etapas oficiais. O fecho usa uma mensagem de controlo assinada e o encerramento TLS.

| Etapa | Interação oficial | Verificação do adaptador |
| --- | --- | --- |
| Setup | Configuração e distribuição de chaves públicas do protocolo | Identidade, sessão, ronda e etapa esperada |
| Share keys | Troca de material cifrado previsto pelo SecAgg+ | Rota e correlação do pedido e resposta |
| Collect masked vectors | Contribuição mascarada e metadados públicos | Peso fixo, estado OK e registo de parâmetros vazio |
| Unmask | Respostas autorizadas pelo workflow para concluir o agregado | Etapa, identidade, unicidade e participantes observados |

O limite protobuf é 2 MiB em ambos os endpoints. O frame acrescenta 156 B por mensagem, incluindo a assinatura. O prazo de operação TCP/TLS é 5 s e o workflow usa 12 s por etapa. A sessão usa cinco shares, limiar três, peso máximo 32, clipping 1, quantização 65 536, módulo 2³² e pesos 8, 12, 16, 20 e 24. O WSL2 usou uma thread numérica por processo, Python 3.12.3, OpenSSL 3.0.13, Flower 1.44.0, cryptography 50.0.2 e NumPy 2.5.5. A seed pública determina os vetores artificiais e a ordem. A aleatoriedade criptográfica segue as bibliotecas oficiais. [Configuração](../../configs/phase_5c_integrated.json) · [Plano congelado](../../results/security/phase-5c-secagg-v1/plan.json) · [Manifesto pré-execução](../../results/security/phase-5c-secagg-v1/pre-run-manifest.json).

## Piloto e conformidade

As três tentativas de preparação interrompidas ficaram fora da matriz. O diagnóstico identificou que o mod oficial esvazia o ArrayRecord do FitRes e conserva o seu marcador, o peso e o estado público. A validação anterior rejeitava esse marcador previsto. A correção admite o registo vazio com peso igual ao da identidade autenticada e estado OK, e mantém a recusa de conteúdo de tensor individual. O piloto GRU D0 corrigido aceitou cinco contribuições, recebeu cinco respostas finais e produziu erro máximo de 4,06 × 10⁻⁵. Nenhuma sessão científica foi repetida. [Tentativas](../../results/security/phase-5c-secagg-v1/pilot-diagnostics/interpretation.json) · [Piloto](../../results/security/phase-5c-secagg-v1/pilot/01-gru-D0.json).

Os testes locais verificaram a vinculação da identidade, assinatura, replay, contexto e etapa, correlação, tamanho, digest, peso e estrutura pública. O token permanece por consumir quando a validação é recusada. Nas duas sessões de conformidade, dois envios mascarados ou duas respostas de unmask ficaram abaixo do limiar. O workflow preservou o estado anterior e recusou libertar o agregado nos dois casos. Os abandonos são omissões controladas de respostas modeladas pelo adaptador. As ligações permanecem disponíveis para encerrar de forma autenticada. O ensaio cobre a política de participação programada e a reação oficial ao limiar. [Resumo numérico e de custos](../../results/security/phase-5c-secagg-v1/summary.csv).

## Nove sessões integradas

As nove sessões foram realizadas sequencialmente, uma por arquitetura e cenário, após o piloto. D0 obteve cinco vetores e cinco respostas finais. D1 obteve três e três. D2 manteve cinco vetores com três respostas finais. Ao todo houve 39 vetores incluídos e 33 respostas finais. Não houve clipping.

| Arquitetura | Cenário | Vetores / respostas finais | Soma dos pesos | Erro máximo | Workflow (ms) |
| --- | --- | ---: | ---: | ---: | ---: |
| GRU | D0 | 5 / 5 | 80 | 4,11 × 10⁻⁵ | 52,97 |
| GRU | D1 | 3 / 3 | 36 | 6,36 × 10⁻⁵ | 71,92 |
| GRU | D2 | 5 / 3 | 80 | 4,08 × 10⁻⁵ | 44,51 |
| LSTM | D0 | 5 / 5 | 80 | 3,84 × 10⁻⁵ | 53,44 |
| LSTM | D1 | 3 / 3 | 36 | 5,93 × 10⁻⁵ | 69,97 |
| LSTM | D2 | 5 / 3 | 80 | 4,65 × 10⁻⁵ | 45,74 |
| Transformer | D0 | 5 / 5 | 80 | 4,53 × 10⁻⁵ | 58,65 |
| Transformer | D1 | 3 / 3 | 36 | 5,83 × 10⁻⁵ | 74,11 |
| Transformer | D2 | 5 / 3 | 80 | 4,20 × 10⁻⁵ | 48,91 |

O auditor é o coordenador externo ao servidor e aos cinco clientes. Reconstrói os vetores artificiais com o gerador comum e calcula independentemente, em float64, a média ponderada convencional e a referência pós-clipping. Ao receber apenas o agregado produzido pelo servidor, verifica participantes, peso total, MAE, RMSE e erro máximo. A tolerância admite um quantum por coordenada ponderada e contribuinte, mais a margem aritmética em float32, divididos pela soma dos pesos normalizados. Foi de 6,20 × 10⁻⁵ com soma 80 e de 8,27 × 10⁻⁵ com soma 36. Todos os resultados ficaram dentro dos respetivos limites. O MAE variou de 8,84 × 10⁻⁶ a 1,56 × 10⁻⁵ e o RMSE de 1,10 × 10⁻⁵ a 1,94 × 10⁻⁵. [Valores integrais e tolerâncias](../../results/security/phase-5c-secagg-v1/summary.csv).

## Custos observados

A mediana dos workflows foi 53,44 ms, com intervalo de 44,51 a 74,11 ms. A mediana do intervalo que inclui arranque e fecho dos trabalhadores foi 565,62 ms, com intervalo de 544,48 a 582,43 ms. A emissão das credenciais anterior ao arranque e a comparação posterior do auditor ficam fora deste cronómetro. As medianas de ligação do cliente por sessão variaram de 0,030 a 0,064 ms e as de handshake de 1,37 a 3,17 ms. A mediana de assinatura no servidor ficou entre 29,37 e 31,71 µs por mensagem protobuf, e a de verificação entre 86,37 e 92,89 µs. O pico de RSS por servidor ficou entre 63,52 e 64,77 MiB. A tabela conserva o máximo por cliente, as medições por processo e o RSS de pico cumulativo do auditor entre sessões do mesmo comando.

Os valores lógicos representam o tamanho dos vetores artificiais elegíveis. Os bytes protobuf e de frame contam as quatro etapas separadas do fecho. O fluxo TCP inclui handshake, mensagens e fecho, por direção. Os contadores reconciliaram os dois endpoints. Cabeçalhos TCP/IP e retransmissões ficam fora da contagem. Os valores foram medidos nesta integração e descrevem uma sessão por célula, sem inferência estatística. [Tabela de custos](../../results/security/phase-5c-secagg-v1/summary.csv) · [Manifesto de resultados](../../results/security/phase-5c-secagg-v1/manifest.json).

## Fronteira de confiança e limites

A CA efémera e a distribuição inicial de credenciais pertencem ao coordenador de confiança. Cada cliente recebe apenas as credenciais próprias e o registo público necessário para verificar o servidor. O servidor conhece o contrato público e a disponibilidade. O seu processo carece da seed dos vetores, dos vetores individuais e da referência do auditor. O servidor termina TLS e consegue ler os protobuf de protocolo que lhe são destinados. O adaptador valida a estrutura pública e a ausência de arrays individuais em claro. A forma, o tipo e a finitude dos vetores originais são verificados localmente no cliente.

A proteção supõe endpoints, registo e anfitrião confiáveis e as hipóteses SecAgg+ aplicáveis à participação. A separação de processos não isola perante o administrador do computador. A ausência de arrays individuais em claro na interface é evidência funcional, sem prova criptográfica independente. Conluio, adversários ativos, reinício persistente, perdas reais de rede, implantação em edge/gateway/cloud e utilidade de classificação permanecem por avaliar. A DP-SGD e a agregação robusta foram avaliadas separadamente. A combinação exigiria rever a unidade de privacidade, composição e operações além da soma segura. [Roteiro da demonstração](phase-5c-demonstration-README.md).

