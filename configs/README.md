# Configurações experimentais

[Documentação](../docs/README.md) · [Reprodutibilidade](../docs/reproducibility.md) · [Manutenção 5E](../docs/maintenance-5e.md)

Este diretório reúne os ficheiros JSON com os protocolos, parâmetros e políticas de integridade utilizados nas várias fases do projeto.

> **Nota de integridade:** os ficheiros marcados como **Bloqueado por manifesto** têm o seu digest SHA-256 registado em manifestos científicos ou de manutenção sob `results/security/` e não devem ser alterados sem atualizar o respetivo processo de auditoria.

## Inventário dos ficheiros

| Ficheiro | Fase / Âmbito | Finalidade | Integridade |
| --- | --- | --- | --- |
| `experiment_v2.json` | V2 (rascunho inicial) | Definição inicial de atributos, janelas temporais e sementes para ToN_IoT V2. | Não bloqueado |
| `security_experiments.json` | Fase 1A | Parâmetros da matriz benigna FedAvg (arquiteturas, sementes, 20 rondas, 5 clientes). | Bloqueado por manifesto |
| `phase_1b_conditions.json` | Fase 1B.1 | Condições de atraso e indisponibilidade transitória no arranque dos clientes. | Referenciado em testes |
| `phase_1b_integrity.json` | Fase 1B.2 | Casos sintéticos, tolerâncias e decisões esperadas da validação estrutural de contribuições. | Bloqueado por manifesto |
| `phase_2_aggregation.json` | Fase 2A | Definições, quórum mínimo e casos sintéticos dos estimadores FedAvg, mediana coordenada e média aparada. | Bloqueado por manifesto |
| `phase_2b_aggregation_utility.json` | Fase 2B | Estratégias, sementes e referências 1A da comparação benigna de agregadores. | Referenciado em testes |
| `phase_2c_aggregation_robustness.json` | Fase 2C | Bateria de 20 casos canónicos de dispersão, extremos, heterogeneidade e precisão numérica. | Referenciado em testes |
| `phase_3a_privacy.json` | Fase 3A.1 | Protocolo de DP-SGD por janela processada, contabilização RDP e validação sintética. | Bloqueado por manifesto |
| `phase_3a2a_pilot.json` | Fase 3A.2a | Configuração do piloto federado GRU com DP-SGD (`sigma = 1.2`, 20 rondas). | Bloqueado por manifesto |
| `phase_3a2b_matrix.json` | Fase 3A.2b | Matriz completa de utilidade DP (3 arquiteturas, 3 sementes, 4 níveis de ruído e orçamento composto). | Bloqueado por manifesto |
| `phase_3b_membership.json` | Fase 3B | Parâmetros dos indicadores sintéticos agregados de exposição (Membership Inference). | Bloqueado por manifesto |
| `phase_3c_reconstruction.json` | Fase 3C | Parâmetros das sondas e resposta a padrões artificiais conhecidos (Model Inversion). | Bloqueado por manifesto |
| `phase_4a1_communication.json` | Fase 4A.1 | Casos de conformidade e rejeição para mTLS 1.3 e envelope Ed25519 em loopback. | Bloqueado por manifesto |
| `phase_4a2_multiprocess.json` | Fase 4A.2 | Protocolo multiprocesso com modos `C0`, `C1` e `C2` e limites de aplicação. | Bloqueado por manifesto |
| `phase_4a2r2_stability.json` | Fase 4A.2r2 | Diagnóstico de `backlog` TCP, transferência e bateria de estabilidade. | Bloqueado por manifesto |
| `phase_4b1_secagg.json` | Fase 4B.1 | Casos de conformidade, saturação e quórum do protocolo SecAgg+ (Flower 1.44.0). | Bloqueado por manifesto |
| `phase_4b2_secagg_matrix.json` | Fase 4B.2 | Matriz emparelhada SecAgg+ vs FedAvg nos cenários de disponibilidade `D0`, `D1` e `D2`. | Bloqueado por manifesto |
| `phase_5a_source_representations.json` | Fase 5A / 5E | Política de pares LF/CRLF e aliases canónicos para verificação de fontes congeladas. | Política 5A |
| `phase_5a_sanitized_sources.json` | Fase 5A / 5E | Catálogo suplementar de representações públicas sanitizadas (20 artefactos). | Política 5A |
| `phase_5b_latency.json` | Fase 5B | Protocolo de diagnóstico controlado de latência TLS e `TCP_NODELAY`. | Bloqueado por manifesto |
| `phase_5c_integrated.json` | Fase 5C | Protótipo integrado mTLS 1.3 + Ed25519 + SecAgg+ com cenários `D0`–`D2` e recusas. | Bloqueado por manifesto |
| `phase_5d2_minimal_plan.json` | Fase 5D.1 / 5D.2 | Plano mínimo proposto antes da autorização de execução da Fase 5D.2. | Verificado em testes |
| `phase_5d2_definitive.json` | Fase 5D.2 | Configuração definitiva autorizada para aprendizagem (local/central/FedAvg) e benchmark de inferência CPU. | Bloqueado por manifesto |
