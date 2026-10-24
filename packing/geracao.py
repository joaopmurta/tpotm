"""Geração de peças aleatórias, repetível pela semente.

Cada função cria o próprio Random(semente): a mesma semente gera as mesmas
peças, o que permite entregar exatamente o mesmo problema ao guloso e ao
genético.

As peças podem ser definidas de dois jeitos:
- `quantidade`: um número fixo de peças;
- `carga_percentual`: peças até a soma das áreas chegar a esta porcentagem da
  área disponível (todas as `quantidade_chapas` chapas), sem ultrapassar. É o
  que o benchmark usa, porque a carga tem o mesmo significado para retângulos e
  para peças irregulares.

Os limites de tamanho (10% a 40% do lado da chapa) e o preenchimento das peças
irregulares (40% a 70% do retângulo de referência) são escolhas deste projeto.
"""

from itertools import count
from random import Random

from .algoritmos import Chapa, PecaIrregular, PecaRetangular, _normalizar_celulas


# Tons pastéis quentes para combinar com a interface; vizinhas na lista são bem
# diferentes, porque as peças recebem as cores em sequência.
_PALETA = (
    "#D98E73",  # terracota
    "#F6D7A8",  # amarelo-pêssego
    "#B98A76",  # marrom claro
    "#F4A988",  # laranja pastel
    "#FBE8B5",  # amarelo claro
    "#C97B63",  # terracota escuro
    "#EFC3A4",  # pêssego
    "#E8A598",  # vermelho rosado
    "#FFF3D6",  # creme
    "#CDA88C",  # areia
    "#E38B75",  # vermelho terracota
    "#F2D0B8",  # bege rosado
)


def _cor_da_peca(indice: int) -> str:
    # Em sequência, não sorteada: não consome o gerador nem muda as formas.
    return _PALETA[indice % len(_PALETA)]


