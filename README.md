# Encaixe de peças em chapas: guloso × genético

Trabalho final de Otimização de Sistemas (PUC Minas), sugestão (c) do
enunciado: alocar placas numa chapa minimizando o espaço não utilizado, sem
sobreposição, e plotar a solução. O projeto compara dois algoritmos:

- **Guloso:** coloca as peças da maior para a menor, cada uma no melhor lugar
  disponível naquele momento, sem voltar atrás.
- **Genético:** usa o mesmo procedimento de encaixe, mas evolui uma população de
  ordens diferentes para as peças e fica com a melhor.

As peças podem ser **retangulares** (como no enunciado) ou **irregulares**
(recortadas, montadas numa malha de células), e o cenário pode ter **uma ou
mais chapas** iguais (cada peça vai para a primeira chapa em que couber). No experimento há ainda o modo
**controle**: retângulos na mesma malha do irregular, para isolar o efeito do
formato das peças.

## Versão online (não precisa instalar nada)

**Endereço:** <https://tpotm.onrender.com>

Basta abrir o endereço no navegador. O site fica num plano gratuito, que
"adormece" depois de 15 minutos sem acesso: o primeiro acesso depois disso pode
levar cerca de um minuto para carregar. Os cálculos também são mais lentos que
num computador comum, então simulações grandes do genético podem demorar alguns
segundos.

Instalar o projeto localmente só é necessário para rodar os testes, conferir os
resultados ou usar o menu do terminal (seções 2 a 4 abaixo).

## Conteúdo

```
manage.py              ponto de entrada do Django (interface e testes)
requirements.txt       dependências para pip
environment.yml        o mesmo ambiente, para Conda
render.yaml            configuração do deploy no Render
packing/               algoritmos e ferramentas (não depende do Django)
  algoritmos.py          guloso, genético, busca aleatória e os dois decodificadores
  geracao.py             geração das peças aleatórias (com semente)
  benchmark.py           experimento completo; grava o CSV
  resultados.py          resumo, estatísticas e conferência do CSV (os testes precisam da SciPy)
  empates.py             experimento dos empates por quantidade de peças
  simulacao.py           prepara o passo a passo usado pela interface
  menu.py                menu do terminal (python -m packing)
interface/             app Django: página, rotas da API, JS e CSS
tpotm_site/            configuração do Django
tests/                 testes automáticos
resultados/
  benchmark.csv            experimento principal (108 linhas), usado no relatório
  benchmark_repeticoes.csv 10 repetições com a busca aleatória (1350 linhas)
  empates_por_quantidade.csv   experimento dos empates (720 cenários)
  benchmark_por_quantidade.csv primeira versão do experimento, só como histórico
docs/
  fontes.md              modelagem do problema, origem dos algoritmos e referências
  notas_relatorio.md     decisões de método, resultados e limitações
```

## Algoritmos e fontes

| Parte | Origem |
| --- | --- |
| Encaixe de retângulos: MaxRects com Best Short Side Fit | Jylänki (2010) |
| Encaixe na malha: primeira posição livre, linha por linha | variação da heurística *bottom-left* (Baker; Coffman; Rivest, 1980) sobre representação *raster* (Bennell; Oliveira, 2008) |
| Genético combinado com uma heurística de posicionamento *bottom-left* | abordagem estudada por Hopper e Turton (2001) |
| Cruzamento ordenado (OX) | Davis (1985) |
| Seleção por torneio, mutação por troca e elitismo | |
| Busca aleatória com o mesmo limite de avaliações (controle do genético) | |
| Várias chapas: cada peça vai para a primeira chapa em que couber | |
| Ordem do guloso: área decrescente | |
| Geração das peças irregulares | processo do tipo do modelo de crescimento de Eden (1961) |

Só estão creditadas as origens que conseguimos confirmar numa fonte. As linhas
em branco são técnicas comuns cuja origem não confirmamos, ou escolhas deste
projeto. Referências completas, com DOI, em [docs/fontes.md](docs/fontes.md).

## Instalação local (opcional)

O projeto precisa de **Python 3.10 ou mais novo** (foi testado no 3.11). Os
algoritmos usam só a biblioteca padrão do Python; o Django é a interface web, e
`whitenoise` e `gunicorn` só são usados no servidor.

