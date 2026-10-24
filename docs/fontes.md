# Modelagem, algoritmos e referências

Este documento descreve o problema, de onde vem cada parte dos algoritmos e as
referências usadas. As decisões de método do experimento e os resultados estão
em [notas_relatorio.md](notas_relatorio.md).

**Critério dos créditos:** só está atribuído a um autor o que foi confirmado
numa fonte (o próprio trabalho, o resumo dele ou referências secundárias
concordantes). O que aparece sem crédito é técnica comum cuja origem não foi
confirmada, ou escolha deste projeto.

## O problema

O trabalho trata da sugestão (c) do enunciado: alocar placas numa chapa
minimizando o espaço não utilizado, sem sobreposição, e plotar a solução.

**Dados:** *m* chapas iguais (1 por padrão; até 4 na interface), cada uma com
largura *W* e altura *H*, e um conjunto de peças. No modo retangular, cada peça
*i* tem largura *Lᵢ* e altura *Aᵢ*; no modo irregular, cada peça é um conjunto
de células de uma malha (um poliominó).

**Decisão:** quais peças colocar e, para cada uma, a chapa, a posição
(*xᵢ*, *yᵢ*) e a orientação (rotação de 90°, e espelhamento opcional no modo
irregular).

**Restrições:** toda peça colocada fica inteira dentro da sua chapa, e duas
peças da mesma chapa não se sobrepõem.

**Objetivo:** maximizar a área ocupada, o que equivale a minimizar o espaço não
utilizado, `m·W·H − Σ área das peças colocadas`. Na métrica de desperdício,
esse valor é dividido por `m·W·H`.

Quando a soma das áreas das peças passa da área disponível, nem todas cabem e o
algoritmo também escolhe quais usar. Com uma chapa, é a mochila bidimensional,
chamada *Single Knapsack Problem* na tipologia de Wäscher, Haußner e Schumann
(2007). Abaixo de 100% de carga todas as peças podem caber, e o problema se
reduz a arranjá-las.

Outra formulação comum é colocar todas as peças usando o menor número possível
de chapas, o *bin packing* bidimensional (Lodi, Martello e Monaci, 2002). Aqui o
número de chapas é fixo e escolhido pelo usuário.

## Peças retangulares: MaxRects com Best Short Side Fit

Cada chapa é representada pela lista dos maiores retângulos livres (*maximal
rectangles*), que podem se sobrepor. A peça é testada no canto superior esquerdo
de cada espaço livre, em pé e girada. Vence a tentativa cuja menor sobra lateral
é a menor, o critério *Best Short Side Fit*. Depois da colocação, cada espaço
invadido é dividido em até quatro faixas, e as faixas contidas em outras são
removidas. Método e critério: Jylänki (2010).

O guloso tenta as peças por área decrescente (escolha do projeto).

## Peças irregulares: malha e primeira posição livre

Chapa e peças são discretizadas numa malha de células quadradas (10 mm por
padrão), a representação *raster* (pixel) apresentada no tutorial de Bennell e
Oliveira (2008). Cada peça é um conjunto de células ligadas pelos lados; tocar
só pela diagonal não conecta. As sobras de borda menores que uma célula contam
como desperdício.

A peça varre a chapa linha por linha, da esquerda para a direita, e fica na
primeira posição em que nenhuma célula colide. É uma variação em malha da
heurística *bottom-left* de Baker, Coffman e Rivest (1980), com a origem no
canto superior esquerdo. A orientação original é testada na chapa inteira antes
de qualquer rotação (escolha do projeto).

A ocupação de cada chapa fica num único inteiro usado como tabuleiro de bits (a
célula (x, y) é o bit `y·colunas + x`), e o teste de colisão usa deslocamentos e
operações lógicas sobre esse inteiro. É só uma forma mais rápida de fazer a
mesma busca: os resultados são idênticos aos do teste célula a célula.

## Várias chapas

Cada peça é tentada nas chapas em ordem e vai para a primeira em que couber;
dentro da chapa, vale o decodificador do modo. Consequência útil para conferir:
no guloso, a primeira chapa recebe exatamente as mesmas peças que receberia se
fosse a única, e as outras só acrescentam área. Escolha do projeto.

## Algoritmo genético

