# Registo da divulgação científica · versão 1

Em 1 de dezembro de 2026 o responsável autorizou a divulgação académica e pública de agregados auditados. A regra de atribuição, a proveniência e o âmbito institucional foram revistos. Este registo aplica-se exclusivamente à versão 1 das saídas indicadas. As tabelas são resultados analíticos do projeto sobre um benchmark académico e contêm apenas estatísticas de avaliação agregadas. [Condições e referências ToN_IoT](final-dataset-terms.md).

## Decisão por saída

| Grupo e ID | Versão, origem e unidade | Campos, dependências e risco residual | Decisão |
| --- | --- | --- | --- |
| A01 | v1, projeções públicas e reconciliação do inventário 3A | σ, ε por candidato, δ, amostragem, passos e composição dos 27. O registo efetivo por cliente permanece local. | Autorizar |
| A02 | v1, endpoint final 3A, arquitetura × condição, três seeds | Seis métricas, média, DP amostral e n. Validação real. Controlos sem garantia própria. | Autorizar minimizado |
| A03 | v1, endpoint escolhido por BCE 3A, arquitetura × condição | Mesmas métricas e média/DP das rondas. A escolha acrescenta dependência do histórico de validação. | Autorizar minimizado |
| A04 | v1, diferenças candidato menos controlo dentro de seed, por arquitetura × σ × endpoint | Média, DP amostral e n. Controlos e validação reais. Exclui pares individuais e contrastes históricos. | Autorizar minimizado |
| A05 | v1, nova figura de A01 e A02 para apenas candidatos DP | F1 final e DP por arquitetura e ε. Eixos derivados só dos pontos publicados. Validação real. | Autorizar minimizado |
| A06 | v1, série de validação 3A por ronda | Sequência densa acresce dependências e permite explorar ligações entre estados selecionados, finais e intermédios. | Restrito a consulta local autorizada |
| A07 | v1, resumo de custos 3A, arquitetura × condição | Segundos e RSS observado arredondados. Custo real pode refletir condições de execução. Exclui utilizadores, hosts, horários e telemetria de cada execução. | Autorizar minimizado |
| B01 | v1, 5D.2 final, arquitetura × estratégia, média de três seeds | Seis métricas, DP amostral e n; número definido de modelos agregado. Macro local por seed. Depende de validação real, novos braços e FedAvg 1A. | Autorizar minimizado |
| B02 | v1, 5D.2 selecionada por BCE, arquitetura × estratégia | Mesmas métricas. Épocas/rondas médias em cada seed antes de agregar. Dependência adicional da seleção interna. | Autorizar minimizado |
| B03 | v1, 5D.2, três contrastes por arquitetura e endpoint | Diferenças calculadas por seed, média e n. Dispersão emparelhada omitida porque combinada com as dispersões marginais e a referência histórica permite inferir covariâncias com apenas três seeds. | Autorizar minimizado |
| B04 | v1, telemetria agregada por arquitetura × estratégia | Tempo de treino, validação e runner em segundos inteiros, incluindo cinco durações locais médias dentro da seed. FedAvg histórico disponibiliza apenas duração de runner comparável na fonte. | Autorizar minimizado |
| B05 | v1, figura sobre B01 | F1 final e DP amostral. Sem marcadores individuais. | Autorizar minimizado |
| B06 | v1, figura sobre B01 | Precision, recall e FPR finais e DP amostral. Sem marcadores individuais. | Autorizar minimizado |
| B07 | v1, heterogeneidade dos clientes 5D.2 | A distribuição dos cinco clientes aliada aos resumos publicados e à repetição entre seeds aumenta a inferência sobre clientes. | Restrito a consulta local autorizada |
| B08 | v1, figura sobre B03 | Diferenças médias emparelhadas de F1 final. Mesmo detalhe de B03. | Autorizar minimizado |

O responsável do projeto governa a versão e retenção de todas as saídas desta tabela. As autorizadas podem circular pelo GitHub público, no pacote científico local destinado à redação, no relatório académico e por canal institucional para grupo, docente e avaliadores. Na rede pública terceiros podem copiar e conservar versões, com revogação efetiva fora do controlo do projeto. Arquivos de trabalho ficam sob permissões existentes e seguem a conservação segura do Iscte. Transferências futuras de saídas restritas exigem aprovação individual, canal autenticado, audiência final e avaliação da granularidade. Nenhum acesso novo foi concedido nesta etapa.

## Auditoria conjunta

A unidade DP é uma janela processada de treino sob adjacência add/remove representada pela contribuição zero num slot fixo. A garantia assume pré-processamento, partições e ponderações fixos, clientes disjuntos nas hipóteses do protocolo, clipping por amostra, amostragem Poisson independente e ruído gaussiano. Compor os passos de cada ronda e os candidatos por RDP antes da única conversão para δ global. O calendário arquivado reconcilia 2 200 passos por cliente por candidato, q = 1/110 e 27 candidatos, com ε acumulado 18,671044 a δ 10⁻⁶ e zero reservas. É um ε elevado. A sobreposição e dependência das janelas impede estender esta interpretação a IP, dispositivo ou evento. [Protocolo e arquitetura DP](phase-3a2b-privacy-utility.md).

As audiências públicas observam em conjunto as mesmas saídas da versão 1, ligadas aos 27 candidatos e aos controlos. A05 deriva das tabelas publicadas. A02, A03 e A04 observam validação e controlos reais, com dependência do critério BCE em A03 e A04 selecionado. A07 contém custos fora do accountant. A contabilização aplica-se aos mecanismos DP sob as suas hipóteses. Os braços B são todos não-DP. Resultados já públicos de FedAvg dão referências adicionais e entraram na análise de cruzamento.

As saídas omitem extremos, matrizes, identificadores, linhas por seed e por cliente. As métricas são arredondadas a três decimais. Células com menos de três valores definidos publicam o denominador agregado e suprimem estatísticas. A agregação com três seeds mantém risco residual. Foram omitidas a série densa A06, a heterogeneidade B07 e as dispersões conjuntas de B03. Os PDF e PNG novos derivam apenas dos CSV aprovados, sem metadados de proveniência local. [Catálogo original](final-academic-artifact-catalog.csv) · [Grupo A](../../results/security/phase-3a-academic-v1/README.md) · [Grupo B](../../results/security/phase-5d2-learning-academic-v1/README.md).