Todos os comandos abaixo devem ser rodados **dentro da pasta do projeto** (a que
contém `manage.py`).

**Opção A, com pip (ambiente virtual):**

```bash
# Linux / macOS
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

```powershell
# Windows (PowerShell)
py -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

**Opção B, com Conda:**

```bash
conda env create -f environment.yml
conda activate tpotm
```

## 1. Interface web

```bash
python manage.py runserver
```

Abra **http://127.0.0.1:8000/** no navegador. Para encerrar, use `Ctrl+C` no
terminal. Não há banco de dados nem login, então não é preciso rodar `migrate`.
Se a porta 8000 estiver ocupada, use outra: `python manage.py runserver 8001`.

A página tem duas abas.

**Simulação.** Escolha o modo (retangular ou irregular), o algoritmo, o tamanho
e a quantidade de chapas (1 a 4) e as peças, e clique em **Simular**. O (i) ao lado de "Cenário" explica
cada campo. A chapa abre já com a solução plotada, com as peças numeradas; o
botão **Baixar imagem** a salva em PNG, com a área ocupada na legenda. **Ver o
passo a passo** mostra como o algoritmo chegou nela:

- No **retangular**, cada peça é testada em cada espaço livre, em pé e girada.
  Tentativas que cabem aparecem em verde e as que não cabem em vermelho
  tracejado; a escolhida é a de menor sobra.
- No **irregular**, a peça varre a chapa linha por linha até achar uma posição
  sem colisão. As células que colidem ficam vermelhas.
- **Reproduzir**, **Peça anterior** e **Próxima peça** controlam a animação, e a
  velocidade vai de 0 a 10. As setas do teclado e a barra de espaço também
  funcionam.
- No **genético**, a visão **Evolução** mostra o desperdício de cada indivíduo
  ao longo das gerações e o melhor layout de cada uma. A visão **Passo a passo
  da melhor ordem** mostra o encaixe da ordem vencedora.

O tempo exibido na simulação inclui o registro dos passos para a animação. Para
comparar tempos, use o benchmark.

**Benchmark.** Lê `resultados/benchmark.csv` e mostra:

- desperdício por carga em cada modo;
- quanto do desperdício do guloso o genético elimina;
- tempo de execução por número de peças;
- a tabela completa, que pode ser filtrada e ordenada.

Também é possível abrir outro CSV do computador.

## 2. Menu no terminal (sem interface)

```bash
python -m packing
```

O menu tem as opções: simular um cenário (guloso e genético nas mesmas peças,
com o layout desenhado em texto), rodar o benchmark (rápido ou completo), ver o
resumo dos resultados salvos, conferir esses resultados, rodar os testes e abrir
a interface web.

## 3. Validar o código

```bash
python manage.py test
```

O resultado esperado termina em `OK`. Os testes conferem, entre outras coisas:

- nenhuma peça sai da chapa nem se sobrepõe a outra, nos três modos;
- todas as peças geradas são conectadas, com cor válida e tamanho dentro dos
  limites;
- a mesma semente sempre gera as mesmas peças e o mesmo resultado;
- o genético nunca fica pior que o guloso (ele começa da ordem do guloso e
  nunca descarta o melhor indivíduo);
- a busca aleatória também nunca fica pior que o guloso, repete o resultado
  com a mesma semente e começa pelas mesmas ordens que a população inicial do
  genético;
- o benchmark com repetições usa sementes diferentes em cada repetição, e o
  resumo estatístico, o teste t pareado e o teste de Wilcoxon dão os valores
  esperados (esses testes são pulados se a SciPy não estiver instalada);
- o passo a passo mostrado na interface leva exatamente ao layout que o
  algoritmo devolveu, e pedir esse registro não altera o resultado;
- a geração por carga nunca ultrapassa a carga pedida;
- a interface carrega, a API responde e recusa parâmetros inválidos.

## 4. Validar os resultados

Os resultados usados no relatório estão em `resultados/benchmark.csv`: 3 chapas
(300×200, 400×400 e 500×700 mm) × 6 cargas (75% a 5000%) × 3 modos, cada um com
guloso e genético, totalizando 108 linhas. Cada linha registra a semente e a
configuração usadas.

