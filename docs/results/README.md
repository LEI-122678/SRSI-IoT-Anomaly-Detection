# Resultados experimentais

[← Índice da documentação](../README.md)

A análise distingue as experiências **V2-B (divisão temporal)** e **V2-C (separação por IP)**. O conjunto de avaliação V2-C já foi utilizado uma vez no protocolo congelado; não é fonte para novas escolhas de hiperparâmetros.

## Páginas

- [Comparação centralizada vs. federada](centralized-vs-federated.md)
- [Limitações e validade das conclusões](limitations.md)
- [Experiência V2-B](../experiments/v2b.md)
- [Experiência V2-C](../experiments/v2c.md)
- [Demonstração Flower e model poisoning](../federated-security-demo.md)

## Resultados da agregação robusta

- [Síntese da Fase 2](../experiments/phase-2-summary.md)
- [Fase 2A · Manifesto matemático](../../results/security/aggregation-35a19939b8c1409e96df8ac48a385401/manifest.json)
- [Fase 2B · Manifesto da matriz benigna](../../results/security/utility-phase-2b-v1/utility_manifest.json)
- [Fase 2C · Manifesto da bateria sintética](../../results/security/robustness-phase-2c-v1/manifest.json)

## Dados publicados

Os CSV em [`results/tables/`](../../results/tables/) e o consolidado [`results/v2c_final_results_consolidated.json`](../../results/v2c_final_results_consolidated.json) contêm as métricas reais, enquanto os checkpoints `.pt` se mantêm locais.

- `v2c_final_evaluation_models.csv`: 18 linhas, uma por modelo, abordagem e seed.
- `v2c_final_evaluation_summary.csv`: 6 linhas, médias e desvios-padrão.
- `v2c_final_evaluation_per_ip.csv`: 54 linhas, métricas por IP.
- `v2c_final_mixed_ips_summary.csv`: 6 linhas, análise derivada dos dois IPs mistos.

Não interpretar resultados de validação interna como se fossem resultados de avaliação final.

## Experiência complementar de segurança

Foi realizada uma demonstração federada com Flower,
envolvendo cinco clientes lógicos e 20 rondas de treino.

Na ronda 20, a GRU obteve um F1-score de 0,8705
no cenário benigno e de 0,0000 no cenário com um
cliente malicioso.

Estes resultados foram obtidos com validação interna,
separadamente da avaliação final V2-C.

A configuração, os resultados, os artefactos e as
limitações encontram-se descritos em
[Demonstração federada e segurança](../federated-security-demo.md).
