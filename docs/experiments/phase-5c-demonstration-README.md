# Demonstração académica do protótipo integrado

Executar no WSL2, a partir da raiz do repositório ou do ZIP extraído, com o ambiente de comunicação validado ativo. O ambiente deve disponibilizar Python 3.12, Flower 1.44.0, cryptography e NumPy. Confirmar o Python ativo e as dependências antes da demonstração.

```bash
python --version
python -m pip --disable-pip-version-check check
unset SSLKEYLOGFILE
export OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 NUMEXPR_NUM_THREADS=1
python -B -m src.evaluation.phase_5c_integrated --mode demo --output "$(mktemp -d)/demo"
```

O comando abre o servidor exclusivamente em 127.0.0.1 e executa uma sessão GRU D0 com vetores artificiais. O diretório temporário guarda apenas métricas, configuração e manifestos. O terminal mostra o início do Flower, os cinco clientes autenticados, o identificador abreviado de sessão, as quatro etapas, os vetores elegíveis, as respostas finais, a norma do agregado, o erro máximo e o encerramento. Os certificados e estados privados são efémeros. O agregado artificial pode variar dentro da tolerância devido à quantização estocástica do mecanismo oficial.

## Segmento técnico de 60–90 segundos

O vídeo tem até 15 minutos e inclui os cinco elementos. Este segmento cabe na intervenção técnica de um elemento e deixa espaço para os restantes.

1. Mostrar por 20 segundos o diagrama com os clientes, o servidor, o canal mTLS/Ed25519 e o auditor.
2. Executar o comando e apontar as quatro etapas e as cinco respostas autenticadas da sessão D0.
3. Mostrar o número de vetores, a norma pública do agregado e o erro máximo verificado. Referir que D1 incluiu três vetores e D2 reteve cinco com três respostas finais.
4. Fechar indicando o âmbito do laboratório e a separação da DP, da agregação robusta e da avaliação de modelos reais.

[Resultados](phase-5c-integrated-demonstration-results.md) · [Diagrama vetorial](../../results/security/phase-5c-secagg-v1/figures/arquitetura-integrada.pdf).

