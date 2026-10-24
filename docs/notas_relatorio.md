# Notas para o relatório

Registro das decisões de método tomadas durante o desenvolvimento e do que os
dados mostram até agora. Os números vêm de `resultados/benchmark.csv`, gerado
em 10/10/2026 com `python -m packing.benchmark --saida resultados/benchmark.csv`
(semente 0, população 24, 40 gerações, célula de 10 mm, sem espelhamento).

**Reprodutibilidade.** Em 23/10/2026 o CSV ganhou as colunas `populacao`,
`geracoes`, `celula_mm` e `espelhamento`, preenchidas com a configuração acima,
que foi a usada na execução. Depois de mudanças no código (o registro de passos
para a interface), as 72 linhas com carga até 300% foram refeitas com
`python -m packing.resultados --conferir --ate-carga 300` e saíram idênticas,
exceto o tempo. O mesmo comando, sem `--ate-carga`, refaz tudo.

## 1. Os cenários são definidos por carga, não por quantidade de peças

**Carga** = soma das áreas de todas as peças do cenário, em % da área da
chapa. O gerador sorteia peças até chegar à carga pedida, sem ultrapassá-la.
A quantidade de peças passa a ser consequência e fica registrada no CSV
(`quantidade_pecas`), junto com a carga pedida (`carga_alvo_percentual`) e a
que realmente saiu (`carga_percentual`).

**Por que mudamos.** A primeira versão do benchmark fixava a quantidade (20,
200, 500 e 1000 peças). Isso não era comparável entre os modos, porque uma
peça irregular ocupa de 40% a 70% da caixa que um retângulo ocuparia inteira:

| 20 peças | Carga resultante |
| --- | --- |
| Retangular | 112% a 125% da chapa |
| Irregular | 58% a 74% da chapa |

Com carga abaixo de 100% todas as peças cabem; quando cabem, o desperdício é
fixado pelas peças e guloso e genético empatam obrigatoriamente. Ou seja, o
empate do irregular com 20 peças era efeito da carga, não da topologia. Os
resultados dessa versão antiga estão guardados em
`resultados/benchmark_por_quantidade.csv`, só como histórico.

## 2. Níveis de carga escolhidos e o que cada um testa

| Carga | Peças (ret. / irreg.) | O que o nível testa |
| --- | --- | --- |
| 75% | ~12 / ~23 | Folga. Tudo deveria caber; o esperado é empate. Serve de verificação: se aparecer diferença aqui, é porque um algoritmo não conseguiu arrumar peças que cabiam. |
| 100% | ~16 / ~30 | Arranjo puro. A área das peças é quase igual à da chapa; quem arruma melhor deixa menos peças de fora. |
| 150% | ~23 / ~44 | Leve excesso. Além de arrumar, é preciso deixar algumas peças de fora. |
| 300% | ~43 / ~86 | Excesso moderado. |
| 1000% | ~155 / ~290 | Excesso grande. |
| 5000% | ~800 / ~1500 | Teste de escala. É o equivalente do antigo cenário de 1000 peças. |

O nível de 5000% vale pelo **tempo de execução**, não pela qualidade: com
tantas peças sobrando, sempre há uma pequena para tapar cada buraco, o
desperdício se aproxima de zero para qualquer método razoável e a diferença
entre os algoritmos encolhe. Para comparar qualidade, os níveis informativos
são 100%, 150% e 300%.

## 3. Com carga acima de 100%, o problema inclui escolher as peças

Acima de 100% nem tudo cabe, então o algoritmo decide também *quais* peças
usar. Isso não é um erro de método: é um problema conhecido e legítimo
(variante "mochila" do empacotamento bidimensional, em que se maximiza a área
aproveitada de uma única chapa), e corresponde à situação real de ter mais
pedidos do que material. A função de aptidão do genético (área alocada) já é a
medida correta para ele.

O que precisa constar no relatório:

- Dizer explicitamente que, acima de 100%, mede-se arranjo **e** seleção; a
  100% ou menos, só arranjo.
- Não comparar desperdícios entre níveis de carga como se fossem o mesmo
  problema: o desperdício cai com a carga porque há mais peças para escolher,
  não porque o algoritmo ficou melhor.
- O guloso ordena por área decrescente, um critério pensado para arranjo. Com
  muito excesso ele insiste nas peças maiores, o que não é necessariamente a
  melhor seleção; parte do ganho do genético nesses níveis vem de escolher
  melhor, não de arrumar melhor.

## 4. O que foi corrigido para a comparação ser justa

