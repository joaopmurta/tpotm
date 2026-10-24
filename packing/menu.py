"""Menu no terminal: usa o projeto sem abrir a interface web.

Rodar a partir da pasta raiz do projeto:

    python -m packing

O menu só faz perguntas e chama as mesmas funções que a interface e o
benchmark usam; nenhuma regra do algoritmo mora aqui.
"""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path
from typing import Callable, TypeVar

from .algoritmos import PosicaoIrregular, ResultadoEmpacotamento
from .benchmark import CARGAS_PADRAO, CHAPAS_PADRAO, escrever_csv, executar_benchmark
from .resultados import (
    ARQUIVO_PADRAO,
    conferir,
    formatar_resumo,
    ler_csv,
    listar_csvs_de_benchmark,
    resumir,
)
from .simulacao import ParametrosSimulacao, area_das_pecas, executar, gerar_cenario, ler_parametros

RAIZ = Path(__file__).resolve().parent.parent
_SIMBOLOS = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789"
_Valor = TypeVar("_Valor")


def _perguntar(
    texto: str, padrao: str, converter: Callable[[str], _Valor] = str
) -> _Valor:
    """Pergunta até receber uma resposta válida; Enter aceita o padrão."""
    while True:
        resposta = input(f"{texto} [{padrao}]: ").strip() or padrao
        try:
            return converter(resposta)
        except ValueError as erro:
            print(f"  Valor inválido: {erro}")


def _escolher(texto: str, opcoes: tuple[str, ...], padrao: str) -> str:
    def converter(resposta: str) -> str:
        # Aceita o nome inteiro ou só o começo dele ("irr" -> "irregular").
        candidatas = [opcao for opcao in opcoes if opcao.startswith(resposta.lower())]
        if len(candidatas) != 1:
            raise ValueError(f"escolha um de: {', '.join(opcoes)}")
        return candidatas[0]

    return _perguntar(f"{texto} ({'/'.join(opcoes)})", padrao, converter)


def _numero(texto: str) -> str:
    """Aceita só números (vírgula ou ponto decimal); devolve como texto."""
    try:
        float(texto.replace(",", "."))
    except ValueError:
        raise ValueError("digite um número") from None
    return texto.replace(",", ".")


def _inteiro(texto: str) -> str:
    """Aceita só números inteiros; devolve como texto."""
    try:
        int(texto)
    except ValueError:
        raise ValueError("digite um número inteiro") from None
    return texto


def _sim_ou_nao(texto: str, padrao: bool) -> bool:
    def converter(resposta: str) -> bool:
        if resposta.lower() in ("s", "sim", "y"):
            return True
        if resposta.lower() in ("n", "nao", "não"):
            return False
        raise ValueError("responda s ou n")

    return _perguntar(f"{texto} (s/n)", "s" if padrao else "n", converter)


# ---------------------------------------------------------------- desenho


def desenhar(resultado: ResultadoEmpacotamento, largura_maxima: int = 72) -> str:
    """Desenha o layout com letras: cada peça é um símbolo, "·" é sobra.

    No modo de malha cada célula vira um caractere (ou dois, para parecer
    quadrada). No retangular a chapa é reamostrada numa grade de caracteres,
    então o desenho é aproximado. Com várias chapas, desenha uma abaixo da outra.
    """
    chapa = resultado.chapa
    malha = bool(resultado.posicoes) and isinstance(resultado.posicoes[0], PosicaoIrregular)
    if malha:
        celula = resultado.posicoes[0].tamanho_celula_mm
        colunas, linhas = chapa.largura // celula, chapa.altura // celula
        # Caracteres de terminal são ~2x mais altos que largos: duplicar cada
        # célula na horizontal deixa as peças com a proporção certa.
        repetir = 2 if colunas * 2 <= largura_maxima else 1
        if colunas * repetir > largura_maxima:
            return "(malha larga demais para desenhar no terminal)"
    else:
        mm_por_coluna = max(1.0, chapa.largura / largura_maxima)
        mm_por_linha = mm_por_coluna * 2
        colunas = int(chapa.largura / mm_por_coluna)
        linhas = max(1, int(chapa.altura / mm_por_linha))
        repetir = 1

    grades = [[["·"] * colunas for _ in range(linhas)] for _ in range(resultado.quantidade_chapas)]
    for indice, posicao in enumerate(resultado.posicoes):
        simbolo = _SIMBOLOS[indice % len(_SIMBOLOS)]
        grade = grades[posicao.chapa]
        if malha:
            for dx, dy in posicao.celulas:
                grade[posicao.y + dy][posicao.x + dx] = simbolo
            continue
        for linha in range(linhas):
            y = (linha + 0.5) * mm_por_linha
            if not posicao.y <= y < posicao.y + posicao.altura:
                continue
            for coluna in range(colunas):
                x = (coluna + 0.5) * mm_por_coluna
                if posicao.x <= x < posicao.x + posicao.largura:
                    grade[linha][coluna] = simbolo

    blocos = []
    for numero, grade in enumerate(grades, start=1):
        texto = "\n".join("".join(simbolo * repetir for simbolo in linha) for linha in grade)
        blocos.append(texto if len(grades) == 1 else f"Chapa {numero}:\n{texto}")
    return "\n\n".join(blocos)


