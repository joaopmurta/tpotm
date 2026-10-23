# Modelagem, algoritmos e referências

Este documento descreve o problema, de onde vem cada parte dos algoritmos e as
referências usadas. As decisões de método do experimento e os resultados estão
em [notas_relatorio.md](notas_relatorio.md).

## O problema

O trabalho trata da sugestão (c) do enunciado: alocar placas numa chapa
minimizando o espaço não utilizado, sem sobreposição, e plotar a solução.

**Dados:** uma chapa retangular de largura *W* e altura *H* e um conjunto de
peças. No modo retangular, cada peça *i* tem largura *Lᵢ* e altura *Aᵢ*; no
modo irregular, cada peça é um conjunto de células de uma malha (um poliominó).

**Decisão:** quais peças colocar e, para cada uma, a posição (*xᵢ*, *yᵢ*) e a
orientação (rotação de 90°, e espelhamento opcional no modo irregular).

**Restrições:** toda peça colocada fica inteira dentro da chapa, e duas peças
não se sobrepõem.

**Objetivo:** maximizar a área ocupada, o que equivale a minimizar o espaço não
utilizado, `W·H − Σ área das peças colocadas`. Na métrica de desperdício, esse
valor é dividido por `W·H`.

Quando a soma das áreas das peças passa da área da chapa, nem todas cabem e o
algoritmo também escolhe quais usar. Na tipologia de Wäscher, Haußner e
Schumann (2007), é um problema de maximização da saída com um único objeto
grande, o *single knapsack problem* bidimensional, com itens regulares
(retângulos) ou irregulares. Abaixo de 100% de carga todas as peças podem caber,
e o problema se reduz a arranjá-las.

Uma formulação alternativa, também comum, é usar várias chapas e colocar todas
as peças minimizando o número de chapas (*bin packing*; Lodi, Martello e
Monaci, 2002). Este projeto usa uma chapa só.

## Peças retangulares: MaxRects com Best Short Side Fit

A chapa é representada pela lista dos maiores retângulos livres (*maximal
rectangles*), que podem se sobrepor. Cada peça é testada no canto superior
esquerdo de cada espaço livre, em pé e girada. Vence a tentativa cuja menor
sobra lateral é a menor, o critério *Best Short Side Fit*. Depois da colocação,
cada espaço invadido é dividido em até quatro faixas, e as faixas contidas em
outras são removidas. Método e critério: Jylänki (2010).

O guloso tenta as peças por área decrescente, prática comum nas heurísticas
construtivas de empacotamento (Hopper e Turton, 2001).

## Peças irregulares: malha e primeira posição livre

Chapa e peças são discretizadas numa malha de células quadradas (10 mm por
padrão): é a representação *raster* descrita por Bennell e Oliveira (2008).
Cada peça é um conjunto de células ligadas pelos lados; tocar só pela diagonal
não conecta. As sobras de borda menores que uma célula contam como desperdício.

A peça varre a chapa linha por linha, da esquerda para a direita, e fica na
primeira posição em que nenhuma célula colide. É uma variação em malha da
heurística *bottom-left* de Baker, Coffman e Rivest (1980), com a origem no
canto superior esquerdo. A orientação original é testada na chapa inteira antes
de qualquer rotação. Essa ordem de teste é uma escolha deste projeto.

A ocupação fica num único inteiro usado como tabuleiro de bits (a célula
(x, y) é o bit `y·colunas + x`), e o teste de colisão usa deslocamentos e
operações lógicas sobre esse inteiro. É só uma forma mais rápida de fazer a
mesma busca: os resultados são idênticos aos do teste célula a célula.

## Algoritmo genético

Nos dois modos, o cromossomo é uma permutação das peças (a ordem de tentativa)
e o decodificador é o mesmo do guloso. Essa combinação de cromossomo de ordem
com heurística de posicionamento vem de Jakobs (1996) e foi avaliada
empiricamente por Hopper e Turton (2001). O guloso, portanto, é o mesmo
decodificador aplicado a uma única ordem.

| Componente | Escolha | Fonte |
| --- | --- | --- |
| Cromossomo | permutação das peças | Jakobs (1996) |
| População inicial | ordem do guloso + ordens aleatórias | escolha do projeto |
| Aptidão | (área colocada, nº de peças), comparadas nessa ordem | escolha do projeto |
| Seleção | torneio de 3 indivíduos | Goldberg (1989) |
| Cruzamento | cruzamento ordenado (OX) | atribuído a Davis (1985) |
| Mutação | troca de duas posições, probabilidade 0,15 | Goldberg (1989) |
| Elitismo | os 2 melhores passam intactos | Goldberg (1989) |
| Parâmetros | população 24, 40 gerações, nos dois modos | escolha do projeto |

Como a ordem do guloso está na população inicial e o elitismo preserva o
melhor indivíduo, o genético nunca termina pior que o guloso. Ele busca só a
ordem; posição e orientação continuam sendo decididas pelo decodificador.

## Geração das peças

Todas as peças são geradas com semente, e cada cenário entrega a mesma lista ao
guloso e ao genético.

- **Retangulares:** largura e altura independentes, entre 10% e 40% do lado
  correspondente da chapa.
- **Irregulares:** sorteia-se um retângulo de referência (10% a 40% da chapa,
  em células) e uma forma que ocupa de 40% a 70% dele. A forma cresce a partir
  de uma célula, acrescentando a cada passo uma célula vizinha sorteada: um
  processo do tipo do modelo de crescimento de Eden (1961). As formas são
  sempre conectadas e repetíveis, mas não são uma amostra uniforme de todos os
  poliominós, e podem ter buracos internos.