A hipótese inicial era: *o genético é melhor no geral, mas não traz ganho com
peças irregulares*. Na primeira versão do código o genético de fato empatava
com o guloso no modo irregular, mas por três motivos que não eram a topologia:

1. **Orçamento de busca diferente.** O genético irregular usava 8 indivíduos
   e 5 gerações; o retangular, 24 e 40. Hoje os dois usam 24 e 40.
2. **Carga diferente.** Descrito na seção 1.
3. **Decodificador diferente.** O modo retangular usa MaxRects e o irregular
   usa busca em malha, então duas coisas mudavam ao mesmo tempo. Foi criado o
   modo `controle`: retângulos descritos em malha, com o mesmo gerador, a
   mesma malha e o mesmo decodificador do irregular. A comparação que isola a
   topologia é **irregular contra controle**.

Para o orçamento igual ser viável, o teste de encaixe em malha foi reescrito
com operações de bits. A mudança é só de velocidade: os resultados foram
conferidos contra a versão original em 250 cenários aleatórios e são
idênticos.

A cor das peças é atribuída em sequência, sem sorteio, para não consumir
números do gerador aleatório e não interferir nas formas.

## 5. O que os dados mostram

Desperdício médio das três chapas, em %:

| Carga | Retangular: guloso → genético | Controle: guloso → genético | Irregular: guloso → genético |
| --- | --- | --- | --- |
| 75% | 27,7 → 27,7 | 26,7 → 26,7 | 26,8 → 26,6 |
| 100% | 14,2 → 8,1 | 11,8 → 4,5 | 22,1 → 18,1 |
| 150% | 15,0 → 5,7 | 7,5 → 2,9 | 18,5 → 14,1 |
| 300% | 8,3 → 3,9 | 5,2 → 2,3 | 17,2 → 13,1 |
| 1000% | 6,4 → 2,8 | 1,1 → 0,1 | 12,8 → 10,7 |
| 5000% | 5,0 → 2,7 | 0,3 → 0,0 | 9,9 → 8,2 |

Quanto do desperdício do guloso o genético elimina:

| Carga | Retangular | Controle | Irregular |
| --- | --- | --- | --- |
| 100% | 43% | 62% | 18% |
| 150% | 62% | 62% | 24% |
| 300% | 53% | 56% | 24% |
| 1000% | 56% | 89% | 16% |
| 5000% | 46% | 100% | 17% |

Leitura:

- **A hipótese, como estava escrita, não se confirma:** com comparação justa
  o genético melhora o irregular em todos os níveis acima de 75% (de 1,7 a
  4,4 pontos percentuais em média).
- **Uma versão mais fraca dela se sustenta como indicativo:** com retângulos
  (modos retangular e controle) o genético elimina cerca de metade ou mais do
  desperdício do guloso; com peças irregulares, cerca de um quinto. Em pontos
  percentuais o ganho é parecido (por exemplo, 4,4 no irregular e 4,6 no
  controle a 150%), mas o irregular parte de um desperdício muito maior e
  continua longe do controle depois da busca.
- **A topologia pesa mais que o algoritmo:** a 150%, trocar guloso por
  genético reduz o desperdício do irregular de 18,5% para 14,1%; trocar peças
  irregulares por retângulos, com o mesmo guloso, reduz de 18,5% para 7,5%.
- **A 75% há empate**, como esperado. A única exceção é a chapa 400x400 no
  irregular, em que o guloso deixou uma peça de fora e o genético encaixou
  todas.
- **Explicação provável, ainda não testada:** o genético só altera a ordem
  das peças. Com retângulos, mudar a ordem muda bastante o encaixe; com peças
  recortadas, sobram vãos que nenhuma ordem preenche, porque a menor peça
  disponível é maior que eles.

Tempo: o maior caso (irregular, 500x700, 5000%, 1482 peças) leva 103 s no
genético e 1,1 s no guloso. O genético retangular não passa de 2,2 s em
nenhum cenário. O experimento inteiro roda em menos de 5 minutos.

## 6. Empates quando as peças são definidas por quantidade

**Observação que motivou a investigação (23/10/2026).** Na interface, gerando
peças por quantidade, o modo irregular parecia empatar sempre: guloso e
genético com o mesmo desperdício.

**Experimento.** `python -m packing.empates --saida resultados/empates_por_quantidade.csv`:
3 modos × 3 chapas (300×200, 400×400, 500×700) × 10 quantidades (5 a 100
peças) × 8 sementes = 720 cenários, genético com população 24 e 40 gerações.
Cada célula da tabela abaixo reúne 24 cenários (3 chapas × 8 sementes).