def _sortear_limite(lado: int, sorteio: Random) -> int:
    """Sorteia um tamanho inteiro entre 10% (para cima) e 40% (para baixo) de
    `lado`, nunca menor que 1."""
    menor = max(1, (lado + 9) // 10)
    maior = max(menor, lado * 4 // 10)
    return sorteio.randint(menor, maior)


def _area_alvo(
    chapa: Chapa,
    quantidade: int | None,
    carga_percentual: float | None,
    quantidade_chapas: int,
) -> float | None:
    """Valida o critério de parada e devolve a área-alvo (ou None)."""
    if (quantidade is None) == (carga_percentual is None):
        raise ValueError("Informe a quantidade ou a carga_percentual, não as duas.")
    if quantidade is not None:
        if quantidade < 0:
            raise ValueError("A quantidade não pode ser negativa.")
        return None
    if carga_percentual <= 0:
        raise ValueError("A carga precisa ser positiva.")
    if quantidade_chapas < 1:
        raise ValueError("É preciso pelo menos uma chapa.")
    return chapa.area * quantidade_chapas * carga_percentual / 100


def gerar_pecas_retangulares(
    chapa: Chapa,
    quantidade: int | None = None,
    *,
    semente: int = 0,
    carga_percentual: float | None = None,
    quantidade_chapas: int = 1,
) -> list[PecaRetangular]:
    """Gera retângulos com lados de 10% a 40% do lado correspondente da chapa."""
    area_alvo = _area_alvo(chapa, quantidade, carga_percentual, quantidade_chapas)
    sorteio = Random(semente)

    pecas: list[PecaRetangular] = []
    area_total = 0
    for indice in count():
        if quantidade is not None and indice >= quantidade:
            break
        peca = PecaRetangular(
            f"peca-{indice + 1:03d}",
            _sortear_limite(chapa.largura, sorteio),
            _sortear_limite(chapa.altura, sorteio),
            _cor_da_peca(indice),
        )
        # Por carga: para antes da peça que passaria do alvo, então a carga
        # real fica igual ou um pouco abaixo da pedida.
        if area_alvo is not None and area_total + peca.area > area_alvo:
            break
        pecas.append(peca)
        area_total += peca.area
    return pecas


def _gerar_forma(
    sorteio: Random,
    quantidade_celulas: int,
    largura_limite: int,
    altura_limite: int,
) -> tuple[tuple[int, int], ...]:
    """Cresce uma forma conectada célula a célula, dentro de um retângulo.

    Parte de (0, 0) e, a cada passo, sorteia uma célula vazia vizinha (pelo
    lado) da forma. É um processo de crescimento do tipo do modelo de Eden
    (1961); como toda célula nova encosta na forma, ela é sempre conectada.
    As formas são repetíveis, mas não são uma amostra uniforme de todos os
    poliominós possíveis.
    """
    celulas = {(0, 0)}
    while len(celulas) < quantidade_celulas:
        borda: set[tuple[int, int]] = set()
        for x, y in celulas:
            for vizinha in ((x + 1, y), (x - 1, y), (x, y + 1), (x, y - 1)):
                if (
                    0 <= vizinha[0] < largura_limite
                    and 0 <= vizinha[1] < altura_limite
                    and vizinha not in celulas
                ):
                    borda.add(vizinha)
        # sorted(): a ordem de um set não é garantida, e sem ordenar a mesma
        # semente poderia gerar formas diferentes.
        celulas.add(sorteio.choice(sorted(borda)))
    return _normalizar_celulas(celulas)


def gerar_pecas_irregulares(
    chapa: Chapa,
    quantidade: int | None = None,
    *,
    semente: int = 0,
    tamanho_celula_mm: int = 10,
    preenchimento: tuple[float, float] = (0.40, 0.70),
    carga_percentual: float | None = None,
    quantidade_chapas: int = 1,
) -> list[PecaIrregular]:
    """Gera peças irregulares (poliominós) dentro de limites relativos à chapa.

    Para cada peça, sorteia um retângulo de referência (10% a 40% da chapa, em
    células) e uma forma que ocupa a fração `preenchimento` dele. Com
    (1.0, 1.0) a forma é o retângulo inteiro: é o grupo de controle do
    benchmark, que muda só o formato das peças em relação ao modo irregular.
    """
    area_alvo = _area_alvo(chapa, quantidade, carga_percentual, quantidade_chapas)
    menor_fracao, maior_fracao = preenchimento
    if not 0 < menor_fracao <= maior_fracao <= 1:
        raise ValueError("O preenchimento precisa obedecer 0 < mínimo <= máximo <= 1.")
    if tamanho_celula_mm <= 0:
        raise ValueError("O tamanho da célula precisa ser positivo.")
    colunas = chapa.largura // tamanho_celula_mm
    linhas = chapa.altura // tamanho_celula_mm
    if colunas < 1 or linhas < 1:
        raise ValueError("A chapa precisa comportar pelo menos uma célula.")

    sorteio = Random(semente)
    pecas: list[PecaIrregular] = []
    area_total = 0
    for indice in count():
        if quantidade is not None and indice >= quantidade:
            break
        largura_limite = _sortear_limite(colunas, sorteio)
        altura_limite = _sortear_limite(linhas, sorteio)
        area_limite = largura_limite * altura_limite
        menor_area = max(1, int(area_limite * menor_fracao))
        maior_area = max(menor_area, int(area_limite * maior_fracao))
        quantidade_celulas = sorteio.randint(menor_area, maior_area)
        forma = _gerar_forma(sorteio, quantidade_celulas, largura_limite, altura_limite)
        area = len(forma) * tamanho_celula_mm**2  # em mm², como chapa.area
        if area_alvo is not None and area_total + area > area_alvo:
            break
        pecas.append(PecaIrregular(f"peca-{indice + 1:03d}", forma, _cor_da_peca(indice)))
        area_total += area
    return pecas
