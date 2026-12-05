"""Estruturas de dados e algoritmos de encaixe (guloso e genético).

ORGANIZAÇÃO
-----------
1. Estruturas de dados: chapa, peças, posições e resultado.
2. Modo retangular: decodificador MaxRects com critério Best Short Side Fit.
3. Algoritmo genético: busca da melhor ordem das peças (serve aos dois modos),
   e a busca aleatória que serve de controle para ele.
4. Modo irregular: peças em malha (poliominós), primeira posição livre.

IDEIA CENTRAL
-------------
Guloso e genético usam o mesmo DECODIFICADOR, uma função que recebe uma ordem
de peças e as coloca na chapa uma a uma. O guloso decodifica uma ordem fixa
(maior área primeiro); o genético evolui muitas ordens e fica com a melhor.
O genético não escolhe posição nem rotação: isso é sempre do decodificador.
Combinar um algoritmo genético com uma heurística de posicionamento do tipo
bottom-left é a abordagem estudada por Hopper e Turton (2001).

A busca aleatória usa o mesmo decodificador e o mesmo número de avaliações do
genético, mas sorteia as ordens em vez de evoluí-las. Serve de controle: a
diferença entre os dois mede o que a seleção, o cruzamento e a mutação
acrescentam a simplesmente testar muitas ordens.

Com várias chapas iguais, cada peça vai para a primeira chapa em que couber.

FONTES (só o que foi confirmado; o resto é escolha deste projeto)
------
- MaxRects e Best Short Side Fit: Jylänki (2010).
- Heurística bottom-left: Baker, Coffman e Rivest (1980); aqui o eixo y cresce
  para baixo, então a varredura começa no canto superior esquerdo.
- Representação em malha (raster) para peças irregulares: Bennell e
  Oliveira (2008).
- Cruzamento ordenado (OX): Davis (1985).
- Referências completas em docs/fontes.md.

CONVENÇÕES
----------
- Origem (0, 0) no canto superior esquerdo; x cresce para a direita, y para baixo.
- Nomes com "_" são internos; a API pública é o que packing/__init__.py exporta.
- No modo retangular as medidas estão em mm. No irregular, x e y das posições
  contam células (multiplique por tamanho_celula_mm para obter mm).
"""

from __future__ import annotations

from collections import deque
from dataclasses import dataclass
from random import Random
from string import hexdigits
from time import perf_counter_ns
from typing import Callable, TypeVar


# ============================================================================
# 1. ESTRUTURAS DE DADOS
# ============================================================================
# Imutáveis (frozen): podem ser comparadas, usadas em conjuntos e nunca mudam
# no meio do algoritmo. A validação fica em __post_init__.


@dataclass(frozen=True)
class Chapa:
    largura: int
    altura: int

    def __post_init__(self) -> None:
        if self.largura <= 0 or self.altura <= 0:
            raise ValueError("As dimensões da chapa precisam ser positivas.")

    @property
    def area(self) -> int:
        return self.largura * self.altura


COR_PADRAO = "#E3B091"


def _validar_cor(cor: str) -> None:
    # A cor vai parar no HTML/SVG da interface, então só aceita exatamente
    # "#" seguido de 6 dígitos hexadecimais.
    if (
        len(cor) != 7
        or cor[0] != "#"
        or any(digito not in hexdigits for digito in cor[1:])
    ):
        raise ValueError("A cor da peça precisa estar no formato hexadecimal #RRGGBB.")


@dataclass(frozen=True)
class PecaRetangular:
    identificador: str
    largura: int
    altura: int
    # Só para desenhar; nenhum algoritmo usa a cor.
    cor: str = COR_PADRAO

    def __post_init__(self) -> None:
        if not self.identificador:
            raise ValueError("A peça precisa de um identificador.")
        if self.largura <= 0 or self.altura <= 0:
            raise ValueError("As dimensões da peça precisam ser positivas.")
        _validar_cor(self.cor)

    @property
    def area(self) -> int:
        return self.largura * self.altura


@dataclass(frozen=True)
class PecaIrregular:
    """Peça formada por células quadradas de uma malha (um "poliominó").

    `celulas` é uma tupla de pares (x, y). Exemplo, um "L" de 4 células:

        celulas = ((0, 0), (0, 1), (0, 2), (1, 2))      X .
                                                        X .
                                                        X X

    A forma precisa estar normalizada (encostada em x=0 e y=0), para que duas
    peças com o mesmo desenho tenham a mesma tupla.
    """

    identificador: str
    celulas: tuple[tuple[int, int], ...]
    cor: str

    def __post_init__(self) -> None:
        if not self.identificador:
            raise ValueError("A peça precisa de um identificador.")
        if not self.celulas or len(set(self.celulas)) != len(self.celulas):
            raise ValueError("A peça precisa ter células únicas.")
        if any(x < 0 or y < 0 for x, y in self.celulas):
            raise ValueError("As células da peça não podem ter coordenadas negativas.")
        if min(x for x, _ in self.celulas) != 0 or min(y for _, y in self.celulas) != 0:
            raise ValueError("As células da peça precisam começar em (0, 0).")
        _validar_cor(self.cor)
        if not _forma_conectada(self.celulas):
            raise ValueError("Todas as células da peça precisam estar conectadas pelos lados.")

    @property
    def area_em_celulas(self) -> int:
        return len(self.celulas)

    # Largura e altura da caixa envolvente da forma.
    @property
    def largura_em_celulas(self) -> int:
        return max(x for x, _ in self.celulas) + 1

    @property
    def altura_em_celulas(self) -> int:
        return max(y for _, y in self.celulas) + 1


@dataclass(frozen=True)
class PosicaoRetangular:
    """Uma peça retangular já colocada na chapa.

    `largura` e `altura` são as dimensões COMO FORAM COLOCADAS: se
    `girada=True`, elas estão trocadas em relação à peça original. `chapa` é o
    índice da chapa (0 = primeira).
    """

    identificador: str
    x: int
    y: int
    largura: int
    altura: int
    girada: bool
    cor: str = COR_PADRAO
    chapa: int = 0

    @property
    def area(self) -> int:
        return self.largura * self.altura


@dataclass(frozen=True)
class PosicaoIrregular:
    """Uma peça irregular já colocada na chapa.

    - `x`, `y`: deslocamento da peça na malha, em CÉLULAS (não em mm).
    - `celulas`: a forma já rotacionada/espelhada, relativa a (x, y). A célula
      (dx, dy) da peça ocupa a célula (x + dx, y + dy) da chapa.
    - `rotacao_graus` / `espelhada`: só descrevem qual transformação foi usada;
      `celulas` já vem com ela aplicada, então para desenhar basta `celulas`.
    - `chapa`: índice da chapa (0 = primeira).
    """

    identificador: str
    x: int
    y: int
    celulas: tuple[tuple[int, int], ...]
    tamanho_celula_mm: int
    cor: str
    rotacao_graus: int
    espelhada: bool
    chapa: int = 0

    @property
    def area(self) -> int:
        # Convertida para mm² para ficar na mesma unidade de Chapa.area.
        return len(self.celulas) * self.tamanho_celula_mm**2


