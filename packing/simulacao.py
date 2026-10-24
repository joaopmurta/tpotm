"""Prepara uma simulação para a interface web.

A interface manda os parâmetros escolhidos no formulário; este módulo gera as
peças, roda o algoritmo pedindo o registro de passos e devolve tudo como
dicionários e listas simples, prontos para virar JSON.

Fica fora do Django de propósito: assim dá para testar sem servidor e o menu
do terminal reaproveita as mesmas regras (limites, geração do cenário).
"""

from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import Mapping

from .algoritmos import (
    Chapa,
    GeracaoGenetico,
    PecaIrregular,
    PecaRetangular,
    PosicaoIrregular,
    PosicaoRetangular,
    ResultadoEmpacotamento,
    empacotar_genetico,
    empacotar_guloso,
    empacotar_irregular_genetico,
    empacotar_irregular_guloso,
)
from .geracao import gerar_pecas_irregulares, gerar_pecas_retangulares

MODOS = ("retangular", "irregular", "controle")
ALGORITMOS = ("guloso", "genetico")
CRITERIOS = ("carga", "quantidade")

# Limites do formulário. Servem para a simulação responder em poucos segundos
# (inclusive no servidor gratuito do Render, que tem CPU fraca) e para o
# desenho continuar legível. O benchmark não tem esses limites.
LIMITES = {
    "largura": (50, 2000),
    "altura": (50, 2000),
    "carga": (10, 500),
    "quantidade": (1, 200),
    "semente": (0, 999_999),
    "celula_mm": (5, 100),
    "populacao": (2, 60),
    "geracoes": (1, 100),
    "chapas": (1, 4),
}
MAXIMO_PECAS = 200
MAXIMO_CELULAS = 10_000


@dataclass(frozen=True)
class ParametrosSimulacao:
    modo: str = "retangular"
    algoritmo: str = "guloso"
    largura: int = 300
    altura: int = 200
    # Quantidade de chapas iguais; cada peça vai para a primeira em que couber.
    chapas: int = 1
    # "carga": `valor` é a % da área da chapa; "quantidade": nº de peças.
    criterio: str = "carga"
    valor: float = 150
    semente: int = 0
    # Os dois abaixo só valem nos modos de malha (irregular e controle).
    celula_mm: int = 10
    espelhar: bool = False
    # Os dois abaixo só valem para o genético.
    populacao: int = 24
    geracoes: int = 40


def _inteiro(dados: Mapping[str, str], nome: str, padrao: int) -> int:
    texto = str(dados.get(nome, padrao)).strip()
    try:
        valor = int(float(texto.replace(",", ".")))
    except ValueError:
        raise ValueError(f"O campo {nome!r} precisa ser um número inteiro.") from None
    menor, maior = LIMITES[nome]
    if not menor <= valor <= maior:
        raise ValueError(f"O campo {nome!r} precisa ficar entre {menor} e {maior}.")
    return valor


def _opcao(dados: Mapping[str, str], nome: str, opcoes: tuple[str, ...], padrao: str) -> str:
    valor = str(dados.get(nome, padrao)).strip().lower()
    if valor not in opcoes:
        raise ValueError(f"O campo {nome!r} precisa ser um de: {', '.join(opcoes)}.")
    return valor


def ler_parametros(dados: Mapping[str, str]) -> ParametrosSimulacao:
    """Converte e valida os campos do formulário (que chegam como texto).

    Levanta ValueError com uma mensagem pronta para mostrar ao usuário.
    Campos ausentes ficam com o valor padrão de ParametrosSimulacao.
    """
    padrao = ParametrosSimulacao()
    criterio = _opcao(dados, "criterio", CRITERIOS, padrao.criterio)
    texto_valor = str(dados.get("valor", padrao.valor)).strip().replace(",", ".")
    try:
        valor = float(texto_valor)
    except ValueError:
        raise ValueError("O campo 'valor' precisa ser um número.") from None
    menor, maior = LIMITES[criterio]
    if not menor <= valor <= maior:
        nome = "A carga (%)" if criterio == "carga" else "A quantidade de peças"
        raise ValueError(f"{nome} precisa ficar entre {menor} e {maior}.")
    if criterio == "quantidade":
        valor = float(int(valor))

    parametros = ParametrosSimulacao(
        modo=_opcao(dados, "modo", MODOS, padrao.modo),
        algoritmo=_opcao(dados, "algoritmo", ALGORITMOS, padrao.algoritmo),
        largura=_inteiro(dados, "largura", padrao.largura),
        altura=_inteiro(dados, "altura", padrao.altura),
        chapas=_inteiro(dados, "chapas", padrao.chapas),
        criterio=criterio,
        valor=valor,
        semente=_inteiro(dados, "semente", padrao.semente),
        celula_mm=_inteiro(dados, "celula_mm", padrao.celula_mm),
        espelhar=str(dados.get("espelhar", "")).strip().lower() in ("1", "true", "sim", "on"),
        populacao=_inteiro(dados, "populacao", padrao.populacao),
        geracoes=_inteiro(dados, "geracoes", padrao.geracoes),
    )
    if parametros.modo != "retangular":
        colunas = parametros.largura // parametros.celula_mm
        linhas = parametros.altura // parametros.celula_mm
        if colunas < 2 or linhas < 2:
            raise ValueError("Com essa célula a malha fica pequena demais; diminua a célula.")
        total_celulas = colunas * linhas * parametros.chapas
        if total_celulas > MAXIMO_CELULAS:
            raise ValueError(
                f"A malha teria {total_celulas} células (máximo {MAXIMO_CELULAS}); "
                "aumente a célula, diminua a chapa ou use menos chapas."
            )
    return parametros


