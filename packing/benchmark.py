"""Experimento principal: guloso x genético nos mesmos cenários.

Uso (a partir da pasta raiz do projeto):

    python -m packing.benchmark --saida resultados/benchmark.csv

Sem opções, roda 3 chapas x 6 cargas x 3 modos, com guloso e genético em cada
cenário (108 linhas, alguns minutos). Cada cenário usa uma chapa só; com
--num-chapas N, há N chapas iguais e a carga passa a ser relativa à área total.

Carga é a soma das áreas das peças em % da área da chapa (150 = peças para
cobrir uma chapa e meia). Os modos são:
- retangular: retângulos em mm, decodificador MaxRects;
- irregular: peças recortadas em malha, decodificador de malha;
- controle: retângulos na malha, com o mesmo gerador e decodificador do
  irregular. Retangular e irregular diferem no formato das peças e no
  decodificador ao mesmo tempo; comparar irregular com controle isola o
  formato.

A justificativa dos níveis de carga está em docs/notas_relatorio.md.

REPETIÇÕES E CONTROLE
---------------------
    python -m packing.benchmark --repeticoes 10 --aleatoria \\
        --cargas 75 100 150 300 1000 --saida resultados/benchmark_repeticoes.csv

--repeticoes N roda tudo N vezes, cada vez com outro grupo de sementes:
semente, semente + 100, semente + 200... Dentro do grupo, cada chapa soma o
seu índice (0, 1, 2), como na execução simples; o passo de 100 garante que
duas chapas nunca repitam semente. Com N = 1 o resultado é o de antes.

--aleatoria acrescenta a busca aleatória (linha "aleatoria" no CSV): o
mesmo decodificador e o mesmo número de avaliações do genético, com as
ordens sorteadas em vez de evoluídas.
"""

from __future__ import annotations

import argparse
import csv
import json
import sys
from dataclasses import asdict, dataclass, fields
from pathlib import Path
from typing import Callable, TextIO

from .algoritmos import (
    Chapa,
    PecaIrregular,
    PecaRetangular,
    ResultadoEmpacotamento,
    avaliacoes_do_genetico,
    empacotar_aleatorio,
    empacotar_genetico,
    empacotar_guloso,
    empacotar_irregular_aleatorio,
    empacotar_irregular_genetico,
    empacotar_irregular_guloso,
)
from .geracao import gerar_pecas_irregulares, gerar_pecas_retangulares


MODOS = ("retangular", "irregular", "controle")
CHAPAS_PADRAO = (Chapa(300, 200), Chapa(400, 400), Chapa(500, 700))
CARGAS_PADRAO = (75, 100, 150, 300, 1000, 5000)
# Distância entre as sementes de duas repetições (veja REPETIÇÕES acima).
PASSO_SEMENTE = 100


@dataclass(frozen=True)
class LinhaBenchmark:
    """Resultado de um algoritmo num cenário (uma linha do CSV)."""

    modo: str
    largura_chapa: int
    altura_chapa: int
    # Carga pedida ao gerador, em % da área da chapa.
    carga_alvo_percentual: float
    # Carga real: o gerador para antes de ultrapassar o alvo.
    carga_percentual: float
    quantidade_pecas: int
    algoritmo: str
    pecas_alocadas: int
    desperdicio_percentual: float
    tempo_ms: float
    verificacoes: int
    # Configuração usada, para a linha poder ser refeita (resultados.py
    # --conferir). celula_mm e espelhamento só valem nos modos de malha.
    semente: int
    populacao: int
    geracoes: int
    celula_mm: int
    espelhamento: bool
    quantidade_chapas: int


def _criar_linha(
    modo: str,
    algoritmo: str,
    resultado: ResultadoEmpacotamento,
    quantidade: int,
    carga_alvo: float,
    carga_percentual: float,
    configuracao: dict,
) -> LinhaBenchmark:
    return LinhaBenchmark(
        modo=modo,
        largura_chapa=resultado.chapa.largura,
        altura_chapa=resultado.chapa.altura,
        carga_alvo_percentual=carga_alvo,
        carga_percentual=carga_percentual,
        quantidade_pecas=quantidade,
        algoritmo=algoritmo,
        pecas_alocadas=len(resultado.posicoes),
        desperdicio_percentual=resultado.desperdicio_percentual,
        tempo_ms=resultado.tempo_ms,
        verificacoes=resultado.verificacoes,
        **configuracao,
    )