@dataclass(frozen=True)
class ResultadoEmpacotamento:
    """O que todo algoritmo devolve. `chapa` são as dimensões de cada chapa;
    há `quantidade_chapas` chapas iguais."""

    chapa: Chapa
    posicoes: tuple[PosicaoRetangular | PosicaoIrregular, ...]
    identificadores_nao_alocados: tuple[str, ...]
    tempo_ms: float
    # Posições candidatas examinadas: medida de esforço que, ao contrário de
    # tempo_ms, não depende da máquina.
    verificacoes: int
    algoritmo: str
    quantidade_chapas: int = 1

    @property
    def area_disponivel(self) -> int:
        return self.chapa.area * self.quantidade_chapas

    @property
    def area_usada(self) -> int:
        return sum(posicao.area for posicao in self.posicoes)

    @property
    def aproveitamento_percentual(self) -> float:
        return 100 * self.area_usada / self.area_disponivel

    @property
    def desperdicio_percentual(self) -> float:
        return 100 - self.aproveitamento_percentual


@dataclass(frozen=True)
class GeracaoGenetico:
    """Retrato de uma geração do genético, para visualizar a evolução.

    `areas_alocadas` traz a área (mm²) que cada indivíduo da população
    conseguiu alocar, do melhor para o pior. `melhor_ordem` e
    `melhor_posicoes` descrevem o melhor indivíduo encontrado até ali.
    """

    numero: int
    areas_alocadas: tuple[int, ...]
    melhor_ordem: tuple[str, ...]
    melhor_posicoes: tuple[PosicaoRetangular | PosicaoIrregular, ...]


# Registro de passos, usado só pela simulação visual: os decodificadores
# anotam nesta lista cada ação ("peça X", "tentativa", "colocada"). Com None
# (o padrão, e sempre no benchmark) nada é anotado e o resultado é o mesmo.
Registro = list[dict]


@dataclass(frozen=True)
class _EspacoLivre:
    """Retângulo vazio da chapa onde ainda cabe alguma coisa (modo retangular)."""

    x: int
    y: int
    largura: int
    altura: int


@dataclass
class _Contador:
    # Mutável: é repassado entre as funções, que vão somando as verificações.
    verificacoes: int = 0


def _forma_conectada(celulas: tuple[tuple[int, int], ...]) -> bool:
    """Diz se as células formam uma peça só, ligadas pelos lados (não pela
    diagonal). Busca em largura a partir da primeira célula."""
    conjunto = set(celulas)
    visitadas = {celulas[0]}
    fila = deque([celulas[0]])
    while fila:
        x, y = fila.popleft()
        for vizinha in ((x + 1, y), (x - 1, y), (x, y + 1), (x, y - 1)):
            if vizinha in conjunto and vizinha not in visitadas:
                visitadas.add(vizinha)
                fila.append(vizinha)
    return len(visitadas) == len(conjunto)


def _validar_identificadores(pecas: tuple[PecaRetangular, ...] | tuple[PecaIrregular, ...]) -> None:
    identificadores = [peca.identificador for peca in pecas]
    if len(identificadores) != len(set(identificadores)):
        raise ValueError("Os identificadores das peças precisam ser únicos.")


def _validar_quantidade_chapas(quantidade_chapas: int) -> None:
    if quantidade_chapas < 1:
        raise ValueError("É preciso pelo menos uma chapa.")


# ============================================================================
# 2. MODO RETANGULAR — MaxRects com Best Short Side Fit (Jylänki, 2010)
# ============================================================================
# A chapa é descrita pela lista dos maiores retângulos vazios (espaços livres),
# que podem se sobrepor entre si.
#
#   Chapa vazia: 1 espaço livre (a chapa toda).
#   Depois de colocar P no canto:
#
#       +-----+-----------+        espaço A = faixa à direita de P
#       |  P  |     A     |                   (altura inteira da chapa)
#       +-----+ . . . . . |        espaço B = faixa abaixo de P
#       |        B        |                   (largura inteira da chapa)
#       +-----------------+        A e B se sobrepõem no canto inferior direito
#
# Manter os retângulos máximos e sobrepostos, em vez de cortar a sobra em
# pedaços disjuntos, evita perder possibilidades de encaixe por um corte
# arbitrário. Cada colocação escolhe o espaço e a orientação
# (_buscar_posicao_retangular) e depois atualiza os espaços livres
# (_dividir_espacos_livres).


def _cruzam(
    espaco: _EspacoLivre, x: int, y: int, largura: int, altura: int
) -> bool:
    """Diz se o retângulo (x, y, largura, altura) invade o espaço livre.
    Encostar pela borda não conta."""
    return not (
        x >= espaco.x + espaco.largura
        or x + largura <= espaco.x
        or y >= espaco.y + espaco.altura
        or y + altura <= espaco.y
    )


def _contem(externo: _EspacoLivre, interno: _EspacoLivre) -> bool:
    """Diz se `interno` está inteiro dentro de `externo`."""
    return (
        interno.x >= externo.x
        and interno.y >= externo.y
        and interno.x + interno.largura <= externo.x + externo.largura
        and interno.y + interno.altura <= externo.y + externo.altura
    )


