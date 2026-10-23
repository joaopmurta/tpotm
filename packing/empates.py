"""Experimento: quando o guloso e o genético empatam?

Uso (a partir da pasta raiz do projeto):

    python -m packing.empates --saida resultados/empates_por_quantidade.csv
    python -m packing.empates --resumo resultados/empates_por_quantidade.csv

Motivação: na interface, gerando peças por QUANTIDADE, o modo irregular parecia
sempre empatar. Este experimento varre quantidades de peças, sementes e chapas
e registra, para cada cenário, a carga resultante, se o guloso conseguiu
colocar todas as peças e se os dois algoritmos empataram.

A regra lógica por trás do resultado: se o guloso já coloca TODAS as peças, a
área ocupada é a máxima possível, então o genético não tem como fazer melhor e
o empate é obrigatório. Como uma peça irregular ocupa só 40% a 70% da sua caixa,
a mesma quantidade de peças irregulares cobre bem menos chapa que a de
retângulos, e por isso "cabem todas" (e empatam) até quantidades maiores.

Leva cerca de 10 minutos com 6 processos (o genético na malha é o mais lento).
"""

from __future__ import annotations

import argparse
import csv
import sys
from collections import defaultdict
from dataclasses import asdict, dataclass, fields
from multiprocessing import Pool
from pathlib import Path

from .simulacao import ParametrosSimulacao, area_das_pecas, executar, gerar_cenario

MODOS = ("retangular", "irregular", "controle")
CHAPAS = ((300, 200), (400, 400), (500, 700))
QUANTIDADES = (5, 10, 15, 20, 25, 30, 40, 50, 70, 100)
SEMENTES = 8


@dataclass(frozen=True)
class LinhaEmpate:
    modo: str
    chapa: str
    quantidade_pecas: int
    semente: int
    carga_percentual: float
    guloso_aloca_todas: bool
    desperdicio_guloso: float
    desperdicio_genetico: float
    empate: bool


def executar_cenario(argumentos: tuple[str, tuple[int, int], int, int]) -> LinhaEmpate:
    """Roda guloso e genético (população 24, 40 gerações) num cenário."""
    modo, (largura, altura), quantidade, semente = argumentos
    parametros = ParametrosSimulacao(
        modo=modo, largura=largura, altura=altura,
        criterio="quantidade", valor=quantidade, semente=semente,
    )
    chapa, pecas = gerar_cenario(parametros)
    guloso = executar(parametros, chapa, pecas, "guloso")
    genetico = executar(parametros, chapa, pecas, "genetico")
    return LinhaEmpate(
        modo=modo,
        chapa=f"{largura}x{altura}",
        quantidade_pecas=quantidade,
        semente=semente,
        carga_percentual=100 * area_das_pecas(pecas, parametros.celula_mm) / chapa.area,
        guloso_aloca_todas=len(guloso.posicoes) == len(pecas),
        desperdicio_guloso=guloso.desperdicio_percentual,
        desperdicio_genetico=genetico.desperdicio_percentual,
        empate=abs(guloso.desperdicio_percentual - genetico.desperdicio_percentual) < 1e-9,
    )


def ler(caminho: Path) -> list[dict]:
    with open(caminho, newline="", encoding="utf-8") as arquivo:
        linhas = list(csv.DictReader(arquivo))
    for linha in linhas:
        linha["quantidade_pecas"] = int(linha["quantidade_pecas"])
        for coluna in ("carga_percentual", "desperdicio_guloso", "desperdicio_genetico"):
            linha[coluna] = float(linha[coluna])
        for coluna in ("guloso_aloca_todas", "empate"):
            linha[coluna] = linha[coluna] == "True"
    return linhas


def resumir(linhas: list[dict]) -> str:
    """Tabela: para cada modo e quantidade, carga média e % de empates."""
    grupos: dict[tuple[str, int], list[dict]] = defaultdict(list)
    for linha in linhas:
        grupos[(linha["modo"], linha["quantidade_pecas"])].append(linha)
    saida = [
        "| Modo | Peças | Carga média | Empates | Guloso coloca todas | Ganho médio do genético (p.p.) |",
        "| --- | --- | --- | --- | --- | --- |",
    ]
    for (modo, quantidade), itens in sorted(
        grupos.items(), key=lambda par: (MODOS.index(par[0][0]), par[0][1])
    ):
        total = len(itens)
        carga = sum(item["carga_percentual"] for item in itens) / total
        empates = sum(item["empate"] for item in itens) / total
        todas = sum(item["guloso_aloca_todas"] for item in itens) / total
        ganho = sum(item["desperdicio_guloso"] - item["desperdicio_genetico"] for item in itens) / total
        saida.append(
            f"| {modo} | {quantidade} | {carga:.0f}% | {100 * empates:.0f}% | "
            f"{100 * todas:.0f}% | {ganho:.2f} |".replace(".", ",")
        )
    violacoes = sum(1 for linha in linhas if linha["guloso_aloca_todas"] and not linha["empate"])
    saida.append("")
    saida.append(
        f"Cenários em que o guloso colocou todas as peças e mesmo assim não houve empate: {violacoes}."
    )
    return "\n".join(saida)


def main() -> None:
    analisador = argparse.ArgumentParser(description="Investiga os empates entre guloso e genético.")
    analisador.add_argument("--saida", type=Path, help="Roda o experimento e salva o CSV aqui.")
    analisador.add_argument("--resumo", type=Path, help="Só resume um CSV já gerado.")
    analisador.add_argument("--processos", type=int, default=6)
    opcoes = analisador.parse_args()
    if opcoes.resumo:
        print(resumir(ler(opcoes.resumo)))
        return
    if not opcoes.saida:
        analisador.error("use --saida ARQUIVO para rodar ou --resumo ARQUIVO para resumir")

    cenarios = [
        (modo, chapa, quantidade, semente)
        for modo in MODOS
        for chapa in CHAPAS
        for quantidade in QUANTIDADES
        for semente in range(SEMENTES)
    ]
    linhas: list[LinhaEmpate] = []
    # Cada cenário é independente, então dá para rodar vários ao mesmo tempo.
    with Pool(opcoes.processos) as pool:
        for numero, linha in enumerate(pool.imap(executar_cenario, cenarios, chunksize=4), start=1):
            linhas.append(linha)
            if numero % 60 == 0:
                print(f"{numero} de {len(cenarios)} cenários", file=sys.stderr, flush=True)
    opcoes.saida.parent.mkdir(parents=True, exist_ok=True)
    with opcoes.saida.open("w", newline="", encoding="utf-8") as arquivo:
        escritor = csv.DictWriter(arquivo, fieldnames=[campo.name for campo in fields(LinhaEmpate)])
        escritor.writeheader()
        escritor.writerows(asdict(linha) for linha in linhas)
    print(resumir(ler(opcoes.saida)))


if __name__ == "__main__":
    main()