def gerar_pecas_do_cenario(
    modo: str,
    chapa: Chapa,
    carga_alvo: float,
    semente: int,
    tamanho_celula_mm: int = 10,
    quantidade_chapas: int = 1,
) -> tuple[list[PecaRetangular] | list[PecaIrregular], int]:
    """As peças de um cenário e a soma das áreas delas, em mm². Todos os
    algoritmos do cenário recebem esta mesma lista."""
    if modo == "retangular":
        pecas = gerar_pecas_retangulares(
            chapa, semente=semente, carga_percentual=carga_alvo, quantidade_chapas=quantidade_chapas
        )
        return pecas, sum(peca.area for peca in pecas)
    # Irregular e controle só diferem no preenchimento das formas.
    preenchimento = (1.0, 1.0) if modo == "controle" else (0.40, 0.70)
    pecas = gerar_pecas_irregulares(
        chapa,
        semente=semente,
        tamanho_celula_mm=tamanho_celula_mm,
        preenchimento=preenchimento,
        carga_percentual=carga_alvo,
        quantidade_chapas=quantidade_chapas,
    )
    return pecas, sum(peca.area_em_celulas for peca in pecas) * tamanho_celula_mm**2


def executar_caso(
    modo: str,
    chapa: Chapa,
    carga_alvo: float,
    semente: int,
    tamanho_celula_mm: int,
    permitir_espelhamento: bool,
    tamanho_populacao: int,
    geracoes: int,
    quantidade_chapas: int = 1,
    com_aleatoria: bool = False,
) -> tuple[LinhaBenchmark, ...]:
    """Roda guloso e genético (e, se pedido, a busca aleatória) nas mesmas
    peças de um cenário. Devolve uma linha por algoritmo, nessa ordem."""
    # A busca aleatória recebe o limite de avaliações do genético; ele mesmo
    # fica abaixo do limite, porque não decodifica de novo ordens repetidas.
    avaliacoes = avaliacoes_do_genetico(tamanho_populacao, geracoes)
    aleatoria = None
    pecas, area_pecas = gerar_pecas_do_cenario(
        modo, chapa, carga_alvo, semente, tamanho_celula_mm, quantidade_chapas
    )
    if modo == "retangular":
        guloso = empacotar_guloso(chapa, pecas, quantidade_chapas=quantidade_chapas)
        genetico = empacotar_genetico(
            chapa,
            pecas,
            quantidade_chapas=quantidade_chapas,
            semente=semente,
            tamanho_populacao=tamanho_populacao,
            geracoes=geracoes,
        )
        if com_aleatoria:
            aleatoria = empacotar_aleatorio(
                chapa,
                pecas,
                quantidade_chapas=quantidade_chapas,
                semente=semente,
                avaliacoes=avaliacoes,
            )
    else:
        guloso = empacotar_irregular_guloso(
            chapa,
            pecas,
            tamanho_celula_mm=tamanho_celula_mm,
            permitir_espelhamento=permitir_espelhamento,
            quantidade_chapas=quantidade_chapas,
        )
        genetico = empacotar_irregular_genetico(
            chapa,
            pecas,
            tamanho_celula_mm=tamanho_celula_mm,
            permitir_espelhamento=permitir_espelhamento,
            quantidade_chapas=quantidade_chapas,
            semente=semente,
            tamanho_populacao=tamanho_populacao,
            geracoes=geracoes,
        )
        if com_aleatoria:
            aleatoria = empacotar_irregular_aleatorio(
                chapa,
                pecas,
                tamanho_celula_mm=tamanho_celula_mm,
                permitir_espelhamento=permitir_espelhamento,
                quantidade_chapas=quantidade_chapas,
                semente=semente,
                avaliacoes=avaliacoes,
            )
    carga = 100 * area_pecas / (chapa.area * quantidade_chapas)
    quantidade = len(pecas)
    configuracao = {
        "semente": semente,
        "populacao": tamanho_populacao,
        "geracoes": geracoes,
        "celula_mm": tamanho_celula_mm,
        "espelhamento": permitir_espelhamento,
        "quantidade_chapas": quantidade_chapas,
    }
    linhas = [
        _criar_linha(modo, "guloso", guloso, quantidade, carga_alvo, carga, configuracao),
        _criar_linha(modo, "genetico", genetico, quantidade, carga_alvo, carga, configuracao),
    ]
    if aleatoria is not None:
        linhas.append(
            _criar_linha(modo, "aleatoria", aleatoria, quantidade, carga_alvo, carga, configuracao)
        )
    return tuple(linhas)