**Resumo.** Para ver a média das três chapas:

```bash
python -m packing.resultados              # tabela no terminal
python -m packing.resultados --markdown   # a mesma tabela em Markdown
```

| Modo | Carga | Peças | Desperdício guloso (%) | Desperdício genético (%) | Ganho (p.p.) | Redução relativa | Tempo máx. genético (s) |
| --- | --- | --- | --- | --- | --- | --- | --- |
| retangular | 75% | 12–12 | 27,65 | 27,65 | 0,00 | 0% | 0,8 |
| retangular | 100% | 15–16 | 14,15 | 8,05 | 6,09 | 43% | 0,4 |
| retangular | 150% | 23–24 | 14,98 | 5,67 | 9,32 | 62% | 0,5 |
| retangular | 300% | 39–45 | 8,25 | 3,86 | 4,39 | 53% | 0,9 |
| retangular | 1000% | 151–162 | 6,37 | 2,78 | 3,59 | 56% | 0,8 |
| retangular | 5000% | 790–822 | 4,97 | 2,69 | 2,29 | 46% | 2,2 |
| irregular | 75% | 22–26 | 26,84 | 26,55 | 0,29 | 1% | 0,5 |
| irregular | 100% | 26–34 | 22,12 | 18,06 | 4,06 | 18% | 0,7 |
| irregular | 150% | 39–48 | 18,49 | 14,08 | 4,41 | 24% | 1,5 |
| irregular | 300% | 78–91 | 17,19 | 13,11 | 4,08 | 24% | 5,2 |
| irregular | 1000% | 277–309 | 12,75 | 10,68 | 2,07 | 16% | 26,0 |
| irregular | 5000% | 1478–1518 | 9,92 | 8,24 | 1,68 | 17% | 103,3 |
| controle | 75% | 10–12 | 26,71 | 26,71 | 0,00 | 0% | 0,4 |
| controle | 100% | 15–16 | 11,78 | 4,48 | 7,30 | 62% | 0,2 |
| controle | 150% | 23–25 | 7,53 | 2,89 | 4,64 | 62% | 0,6 |
| controle | 300% | 49–51 | 5,19 | 2,30 | 2,89 | 56% | 1,8 |
| controle | 1000% | 148–168 | 1,08 | 0,12 | 0,97 | 89% | 5,5 |
| controle | 5000% | 788–821 | 0,29 | 0,00 | 0,29 | 100% | 28,9 |

Na tabela, **ganho** é a diferença de desperdício entre guloso e genético, em
pontos percentuais. **Redução relativa** é quanto do desperdício do guloso o
genético eliminou.

**Conferência.** Todos os valores, exceto o tempo, são determinísticos: com a
mesma semente e a mesma configuração, saem iguais em qualquer máquina. Este
comando refaz cada cenário do CSV e compara peças, alocações, desperdício e
verificações:

```bash
python -m packing.resultados --conferir --ate-carga 300   # cerca de 1 a 2 minutos
python -m packing.resultados --conferir                   # tudo; vários minutos
```

O resultado esperado é `Todas as N linhas conferidas foram reproduzidas
exatamente`. O tempo não é comparado, porque depende da máquina.

**Empates por quantidade.** Com poucas peças, todas cabem na chapa e os dois
algoritmos empatam obrigatoriamente. O experimento que mede isso (720 cenários)
está em `resultados/empates_por_quantidade.csv`, e a análise em
`docs/notas_relatorio.md`, seção 6:

```bash
python -m packing.empates --resumo resultados/empates_por_quantidade.csv   # tabela
python -m packing.empates --saida resultados/empates_por_quantidade.csv    # refaz (cerca de 10 minutos)
```

**Repetições e controle.** O `benchmark.csv` tem uma instância (um conjunto
de peças) por chapa e carga. O `resultados/benchmark_repeticoes.csv` repete o
experimento com 10 sementes por chapa. São 3 chapas × 10 sementes = 30
instâncias por modo e carga, nas cargas de 75% a 1000%. A carga de 5000% ficou
de fora por causa do tempo.

