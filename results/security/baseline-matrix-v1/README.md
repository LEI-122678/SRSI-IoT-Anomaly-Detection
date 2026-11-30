# Referências benignas · Fase 1A.2

As nove execuções abrangem GRU, LSTM e Transformer nas seeds 42, 123 e 2026. A avaliação é exclusivamente a validação interna V2-C. A ronda selecionada minimiza a BCE de validação entre as rondas 1–20. A ronda final é sempre a 20.

Os CSV individuais mantêm a precisão dos valores originais. A tabela agregada tem média, desvio-padrão amostral, mínimo, máximo e número de seeds para cada arquitetura e tipo de checkpoint. Tempos e bytes são custos da execução completa e aparecem com os mesmos valores nas duas categorias. As bandas das curvas representam ±1 desvio-padrão amostral entre seeds.

RSS corresponde ao processo partilhado. Os bytes referem-se aos tensores serializados em cada direção e o tráfego de rede fica por medir. Os gráficos estão em PDF vetorial e PNG de 300 dpi. O manifesto liga os ficheiros consolidados aos sete artefactos de cada execução por SHA-256.

Interpretação e protocolo em [phase-1a-baselines.md](../../../docs/experiments/phase-1a-baselines.md).