# ---------------------------------------------------------------- opções


def simular_cenario() -> None:
    print("\nSimular um cenário (Enter aceita o valor entre colchetes)\n")
    padrao = ParametrosSimulacao()
    dados: dict[str, str] = {}
    dados["modo"] = _escolher("Modo", ("retangular", "irregular"), padrao.modo)
    largura, altura = _perguntar(
        "Chapa em mm, LARGURAxALTURA", "300x200", _ler_dimensoes
    )
    dados["largura"], dados["altura"] = str(largura), str(altura)
    dados["chapas"] = _perguntar("Quantidade de chapas (1 a 4)", "1", _inteiro)
    dados["criterio"] = _escolher("Definir as peças por", ("carga", "quantidade"), "carga")
    if dados["criterio"] == "carga":
        dados["valor"] = _perguntar("Carga (% da área da chapa)", "150", _numero)
    else:
        dados["valor"] = _perguntar("Quantidade de peças", "20", _inteiro)
    dados["semente"] = _perguntar("Semente", "0", _inteiro)
    if dados["modo"] != "retangular":
        dados["celula_mm"] = _perguntar("Tamanho da célula (mm)", "10", _inteiro)
        dados["espelhar"] = "sim" if _sim_ou_nao("Permitir espelhar as peças?", False) else "nao"
    dados["populacao"] = _perguntar("Genético: tamanho da população", "24", _inteiro)
    dados["geracoes"] = _perguntar("Genético: número de gerações", "40", _inteiro)

    try:
        parametros = ler_parametros(dados)
        chapa, pecas = gerar_cenario(parametros)
    except ValueError as erro:
        print(f"\nNão foi possível montar o cenário: {erro}")
        return

    carga = 100 * area_das_pecas(pecas, parametros.celula_mm) / (chapa.area * parametros.chapas)
    referencia = "da chapa" if parametros.chapas == 1 else f"das {parametros.chapas} chapas"
    print(f"\n{len(pecas)} peças geradas (carga real {carga:.0f}% {referencia}). Rodando...")
    resultados = {}
    for algoritmo in ("guloso", "genetico"):
        resultados[algoritmo] = executar(parametros, chapa, pecas, algoritmo)

    print(f"\n{'Algoritmo':<10} {'Alocadas':>9} {'Desperdício':>12} {'Tempo':>11} {'Verificações':>13}")
    for algoritmo, resultado in resultados.items():
        desperdicio = f"{resultado.desperdicio_percentual:.2f}".replace(".", ",")
        tempo = f"{resultado.tempo_ms:.1f}".replace(".", ",")
        print(
            f"{algoritmo:<10} {len(resultado.posicoes):>4} de {len(pecas):<3}"
            f"{desperdicio:>11}%{tempo:>9} ms{resultado.verificacoes:>13}"
        )
    if len(resultados["guloso"].posicoes) == len(pecas):
        print(
            "\nTodas as peças couberam já no guloso: o genético não tinha como melhorar,"
            "\nentão o empate é obrigatório. Use mais peças (carga acima de 100%)."
        )
    for algoritmo, resultado in resultados.items():
        if _sim_ou_nao(f"\nDesenhar o layout do {algoritmo}?", algoritmo == "genetico"):
            print()
            print(desenhar(resultado))


def _ler_dimensoes(texto: str) -> tuple[int, int]:
    partes = texto.lower().replace(" ", "").split("x")
    if len(partes) != 2 or not all(parte.isdigit() for parte in partes):
        raise ValueError("use LARGURAxALTURA, por exemplo 300x200")
    return int(partes[0]), int(partes[1])


