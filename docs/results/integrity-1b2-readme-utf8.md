# Bateria sintética de integridade · Fase 1B.2

> Edição de leitura. Corrige exclusivamente a interpretação da codificação do [README original](../../results/security/integrity-5066eaa042504e819f9f909dda8a17c9/README.md). O original mantém os seus bytes e o hash registado no [manifesto histórico](../../results/security/integrity-5066eaa042504e819f9f909dda8a17c9/manifest.json).

As contribuições são tensores artificiais de teste. Os casos e resultados esperados foram fixados no ficheiro de configuração. O quórum é de três clientes distintos entre cinco previstos. A agregação com quórum usa FedAvg Flower e pesos relativos às entradas aceites.

O tempo mede apenas a validação das contribuições. Os bytes contam o payload dos tensores aceites serializados para o FedAvg em memória. Os casos sem agregação têm zero bytes nesta etapa. Não existe tráfego de rede ou treino.

As taxas incluem numeradores e denominadores. Um denominador nulo produz valor JSON null. A rejeição de entradas tecnicamente inválidas é uma medição de conformidade neste conjunto de testes.
