# Vídeo · Evidência e demonstração

O vídeo tem até 15 minutos e inclui os cinco elementos. Destacar as comparações V2-C e 5D.2, a 3A autorizada, as fronteiras de confiança e o protótipo em loopback. Usar as tabelas prioritárias do [índice](final-report-outline.md) e o diagrama vetorial Edge/Gateway/Cloud.

Segmento técnico de 60–90 segundos, em ambiente WSL2 de comunicações validado e um diretório de saída novo.

```bash
unset SSLKEYLOGFILE
export OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 NUMEXPR_NUM_THREADS=1
python -B -m src.evaluation.phase_5c_integrated --mode demo --output "$(mktemp -d)/demo"
```

1. Mostrar clientes, mTLS/Ed25519, servidor e auditor separado durante 15–20 segundos.
2. Apresentar os cinco clientes artificiais, as quatro etapas oficiais e o agregado ponderado. Usar registo arquivado se não for possível executar durante a gravação.
3. Mostrar erro face ao oráculo e fecho, e referir a diferença entre recibo, vetor agregado e quórum. Concluir com o âmbito local e os mecanismos estudados separadamente.

Distinguir hipótese e demonstração. DP e estimadores robustos têm protocolos separados. O perfil de inferência usa modelos inicializados e entradas artificiais num computador. A implantação física distribuída ficou por avaliar. [Demonstração](phase-5c-demonstration-README.md).
