# Fase 5C · Demonstração sintética integrada proposta

**Estado.** Desenho para análise de viabilidade. A demonstração requer aprovação, adaptação de transporte e um protocolo de medição próprio.

## Desenho e viabilidade

Usar um coordenador, cinco identidades de teste e um auditor num processo separado, em loopback WSL2. Cada identidade recebe certificado efémero e chave de assinatura própria. O vínculo entre certificado, identidade Flower e chave Ed25519 deve ser explícito. Usar Flower SecAgg+ oficial com FedAvg ponderado, cinco shares e limiar três, em duas camadas. O adaptador autentica sessão, ronda, destinatário, operação e bytes serializados antes da entrega à etapa SecAgg+. Cada mensagem aceite consome a respetiva chave de unicidade no estado da sessão ativa. A política regista conjunto elegível, etapas, prazos, quórum, contribuintes e abandonos.

A adaptação exige verificar que o Flower usa apenas o transporte autenticado em todas as etapas e que o servidor nunca recebe o tensor individual em claro. Começar por confirmar viabilidade das interfaces de transporte e pontos de validação de cada classe de mensagem. O servidor pode verificar formato, tamanho, identidade, vinculação à ronda e consistência dos campos públicos. Uma garantia sobre norma, finitude ou valores do vetor individual exigiria validação no cliente sob confiança explícita ou um protocolo adicional com prova adequada.

A soma segura pode transportar o numerador ponderado e o denominador. Mediana coordenada e média aparada precisam de comparação ou seleção por ordem, além da soma. Ficam fora da demonstração proposta. Uma variante DP exigiria protocolo próprio que fixe adjacência e unidade, clipping, ponto e autoridade do ruído, participação, constituição do mecanismo sob abandono, visão do servidor, composição e política de divulgação. As entradas da demonstração são artificiais, independentes de dados e pesos aprendidos.

## Evidência e critérios

- O auditor gera a referência de média ponderada em float64 e calcula o erro absoluto máximo, MAE e RMSE. Fixar a tolerância da quantização antes de observar resultados e registar se há clipping.
- Demonstrar D0 com todos disponíveis, D1 com perda antes do envio e D2 com perda na etapa final dentro do limiar. Acima e abaixo do limiar reportar separadamente a disponibilidade e a aceitação. Uma recusa ou mensagem duplicada conserva o último estado aprovado.
- Usar uma configuração de referência documentada e três sessões independentes por condição aprovada. Registar uma ronda isolada do workflow, a sessão completa, bytes de aplicação e bytes observados no fluxo, processos, RSS e intervenções. Medir a implementação integrada diretamente.
- A autorização de publicação abrange métricas e resumos artificiais revistos. Contribuições individuais mascaradas, shares, estado de geradores, chaves e conteúdo de recuperação ficam fora dos artefactos divulgados.

A demonstração é viável em princípio se o adaptador preservar identidade e estado em todas as etapas e a interface documentada do Flower permitir a validação de metadados. O encerramento precisa de revisão das fronteiras e do modelo de ameaça, incluindo confiança no auditor, autenticação e hipóteses sobre participação. O ensaio funcional deixa por avaliar a implantação distribuída, colusão geral, resistência a um adversário ativo e a utilidade real.