def gerar_cenario(
    parametros: ParametrosSimulacao,
) -> tuple[Chapa, list[PecaRetangular] | list[PecaIrregular]]:
    """Gera a chapa e as peças descritas pelos parâmetros."""
    chapa = Chapa(parametros.largura, parametros.altura)
    if parametros.criterio == "carga":
        quantidade, carga = None, parametros.valor
    else:
        quantidade, carga = int(parametros.valor), None
    if parametros.modo == "retangular":
        pecas = gerar_pecas_retangulares(
            chapa,
            quantidade,
            semente=parametros.semente,
            carga_percentual=carga,
            quantidade_chapas=parametros.chapas,
        )
    else:
        pecas = gerar_pecas_irregulares(
            chapa,
            quantidade,
            semente=parametros.semente,
            tamanho_celula_mm=parametros.celula_mm,
            # Mesma regra do benchmark: o controle é a mesma malha com peças cheias.
            preenchimento=(1.0, 1.0) if parametros.modo == "controle" else (0.40, 0.70),
            carga_percentual=carga,
            quantidade_chapas=parametros.chapas,
        )
    if len(pecas) > MAXIMO_PECAS:
        raise ValueError(
            f"Esse cenário tem {len(pecas)} peças; a simulação aceita até "
            f"{MAXIMO_PECAS}. Diminua a carga ou a quantidade."
        )
    if not pecas:
        raise ValueError("Nenhuma peça foi gerada; aumente a carga ou a quantidade.")
    return chapa, pecas


def executar(
    parametros: ParametrosSimulacao,
    chapa: Chapa,
    pecas: list[PecaRetangular] | list[PecaIrregular],
    algoritmo: str,
    *,
    registro: list[dict] | None = None,
    historico: list[GeracaoGenetico] | None = None,
) -> ResultadoEmpacotamento:
    """Roda `algoritmo` ("guloso" ou "genetico") no modo dos parâmetros."""
    if parametros.modo == "retangular":
        if algoritmo == "guloso":
            return empacotar_guloso(
                chapa, pecas, quantidade_chapas=parametros.chapas, registro=registro
            )
        return empacotar_genetico(
            chapa,
            pecas,
            quantidade_chapas=parametros.chapas,
            semente=parametros.semente,
            tamanho_populacao=parametros.populacao,
            geracoes=parametros.geracoes,
            registro=registro,
            historico=historico,
        )
    malha = {
        "tamanho_celula_mm": parametros.celula_mm,
        "permitir_espelhamento": parametros.espelhar,
        "quantidade_chapas": parametros.chapas,
    }
    if algoritmo == "guloso":
        return empacotar_irregular_guloso(chapa, pecas, registro=registro, **malha)
    return empacotar_irregular_genetico(
        chapa,
        pecas,
        semente=parametros.semente,
        tamanho_populacao=parametros.populacao,
        geracoes=parametros.geracoes,
        registro=registro,
        historico=historico,
        **malha,
    )


def area_das_pecas(
    pecas: list[PecaRetangular] | list[PecaIrregular], celula_mm: int
) -> int:
    """Soma das áreas das peças em mm² (vale para os dois tipos de peça)."""
    return sum(
        peca.area if isinstance(peca, PecaRetangular) else peca.area_em_celulas * celula_mm**2
        for peca in pecas
    )


def _peca_json(peca: PecaRetangular | PecaIrregular, celula_mm: int) -> dict:
    if isinstance(peca, PecaRetangular):
        return {
            "id": peca.identificador,
            "cor": peca.cor,
            "largura": peca.largura,
            "altura": peca.altura,
            "area": peca.area,
        }
    return {
        "id": peca.identificador,
        "cor": peca.cor,
        "celulas": peca.celulas,
        "largura": peca.largura_em_celulas,
        "altura": peca.altura_em_celulas,
        "area": peca.area_em_celulas * celula_mm**2,
    }