def _dividir_espacos_livres(
    espacos: list[_EspacoLivre],
    posicao: PosicaoRetangular,
    contador: _Contador,
) -> list[_EspacoLivre]:
    """Atualiza os espaços livres depois que uma peça foi colocada.

    Passo 1: todo espaço livre que a peça invade é substituído por até 4
    faixas, uma para cada lado em que sobrou algo:

        +---------------------+
        |        cima         |      esquerda e direita usam a ALTURA INTEIRA
        |.....+-------+.......|      do espaço original; cima e baixo usam a
        | esq |  peça |  dir  |      LARGURA INTEIRA. Por isso as faixas se
        |.....+-------+.......|      sobrepõem nos cantos — é intencional.
        |        baixo        |
        +---------------------+

    Passo 2: remove os espaços que ficaram totalmente dentro de outro, pois
    são redundantes (tudo que cabe neles cabe no maior).
    """
    divididos: list[_EspacoLivre] = []
    for espaco in espacos:
        contador.verificacoes += 1
        if not _cruzam(espaco, posicao.x, posicao.y, posicao.largura, posicao.altura):
            divididos.append(espaco)
            continue

        # Faixas que sobram à esquerda, à direita, acima e abaixo da peça.
        if posicao.x > espaco.x:
            divididos.append(
                _EspacoLivre(espaco.x, espaco.y, posicao.x - espaco.x, espaco.altura)
            )
        if posicao.x + posicao.largura < espaco.x + espaco.largura:
            divididos.append(
                _EspacoLivre(
                    posicao.x + posicao.largura,
                    espaco.y,
                    espaco.x + espaco.largura - posicao.x - posicao.largura,
                    espaco.altura,
                )
            )
        if posicao.y > espaco.y:
            divididos.append(
                _EspacoLivre(espaco.x, espaco.y, espaco.largura, posicao.y - espaco.y)
            )
        if posicao.y + posicao.altura < espaco.y + espaco.altura:
            divididos.append(
                _EspacoLivre(
                    espaco.x,
                    posicao.y + posicao.altura,
                    espaco.largura,
                    espaco.y + espaco.altura - posicao.y - posicao.altura,
                )
            )

    # Passo 2, O(k²) para k espaços: o trecho mais caro do modo retangular.
    # Atenção: dois espaços idênticos se removeriam mutuamente. Isso não ocorre
    # porque a lista de entrada nunca tem um espaço contido em outro.
    sem_sobras: list[_EspacoLivre] = []
    for indice, candidato in enumerate(divididos):
        contido = False
        for outro_indice, outro in enumerate(divididos):
            if indice == outro_indice:
                continue
            contador.verificacoes += 1
            if _contem(outro, candidato):
                contido = True
                break
        if not contido:
            sem_sobras.append(candidato)
    return sem_sobras


def _buscar_posicao_retangular(
    peca: PecaRetangular,
    espacos: list[_EspacoLivre],
    contador: _Contador,
    registro: Registro | None = None,
    indice_chapa: int = 0,
) -> PosicaoRetangular | None:
    """Escolhe onde colocar a peça pelo critério Best Short Side Fit.

    A peça é testada no canto superior esquerdo de cada espaço livre, nas duas
    orientações. Vence a tentativa cuja menor sobra (na largura ou na altura)
    é a menor, isto é, a mais justa em pelo menos uma direção (Jylänki, 2010).
    Devolve None se a peça não cabe em nenhum espaço.
    """
    melhor: tuple[tuple[int, int, int, int], PosicaoRetangular] | None = None
    orientacoes = [(peca.largura, peca.altura, False)]
    if peca.largura != peca.altura:  # girar um quadrado não muda nada
        orientacoes.append((peca.altura, peca.largura, True))

    for indice_espaco, espaco in enumerate(espacos):
        for largura, altura, girada in orientacoes:
            contador.verificacoes += 1
            if largura > espaco.largura or altura > espaco.altura:
                if registro is not None:
                    registro.append(
                        _tentativa_retangular(
                            peca, espaco, indice_espaco, largura, altura, girada, None, False,
                            indice_chapa,
                        )
                    )
                continue
            sobra_largura = espaco.largura - largura
            sobra_altura = espaco.altura - altura
            # Critério e desempates, comparados nesta ordem: menor sobra (BSSF),
            # maior sobra, mais acima, mais à esquerda.
            pontuacao = (
                min(sobra_largura, sobra_altura),
                max(sobra_largura, sobra_altura),
                espaco.y,
                espaco.x,
            )
            candidata = PosicaoRetangular(
                peca.identificador, espaco.x, espaco.y, largura, altura, girada, peca.cor,
                indice_chapa,
            )
            melhorou = melhor is None or pontuacao < melhor[0]
            if melhorou:
                melhor = pontuacao, candidata
            if registro is not None:
                registro.append(
                    _tentativa_retangular(
                        peca, espaco, indice_espaco, largura, altura, girada, pontuacao, melhorou,
                        indice_chapa,
                    )
                )
    return melhor[1] if melhor else None


def _tentativa_retangular(
    peca: PecaRetangular,
    espaco: _EspacoLivre,
    indice_espaco: int,
    largura: int,
    altura: int,
    girada: bool,
    pontuacao: tuple[int, int, int, int] | None,
    melhor_ate_agora: bool,
    indice_chapa: int,
) -> dict:
    """Monta o passo "tentei a peça neste espaço" para o registro."""
    return {
        "tipo": "tentativa",
        "peca": peca.identificador,
        "chapa": indice_chapa,
        "x": espaco.x,
        "y": espaco.y,
        "largura": largura,
        "altura": altura,
        "girada": girada,
        "espaco": [espaco.x, espaco.y, espaco.largura, espaco.altura],
        "indice_espaco": indice_espaco,
        "cabe": pontuacao is not None,
        # (menor sobra, maior sobra): o critério BSSF que decide a escolha.
        "sobras": None if pontuacao is None else [pontuacao[0], pontuacao[1]],
        "melhor_ate_agora": melhor_ate_agora,
    }


def _espacos_para_registro(espacos: list[_EspacoLivre], indice_chapa: int) -> dict:
    return {
        "tipo": "espacos",
        "chapa": indice_chapa,
        "espacos": [[espaco.x, espaco.y, espaco.largura, espaco.altura] for espaco in espacos],
    }


def _decodificar_retangulos(
    chapa: Chapa,
    pecas: tuple[PecaRetangular, ...],
    ordem: tuple[int, ...],
    contador: _Contador,
    registro: Registro | None = None,
    quantidade_chapas: int = 1,
) -> tuple[tuple[PosicaoRetangular, ...], tuple[str, ...]]:
    """Decodificador retangular: transforma uma ordem em um layout.

    `ordem` traz índices de `pecas`, na ordem em que serão tentadas. Cada peça
    vai para a primeira chapa em que couber. Peça que não cabe em nenhuma é
    anotada e pulada; as seguintes continuam sendo tentadas.
    """
    espacos_por_chapa = [
        [_EspacoLivre(0, 0, chapa.largura, chapa.altura)] for _ in range(quantidade_chapas)
    ]
    posicoes: list[PosicaoRetangular] = []
    nao_alocadas: list[str] = []
    if registro is not None:
        for indice_chapa, espacos in enumerate(espacos_por_chapa):
            registro.append(_espacos_para_registro(espacos, indice_chapa))

    for posicao_na_ordem, indice_peca in enumerate(ordem):
        peca = pecas[indice_peca]
        if registro is not None:
            registro.append(
                {
                    "tipo": "peca",
                    "peca": peca.identificador,
                    "posicao_na_ordem": posicao_na_ordem,
                    "largura": peca.largura,
                    "altura": peca.altura,
                }
            )
        posicao = None
        for indice_chapa, espacos in enumerate(espacos_por_chapa):
            posicao = _buscar_posicao_retangular(
                peca, espacos, contador, registro, indice_chapa
            )
            if posicao is not None:
                break
        if posicao is None:
            nao_alocadas.append(peca.identificador)
            if registro is not None:
                registro.append(
                    {
                        "tipo": "descartar",
                        "peca": peca.identificador,
                        "motivo": "Não cabe em nenhum espaço livre, nem girada."
                        if quantidade_chapas == 1
                        else f"Não cabe em nenhuma das {quantidade_chapas} chapas, nem girada.",
                    }
                )
            continue
        posicoes.append(posicao)
        espacos_por_chapa[posicao.chapa] = _dividir_espacos_livres(
            espacos_por_chapa[posicao.chapa], posicao, contador
        )
        if registro is not None:
            registro.append(
                {
                    "tipo": "colocar",
                    "peca": peca.identificador,
                    "chapa": posicao.chapa,
                    "x": posicao.x,
                    "y": posicao.y,
                    "largura": posicao.largura,
                    "altura": posicao.altura,
                    "girada": posicao.girada,
                }
            )
            registro.append(
                _espacos_para_registro(espacos_por_chapa[posicao.chapa], posicao.chapa)
            )
    return tuple(posicoes), tuple(nao_alocadas)