- **Controle:** igual ao irregular, com preenchimento de 100% (a forma é o
  retângulo de referência inteiro).
- **Quantidade de peças:** número fixo (`quantidade`) ou até atingir uma carga
  (`carga_percentual`), sem ultrapassá-la. O benchmark usa a carga.

Os limites de 10% a 40% e de 40% a 70% são escolhas do projeto.

## Métricas

- **Carga:** `100 · soma das áreas de todas as peças / área da chapa`.
- **Desperdício:** `100 · (área da chapa − área colocada) / área da chapa`.
- **Tempo:** milissegundos de execução; depende da máquina.
- **Verificações:** posições candidatas examinadas pelo decodificador. No
  genético, ordens repetidas não são decodificadas de novo. Não inclui o custo
  dos operadores genéticos e não substitui a análise de complexidade.

## Complexidade

Para *n* peças, *G* gerações e população *P*:

- **Retangular, guloso:** ordenação O(n log n) e decodificação O(n³) no pior
  caso, por causa da manutenção quadrática da lista de espaços livres.
- **Retangular, genético:** O(G · P · n³), sem descontar as ordens repetidas.
- **Malha, guloso:** O(n · R · C · A/w), onde R é o número de orientações (até
  8), C o número de células da peça, A o número de células da chapa e w o
  tamanho da palavra da máquina (as operações de bits tratam w células de uma
  vez).
- **Malha, genético:** O(G · P · n · R · C · A/w).

São limites superiores desta implementação; não dizem qual algoritmo encontra
a melhor solução.

## Referências

Artigos de periódico de 2023 em diante (exigência do enunciado) estão marcados
com ★. Todas as referências com DOI foram conferidas no registro do Crossref.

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
5. ★ FANG, J.; RAO, Y.; SHI, M. A deep reinforcement learning algorithm for the
   rectangular strip packing problem. *PLOS ONE*, v. 18, n. 3, e0282598,
   2023. DOI: [10.1371/journal.pone.0282598](https://doi.org/10.1371/journal.pone.0282598).
   Escolhe a ordem das peças com aprendizado por reforço e as posiciona com
   MaxRects e *bottom-left*: a mesma divisão "ordem + decodificador" deste
   trabalho, com outro método para a ordem.
6. GOLDBERG, D. E. *Genetic Algorithms in Search, Optimization, and Machine
   Learning*. Reading: Addison-Wesley, 1989.
7. HOPPER, E.; TURTON, B. C. H. An empirical investigation of meta-heuristic
   and heuristic algorithms for a 2D packing problem. *European Journal of
   Operational Research*, v. 128, n. 1, p. 34–57, 2001.
   DOI: [10.1016/S0377-2217(99)00357-4](https://doi.org/10.1016/S0377-2217(99)00357-4).
8. HOPPER, E.; TURTON, B. C. H. A review of the application of meta-heuristic
   algorithms to 2D strip packing problems. *Artificial Intelligence Review*,
   v. 16, n. 4, p. 257–300, 2001. DOI: [10.1023/A:1012590107280](https://doi.org/10.1023/A:1012590107280).
9. JAKOBS, S. On genetic algorithms for the packing of polygons. *European
   Journal of Operational Research*, v. 88, n. 1, p. 165–181, 1996.
   DOI: [10.1016/0377-2217(94)00166-9](https://doi.org/10.1016/0377-2217(94)00166-9).
10. JYLÄNKI, J. *A Thousand Ways to Pack the Bin: a practical approach to
    two-dimensional rectangle bin packing*. 2010. Texto e código de
    referência: <https://github.com/juj/RectangleBinPack>.
11. ★ LAMAS-FERNANDEZ, C.; BENNELL, J. A.; MARTINEZ-SYKORA, A. Voxel-based
    solution approaches to the three-dimensional irregular packing problem.
    *Operations Research*, v. 71, n. 4, p. 1298–1317, 2023.
    DOI: [10.1287/opre.2022.2260](https://doi.org/10.1287/opre.2022.2260).
    Representa peças irregulares por células (voxels), a versão 3D da malha
    usada aqui, e as resolve com meta-heurísticas.
12. LODI, A.; MARTELLO, S.; MONACI, M. Two-dimensional packing problems: a
    survey. *European Journal of Operational Research*, v. 141, n. 2,
    p. 241–252, 2002. DOI: [10.1016/S0377-2217(02)00123-6](https://doi.org/10.1016/S0377-2217(02)00123-6).
13. LODI, A.; MARTELLO, S.; VIGO, D. Heuristic and metaheuristic approaches
    for a class of two-dimensional bin packing problems. *INFORMS Journal on
    Computing*, v. 11, n. 4, p. 345–357, 1999.
    DOI: [10.1287/ijoc.11.4.345](https://doi.org/10.1287/ijoc.11.4.345).
14. ★ MENG, L.; DING, L.; MUSHTAQ, R. T.; ANWAR, S.; KHAN, A. M. Efficient
    packing of 2D irregular parts: a hybrid approach incorporating a modified
    genetic algorithm and image processing. *Mathematics*, v. 12, n. 22,
    3470, 2024. DOI: [10.3390/math12223470](https://doi.org/10.3390/math12223470).
    Algoritmo genético modificado com representação por imagem (pixels) para
    peças irregulares. Só o resumo foi consultado.
15. WÄSCHER, G.; HAUßNER, H.; SCHUMANN, H. An improved typology of cutting and
    packing problems. *European Journal of Operational Research*, v. 183, n. 3,
    p. 1109–1130, 2007. DOI: [10.1016/j.ejor.2005.12.047](https://doi.org/10.1016/j.ejor.2005.12.047).
