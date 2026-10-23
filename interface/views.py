"""As três rotas da interface.

- "/"              : a página (uma tela só, com as abas Simulação e Benchmark).
- "/api/simular"   : roda uma simulação e devolve o passo a passo em JSON.
- "/api/benchmark" : lê um CSV de resultados/ e devolve as linhas em JSON.

As views são finas de propósito: toda a lógica está no pacote `packing`, que
também é usado pelo benchmark e pelo menu do terminal.
"""

from __future__ import annotations

from django.conf import settings
from django.http import HttpRequest, JsonResponse
from django.shortcuts import render
from django.views.decorators.http import require_GET

from packing.benchmark import CARGAS_PADRAO, CHAPAS_PADRAO
from packing.resultados import ler_csv, listar_csvs_de_benchmark
from packing.simulacao import LIMITES, ParametrosSimulacao, ler_parametros, simular


@require_GET
def inicio(request: HttpRequest):
    contexto = {
        # Vão para o JavaScript via json_script (veja o template).
        "configuracao": {
            "padrao": ParametrosSimulacao().__dict__,
            "limites": LIMITES,
            "cargas_benchmark": list(CARGAS_PADRAO),
            "chapas_benchmark": [f"{c.largura}x{c.altura}" for c in CHAPAS_PADRAO],
        }
    }
    return render(request, "interface/index.html", contexto)


@require_GET
def api_simular(request: HttpRequest) -> JsonResponse:
    try:
        parametros = ler_parametros(request.GET)
        resposta = simular(parametros)
    except ValueError as erro:
        # Erros de validação viram uma mensagem para mostrar no formulário.
        return JsonResponse({"erro": str(erro)}, status=400)
    return JsonResponse(resposta)


def _arquivos_csv() -> list[str]:
    return [caminho.name for caminho in listar_csvs_de_benchmark(settings.PASTA_RESULTADOS)]


@require_GET
def api_benchmark(request: HttpRequest) -> JsonResponse:
    arquivos = _arquivos_csv()
    if not arquivos:
        return JsonResponse(
            {
                "erro": "Nenhum CSV em resultados/. Gere com: "
                "python -m packing.benchmark --saida resultados/benchmark.csv",
                "arquivos": [],
            },
            status=404,
        )
    padrao = "benchmark.csv" if "benchmark.csv" in arquivos else arquivos[0]
    nome = request.GET.get("arquivo", padrao)
    # Só aceita nomes que existem na pasta: impede ler arquivos fora dela.
    if nome not in arquivos:
        return JsonResponse({"erro": f"Arquivo desconhecido: {nome}", "arquivos": arquivos}, status=404)
    linhas = ler_csv(settings.PASTA_RESULTADOS / nome)
    colunas = list(linhas[0].keys()) if linhas else []
    return JsonResponse({"arquivo": nome, "arquivos": arquivos, "colunas": colunas, "linhas": linhas})