def _ordem_gulosa_retangular(pecas: tuple[PecaRetangular, ...]) -> tuple[int, ...]:
    # Área decrescente; no empate, o maior lado primeiro.
    return tuple(
        sorted(
            range(len(pecas)),
            key=lambda indice: (
                pecas[indice].area,
                max(pecas[indice].largura, pecas[indice].altura),
            ),
            reverse=True,
        )
    )


def _resultado(
    chapa: Chapa,
    posicoes: tuple[PosicaoRetangular, ...] | tuple[PosicaoIrregular, ...],
    nao_alocadas: tuple[str, ...],
    inicio: int,
    contador: _Contador,
    algoritmo: str,
    quantidade_chapas: int,
) -> ResultadoEmpacotamento:
    """Monta o ResultadoEmpacotamento e fecha o cronômetro (ns -> ms)."""
    return ResultadoEmpacotamento(
        chapa=chapa,
        posicoes=posicoes,
        identificadores_nao_alocados=nao_alocadas,
        tempo_ms=(perf_counter_ns() - inicio) / 1_000_000,
        verificacoes=contador.verificacoes,
        algoritmo=algoritmo,
        quantidade_chapas=quantidade_chapas,
    )


def empacotar_guloso(
    chapa: Chapa,
    pecas: list[PecaRetangular] | tuple[PecaRetangular, ...],
    *,
    quantidade_chapas: int = 1,
    registro: Registro | None = None,
) -> ResultadoEmpacotamento:
    """Guloso: decodifica uma única ordem, da maior para a menor área."""
    pecas = tuple(pecas)
    _validar_identificadores(pecas)
    _validar_quantidade_chapas(quantidade_chapas)
    inicio = perf_counter_ns()
    contador = _Contador()
    ordem = _ordem_gulosa_retangular(pecas)
    posicoes, nao_alocadas = _decodificar_retangulos(
        chapa, pecas, ordem, contador, registro, quantidade_chapas
    )
    return _resultado(
        chapa, posicoes, nao_alocadas, inicio, contador, "guloso", quantidade_chapas
    )


# ============================================================================
# 3. ALGORITMO GENÉTICO (serve aos dois modos)
# ============================================================================
# Cromossomo: uma permutação dos índices das peças (a ordem de tentativa).
# Aptidão: (área alocada, nº de peças alocadas), obtida
# rodando o decodificador; maior é melhor. Os operadores preservam a
# permutação, para nenhuma peça aparecer repetida ou faltar.

# Layout devolvido pelo decodificador de cada modo; o genético só o repassa.
_TipoAvaliacao = TypeVar("_TipoAvaliacao")

# Elitismo: quantos dos melhores passam intactos para a geração seguinte.
_ELITE = 2


def _cruzar_ordens(
    primeira: tuple[int, ...], segunda: tuple[int, ...], sorteio: Random
) -> tuple[int, ...]:
    """Cruzamento ordenado (OX; Davis, 1985).

    Copia um trecho sorteado do 1º pai, nas mesmas posições, e preenche o
    resto com os genes que faltam, na ordem em que aparecem no 2º pai.

        pai 1:  (0 1 2 3 4 5)   trecho sorteado = posições 2..3
        pai 2:  (5 3 1 0 4 2)
        filho:  (_ _ 2 3 _ _)   <- trecho do pai 1
                (5 1 2 3 0 4)   <- faltavam 5,1,0,4 na ordem do pai 2

    """
    if len(primeira) < 2:
        return primeira
    inicio, fim = sorted(sorteio.sample(range(len(primeira)), 2))
    filha = [-1] * len(primeira)
    filha[inicio : fim + 1] = primeira[inicio : fim + 1]
    herdados = set(primeira[inicio : fim + 1])
    restante = [gene for gene in segunda if gene not in herdados]
    indice_restante = 0
    for indice, gene in enumerate(filha):
        if gene == -1:
            filha[indice] = restante[indice_restante]
            indice_restante += 1
    return tuple(filha)


def _mutar_ordem(ordem: tuple[int, ...], sorteio: Random) -> tuple[int, ...]:
    """Mutação por troca: sorteia duas posições e troca as peças de lugar."""
    if len(ordem) < 2:
        return ordem
    primeiro, segundo = sorteio.sample(range(len(ordem)), 2)
    mutada = list(ordem)
    mutada[primeiro], mutada[segundo] = mutada[segundo], mutada[primeiro]
    return tuple(mutada)