| Peças | Retangular: carga / empates | Controle: carga / empates | Irregular: carga / empates |
| --- | --- | --- | --- |
| 5 | 32% / 100% | 30% / 100% | 17% / 100% |
| 10 | 62% / 100% | 60% / 100% | 34% / 100% |
| 15 | 93% / 33% | 92% / 42% | 51% / 100% |
| 20 | 121% / 0% | 122% / 4% | 67% / 79% |
| 25 | 153% / 0% | 156% / 0% | 84% / 21% |
| 30 | 186% / 0% | 187% / 4% | 101% / 0% |
| 40 | 258% / 4% | 248% / 0% | 133% / 0% |
| 50 | 324% / 4% | 313% / 8% | 165% / 0% |
| 70 | 454% / 4% | 437% / 8% | 230% / 0% |
| 100 | 636% / 0% | 628% / 8% | 334% / 0% |

**O que explica os empates.** Em todos os 720 cenários, sempre que o guloso
conseguiu colocar todas as peças, o genético empatou. Não é coincidência, é uma
consequência do objetivo: o genético maximiza a área colocada, e se todas as
peças já estão na chapa não existe área a ganhar. Por isso, abaixo de 100% de
carga, o empate é obrigatório sempre que tudo cabe.

**Por que o irregular empata até quantidades maiores.** Uma peça irregular
ocupa de 40% a 70% da sua caixa, enquanto um retângulo ocupa a caixa inteira.
A mesma quantidade de peças irregulares cobre, então, pouco mais da metade da
chapa: 20 peças irregulares somam 67% da chapa, contra 121% para 20
retângulos. Com 20 peças (o valor padrão do modo "por quantidade" na
interface), quase sempre todas as irregulares cabem, e os dois algoritmos
empatam. É o efeito de carga já descrito na seção 1, agora medido com mais
sementes.

**O que acontece quando sobra peça.** Com carga acima de ~100%, o modo
irregular **não empatou em nenhum cenário**, e o genético reduziu o
desperdício em 2,4 a 3,9 pontos percentuais em média, um ganho da mesma ordem
dos outros modos. Já retangular e controle ainda empataram em alguns cenários
(até 8%), em que o guloso já chegava a uma solução que o genético não melhorou.

**Leitura para o relatório.**

- O empate observado por quantidade é um efeito da carga (todas as peças
  cabem), não uma limitação do genético com peças irregulares.
- Para comparar algoritmos, só fazem sentido cenários em que sobram peças; por
  isso o benchmark principal é definido por carga.
- Este experimento reforça a seção 5: o genético melhora o irregular em pontos
  percentuais tanto quanto os outros modos. A diferença está no desperdício
  que sobra depois da busca, bem maior com peças irregulares.

## 7. Limitações a declarar

- **Uma semente por cenário.** Cada célula das tabelas é a média de apenas
  três chapas, uma execução cada. Não há intervalo de confiança; a diferença
  entre 18% e 24% dentro do irregular, por exemplo, não deve ser interpretada.
  Repetir com outras sementes (`--semente`) é o passo que transformaria o
  indicativo em evidência.
- **Carga real abaixo da pedida.** O gerador para antes de ultrapassar o
  alvo, então a carga real fica até alguns pontos abaixo (o pior caso foi
  93% para um alvo de 100%). O valor real está no CSV.
- **Tamanho das peças relativo à chapa.** Cada lado tem de 10% a 40% do lado
  da chapa, então cabem poucas dezenas de peças em qualquer chapa. O
  experimento não cobre o caso de muitas peças pequenas numa chapa grande.
- **Formas irregulares não uniformes.** O gerador cresce a forma célula a
  célula; não é uma amostra uniforme de todas as formas possíveis, e as
  formas podem ter buracos internos.
- **O genético só evolui a ordem.** Posição e rotação são decididas pelo
  decodificador. Um genético que também evoluísse a orientação poderia se
  sair diferente com peças irregulares.
- **Decodificador de malha simples.** Ele só gira a peça se ela não couber em
  lugar nenhum sem girar. Vale para irregular e controle igualmente, então
  não afeta a comparação entre os dois, mas afeta os valores absolutos.
- **Espelhamento desligado** neste experimento.
- **Uma chapa por cenário.** A opção de várias chapas (interface, menu e
  `--num-chapas` no benchmark) foi acrescentada depois e não entrou no
  experimento salvo. O CSV ganhou a coluna `quantidade_chapas`, preenchida com 1,
  que é o valor usado na execução.
- **Tempos** dependem da máquina; servem para comparar ordens de grandeza.