def executar_benchmark(
    chapas: list[Chapa] | tuple[Chapa, ...] = CHAPAS_PADRAO,
    cargas: list[float] | tuple[float, ...] = CARGAS_PADRAO,
    *,
    modos: list[str] | tuple[str, ...] = MODOS,
    semente: int = 0,
    tamanho_celula_mm: int = 10,
    permitir_espelhamento: bool = False,
    tamanho_populacao: int = 24,
    geracoes: int = 40,
    quantidade_chapas: int = 1,
    repeticoes: int = 1,
    com_aleatoria: bool = False,
    ao_concluir_caso: Callable[..., None] | None = None,
) -> list[LinhaBenchmark]:
    """Roda todos os cenários (repetição x modo x chapa x carga).

    `ao_concluir_caso`, opcional, recebe as linhas de cada cenário, uma por
    algoritmo (usado para mostrar o progresso).
    """
    if any(carga <= 0 for carga in cargas):
        raise ValueError("A carga precisa ser positiva.")
    desconhecidos = set(modos) - set(MODOS)
    if desconhecidos:
        raise ValueError(f"Modo desconhecido: {', '.join(sorted(desconhecidos))}.")
    if repeticoes < 1:
        raise ValueError("É preciso pelo menos uma repetição.")
    if repeticoes > 1 and len(chapas) > PASSO_SEMENTE:
        raise ValueError(f"Com repetições, use no máximo {PASSO_SEMENTE} chapas.")

    linhas: list[LinhaBenchmark] = []
    for repeticao in range(repeticoes):
        for modo in modos:
            for indice_chapa, chapa in enumerate(chapas):
                # Uma semente por chapa, igual para todas as cargas: as peças de
                # um cenário são as primeiras do cenário de carga maior.
                semente_caso = semente + PASSO_SEMENTE * repeticao + indice_chapa
                for carga in cargas:
                    caso = executar_caso(
                        modo,
                        chapa,
                        carga,
                        semente_caso,
                        tamanho_celula_mm,
                        permitir_espelhamento,
                        tamanho_populacao,
                        geracoes,
                        quantidade_chapas,
                        com_aleatoria,
                    )
                    linhas.extend(caso)
                    if ao_concluir_caso is not None:
                        ao_concluir_caso(*caso)
    return linhas


def _ler_chapa(valor: str) -> Chapa:
    """Converte "400x250" em Chapa(400, 250) (usada pelo argparse)."""
    try:
        largura, altura = (int(parte) for parte in valor.lower().split("x", maxsplit=1))
        return Chapa(largura, altura)
    except (ValueError, TypeError) as erro:
        raise argparse.ArgumentTypeError(
            f"Dimensão inválida {valor!r}; use LARGURAxALTURA, por exemplo 400x250."
        ) from erro


def _descrever_chapa(linha: LinhaBenchmark) -> str:
    dimensoes = f"{linha.largura_chapa}x{linha.altura_chapa}"
    return dimensoes if linha.quantidade_chapas == 1 else f"{linha.quantidade_chapas}x {dimensoes}"


def _imprimir_tabela(linhas: list[LinhaBenchmark]) -> None:
    print(
        "Modo | Chapa | Carga alvo | Carga | Peças | Algoritmo | Alocadas | Desperdício | "
        "Tempo (ms) | Verificações"
    )
    print("-" * 100)
    for linha in linhas:
        print(
            f"{linha.modo} | {_descrever_chapa(linha)} | "
            f"{linha.carga_alvo_percentual:g}% | {linha.carga_percentual:.0f}% | "
            f"{linha.quantidade_pecas} | {linha.algoritmo} | {linha.pecas_alocadas} | "
            f"{linha.desperdicio_percentual:.2f}% | {linha.tempo_ms:.3f} | "
            f"{linha.verificacoes}"
        )


def escrever_csv(linhas: list[LinhaBenchmark], destino: TextIO) -> None:
    """Escreve as linhas como CSV (o formato lido pela aba Benchmark)."""
    escritor = csv.DictWriter(
        destino, fieldnames=[campo.name for campo in fields(LinhaBenchmark)]
    )
    escritor.writeheader()
    escritor.writerows(asdict(linha) for linha in linhas)