def _posicao_json(posicao: PosicaoRetangular | PosicaoIrregular) -> dict:
    if isinstance(posicao, PosicaoRetangular):
        return {
            "peca": posicao.identificador,
            "x": posicao.x,
            "y": posicao.y,
            "largura": posicao.largura,
            "altura": posicao.altura,
            "girada": posicao.girada,
            "cor": posicao.cor,
            "chapa": posicao.chapa,
        }
    return {
        "peca": posicao.identificador,
        "x": posicao.x,
        "y": posicao.y,
        "celulas": posicao.celulas,
        "rotacao": posicao.rotacao_graus,
        "espelhada": posicao.espelhada,
        "cor": posicao.cor,
        "chapa": posicao.chapa,
    }


def _desperdicio(area_disponivel: int, area_alocada: int) -> float:
    return 100 * (area_disponivel - area_alocada) / area_disponivel


def _historico_json(area_disponivel: int, historico: list[GeracaoGenetico]) -> dict:
    """Resume as gerações sem repetir layouts.

    Com elitismo, o melhor indivíduo muda poucas vezes; guardar o layout em
    toda geração repetiria os mesmos dados dezenas de vezes. Por isso cada
    geração aponta (pelo índice) para uma lista de layouts distintos.
    """
    layouts: list[dict] = []
    indice_por_ordem: dict[tuple[str, ...], int] = {}
    geracoes: list[dict] = []
    for geracao in historico:
        if geracao.melhor_ordem not in indice_por_ordem:
            indice_por_ordem[geracao.melhor_ordem] = len(layouts)
            layouts.append(
                {
                    "ordem": geracao.melhor_ordem,
                    "posicoes": [_posicao_json(posicao) for posicao in geracao.melhor_posicoes],
                }
            )
        desperdicios = [_desperdicio(area_disponivel, area) for area in geracao.areas_alocadas]
        geracoes.append(
            {
                "numero": geracao.numero,
                "desperdicios": [round(valor, 3) for valor in desperdicios],
                "melhor": round(min(desperdicios), 3),
                "media": round(sum(desperdicios) / len(desperdicios), 3),
                "layout": indice_por_ordem[geracao.melhor_ordem],
            }
        )
    return {"geracoes": geracoes, "layouts": layouts}


def simular(parametros: ParametrosSimulacao) -> dict:
    """Roda a simulação completa e devolve um dicionário pronto para JSON."""
    chapa, pecas = gerar_cenario(parametros)
    registro: list[dict] = []
    historico: list[GeracaoGenetico] | None = (
        [] if parametros.algoritmo == "genetico" else None
    )
    resultado = executar(
        parametros, chapa, pecas, parametros.algoritmo, registro=registro, historico=historico
    )

    resposta = {
        "parametros": asdict(parametros),
        "chapa": {"largura": chapa.largura, "altura": chapa.altura, "quantidade": parametros.chapas},
        "malha": None,
        "pecas": [_peca_json(peca, parametros.celula_mm) for peca in pecas],
        "passos": registro,
        "resultado": {
            "algoritmo": parametros.algoritmo,
            "posicoes": [_posicao_json(posicao) for posicao in resultado.posicoes],
            "nao_alocadas": resultado.identificadores_nao_alocados,
            "pecas_alocadas": len(resultado.posicoes),
            "total_pecas": len(pecas),
            "desperdicio_percentual": resultado.desperdicio_percentual,
            "carga_percentual": 100 * area_das_pecas(pecas, parametros.celula_mm) / resultado.area_disponivel,
            "tempo_ms": resultado.tempo_ms,
            "verificacoes": resultado.verificacoes,
        },
        "genetico": None,
    }
    if parametros.modo != "retangular":
        resposta["malha"] = {
            "colunas": chapa.largura // parametros.celula_mm,
            "linhas": chapa.altura // parametros.celula_mm,
            "celula_mm": parametros.celula_mm,
        }
    if historico is not None:
        resposta["genetico"] = _historico_json(resultado.area_disponivel, historico)
        # Referência: o guloso nas mesmas peças (é rápido, então roda à parte).
        guloso = executar(parametros, chapa, pecas, "guloso")
        resposta["genetico"]["desperdicio_guloso"] = guloso.desperdicio_percentual
        # Se o guloso já coloca todas as peças, o genético não tem como
        # melhorar (a área ocupada já é a máxima): a interface explica o empate.
        resposta["genetico"]["guloso_alocou_todas"] = len(guloso.posicoes) == len(pecas)
    return resposta
