# Fase 5B · Protocolo proposto para a diferença de latência TLS

**Estado.** Proposta para revisão prévia. A diferença entre GRU/LSTM e Transformer observada em 4A.2R2 motiva o ensaio. A hipótese primária é que a diferença esteja associada ao tamanho ou às fronteiras de escrita e receção. A hipótese secundária é uma interação com a concorrência e a política de envio da ligação. O desenho admite igualmente ausência de reprodução.

## Desenho

- Usar WSL2, CPU e 127.0.0.1. Fixar versões, perfis, ordem sorteada por seed pública, certificados efémeros e mensagens artificiais determinísticas. Preservar os contratos da matriz como referência de tamanho. Observar cada configuração num processo novo.
- Primeiro, repetir o contraste de controlo TCP e mTLS com três dimensões de payload de 15 492, 20 612 e 36 100 B, mantendo as restantes propriedades constantes. Cruzar cada condição com um e cinco clientes concorrentes. Usar cinco blocos independentes com uma repetição por célula, duas rondas de aquecimento excluídas e 20 medidas. O desenho tem 60 sessões nesta etapa. A célula e a ordem devem constar do manifesto aprovado.
- Se o contraste for reproduzido, escolher antes da segunda etapa os tamanhos mínimo e máximo e manter mTLS. Cruzar escrita única e duas escritas com fronteira fixa, com TCP_NODELAY por socket ligado e desligado e com cinco clientes. Usar cinco blocos com as mesmas regras de medição, num máximo de 40 sessões nesta etapa. Usar a instrumentação do endpoint para observar registos e coalescência. A segunda etapa avalia o conjunto das mudanças de escrita; o material TLS permanece efémero.
- Fixar os tamanhos de buffers pedidos e registar os efetivos com getsockopt. Alterar buffers apenas numa extensão aprovada caso o ensaio inicial deixe uma hipótese específica. Recolher contagens e tempos locais de ACK apenas se houver instrumentação aprovada, sem conteúdo de payload ou chaves. A associação a um intervalo de ACK ou a resposta à opção do socket não estabelece isoladamente a causa.

## Medição e interpretação

Calcular latência da associação da ligação, do handshake, da receção do frame pelo servidor e do envio até à confirmação. Cada duração usa um relógio monotónico local no endpoint. Guardar dimensão lógica, dados do frame, bytes de fluxo, contagens de escrita/leitura, eventos de registo quando disponíveis, buffers efetivos e resultados de todas as sessões. Relatar medianas, p95 por sessão, diferenças emparelhadas e dispersão entre os cinco blocos. O denominador primário é a contribuição aceite dentro da ronda medida; a repetição independente é a sessão.

Considerar reproduzido o efeito se a diferença entre tamanhos em mTLS for superior a 10 ms em pelo menos quatro blocos e a direção se mantiver sob cinco clientes. Uma alteração de fronteira ou de socket sustenta uma associação se, em pelo menos quatro blocos, reduzir a diferença em mais de metade e a duração de receção do frame acompanhar o efeito. Estes critérios são descritivos. Atribuir mecanismo apenas com confirmação independente dos registos, temporização ou ACK. Reportar os contrastes adversos, efeitos menores, dados ausentes e evidência inconclusiva.

Um timeout, divergência do oráculo ou diferença de ambiente interrompe a sessão, preserva a tentativa e suspende novas execuções até diagnóstico. Os sistemas e configurações globais mantêm-se. Esta fase aguarda aprovação.