def main() -> None:
    analisador = argparse.ArgumentParser(
        description="Compara os algoritmos de encaixe de peças."
    )
    analisador.add_argument(
        "--chapas",
        nargs="+",
        type=_ler_chapa,
        default=list(CHAPAS_PADRAO),
        help="Dimensões em LARGURAxALTURA (mm). Padrão: 300x200 400x400 500x700.",
    )
    analisador.add_argument(
        "--cargas",
        nargs="+",
        type=float,
        default=list(CARGAS_PADRAO),
        help="Cargas em %% da área da chapa. Padrão: 75 100 150 300 1000 5000.",
    )
    analisador.add_argument("--modos", nargs="+", choices=MODOS, default=list(MODOS))
    analisador.add_argument("--semente", type=int, default=0)
    analisador.add_argument("--populacao", type=int, default=24)
    analisador.add_argument("--geracoes", type=int, default=40)
    analisador.add_argument("--celula-mm", type=int, default=10)
    analisador.add_argument(
        "--num-chapas", type=int, default=1, help="Chapas iguais por cenário. Padrão: 1."
    )
    analisador.add_argument("--espelhar", action="store_true")
    analisador.add_argument(
        "--repeticoes",
        type=int,
        default=1,
        help="Quantos grupos de sementes rodar (semente, semente+100, ...). Padrão: 1.",
    )
    analisador.add_argument(
        "--aleatoria",
        action="store_true",
        help="Acrescenta a busca aleatória com o mesmo número de avaliações do genético.",
    )
    analisador.add_argument("--formato", choices=("tabela", "csv", "json"), default="tabela")
    analisador.add_argument(
        "--saida",
        type=Path,
        help="Além de imprimir, salva o resultado em CSV neste arquivo (linha a linha).",
    )
    opcoes = analisador.parse_args()

    # O CSV é gravado à medida que os cenários terminam: se a execução for
    # interrompida, o que já rodou fica salvo.
    arquivo_saida = None
    escritor = None
    if opcoes.saida is not None:
        opcoes.saida.parent.mkdir(parents=True, exist_ok=True)
        arquivo_saida = opcoes.saida.open("w", newline="", encoding="utf-8")
        escritor = csv.DictWriter(
            arquivo_saida, fieldnames=[campo.name for campo in fields(LinhaBenchmark)]
        )
        escritor.writeheader()

    nomes = {"guloso": "guloso", "genetico": "genético", "aleatoria": "aleatória"}

    def ao_concluir(*linhas_do_caso: LinhaBenchmark) -> None:
        if escritor is not None:
            escritor.writerows(asdict(linha) for linha in linhas_do_caso)
            arquivo_saida.flush()
        primeira = linhas_do_caso[0]
        tempos = ", ".join(
            f"{nomes[linha.algoritmo]} {linha.tempo_ms / 1000:.2f} s" for linha in linhas_do_caso
        )
        # Em stderr, para não misturar com a saída em stdout.
        print(
            f"[ok] semente {primeira.semente} {primeira.modo} {_descrever_chapa(primeira)} "
            f"carga {primeira.carga_alvo_percentual:g}% ({primeira.quantidade_pecas} peças): {tempos}",
            file=sys.stderr,
            flush=True,
        )

    try:
        linhas = executar_benchmark(
            opcoes.chapas,
            opcoes.cargas,
            modos=opcoes.modos,
            semente=opcoes.semente,
            tamanho_celula_mm=opcoes.celula_mm,
            permitir_espelhamento=opcoes.espelhar,
            tamanho_populacao=opcoes.populacao,
            geracoes=opcoes.geracoes,
            quantidade_chapas=opcoes.num_chapas,
            repeticoes=opcoes.repeticoes,
            com_aleatoria=opcoes.aleatoria,
            ao_concluir_caso=ao_concluir,
        )
    except ValueError as erro:
        analisador.error(str(erro))
    finally:
        if arquivo_saida is not None:
            arquivo_saida.close()

    if opcoes.formato == "json":
        print(json.dumps([asdict(linha) for linha in linhas], indent=2, ensure_ascii=False))
    elif opcoes.formato == "csv":
        escrever_csv(linhas, sys.stdout)
    else:
        _imprimir_tabela(linhas)


if __name__ == "__main__":
    main()
