"""Testes do registro de passos, da simulação, dos resultados e do menu.

O ponto principal aqui é garantir que a animação mostra o que o algoritmo
realmente fez: o passo a passo registrado precisa levar exatamente ao mesmo
layout que o algoritmo devolve, e pedir o registro não pode mudar o resultado.
"""

import io
import json
import tempfile
import unittest
from pathlib import Path

from packing import (
    Chapa,
    empacotar_genetico,
    empacotar_guloso,
    empacotar_irregular_genetico,
    empacotar_irregular_guloso,
    gerar_pecas_irregulares,
    gerar_pecas_retangulares,
)
from packing.benchmark import escrever_csv, executar_benchmark
from packing.menu import desenhar
from packing.resultados import conferir, ler_csv, resumir
from packing.simulacao import executar, gerar_cenario, ler_parametros, simular


def identidade(resultado):
    """O que precisa ser igual entre duas execuções (tudo menos o tempo)."""
    return (resultado.posicoes, resultado.identificadores_nao_alocados, resultado.verificacoes)


class TestesRegistro(unittest.TestCase):
    def test_registro_nao_muda_o_resultado(self) -> None:
        chapa = Chapa(300, 200)
        retangulares = gerar_pecas_retangulares(chapa, semente=3, carga_percentual=200)
        irregulares = gerar_pecas_irregulares(chapa, semente=3, carga_percentual=200)
        casos = (
            (empacotar_guloso, retangulares, {}),
            (empacotar_genetico, retangulares, {"tamanho_populacao": 6, "geracoes": 4}),
            (empacotar_irregular_guloso, irregulares, {"permitir_espelhamento": True}),
            (
                empacotar_irregular_genetico,
                irregulares,
                {"tamanho_populacao": 6, "geracoes": 4, "permitir_espelhamento": True},
            ),
        )
        for funcao, pecas, opcoes in casos:
            sem_registro = funcao(chapa, pecas, **opcoes)
            registro = []
            com_registro = funcao(chapa, pecas, registro=registro, **opcoes)
            self.assertEqual(identidade(sem_registro), identidade(com_registro), funcao.__name__)
            self.assertTrue(registro)
            json.dumps(registro)  # a interface recebe isto como JSON

    def test_passos_retangulares_levam_ao_layout_final(self) -> None:
        chapa = Chapa(300, 200)
        pecas = gerar_pecas_retangulares(chapa, semente=5, carga_percentual=150)
        registro = []
        resultado = empacotar_guloso(chapa, pecas, registro=registro)
        colocadas = [
            (passo["peca"], passo["x"], passo["y"], passo["largura"], passo["altura"])
            for passo in registro
            if passo["tipo"] == "colocar"
        ]
        esperadas = [(p.identificador, p.x, p.y, p.largura, p.altura) for p in resultado.posicoes]
        self.assertEqual(colocadas, esperadas)
        # A peça colocada é sempre a última tentativa marcada como "melhor até agora".
        melhor = None
        for passo in registro:
            if passo["tipo"] == "peca":
                melhor = None
            elif passo["tipo"] == "tentativa" and passo["melhor_ate_agora"]:
                melhor = (passo["x"], passo["y"], passo["largura"], passo["altura"])
            elif passo["tipo"] == "colocar":
                self.assertEqual(melhor, (passo["x"], passo["y"], passo["largura"], passo["altura"]))

    def test_varredura_permite_reconstruir_a_posicao(self) -> None:
        # A interface não recebe cada posição testada na malha; ela refaz as
        # posições a partir do número de tentativas. Este teste garante que
        # essa conta (a mesma do JavaScript) chega na posição encontrada.
        chapa = Chapa(300, 200)
        pecas = gerar_pecas_irregulares(chapa, semente=2, carga_percentual=150)
        registro = []
        empacotar_irregular_guloso(chapa, pecas, registro=registro, permitir_espelhamento=True)
        colunas = chapa.largura // 10
        encontradas = 0
        for passo in registro:
            if passo["tipo"] != "varredura" or passo["encontrada"] is None:
                continue
            por_linha = colunas - passo["largura"] + 1
            indice = passo["tentativas"] - 1
            self.assertEqual(
                (indice % por_linha, indice // por_linha), tuple(passo["encontrada"])
            )
            encontradas += 1
        self.assertGreater(encontradas, 0)

    def test_historico_do_genetico(self) -> None:
        chapa = Chapa(300, 200)
        pecas = gerar_pecas_retangulares(chapa, semente=1, carga_percentual=150)
        historico = []
        resultado = empacotar_genetico(
            chapa, pecas, tamanho_populacao=8, geracoes=6, historico=historico
        )
        # Uma entrada por geração, mais a população final.
        self.assertEqual([g.numero for g in historico], list(range(7)))
        self.assertTrue(all(len(g.areas_alocadas) == 8 for g in historico))
        melhores = [g.areas_alocadas[0] for g in historico]
        self.assertEqual(melhores, sorted(melhores))  # elitismo: nunca piora
        self.assertEqual(historico[-1].melhor_posicoes, resultado.posicoes)
        self.assertEqual(melhores[-1], resultado.area_usada)


class TestesEmpate(unittest.TestCase):
    def test_se_o_guloso_coloca_todas_o_genetico_empata(self) -> None:
        # Regra lógica investigada em packing/empates.py: com todas as peças
        # na chapa, a área ocupada já é a máxima, então não há o que melhorar.
        verificados = 0
        for semente in range(6):
            for quantidade in (5, 10, 15):
                parametros = ler_parametros(
                    {"modo": "irregular", "criterio": "quantidade", "valor": str(quantidade),
                     "semente": str(semente), "populacao": "6", "geracoes": "4"}
                )
                chapa, pecas = gerar_cenario(parametros)
                guloso = executar(parametros, chapa, pecas, "guloso")
                if len(guloso.posicoes) != len(pecas):
                    continue
                genetico = executar(parametros, chapa, pecas, "genetico")
                self.assertAlmostEqual(guloso.desperdicio_percentual, genetico.desperdicio_percentual)
                verificados += 1
        self.assertGreater(verificados, 0)


class TestesSimulacao(unittest.TestCase):
    def test_parametros_invalidos_viram_mensagem(self) -> None:
        for dados in (
            {"largura": "10"},
            {"modo": "triangular"},
            {"valor": "abc"},
            {"criterio": "quantidade", "valor": "100000"},
            {"modo": "irregular", "celula_mm": "5", "largura": "2000", "altura": "2000"},
        ):
            with self.assertRaises(ValueError):
                ler_parametros(dados)

    def test_simulacao_com_duas_chapas(self) -> None:
        for modo in ("retangular", "irregular"):
            dados = simular(ler_parametros({"modo": modo, "chapas": "2", "valor": "150"}))
            self.assertEqual(dados["chapa"]["quantidade"], 2)
            chapas_usadas = {p["chapa"] for p in dados["resultado"]["posicoes"]}
            self.assertEqual(chapas_usadas, {0, 1})
            # Os passos indicam a chapa de cada tentativa e de cada colocação.
            self.assertTrue(all("chapa" in p for p in dados["passos"] if p["tipo"] in ("colocar", "tentativa", "varredura")))
            self.assertLessEqual(dados["resultado"]["carga_percentual"], 150)
        with self.assertRaises(ValueError):
            ler_parametros({"chapas": "9"})

    def test_simulacao_e_coerente_em_todos_os_modos(self) -> None:
        for modo in ("retangular", "irregular", "controle"):
            for algoritmo in ("guloso", "genetico"):
                dados = simular(
                    ler_parametros(
                        {"modo": modo, "algoritmo": algoritmo, "valor": "120", "populacao": "6", "geracoes": "3"}
                    )
                )
                json.dumps(dados)
                resultado = dados["resultado"]
                colocar = [p for p in dados["passos"] if p["tipo"] == "colocar"]
                self.assertEqual(len(colocar), resultado["pecas_alocadas"], (modo, algoritmo))
                self.assertEqual(
                    resultado["pecas_alocadas"] + len(resultado["nao_alocadas"]),
                    resultado["total_pecas"],
                )
                self.assertEqual(dados["malha"] is None, modo == "retangular")
                if algoritmo == "genetico":
                    geracoes = dados["genetico"]["geracoes"]
                    self.assertEqual(len(geracoes), 4)
                    self.assertAlmostEqual(geracoes[-1]["melhor"], resultado["desperdicio_percentual"], places=2)
                    self.assertLessEqual(
                        resultado["desperdicio_percentual"],
                        dados["genetico"]["desperdicio_guloso"] + 1e-9,
                    )


class TestesResultados(unittest.TestCase):
    def setUp(self) -> None:
        linhas = executar_benchmark(
            [Chapa(150, 100)], [100, 200], tamanho_populacao=4, geracoes=2
        )
        self.csv = io.StringIO()
        escrever_csv(linhas, self.csv)

    def _ler(self):
        # ler_csv recebe um caminho, então o CSV passa por um arquivo temporário.
        with tempfile.TemporaryDirectory() as pasta:
            caminho = Path(pasta) / "teste.csv"
            caminho.write_text(self.csv.getvalue(), encoding="utf-8")
            return ler_csv(caminho)

    def test_resumo_tem_uma_linha_por_modo_e_carga(self) -> None:
        resumo = resumir(self._ler())
        self.assertEqual(len(resumo), 3 * 2)
        for item in resumo:
            self.assertGreaterEqual(item["desperdicio_guloso"], item["desperdicio_genetico"])

    def test_conferir_reproduz_e_detecta_alteracao(self) -> None:
        linhas = self._ler()
        conferidas, divergencias = conferir(linhas)
        self.assertEqual(conferidas, len(linhas))
        self.assertEqual(divergencias, [])
        linhas[0]["desperdicio_percentual"] += 1
        _, divergencias = conferir(linhas)
        self.assertEqual(len(divergencias), 1)


class TestesMenu(unittest.TestCase):
    def test_desenho_no_terminal(self) -> None:
        chapa = Chapa(300, 200)
        pecas = gerar_pecas_irregulares(chapa, semente=1, carga_percentual=100)
        resultado = empacotar_irregular_guloso(chapa, pecas)
        linhas = desenhar(resultado).splitlines()
        self.assertEqual(len(linhas), 20)  # 200 mm / 10 mm
        self.assertTrue(all(len(linha) == 60 for linha in linhas))  # 30 células x 2
        ocupadas = sum(len(linha) - linha.count("·") for linha in linhas) // 2
        self.assertEqual(ocupadas, sum(len(p.celulas) for p in resultado.posicoes))


if __name__ == "__main__":
    unittest.main()
