"""Lê, resume e confere os resultados salvos pelo benchmark.

Uso (a partir da pasta raiz do projeto):

    python -m packing.resultados                    # tabela-resumo no terminal
    python -m packing.resultados --markdown         # a mesma tabela em Markdown
    python -m packing.resultados --conferir         # refaz cada cenário e compara
    python -m packing.resultados --conferir --ate-carga 300   # só os mais rápidos

CONFERIR
--------
Tudo no benchmark é determinístico, exceto o tempo: com a mesma semente e a
mesma configuração, as peças, o layout, o desperdício e as verificações saem
iguais em qualquer máquina. A conferência refaz cada cenário do CSV com a
configuração registrada na própria linha e compara essas colunas. O tempo não
é comparado, porque depende da máquina e da carga do sistema.
"""

from __future__ import annotations

import argparse
import csv
import sys
from collections import defaultdict
from pathlib import Path
from typing import Callable

from .algoritmos import Chapa
from .benchmark import executar_caso

ARQUIVO_PADRAO = Path(__file__).resolve().parent.parent / "resultados" / "benchmark.csv"

_INTEIROS = (
    "largura_chapa",
    "altura_chapa",
    "quantidade_pecas",
    "pecas_alocadas",
    "verificacoes",
    "semente",
    "populacao",
    "geracoes",
    "celula_mm",
    "quantidade_chapas",
)
_REAIS = ("carga_alvo_percentual", "carga_percentual", "desperdicio_percentual", "tempo_ms")
# Colunas que precisam sair idênticas ao refazer um cenário.
_DETERMINISTICAS = (
    "quantidade_pecas",
    "carga_percentual",
    "pecas_alocadas",
    "desperdicio_percentual",
    "verificacoes",
)


def eh_csv_de_benchmark(caminho: str | Path) -> bool:
    """Diz se o arquivo tem o cabeçalho do benchmark por carga."""
    with open(caminho, newline="", encoding="utf-8") as arquivo:
        cabecalho = next(csv.reader(arquivo), [])
    return {"modo", "algoritmo", "carga_alvo_percentual", "desperdicio_percentual"} <= set(cabecalho)


def listar_csvs_de_benchmark(pasta: str | Path) -> list[Path]:
    """CSVs da pasta no formato do benchmark (ignora os de outros experimentos)."""
    pasta = Path(pasta)
    if not pasta.is_dir():
        return []
    return sorted(caminho for caminho in pasta.glob("*.csv") if eh_csv_de_benchmark(caminho))


def ler_csv(caminho: str | Path = ARQUIVO_PADRAO) -> list[dict]:
    """Lê o CSV do benchmark convertendo cada coluna para o tipo certo."""
    with open(caminho, newline="", encoding="utf-8") as arquivo:
        linhas = list(csv.DictReader(arquivo))
    for linha in linhas:
        for coluna in _INTEIROS:
            if coluna in linha:
                linha[coluna] = int(float(linha[coluna]))
        for coluna in _REAIS:
            if coluna in linha:
                linha[coluna] = float(linha[coluna])
        if "espelhamento" in linha:
            linha["espelhamento"] = linha["espelhamento"].strip().lower() == "true"
    return linhas


def resumir(linhas: list[dict]) -> list[dict]:
    """Média das chapas para cada (modo, carga): a tabela das notas do relatório.

    `reducao_relativa` = quanto do desperdício do guloso o genético eliminou,
    em %, calculado sobre as médias (ganho médio / desperdício médio do guloso).
    """
    grupos: dict[tuple[str, float], dict[str, list[dict]]] = defaultdict(
        lambda: defaultdict(list)
    )
    for linha in linhas:
        chave = (linha["modo"], linha["carga_alvo_percentual"])
        grupos[chave][linha["algoritmo"]].append(linha)

    resumo = []
    for (modo, carga), por_algoritmo in grupos.items():
        gulosos, geneticos = por_algoritmo["guloso"], por_algoritmo["genetico"]
        if not gulosos or not geneticos:
            continue
        media = lambda itens, coluna: sum(item[coluna] for item in itens) / len(itens)
        guloso = media(gulosos, "desperdicio_percentual")
        genetico = media(geneticos, "desperdicio_percentual")
        quantidades = [item["quantidade_pecas"] for item in gulosos]
        resumo.append(
            {
                "modo": modo,
                "carga_alvo_percentual": carga,
                "chapas": len(gulosos),
                "pecas_min": min(quantidades),
                "pecas_max": max(quantidades),
                "desperdicio_guloso": guloso,
                "desperdicio_genetico": genetico,
                "ganho_pontos": guloso - genetico,
                "reducao_relativa": 100 * (guloso - genetico) / guloso if guloso else 0.0,
                "tempo_max_genetico_s": max(item["tempo_ms"] for item in geneticos) / 1000,
            }
        )
    return resumo


def _numero(valor: float, casas: int = 2) -> str:
    # Vírgula decimal, como no relatório.
    return f"{valor:.{casas}f}".replace(".", ",")