def _buscar_melhor_ordem(
    quantidade: int,
    ordem_inicial: tuple[int, ...],
    avaliar: Callable[[tuple[int, ...]], tuple[tuple[int, int], _TipoAvaliacao]],
    *,
    semente: int,
    tamanho_populacao: int,
    geracoes: int,
    chance_mutacao: float,
    ao_fim_geracao: Callable[
        [int, list[tuple[int, int]], tuple[int, ...], _TipoAvaliacao], None
    ]
    | None = None,
) -> tuple[tuple[int, ...], _TipoAvaliacao]:
    """Laço principal do genético. Devolve a melhor ordem e o seu layout.

    `avaliar` recebe uma ordem e devolve (pontuação, layout); por isso esta
    função serve aos dois modos. O resultado nunca é pior que o do guloso: a
    ordem gulosa entra na população inicial e o elitismo preserva o melhor.

    `ao_fim_geracao`, opcional, observa a evolução (usado pela interface):
    recebe o número da geração, as pontuações da população (da melhor para a
    pior), a melhor ordem até ali e o seu layout.
    """
    if tamanho_populacao < 2:
        raise ValueError("A população precisa ter pelo menos 2 indivíduos.")
    if geracoes < 1:
        raise ValueError("O número de gerações precisa ser pelo menos 1.")
    if not 0 <= chance_mutacao <= 1:
        raise ValueError("A chance de mutação precisa ficar entre 0 e 1.")

    # Gerador próprio: mesma semente, mesmo resultado.
    sorteio = Random(semente)

    # População inicial: a ordem do guloso + ordens embaralhadas ao acaso.
    populacao = [ordem_inicial]
    while len(populacao) < tamanho_populacao:
        cromossomo = list(range(quantidade))
        sorteio.shuffle(cromossomo)
        populacao.append(tuple(cromossomo))

    # Avaliar (decodificar) é a parte cara, e ordens se repetem entre
    # gerações; cada ordem é decodificada uma única vez.
    cache: dict[tuple[int, ...], tuple[tuple[int, int], _TipoAvaliacao]] = {}

    def avaliar_com_cache(ordem: tuple[int, ...]) -> tuple[tuple[int, int], _TipoAvaliacao]:
        if ordem not in cache:
            cache[ordem] = avaliar(ordem)
        return cache[ordem]

    def escolher_pai() -> tuple[int, ...]:
        # Seleção por torneio de tamanho 3.
        candidatos = [sorteio.choice(populacao) for _ in range(3)]
        return max(candidatos, key=lambda ordem: avaliar_com_cache(ordem)[0])

    melhor_ordem = populacao[0]
    melhor_pontuacao, melhor_resultado = avaliar_com_cache(melhor_ordem)
    for numero_geracao in range(geracoes):
        ranqueada = sorted(
            populacao,
            key=lambda ordem: avaliar_com_cache(ordem)[0],
            reverse=True,
        )
        if avaliar_com_cache(ranqueada[0])[0] > melhor_pontuacao:
            melhor_ordem = ranqueada[0]
            melhor_pontuacao, melhor_resultado = avaliar_com_cache(melhor_ordem)
        if ao_fim_geracao is not None:
            ao_fim_geracao(
                numero_geracao,
                [avaliar_com_cache(ordem)[0] for ordem in ranqueada],
                melhor_ordem,
                melhor_resultado,
            )

        # Elitismo: os 2 melhores passam intactos; o resto são filhos.
        nova_populacao = ranqueada[:_ELITE]
        while len(nova_populacao) < tamanho_populacao:
            filha = _cruzar_ordens(escolher_pai(), escolher_pai(), sorteio)
            if sorteio.random() < chance_mutacao:
                filha = _mutar_ordem(filha, sorteio)
            nova_populacao.append(filha)
        populacao = nova_populacao

    # A última geração ainda não foi comparada com o melhor (o laço compara
    # no início de cada volta).
    ranqueada = sorted(
        populacao,
        key=lambda ordem: avaliar_com_cache(ordem)[0],
        reverse=True,
    )
    if avaliar_com_cache(ranqueada[0])[0] > melhor_pontuacao:
        melhor_ordem = ranqueada[0]
        melhor_pontuacao, melhor_resultado = avaliar_com_cache(melhor_ordem)
    if ao_fim_geracao is not None:
        ao_fim_geracao(
            geracoes,
            [avaliar_com_cache(ordem)[0] for ordem in ranqueada],
            melhor_ordem,
            melhor_resultado,
        )
    return melhor_ordem, melhor_resultado


def avaliacoes_do_genetico(tamanho_populacao: int, geracoes: int) -> int:
    """Quantas ordens o genético avalia no máximo: a população inicial e, a
    cada geração, os filhos que entram no lugar dos que não são elite. Com
    população 24 e 40 gerações: 24 + 40 x 22 = 904. Ordens repetidas saem do
    cache, então o número real fica abaixo disso, às vezes bem abaixo: em
    testes, de 236 a 535 em média, conforme o modo e a carga."""
    return tamanho_populacao + geracoes * max(0, tamanho_populacao - _ELITE)


def _busca_aleatoria(
    quantidade: int,
    ordem_inicial: tuple[int, ...],
    avaliar: Callable[[tuple[int, ...]], tuple[tuple[int, int], _TipoAvaliacao]],
    *,
    semente: int,
    avaliacoes: int,
) -> tuple[tuple[int, ...], _TipoAvaliacao]:
    """Controle do genético: avalia `avaliacoes` ordens e fica com a melhor.

    A primeira ordem é a do guloso; as outras são sorteadas, sem seleção,
    cruzamento nem mutação. Os sorteios repetem os do genético: com a mesma
    semente, as primeiras ordens sorteadas são a população inicial dele. Os
    dois partem do mesmo ponto; depois o genético evolui e esta busca continua
    sorteando.
    """
    if avaliacoes < 1:
        raise ValueError("A busca aleatória precisa de pelo menos 1 avaliação.")
    sorteio = Random(semente)
    melhor_ordem = ordem_inicial
    melhor_pontuacao, melhor_resultado = avaliar(ordem_inicial)
    for _ in range(avaliacoes - 1):
        cromossomo = list(range(quantidade))
        sorteio.shuffle(cromossomo)
        ordem = tuple(cromossomo)
        pontuacao, resultado = avaliar(ordem)
        if pontuacao > melhor_pontuacao:
            melhor_ordem, melhor_pontuacao, melhor_resultado = ordem, pontuacao, resultado
    return melhor_ordem, melhor_resultado


def empacotar_genetico(
    chapa: Chapa,
    pecas: list[PecaRetangular] | tuple[PecaRetangular, ...],
    *,
    semente: int = 0,
    tamanho_populacao: int = 24,
    geracoes: int = 40,
    chance_mutacao: float = 0.15,
    quantidade_chapas: int = 1,
    registro: Registro | None = None,
    historico: list[GeracaoGenetico] | None = None,
) -> ResultadoEmpacotamento:
    """Genético: evolui a ordem das peças, decodificada por MaxRects.

    `historico` e `registro`, opcionais, servem à simulação: recebem uma
    entrada por geração e o passo a passo da decodificação da melhor ordem.
    """
    pecas = tuple(pecas)
    _validar_identificadores(pecas)
    _validar_quantidade_chapas(quantidade_chapas)
    inicio = perf_counter_ns()
    contador = _Contador()
    ordem_inicial = _ordem_gulosa_retangular(pecas)
    melhor_ordem, resultado = _buscar_melhor_ordem(
        len(pecas),
        ordem_inicial,
        lambda ordem: _avaliar_retangulos(chapa, pecas, ordem, contador, quantidade_chapas),
        semente=semente,
        tamanho_populacao=tamanho_populacao,
        geracoes=geracoes,
        chance_mutacao=chance_mutacao,
        ao_fim_geracao=_observador(historico, pecas, 1),
    )
    posicoes, nao_alocadas = resultado
    final = _resultado(
        chapa, posicoes, nao_alocadas, inicio, contador, "genetico", quantidade_chapas
    )
    if registro is not None:
        # Fora do cronômetro: decodifica de novo a melhor ordem anotando os
        # passos (o decodificador é determinístico, o layout é o mesmo).
        _decodificar_retangulos(
            chapa, pecas, melhor_ordem, _Contador(), registro, quantidade_chapas
        )
    return final