Nos dois modos, o cromossomo é uma permutação das peças (a ordem de tentativa)
e o decodificador é o mesmo do guloso, que portanto é o decodificador aplicado
a uma única ordem. Combinar algoritmos genéticos com heurísticas de
posicionamento do tipo *bottom-left* é a abordagem investigada por Hopper e
Turton (2001).

| Componente | Escolha | Fonte |
| --- | --- | --- |
| Cromossomo | permutação das peças | |
| População inicial | ordem do guloso + ordens aleatórias | escolha do projeto |
| Aptidão | (área colocada, nº de peças), comparadas nessa ordem | escolha do projeto |
| Seleção | torneio de 3 indivíduos | |
| Cruzamento | cruzamento ordenado (OX) | Davis (1985) |
| Mutação | troca de duas posições, probabilidade 0,15 | |
| Elitismo | os 2 melhores passam intactos | |
| Parâmetros | população 24, 40 gerações, nos dois modos | escolha do projeto |

Como a ordem do guloso está na população inicial e o elitismo preserva o
melhor indivíduo, o genético nunca termina pior que o guloso. Ele busca só a
ordem; chapa, posição e orientação continuam sendo decididas pelo
decodificador.

## Geração das peças

Todas as peças são geradas com semente, e cada cenário entrega a mesma lista ao
guloso e ao genético.

- **Retangulares:** largura e altura independentes, entre 10% e 40% do lado
  correspondente da chapa.
- **Irregulares:** sorteia-se um retângulo de referência (10% a 40% da chapa,
  em células) e uma forma que ocupa de 40% a 70% dele. A forma cresce a partir
  de uma célula, acrescentando a cada passo uma célula vizinha vazia sorteada,
  como no modelo de crescimento de Eden (1961). As formas são sempre conectadas
  e repetíveis, mas não são uma amostra uniforme de todos os poliominós, e
  podem ter buracos internos.
- **Controle:** igual ao irregular, com preenchimento de 100% (a forma é o
  retângulo de referência inteiro).
- **Quantidade de peças:** número fixo (`quantidade`) ou até atingir uma carga
  (`carga_percentual`), relativa à área de todas as chapas, sem ultrapassá-la.

Os limites de 10% a 40% e de 40% a 70% são escolhas do projeto.

## Métricas

- **Carga:** `100 · soma das áreas de todas as peças / área de todas as chapas`.
- **Desperdício:** `100 · (área das chapas − área colocada) / área das chapas`.
- **Tempo:** milissegundos de execução; depende da máquina.
- **Verificações:** posições candidatas examinadas pelo decodificador. No
  genético, ordens repetidas não são decodificadas de novo. Não inclui o custo
  dos operadores genéticos e não substitui a análise de complexidade.

## Complexidade

Para *n* peças, *m* chapas, *G* gerações e população *P*:

- **Retangular, guloso:** ordenação O(n log n) e decodificação O(m · n³) no pior
  caso, por causa da manutenção quadrática das listas de espaços livres.
- **Retangular, genético:** O(G · P · m · n³), sem descontar as ordens repetidas.
- **Malha, guloso:** O(m · n · R · C · A/w), onde R é o número de orientações
  (até 8), C o número de células da peça, A o número de células da chapa e w o
  tamanho da palavra da máquina (as operações de bits tratam w células de uma
  vez).
- **Malha, genético:** O(G · P · m · n · R · C · A/w).

São limites superiores desta implementação; não dizem qual algoritmo encontra
a melhor solução.

## Trabalhos relacionados

Artigos de periódico de 2023 em diante (exigência do enunciado):

- **Fang, Rao e Shi (2023):** escolhem a ordem das peças retangulares com
  aprendizado por reforço (rede *pointer* treinada com REINFORCE) e as
  posicionam com MaxRects e *bottom-left*. É a mesma divisão "ordem +
  posicionamento" deste trabalho, com outro método para a ordem.
- **Lamas-Fernandez, Bennell e Martinez-Sykora (2023):** representam peças
  irregulares 3D por voxels (a versão 3D da malha usada aqui), com um modelo de
  programação linear inteira para instâncias pequenas e meta-heurísticas para
  as maiores.
- **Meng et al. (2024):** encaixe de peças irregulares com um algoritmo
  genético modificado e processamento de imagem (consultado só o resumo).

Outros trabalhos citados: Jakobs (1996) propõe um algoritmo genético para
posicionar polígonos numa placa retangular, combinado com métodos
determinísticos (conforme o resumo); Hopper e Turton (2001b) revisam
meta-heurísticas para empacotamento 2D em faixa, com foco em algoritmos
genéticos.

