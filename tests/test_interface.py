"""Testes da interface web (rotas do Django).

Rodam com `python manage.py test`. Não abrem navegador: conferem que a página
carrega e que as rotas da API respondem com os dados certos.
"""

import os

import django
from django.conf import settings

if not settings.configured:
    os.environ.setdefault("DJANGO_SETTINGS_MODULE", "tpotm_site.settings")
    django.setup()

from django.test import SimpleTestCase  # noqa: E402


class TestesInterface(SimpleTestCase):
    def test_pagina_inicial_carrega(self) -> None:
        resposta = self.client.get("/")
        self.assertEqual(resposta.status_code, 200)
        self.assertContains(resposta, 'id="configuracao"')
        self.assertContains(resposta, "interface/simulacao.js")

    def test_simular_devolve_passos(self) -> None:
        resposta = self.client.get(
            "/api/simular", {"modo": "irregular", "algoritmo": "guloso", "valor": "120"}
        )
        self.assertEqual(resposta.status_code, 200)
        dados = resposta.json()
        self.assertEqual(dados["parametros"]["modo"], "irregular")
        self.assertTrue(dados["passos"])
        self.assertEqual(dados["malha"]["colunas"], 30)

    def test_simular_com_duas_chapas(self) -> None:
        resposta = self.client.get("/api/simular", {"chapas": "2"})
        self.assertEqual(resposta.status_code, 200)
        self.assertEqual(resposta.json()["chapa"]["quantidade"], 2)

    def test_simular_com_parametro_invalido(self) -> None:
        resposta = self.client.get("/api/simular", {"largura": "1"})
        self.assertEqual(resposta.status_code, 400)
        self.assertIn("largura", resposta.json()["erro"])

    def test_benchmark_le_o_csv(self) -> None:
        resposta = self.client.get("/api/benchmark")
        if not (settings.PASTA_RESULTADOS / "benchmark.csv").exists():
            self.skipTest("resultados/benchmark.csv ainda não foi gerado")
        self.assertEqual(resposta.status_code, 200)
        dados = resposta.json()
        self.assertEqual(dados["arquivo"], "benchmark.csv")
        self.assertIn("desperdicio_percentual", dados["colunas"])
        self.assertTrue(dados["linhas"])

    def test_benchmark_recusa_arquivo_fora_da_pasta(self) -> None:
        resposta = self.client.get("/api/benchmark", {"arquivo": "../manage.py"})
        self.assertEqual(resposta.status_code, 404)
