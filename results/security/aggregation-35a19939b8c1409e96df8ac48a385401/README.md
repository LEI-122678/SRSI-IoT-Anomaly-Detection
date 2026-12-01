# Validação matemática da agregação · Fase 2A

Todos os tensores são sintéticos. Cada combinação de caso e estratégia é avaliada
com estado inicial independente. A referência usa aritmética escalar racional
e a aceitação pré-declarada. Os erros relativos excluem coordenadas de referência zero.
A memória é RSS do processo partilhado antes e depois da tentativa, sem medir pico.
O tempo do FedAvg inclui a serialização Flower. O tempo das operações por coordenada
mede o percurso direto em memória. Os casos recusados antes da estratégia não têm tempo
de agregação. Não há treino, avaliação de classificação ou tráfego de rede.