def empacotar_aleatorio(
    chapa: Chapa,
    pecas: list[PecaRetangular] | tuple[PecaRetangular, ...],
    *,
    semente: int = 0,
    # Padrão: o mesmo orçamento do genético com população 24 e 40 gerações.
    avaliacoes: int = avaliacoes_do_genetico(24, 40),
    quantidade_chapas: int = 1,
) -> ResultadoEmpacotamento:
    """Busca aleatória decodificada por MaxRects: o controle do genético."""
    pecas = tuple(pecas)
    _validar_identificadores(pecas)
    _validar_quantidade_chapas(quantidade_chapas)
    inicio = perf_counter_ns()
    contador = _Contador()
    _, (posicoes, nao_alocadas) = _busca_aleatoria(
        len(pecas),
        _ordem_gulosa_retangular(pecas),
        lambda ordem: _avaliar_retangulos(chapa, pecas, ordem, contador, quantidade_chapas),
        semente=semente,
        avaliacoes=avaliacoes,
    )
    return _resultado(
        chapa, posicoes, nao_alocadas, inicio, contador, "aleatoria", quantidade_chapas
    )


def _observador(
    historico: list[GeracaoGenetico] | None,
    pecas: tuple[PecaRetangular, ...] | tuple[PecaIrregular, ...],
    mm2_por_unidade: int,
) -> Callable[[int, list[tuple[int, int]], tuple[int, ...], tuple], None] | None:
    """Cria a função que guarda cada geração em `historico` (ou None).
    `mm2_por_unidade` converte a pontuação para mm² (1 no retangular,
    tamanho_celula_mm² na malha)."""
    if historico is None:
        return None

    def observar(
        numero: int,
        pontuacoes: list[tuple[int, int]],
        ordem: tuple[int, ...],
        resultado: tuple,
    ) -> None:
        historico.append(
            GeracaoGenetico(
                numero=numero,
                areas_alocadas=tuple(area * mm2_por_unidade for area, _ in pontuacoes),
                melhor_ordem=tuple(pecas[indice].identificador for indice in ordem),
                melhor_posicoes=resultado[0],
            )
        )

    return observar


def _avaliar_retangulos(
    chapa: Chapa,
    pecas: tuple[PecaRetangular, ...],
    ordem: tuple[int, ...],
    contador: _Contador,
    quantidade_chapas: int,
) -> tuple[tuple[int, int], tuple[tuple[PosicaoRetangular, ...], tuple[str, ...]]]:
    """Aptidão: (área alocada, nº de peças); a área decide, as peças desempatam."""
    posicoes, nao_alocadas = _decodificar_retangulos(
        chapa, pecas, ordem, contador, None, quantidade_chapas
    )
    area = sum(posicao.area for posicao in posicoes)
    return (area, len(posicoes)), (posicoes, nao_alocadas)


# ============================================================================
# 4. MODO IRREGULAR — peças em malha (poliominós)
# ============================================================================
# A chapa e as peças são discretizadas numa malha de células quadradas
# (representação raster; Bennell e Oliveira, 2008). Sobras de borda menores
# que uma célula contam como desperdício.
#
# A ocupação fica num único inteiro usado como tabuleiro de bits: a célula
# (x, y) é o bit y * colunas + x (1 = ocupada). Numa chapa de 4 colunas:
#
#     células          nº do bit
#     . X . .          0  1  2  3        ocupado = 0b0011_0010
#     X X . .          4  5  6  7        (bits 1, 4 e 5 ligados)
#
# Deslocamentos (>>) e uniões (|) testam a chapa inteira de uma vez, o que
# deixou o decodificador cerca de 10 vezes mais rápido que o teste célula a
# célula, com resultados idênticos.


def _normalizar_celulas(celulas: set[tuple[int, int]]) -> tuple[tuple[int, int], ...]:
    """Encosta a forma em (0, 0) e ordena as células (forma canônica), para
    que orientações repetidas sejam reconhecidas."""
    menor_x = min(x for x, _ in celulas)
    menor_y = min(y for _, y in celulas)
    return tuple(sorted((x - menor_x, y - menor_y) for x, y in celulas))


def _orientacoes(
    celulas: tuple[tuple[int, int], ...], permitir_espelhamento: bool
) -> list[tuple[tuple[tuple[int, int], ...], int, bool]]:
    """Orientações distintas da peça: (celulas, rotação, espelhada).

    Até 4 rotações, ou 8 com espelhamento; as repetidas (formas simétricas)
    são descartadas.
    """
    resultado: list[tuple[tuple[tuple[int, int], ...], int, bool]] = []
    ja_adicionadas: set[tuple[tuple[int, int], ...]] = set()

    for espelhada in ([False, True] if permitir_espelhamento else [False]):
        atual = {(-x if espelhada else x, y) for x, y in celulas}
        for rotacao in (0, 90, 180, 270):
            normalizadas = _normalizar_celulas(atual)
            if normalizadas not in ja_adicionadas:
                resultado.append((normalizadas, rotacao, espelhada))
                ja_adicionadas.add(normalizadas)
            # (x, y) -> (-y, x): 90° no sentido horário (y cresce para baixo).
            atual = {(-y, x) for x, y in atual}
    return resultado


@dataclass(frozen=True)
class _Orientacao:
    """Uma orientação de uma peça, convertida para o tabuleiro de bits."""

    celulas: tuple[tuple[int, int], ...]
    rotacao_graus: int
    espelhada: bool
    largura: int
    altura: int
    # Posição de cada célula (dx, dy) em relação ao canto: dy * colunas + dx.
    deslocamentos: tuple[int, ...]
    # A peça em bits, com o canto no bit 0.
    mascara: int
    # Cantos (x, y) em que a peça fica dentro da chapa; 0 se ela é maior.
    cantos_validos: int
    quantidade_cantos: int


@dataclass(frozen=True)
class _Malha:
    """Orientações e máscaras das peças, calculadas uma vez e reaproveitadas
    em todas as decodificações do genético."""

    colunas: int
    linhas: int
    tamanho_celula_mm: int
    orientacoes: tuple[tuple[_Orientacao, ...], ...]