def rodar_benchmark() -> None:
    print(
        "\n  1) Rápido: chapa 300x200, cargas 100% e 150%, os três modos (segundos)"
        "\n  2) Completo: 3 chapas x 6 cargas x 3 modos, como no relatório (vários minutos)"
    )
    escolha = _perguntar("Qual", "1")
    if escolha == "2":
        destino = ARQUIVO_PADRAO
        if destino.exists() and not _sim_ou_nao(
            f"Isso substitui {destino.relative_to(RAIZ)}. Continuar?", False
        ):
            return
        chapas, cargas = CHAPAS_PADRAO, CARGAS_PADRAO
    elif escolha == "1":
        destino = RAIZ / "resultados" / "benchmark_rapido.csv"
        chapas, cargas = CHAPAS_PADRAO[:1], (100, 150)
    else:
        print("Opção inválida.")
        return

    def progresso(guloso, genetico) -> None:
        print(
            f"  [ok] {guloso.modo} {guloso.largura_chapa}x{guloso.altura_chapa} "
            f"carga {guloso.carga_alvo_percentual:g}%: guloso "
            f"{guloso.desperdicio_percentual:.2f}%, genético {genetico.desperdicio_percentual:.2f}%",
            flush=True,
        )

    linhas = executar_benchmark(chapas, cargas, ao_concluir_caso=progresso)
    destino.parent.mkdir(parents=True, exist_ok=True)
    with destino.open("w", newline="", encoding="utf-8") as arquivo:
        escrever_csv(linhas, arquivo)
    print(f"\nSalvo em {destino.relative_to(RAIZ)} ({len(linhas)} linhas).")


def _escolher_csv() -> Path | None:
    arquivos = listar_csvs_de_benchmark(RAIZ / "resultados")
    if not arquivos:
        print("Nenhum CSV em resultados/. Rode o benchmark primeiro.")
        return None
    for numero, arquivo in enumerate(arquivos, start=1):
        print(f"  {numero}) {arquivo.name}")
    padrao = next(
        (str(i) for i, arquivo in enumerate(arquivos, start=1) if arquivo == ARQUIVO_PADRAO), "1"
    )
    indice = _perguntar("Arquivo", padrao, int)
    if not 1 <= indice <= len(arquivos):
        print("Opção inválida.")
        return None
    return arquivos[indice - 1]


def ver_resultados() -> None:
    print()
    arquivo = _escolher_csv()
    if arquivo is None:
        return
    linhas = ler_csv(arquivo)
    print(f"\nMédia das chapas em {arquivo.name}:\n")
    print(formatar_resumo(resumir(linhas)))
    print("\nRedução relativa = quanto do desperdício do guloso o genético eliminou.")


def conferir_resultados() -> None:
    print()
    arquivo = _escolher_csv()
    if arquivo is None:
        return
    linhas = ler_csv(arquivo)
    if "populacao" not in linhas[0]:
        print("Este CSV não registra a configuração usada; não dá para conferir.")
        return
    print(
        "\nRefazer só as cargas até 300% leva cerca de um minuto; refazer tudo, "
        "vários minutos."
    )
    tudo = _sim_ou_nao("Refazer tudo?", False)

    def mostrar(linha: dict, problemas: list[str]) -> None:
        estado = "ok" if not problemas else "DIVERGE"
        print(
            f"  [{estado}] {linha['modo']} {linha['largura_chapa']}x{linha['altura_chapa']} "
            f"carga {linha['carga_alvo_percentual']:g}%",
            flush=True,
        )

    conferidas, divergencias = conferir(
        linhas, ate_carga=None if tudo else 300, ao_conferir_caso=mostrar
    )
    if divergencias:
        print(f"\n{len(divergencias)} divergência(s):")
        for divergencia in divergencias:
            print("  -", divergencia)
    else:
        print(f"\nAs {conferidas} linhas conferidas foram reproduzidas exatamente (exceto o tempo).")


def rodar_testes() -> None:
    print("\nRodando os testes automáticos (python manage.py test)...\n")
    subprocess.call([sys.executable, "manage.py", "test"], cwd=RAIZ)


def abrir_interface() -> None:
    print(
        "\nIniciando o servidor. Abra http://127.0.0.1:8000/ no navegador."
        "\nPara parar e voltar ao menu, pressione Ctrl+C.\n"
    )
    try:
        subprocess.call([sys.executable, "manage.py", "runserver"], cwd=RAIZ)
    except KeyboardInterrupt:
        pass


OPCOES = (
    ("Simular um cenário (guloso x genético)", simular_cenario),
    ("Rodar o benchmark", rodar_benchmark),
    ("Ver o resumo dos resultados salvos", ver_resultados),
    ("Conferir os resultados salvos (refaz e compara)", conferir_resultados),
    ("Rodar os testes automáticos", rodar_testes),
    ("Abrir a interface web", abrir_interface),
)


def main() -> None:
    print("TPotm — encaixe de peças em chapas (guloso x genético)")
    while True:
        print()
        for numero, (descricao, _) in enumerate(OPCOES, start=1):
            print(f"  {numero}) {descricao}")
        print("  0) Sair")
        escolha = input("Opção: ").strip()
        if escolha in ("0", "q", "sair"):
            return
        if not escolha.isdigit() or not 1 <= int(escolha) <= len(OPCOES):
            print("Opção inválida.")
            continue
        try:
            OPCOES[int(escolha) - 1][1]()
        except KeyboardInterrupt:
            print("\n(interrompido; de volta ao menu)")


if __name__ == "__main__":
    main()
