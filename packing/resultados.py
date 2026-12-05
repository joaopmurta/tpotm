"""Lê, resume e confere os resultados salvos pelo benchmark.

Uso (a partir da pasta raiz do projeto):

    python -m packing.resultados                    # tabela-resumo no terminal
    python -m packing.resultados --markdown         # a mesma tabela em Markdown
    python -m packing.resultados --conferir         # refaz cada cenário e compara
    python -m packing.resultados --conferir --ate-carga 300   # só os mais rápidos
    python -m packing.resultados resultados/benchmark_repeticoes.csv --estatisticas
    python -m packing.resultados resultados/benchmark_repeticoes.csv --estatisticas --latex

ESTATÍSTICAS
------------
Para o CSV com repetições (benchmark --repeticoes N): por modo e carga, a
média e o desvio-padrão do desperdício de cada algoritmo sobre as instâncias,
em quantas instâncias o genético ficou abaixo do guloso e, se houver busca
aleatória, o placar genético x aleatória (vence/empata/perde) com os valores-p
do teste t pareado e do teste de Wilcoxon. Uma instância é um conjunto de
peças (modo, carga, chapa, semente), em que todos os algoritmos rodaram.
Os testes usam a SciPy (pip install scipy), que a interface web não precisa.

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
import statistics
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
    return _formatar_tabela(cabecalho, linhas, markdown)


def _formatar_tabela(cabecalho: list[str], linhas: list[list[str]], markdown: bool) -> str:
    """Tabela em Markdown ou alinhada para o terminal (1ª coluna à esquerda)."""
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


# Dois desperdícios são iguais se diferem menos que isto (são frações de
# áreas inteiras; a diferença vem só do arredondamento do ponto flutuante).
_EMPATE = 1e-9


def _testes_pareados(
    baseline: list[float], testados: list[float]
) -> tuple[float | None, float | None]:
    """Valores-p do teste t pareado e do teste de Wilcoxon, bilaterais.

    Cada lista traz um desperdício por instância, na mesma ordem. Se todas as
    instâncias empatam, os testes não se aplicam (o t divide zero por zero) e
    a função devolve (None, None). O Wilcoxon descarta as instâncias
    empatadas e, se houver alguma, calcula o valor-p pela aproximação normal.

    A SciPy é importada só aqui porque a interface web lê este módulo e não
    precisa dela.
    """
    from scipy.stats import ttest_rel, wilcoxon

    if all(abs(b - t) < _EMPATE for b, t in zip(baseline, testados)):
        return None, None

    # Paired t-test
    t_stat, p_ttest = ttest_rel(baseline, testados)

    # Wilcoxon signed-rank test
    w_stat, p_wilcoxon = wilcoxon(baseline, testados)

    return float(p_ttest), float(p_wilcoxon)


def resumir_estatisticas(linhas: list[dict]) -> list[dict]:
    """Média, desvio e placares por (modo, carga), sobre as instâncias.

    Uma instância reúne as linhas de todos os algoritmos que rodaram nas
    mesmas peças. Só entram instâncias com guloso e genético; a busca
    aleatória entra no resumo se estiver em todas as instâncias do grupo.
    """
    instancias: dict[tuple, dict[str, dict]] = defaultdict(dict)
    for linha in linhas:
        chave = (
            linha["modo"],
            linha["carga_alvo_percentual"],
            linha["largura_chapa"],
            linha["altura_chapa"],
            linha["semente"],
            linha.get("quantidade_chapas", 1),
            linha.get("populacao"),
            linha.get("geracoes"),
            linha.get("celula_mm"),
            linha.get("espelhamento"),
        )
        instancias[chave][linha["algoritmo"]] = linha

    grupos: dict[tuple[str, float], list[dict[str, dict]]] = defaultdict(list)
    for chave, por_algoritmo in instancias.items():
        if "guloso" in por_algoritmo and "genetico" in por_algoritmo:
            grupos[(chave[0], chave[1])].append(por_algoritmo)

    def media_e_desvio(valores: list[float]) -> tuple[float, float]:
        desvio = statistics.stdev(valores) if len(valores) > 1 else 0.0
        return statistics.mean(valores), desvio

    resumo = []
    for (modo, carga), grupo in grupos.items():
        desperdicio = lambda algoritmo: [
            instancia[algoritmo]["desperdicio_percentual"] for instancia in grupo
        ]
        guloso, genetico = desperdicio("guloso"), desperdicio("genetico")
        media_guloso, desvio_guloso = media_e_desvio(guloso)
        media_genetico, desvio_genetico = media_e_desvio(genetico)
        item = {
            "modo": modo,
            "carga_alvo_percentual": carga,
            "instancias": len(grupo),
            "desperdicio_guloso": media_guloso,
            "desvio_guloso": desvio_guloso,
            "desperdicio_genetico": media_genetico,
            "desvio_genetico": desvio_genetico,
            "reducao_relativa": (
                100 * (media_guloso - media_genetico) / media_guloso if media_guloso else 0.0
            ),
            "genetico_abaixo_do_guloso": sum(
                gen < gul - _EMPATE for gen, gul in zip(genetico, guloso)
            ),
            "tem_aleatoria": all("aleatoria" in instancia for instancia in grupo),
        }
        if item["tem_aleatoria"]:
            aleatoria = desperdicio("aleatoria")
            media_aleatoria, desvio_aleatoria = media_e_desvio(aleatoria)
            vence = sum(gen < ale - _EMPATE for gen, ale in zip(genetico, aleatoria))
            perde = sum(gen > ale + _EMPATE for gen, ale in zip(genetico, aleatoria))
            p_t, p_wilcoxon = _testes_pareados(aleatoria, genetico)
            item.update(
                {
                    "desperdicio_aleatoria": media_aleatoria,
                    "desvio_aleatoria": desvio_aleatoria,
                    "genetico_vence_aleatoria": vence,
                    "genetico_empata_aleatoria": len(grupo) - vence - perde,
                    "genetico_perde_aleatoria": perde,
                    "p_t": p_t,
                    "p_wilcoxon": p_wilcoxon,
                }
            )
        resumo.append(item)
    return resumo


def _valor_p(valor: float | None) -> str:
    """Valor-p com 3 casas; "—" quando o teste não se aplica (tudo empatado)."""
    if valor is None:
        return "—"
    return "< 0,001" if valor < 0.001 else _numero(valor, 3)


def formatar_estatisticas(resumo: list[dict], markdown: bool = False) -> str:
    """Tabela do resumir_estatisticas, no terminal ou em Markdown."""
    com_aleatoria = any(item["tem_aleatoria"] for item in resumo)
    cabecalho = ["Modo", "Carga", "Instâncias", "Guloso (%)", "Genético (%)"]
    if com_aleatoria:
        cabecalho.append("Aleatória (%)")
    cabecalho += ["Redução relativa", "Genético < guloso"]
    if com_aleatoria:
        cabecalho += ["Genético x aleatória (V/E/D)", "p (t pareado)", "p (Wilcoxon)"]

    media = lambda item, algoritmo: (
        f"{_numero(item['desperdicio_' + algoritmo])} ± {_numero(item['desvio_' + algoritmo])}"
    )
    linhas = []
    for item in resumo:
        linha = [
            item["modo"],
            f"{item['carga_alvo_percentual']:g}%",
            str(item["instancias"]),
            media(item, "guloso"),
            media(item, "genetico"),
        ]
        if com_aleatoria:
            linha.append(media(item, "aleatoria") if item["tem_aleatoria"] else "")
        linha += [
            f"{_numero(item['reducao_relativa'], 0)}%",
            f"{item['genetico_abaixo_do_guloso']}/{item['instancias']}",
        ]
        if com_aleatoria:
            if item["tem_aleatoria"]:
                linha += [
                    f"{item['genetico_vence_aleatoria']}/{item['genetico_empata_aleatoria']}/"
                    f"{item['genetico_perde_aleatoria']}",
                    _valor_p(item["p_t"]),
                    _valor_p(item["p_wilcoxon"]),
                ]
            else:
                linha += ["", "", ""]
        linhas.append(linha)
    return _formatar_tabela(cabecalho, linhas, markdown)


def formatar_estatisticas_latex(resumo: list[dict]) -> str:
    """O mesmo resumo como tabela LaTeX (booktabs), só o tabular: a legenda
    e o ambiente table ficam no artigo. Supõe a busca aleatória presente."""

    def media(item: dict, algoritmo: str) -> str:
        return (
            f"{_numero(item['desperdicio_' + algoritmo])} $\\pm$ "
            f"{_numero(item['desvio_' + algoritmo])}"
        )

    saida = [
        "% Gerado por: python -m packing.resultados "
        "resultados/benchmark_repeticoes.csv --estatisticas --latex",
        "\\begin{tabular}{llrrrccrr}",
        "\\toprule",
        "Modo & Carga & Guloso & Genético & Aleatória & Gen.\\,$<$\\,gul. & V/E/D"
        " & $p_t$ & $p_W$ \\\\",
        "\\midrule",
    ]
    modo_anterior = None
    for item in resumo:
        if modo_anterior is not None and item["modo"] != modo_anterior:
            saida.append("\\midrule")
        valor_p = lambda chave: (
            _valor_p(item[chave]).replace("<", "$<$").replace("—", "---")
        )
        celulas = [
            item["modo"].capitalize() if item["modo"] != modo_anterior else "",
            f"{item['carga_alvo_percentual']:g}\\%",
            media(item, "guloso"),
            media(item, "genetico"),
            media(item, "aleatoria"),
            f"{item['genetico_abaixo_do_guloso']}/{item['instancias']}",
            f"{item['genetico_vence_aleatoria']}/{item['genetico_empata_aleatoria']}/"
            f"{item['genetico_perde_aleatoria']}",
            valor_p("p_t"),
            valor_p("p_wilcoxon"),
        ]
        saida.append(" & ".join(celulas) + " \\\\")
        modo_anterior = item["modo"]
    saida += ["\\bottomrule", "\\end{tabular}"]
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
        # A busca aleatória só roda de novo se ela estiver no CSV.
        com_aleatoria = any(salva["algoritmo"] == "aleatoria" for salva in salvas)
        refeitas = executar_caso(
            modo, Chapa(largura, altura), carga, semente, celula, espelhar, populacao, geracoes,
            chapas, com_aleatoria,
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
        "--latex",
        action="store_true",
        help="Com --estatisticas: a tabela em LaTeX, para o artigo.",
    )
    analisador.add_argument(
        "--estatisticas",
        action="store_true",
        help="Média ± desvio e placares por modo e carga (para o CSV com repetições).",
    )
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

    if opcoes.estatisticas and not opcoes.conferir:
        resumo = resumir_estatisticas(linhas)
        if opcoes.latex:
            if not all(item["tem_aleatoria"] for item in resumo):
                analisador.error("A tabela LaTeX precisa da busca aleatória (benchmark --aleatoria).")
            print(formatar_estatisticas_latex(resumo))
        else:
            print(formatar_estatisticas(resumo, markdown=opcoes.markdown))
        return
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