def _preparar_malha(
    chapa: Chapa,
    pecas: tuple[PecaIrregular, ...],
    tamanho_celula_mm: int,
    permitir_espelhamento: bool,
) -> _Malha:
    colunas = chapa.largura // tamanho_celula_mm
    linhas = chapa.altura // tamanho_celula_mm
    por_peca: list[tuple[_Orientacao, ...]] = []
    for peca in pecas:
        preparadas: list[_Orientacao] = []
        for celulas, rotacao, espelhada in _orientacoes(
            peca.celulas, permitir_espelhamento
        ):
            largura = max(x for x, _ in celulas) + 1
            altura = max(y for _, y in celulas) + 1
            deslocamentos = tuple(dy * colunas + dx for dx, dy in celulas)
            cantos_por_linha = colunas - largura + 1
            linhas_validas = linhas - altura + 1
            cantos_validos = 0
            if cantos_por_linha > 0 and linhas_validas > 0:
                faixa = (1 << cantos_por_linha) - 1
                for y in range(linhas_validas):
                    cantos_validos |= faixa << (y * colunas)
            preparadas.append(
                _Orientacao(
                    celulas,
                    rotacao,
                    espelhada,
                    largura,
                    altura,
                    deslocamentos,
                    sum(1 << deslocamento for deslocamento in deslocamentos),
                    cantos_validos,
                    max(0, cantos_por_linha) * max(0, linhas_validas),
                )
            )
        por_peca.append(tuple(preparadas))
    return _Malha(colunas, linhas, tamanho_celula_mm, tuple(por_peca))


def _buscar_posicao_irregular(
    malha: _Malha,
    peca: PecaIrregular,
    orientacoes: tuple[_Orientacao, ...],
    ocupado: int,
    contador: _Contador,
    registro: Registro | None = None,
    indice_chapa: int = 0,
) -> tuple[PosicaoIrregular, _Orientacao] | None:
    """Primeira posição livre, varrendo a malha linha por linha.

    Ordem de teste: para cada orientação, cada linha y, cada coluna x. A peça
    só gira se não couber em lugar nenhum na orientação atual. É uma variação
    em malha da heurística bottom-left (Baker; Coffman; Rivest, 1980), com a
    origem no canto superior esquerdo.

    Com bits, para cada orientação: `ocupado >> d` marca os cantos em que a
    célula de deslocamento d bateria; a união sobre todas as células dá os
    cantos em conflito; `cantos_validos & ~conflito` deixa os livres; o bit
    ligado mais baixo é a primeira posição da varredura.
    """
    colunas = malha.colunas
    for orientacao in orientacoes:
        if not orientacao.cantos_validos:
            if registro is not None:
                registro.append(_varredura(peca, orientacao, 0, None, indice_chapa))
            continue
        conflito = 0
        for deslocamento in orientacao.deslocamentos:
            conflito |= ocupado >> deslocamento
        livres = orientacao.cantos_validos & ~conflito
        if not livres:
            # Verificações contam posições candidatas: aqui, todas falharam.
            contador.verificacoes += orientacao.quantidade_cantos
            if registro is not None:
                registro.append(
                    _varredura(peca, orientacao, orientacao.quantidade_cantos, None, indice_chapa)
                )
            continue
        bit = (livres & -livres).bit_length() - 1
        y, x = divmod(bit, colunas)
        # Posições que a varredura teria percorrido até chegar a esta.
        tentativas = y * (colunas - orientacao.largura + 1) + x + 1
        contador.verificacoes += tentativas
        if registro is not None:
            registro.append(_varredura(peca, orientacao, tentativas, (x, y), indice_chapa))
        posicao = PosicaoIrregular(
            peca.identificador,
            x,
            y,
            orientacao.celulas,
            malha.tamanho_celula_mm,
            peca.cor,
            orientacao.rotacao_graus,
            orientacao.espelhada,
            indice_chapa,
        )
        return posicao, orientacao
    return None


def _varredura(
    peca: PecaIrregular,
    orientacao: _Orientacao,
    tentativas: int,
    encontrada: tuple[int, int] | None,
    indice_chapa: int,
) -> dict:
    """Passo do registro para uma varredura: quantas posições foram testadas
    e onde parou. A interface reconstrói as intermediárias, que colidem
    todas, porque a ordem de teste é fixa."""
    return {
        "tipo": "varredura",
        "peca": peca.identificador,
        "chapa": indice_chapa,
        "celulas": orientacao.celulas,
        "rotacao": orientacao.rotacao_graus,
        "espelhada": orientacao.espelhada,
        "largura": orientacao.largura,
        "altura": orientacao.altura,
        "posicoes_validas": orientacao.quantidade_cantos,
        "tentativas": tentativas,
        "encontrada": encontrada,
    }


def _decodificar_irregulares(
    malha: _Malha,
    pecas: tuple[PecaIrregular, ...],
    ordem: tuple[int, ...],
    contador: _Contador,
    registro: Registro | None = None,
    quantidade_chapas: int = 1,
) -> tuple[tuple[PosicaoIrregular, ...], tuple[str, ...]]:
    """Decodificador da malha: mesma ideia de _decodificar_retangulos."""
    ocupado = [0] * quantidade_chapas
    celulas_livres = [malha.colunas * malha.linhas] * quantidade_chapas
    posicoes: list[PosicaoIrregular] = []
    nao_alocadas: list[str] = []
    for posicao_na_ordem, indice_peca in enumerate(ordem):
        peca = pecas[indice_peca]
        if registro is not None:
            registro.append(
                {
                    "tipo": "peca",
                    "peca": peca.identificador,
                    "posicao_na_ordem": posicao_na_ordem,
                    "celulas": peca.celulas,
                    "area": peca.area_em_celulas,
                }
            )
        encontrada = None
        faltou_espaco = False
        for indice_chapa in range(quantidade_chapas):
            # Atalho sem efeito no resultado: com mais células do que as
            # livres, a peça não tem como caber nesta chapa.
            if peca.area_em_celulas > celulas_livres[indice_chapa]:
                contador.verificacoes += 1
                faltou_espaco = True
                continue
            encontrada = _buscar_posicao_irregular(
                malha, peca, malha.orientacoes[indice_peca], ocupado[indice_chapa],
                contador, registro, indice_chapa,
            )
            if encontrada is not None:
                break
        if encontrada is None:
            nao_alocadas.append(peca.identificador)
            if registro is not None:
                if quantidade_chapas > 1:
                    motivo = f"Não coube em nenhuma das {quantidade_chapas} chapas."
                elif faltou_espaco:
                    motivo = (
                        f"Tem {peca.area_em_celulas} células, mas só restam "
                        f"{celulas_livres[0]} livres na chapa."
                    )
                else:
                    motivo = "Não há posição livre em nenhuma orientação."
                registro.append({"tipo": "descartar", "peca": peca.identificador, "motivo": motivo})
            continue
        posicao, orientacao = encontrada
        posicoes.append(posicao)
        if registro is not None:
            registro.append(
                {
                    "tipo": "colocar",
                    "peca": peca.identificador,
                    "chapa": posicao.chapa,
                    "x": posicao.x,
                    "y": posicao.y,
                    "celulas": posicao.celulas,
                    "rotacao": posicao.rotacao_graus,
                    "espelhada": posicao.espelhada,
                }
            )
        ocupado[posicao.chapa] |= orientacao.mascara << (posicao.y * malha.colunas + posicao.x)
        celulas_livres[posicao.chapa] -= peca.area_em_celulas
    return tuple(posicoes), tuple(nao_alocadas)