## Referências

Todas as referências com DOI foram conferidas no registro do Crossref.

1. BAKER, B. S.; COFFMAN JR., E. G.; RIVEST, R. L. Orthogonal packings in two
   dimensions. *SIAM Journal on Computing*, v. 9, n. 4, p. 846–855, 1980.
   DOI: [10.1137/0209064](https://doi.org/10.1137/0209064).
2. BENNELL, J. A.; OLIVEIRA, J. F. The geometry of nesting problems: a
   tutorial. *European Journal of Operational Research*, v. 184, n. 2,
   p. 397–415, 2008. DOI: [10.1016/j.ejor.2006.11.038](https://doi.org/10.1016/j.ejor.2006.11.038).
3. DAVIS, L. Applying adaptive algorithms to epistatic domains. In:
   *Proceedings of the 9th International Joint Conference on Artificial
   Intelligence (IJCAI)*, 1985, p. 162–164.
   [Texto](https://www.ijcai.org/Proceedings/85-1/Papers/029.pdf).
4. EDEN, M. A two-dimensional growth process. In: *Proceedings of the Fourth
   Berkeley Symposium on Mathematical Statistics and Probability*, v. 4.
   Berkeley: University of California Press, 1961, p. 223–239.
5. FANG, J.; RAO, Y.; SHI, M. A deep reinforcement learning algorithm for the
   rectangular strip packing problem. *PLOS ONE*, v. 18, n. 3, e0282598,
   2023. DOI: [10.1371/journal.pone.0282598](https://doi.org/10.1371/journal.pone.0282598).
6. HOPPER, E.; TURTON, B. C. H. An empirical investigation of meta-heuristic
   and heuristic algorithms for a 2D packing problem. *European Journal of
   Operational Research*, v. 128, n. 1, p. 34–57, 2001a.
   DOI: [10.1016/S0377-2217(99)00357-4](https://doi.org/10.1016/S0377-2217(99)00357-4).
7. HOPPER, E.; TURTON, B. C. H. A review of the application of meta-heuristic
   algorithms to 2D strip packing problems. *Artificial Intelligence Review*,
   v. 16, n. 4, p. 257–300, 2001b. DOI: [10.1023/A:1012590107280](https://doi.org/10.1023/A:1012590107280).
8. JAKOBS, S. On genetic algorithms for the packing of polygons. *European
   Journal of Operational Research*, v. 88, n. 1, p. 165–181, 1996.
   DOI: [10.1016/0377-2217(94)00166-9](https://doi.org/10.1016/0377-2217(94)00166-9).
9. JYLÄNKI, J. *A Thousand Ways to Pack the Bin: a practical approach to
   two-dimensional rectangle bin packing*. 2010. Texto e código de
   referência: <https://github.com/juj/RectangleBinPack>.
10. LAMAS-FERNANDEZ, C.; BENNELL, J. A.; MARTINEZ-SYKORA, A. Voxel-based
    solution approaches to the three-dimensional irregular packing problem.
    *Operations Research*, v. 71, n. 4, p. 1298–1317, 2023.
    DOI: [10.1287/opre.2022.2260](https://doi.org/10.1287/opre.2022.2260).
11. LODI, A.; MARTELLO, S.; MONACI, M. Two-dimensional packing problems: a
    survey. *European Journal of Operational Research*, v. 141, n. 2,
    p. 241–252, 2002. DOI: [10.1016/S0377-2217(02)00123-6](https://doi.org/10.1016/S0377-2217(02)00123-6).
12. MENG, L.; DING, L.; MUSHTAQ, R. T.; ANWAR, S.; KHAN, A. M. Efficient
    packing of 2D irregular parts: a hybrid approach incorporating a modified
    genetic algorithm and image processing. *Mathematics*, v. 12, n. 22,
    3470, 2024. DOI: [10.3390/math12223470](https://doi.org/10.3390/math12223470).
13. WÄSCHER, G.; HAUßNER, H.; SCHUMANN, H. An improved typology of cutting and
    packing problems. *European Journal of Operational Research*, v. 183, n. 3,
    p. 1109–1130, 2007. DOI: [10.1016/j.ejor.2005.12.047](https://doi.org/10.1016/j.ejor.2005.12.047).