Cada instância roda três algoritmos: o guloso, o genético e uma **busca
aleatória**. A busca aleatória usa o mesmo decodificador do genético e
decodifica ordens sorteadas ao acaso em vez de evoluí-las. A primeira ordem é a
do guloso. As seguintes saem do mesmo gerador e da mesma semente do genético,
então as 24 primeiras são a população inicial dele.

O limite é de 904 decodificações: a população inicial de 24 e mais 22 filhos em
cada uma das 40 gerações, porque os 2 melhores passam direto. A busca aleatória
usa as 904. O genético guarda as ordens já decodificadas e não decodifica uma
ordem repetida, por isso fica abaixo do limite. Por exemplo, na chapa de
400×400 com 6 sementes, ele decodificou em média 236 ordens no retangular a
100% e 535 a 300%. Pelo mesmo motivo, a busca aleatória costuma levar mais
tempo que o genético.

```bash
python -m packing.resultados resultados/benchmark_repeticoes.csv --estatisticas
python -m packing.resultados resultados/benchmark_repeticoes.csv --estatisticas --markdown
```

Para cada modo e carga, a tabela traz:

- **Guloso / Genético / Aleatória (%)**: o desperdício médio ± o desvio-padrão
  amostral entre as instâncias.
- **Redução relativa**: quanto do desperdício médio do guloso o genético
  eliminou.
- **Genético < guloso**: em quantas instâncias o genético desperdiçou menos que
  o guloso. Nas demais, os dois empataram.
- **Genético x aleatória (V/E/D)**: em quantas instâncias o genético desperdiçou
  menos (V), o mesmo (E) ou mais (D) que a busca aleatória.
- **p (t pareado) / p (Wilcoxon)**: os valores-p do teste t pareado e do teste
  de Wilcoxon (postos sinalizados), bilaterais, sobre o desperdício do genético
  e da busca aleatória em cada instância. O Wilcoxon descarta as instâncias
  empatadas e, se houver alguma, usa a aproximação normal. "—" quer dizer que
  todas as instâncias empataram e os testes não se aplicam.

Os testes usam a SciPy, que a interface não usa:

```bash
pip install scipy
```

Para refazer o experimento (cerca de 15 minutos) e conferir as cargas até 150%
(cerca de 2 minutos):

```bash
python -m packing.benchmark --repeticoes 10 --aleatoria --cargas 75 100 150 300 1000 --saida resultados/benchmark_repeticoes.csv
python -m packing.resultados resultados/benchmark_repeticoes.csv --conferir --ate-carga 150
```

**Gerar tudo de novo:**

```bash
python -m packing.benchmark --saida resultados/benchmark.csv
```

O experimento completo leva alguns minutos e mostra o progresso no terminal. As
opções `--chapas`, `--cargas`, `--modos`, `--semente`, `--populacao`,
`--geracoes`, `--celula-mm`, `--espelhar`, `--num-chapas` (chapas iguais por
cenário; o padrão é 1), `--repeticoes` (sementes por chapa; o padrão é 1) e
`--aleatoria` (inclui a busca aleatória) mudam o experimento; veja
`python -m packing.benchmark --help`. Para medir tempos, rode com a máquina sem
outras tarefas pesadas.

## Publicar no Render

O arquivo `render.yaml` já descreve o serviço. Com o projeto num repositório do
GitHub:

1. Em [render.com](https://render.com), entre com a conta do GitHub.
2. **New > Blueprint**, escolha o repositório e confirme. O Render lê o
   `render.yaml`, instala as dependências, gera a chave secreta e publica.
3. O endereço gerado aparece no topo da página do serviço (o deste projeto é
   <https://tpotm.onrender.com>).

A cada `git push` no repositório, o Render publica a nova versão sozinho.

## Documentação

- [docs/fontes.md](docs/fontes.md): modelagem do problema, como cada algoritmo
  funciona e de onde vem, métricas, complexidade e referências.
- [docs/notas_relatorio.md](docs/notas_relatorio.md): decisões de método (por que
  carga em vez de quantidade, o modo controle, a justiça da comparação),
  resultados e limitações a declarar no relatório.