def _validar_malha(chapa: Chapa, tamanho_celula_mm: int) -> None:
    if tamanho_celula_mm <= 0:
        raise ValueError("O tamanho da célula precisa ser positivo.")
    if chapa.largura < tamanho_celula_mm or chapa.altura < tamanho_celula_mm:
        raise ValueError("A chapa precisa comportar pelo menos uma célula.")


def _ordem_gulosa_irregular(pecas: tuple[PecaIrregular, ...]) -> tuple[int, ...]:
    # Mais células primeiro; no empate, a maior caixa envolvente.
    return tuple(
        sorted(
            range(len(pecas)),
            key=lambda indice: (
                pecas[indice].area_em_celulas,
                pecas[indice].largura_em_celulas * pecas[indice].altura_em_celulas,
            ),
            reverse=True,
        )
    )


def _avaliar_irregulares(
    malha: _Malha,
    pecas: tuple[PecaIrregular, ...],
    ordem: tuple[int, ...],
    contador: _Contador,
    quantidade_chapas: int,
) -> tuple[tuple[int, int], tuple[tuple[PosicaoIrregular, ...], tuple[str, ...]]]:
    """Aptidão na malha: (células alocadas, nº de peças)."""
    posicoes, nao_alocadas = _decodificar_irregulares(
        malha, pecas, ordem, contador, None, quantidade_chapas
    )
    area_em_celulas = sum(len(posicao.celulas) for posicao in posicoes)
    return (area_em_celulas, len(posicoes)), (posicoes, nao_alocadas)


def empacotar_irregular_guloso(
    chapa: Chapa,
    pecas: list[PecaIrregular] | tuple[PecaIrregular, ...],
    *,
    tamanho_celula_mm: int = 10,
    permitir_espelhamento: bool = False,
    quantidade_chapas: int = 1,
    registro: Registro | None = None,
) -> ResultadoEmpacotamento:
    """Guloso na malha: uma única ordem, da maior para a menor peça."""
    pecas = tuple(pecas)
    _validar_identificadores(pecas)
    _validar_malha(chapa, tamanho_celula_mm)
    _validar_quantidade_chapas(quantidade_chapas)
    inicio = perf_counter_ns()
    contador = _Contador()
    malha = _preparar_malha(chapa, pecas, tamanho_celula_mm, permitir_espelhamento)
    ordem = _ordem_gulosa_irregular(pecas)
    posicoes, nao_alocadas = _decodificar_irregulares(
        malha, pecas, ordem, contador, registro, quantidade_chapas
    )
    return _resultado(
        chapa, posicoes, nao_alocadas, inicio, contador, "guloso_irregular", quantidade_chapas
    )


def empacotar_irregular_genetico(
    chapa: Chapa,
    pecas: list[PecaIrregular] | tuple[PecaIrregular, ...],
    *,
    tamanho_celula_mm: int = 10,
    permitir_espelhamento: bool = False,
    semente: int = 0,
    # Mesmo orçamento do genético retangular, para a comparação ser justa.
    tamanho_populacao: int = 24,
    geracoes: int = 40,
    chance_mutacao: float = 0.15,
    quantidade_chapas: int = 1,
    registro: Registro | None = None,
    historico: list[GeracaoGenetico] | None = None,
) -> ResultadoEmpacotamento:
    """Genético na malha; `registro` e `historico` como em empacotar_genetico."""
    pecas = tuple(pecas)
    _validar_identificadores(pecas)
    _validar_malha(chapa, tamanho_celula_mm)
    _validar_quantidade_chapas(quantidade_chapas)
    inicio = perf_counter_ns()
    contador = _Contador()
    malha = _preparar_malha(chapa, pecas, tamanho_celula_mm, permitir_espelhamento)
    melhor_ordem, resultado = _buscar_melhor_ordem(
        len(pecas),
        _ordem_gulosa_irregular(pecas),
        lambda ordem: _avaliar_irregulares(malha, pecas, ordem, contador, quantidade_chapas),
        semente=semente,
        tamanho_populacao=tamanho_populacao,
        geracoes=geracoes,
        chance_mutacao=chance_mutacao,
        ao_fim_geracao=_observador(historico, pecas, tamanho_celula_mm**2),
    )
    posicoes, nao_alocadas = resultado
    final = _resultado(
        chapa, posicoes, nao_alocadas, inicio, contador, "genetico_irregular", quantidade_chapas
    )
    if registro is not None:
        _decodificar_irregulares(
            malha, pecas, melhor_ordem, _Contador(), registro, quantidade_chapas
        )
    return final


def empacotar_irregular_aleatorio(
    chapa: Chapa,
    pecas: list[PecaIrregular] | tuple[PecaIrregular, ...],
    *,
    tamanho_celula_mm: int = 10,
    permitir_espelhamento: bool = False,
    semente: int = 0,
    avaliacoes: int = avaliacoes_do_genetico(24, 40),
    quantidade_chapas: int = 1,
) -> ResultadoEmpacotamento:
    """Busca aleatória na malha: o controle do genético irregular."""
    pecas = tuple(pecas)
    _validar_identificadores(pecas)
    _validar_malha(chapa, tamanho_celula_mm)
    _validar_quantidade_chapas(quantidade_chapas)
    inicio = perf_counter_ns()
    contador = _Contador()
    malha = _preparar_malha(chapa, pecas, tamanho_celula_mm, permitir_espelhamento)
    _, (posicoes, nao_alocadas) = _busca_aleatoria(
        len(pecas),
        _ordem_gulosa_irregular(pecas),
        lambda ordem: _avaliar_irregulares(malha, pecas, ordem, contador, quantidade_chapas),
        semente=semente,
        avaliacoes=avaliacoes,
    )
    return _resultado(
        chapa, posicoes, nao_alocadas, inicio, contador, "aleatoria_irregular", quantidade_chapas
    )