def formatar_resumo(resumo: list[dict], markdown: bool = False) -> str:
    cabecalho = [
        "Modo",
        "Carga",
        "Peças",
        "Desperdício guloso (%)",
        "Desperdício genético (%)",
        "Ganho (p.p.)",
        "Redução relativa",
        "Tempo máx. genético (s)",
    ]
    linhas = [
        [
            item["modo"],
            f"{item['carga_alvo_percentual']:g}%",
            f"{item['pecas_min']}–{item['pecas_max']}",
            _numero(item["desperdicio_guloso"]),
            _numero(item["desperdicio_genetico"]),
            _numero(item["ganho_pontos"]),
            f"{_numero(item['reducao_relativa'], 0)}%",
            _numero(item["tempo_max_genetico_s"], 1),
        ]
        for item in resumo
    ]
    if markdown:
        saida = ["| " + " | ".join(cabecalho) + " |", "|" + " --- |" * len(cabecalho)]
        saida += ["| " + " | ".join(linha) + " |" for linha in linhas]
        return "\n".join(saida)
    larguras = [
        max(len(cabecalho[i]), *(len(linha[i]) for linha in linhas)) if linhas else len(cabecalho[i])
        for i in range(len(cabecalho))
    ]
    formatar = lambda celulas: "  ".join(
        celula.ljust(larguras[i]) if i == 0 else celula.rjust(larguras[i])
        for i, celula in enumerate(celulas)
    )
    saida = [formatar(cabecalho), "  ".join("-" * largura for largura in larguras)]
    saida += [formatar(linha) for linha in linhas]
    return "\n".join(saida)


def conferir(
    linhas: list[dict],
    *,
    ate_carga: float | None = None,
    ao_conferir_caso: Callable[[dict, list[str]], None] | None = None,
) -> tuple[int, list[str]]:
    """Refaz cada cenário do CSV e compara as colunas determinísticas.

    Devolve (quantidade de linhas conferidas, lista de divergências). Lista
    vazia = os resultados salvos foram reproduzidos exatamente.
    """
    cenarios: dict[tuple, list[dict]] = defaultdict(list)
    for linha in linhas:
        if ate_carga is not None and linha["carga_alvo_percentual"] > ate_carga:
            continue
        chave = (
            linha["modo"],
            linha["largura_chapa"],
            linha["altura_chapa"],
            linha["carga_alvo_percentual"],
            linha["semente"],
            linha["populacao"],
            linha["geracoes"],
            linha["celula_mm"],
            linha["espelhamento"],
            linha.get("quantidade_chapas", 1),
        )
        cenarios[chave].append(linha)

    conferidas = 0
    divergencias: list[str] = []
    for chave, salvas in cenarios.items():
        modo, largura, altura, carga, semente, populacao, geracoes, celula, espelhar, chapas = chave
        refeitas = executar_caso(
            modo, Chapa(largura, altura), carga, semente, celula, espelhar, populacao, geracoes,
            chapas,
        )
        por_algoritmo = {linha.algoritmo: linha for linha in refeitas}
        problemas_do_caso: list[str] = []
        for salva in salvas:
            refeita = por_algoritmo[salva["algoritmo"]]
            for coluna in _DETERMINISTICAS:
                valor_salvo, valor_refeito = salva[coluna], getattr(refeita, coluna)
                if abs(valor_salvo - valor_refeito) > 1e-6:
                    problemas_do_caso.append(
                        f"{modo} {largura}x{altura} carga {carga:g}% {salva['algoritmo']}: "
                        f"{coluna} salvo={valor_salvo} refeito={valor_refeito}"
                    )
            conferidas += 1
        divergencias.extend(problemas_do_caso)
        if ao_conferir_caso is not None:
            ao_conferir_caso(salvas[0], problemas_do_caso)
    return conferidas, divergencias


def main() -> None:
    analisador = argparse.ArgumentParser(description="Resume ou confere o CSV do benchmark.")
    analisador.add_argument("arquivo", nargs="?", type=Path, default=ARQUIVO_PADRAO)
    analisador.add_argument("--markdown", action="store_true", help="Resumo em Markdown.")
    analisador.add_argument(
        "--conferir", action="store_true", help="Refaz cada cenário e compara com o CSV."
    )
    analisador.add_argument(
        "--ate-carga",
        type=float,
        help="Na conferência, só refaz cenários com carga até este valor (mais rápido).",
    )
    opcoes = analisador.parse_args()
    if not opcoes.arquivo.exists():
        analisador.error(
            f"{opcoes.arquivo} não existe. Gere com: "
            "python -m packing.benchmark --saida resultados/benchmark.csv"
        )
    linhas = ler_csv(opcoes.arquivo)

    if not opcoes.conferir:
        print(formatar_resumo(resumir(linhas), markdown=opcoes.markdown))
        return

    if "populacao" not in linhas[0]:
        analisador.error("Este CSV não registra a configuração usada; não dá para conferir.")

    def mostrar(linha: dict, problemas: list[str]) -> None:
        estado = "ok" if not problemas else "DIVERGE"
        print(
            f"[{estado}] {linha['modo']} {linha['largura_chapa']}x{linha['altura_chapa']} "
            f"carga {linha['carga_alvo_percentual']:g}%",
            flush=True,
        )

    conferidas, divergencias = conferir(
        linhas, ate_carga=opcoes.ate_carga, ao_conferir_caso=mostrar
    )
    print()
    if divergencias:
        print(f"{len(divergencias)} divergência(s) em {conferidas} linhas conferidas:")
        for divergencia in divergencias:
            print("  -", divergencia)
        sys.exit(1)
    print(f"Todas as {conferidas} linhas conferidas foram reproduzidas exatamente (exceto o tempo).")


if __name__ == "__main__":
    main()
