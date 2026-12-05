"""Testes automáticos do pacote packing.

Rodar (a partir da raiz do projeto):  python manage.py test

Como funciona o unittest: toda função cujo nome começa com "test_" dentro de
uma classe que herda de unittest.TestCase é um teste. Os métodos
self.assert...() fazem as conferências; se alguma falhar, o teste falha.

Repare que quase nenhum teste confere um layout "esperado" exato. Eles
conferem PROPRIEDADES que qualquer resposta correta precisa ter (nada fora da
chapa, nada sobreposto, mesma semente => mesmo resultado). Assim os testes
continuam valendo mesmo se a heurística for melhorada.
"""

import importlib.util
import unittest
from dataclasses import asdict

from packing import (
    Chapa,
    PecaIrregular,
    PecaRetangular,
    PosicaoIrregular,
    ResultadoEmpacotamento,
    avaliacoes_do_genetico,
    empacotar_aleatorio,
    empacotar_genetico,
    empacotar_guloso,
    empacotar_irregular_aleatorio,
    empacotar_irregular_genetico,
    empacotar_irregular_guloso,
    gerar_pecas_irregulares,
    gerar_pecas_retangulares,
)
from packing.algoritmos import GeracaoGenetico, _orientacoes
from packing.benchmark import PASSO_SEMENTE, executar_benchmark
from packing.resultados import (
    _testes_pareados,
    conferir,
    formatar_estatisticas_latex,
    resumir_estatisticas,
)

# Os testes estatísticos usam a SciPy, que a interface não precisa. Sem ela,
# os testes que dependem dela são pulados (aparecem como "skipped").
TEM_SCIPY = importlib.util.find_spec("scipy") is not None


def conferir_resultado(
    testes: unittest.TestCase, resultado: ResultadoEmpacotamento
) -> None:
    """Verificador independente: o layout é fisicamente possível?

    Não confia no algoritmo: "pinta" numa grade todas as unidades ocupadas
    por cada peça e confere que (1) nada sai da chapa e (2) nenhuma unidade é
    pintada duas vezes (sobreposição). Serve para os dois modos e para várias
    chapas (cada unidade é identificada também pela chapa).
    """
    ocupadas: set[tuple[int, int, int]] = set()
    for posicao in resultado.posicoes:
        testes.assertTrue(0 <= posicao.chapa < resultado.quantidade_chapas)
        if isinstance(posicao, PosicaoIrregular):
            coordenadas = {
                (posicao.x + x, posicao.y + y) for x, y in posicao.celulas
            }
            testes.assertTrue(all(x >= 0 and y >= 0 for x, y in coordenadas))
            testes.assertTrue(
                all(
                    (x + 1) * posicao.tamanho_celula_mm <= resultado.chapa.largura
                    for x, _ in coordenadas
                )
            )
            testes.assertTrue(
                all(
                    (y + 1) * posicao.tamanho_celula_mm <= resultado.chapa.altura
                    for _, y in coordenadas
                )
            )
        else:
            coordenadas = {
                (x, y)
                for x in range(posicao.x, posicao.x + posicao.largura)
                for y in range(posicao.y, posicao.y + posicao.altura)
            }
            testes.assertLessEqual(posicao.x + posicao.largura, resultado.chapa.largura)
            testes.assertLessEqual(posicao.y + posicao.altura, resultado.chapa.altura)
        coordenadas = {(posicao.chapa, x, y) for x, y in coordenadas}
        testes.assertFalse(ocupadas.intersection(coordenadas))
        ocupadas.update(coordenadas)


class TestesEmpacotamento(unittest.TestCase):
    def test_pecas_retangulares_sao_repetiveis(self) -> None:
        chapa = Chapa(100, 200)
        primeira = gerar_pecas_retangulares(chapa, 12, semente=4)
        segunda = gerar_pecas_retangulares(chapa, 12, semente=4)
        self.assertEqual(primeira, segunda)
        self.assertTrue(all(10 <= peca.largura <= 40 for peca in primeira))
        self.assertTrue(all(20 <= peca.altura <= 80 for peca in primeira))

    def test_guloso_retangular_nao_sobrepoe_pecas(self) -> None:
        # Caso pequeno o bastante para conferir à mão: 30 + 20 + 25 = 75 de
        # área numa chapa de 100, logo 25% de desperdício.
        chapa = Chapa(10, 10)
        pecas = [
            PecaRetangular("a", 6, 5),
            PecaRetangular("b", 4, 5),
            PecaRetangular("c", 5, 5),
        ]
        resultado = empacotar_guloso(chapa, pecas)
        conferir_resultado(self, resultado)
        self.assertEqual(len(resultado.posicoes), 3)
        self.assertEqual(resultado.area_usada, 75)
        self.assertAlmostEqual(resultado.desperdicio_percentual, 25.0)

    def test_pecas_irregulares_geradas_sao_conectadas_e_coloridas(self) -> None:
        chapa = Chapa(400, 250)
        pecas = gerar_pecas_irregulares(chapa, 20, semente=9)
        repetidas = gerar_pecas_irregulares(chapa, 20, semente=9)
        self.assertEqual(pecas, repetidas)
        self.assertTrue(all(1 <= peca.largura_em_celulas <= 16 for peca in pecas))
        self.assertTrue(all(1 <= peca.altura_em_celulas <= 10 for peca in pecas))
        self.assertTrue(any(peca.area_em_celulas > 8 for peca in pecas))
        self.assertTrue(all(peca.cor.startswith("#") for peca in pecas))

    def test_peca_com_celulas_separadas_e_rejeitada(self) -> None:
        # assertRaises: o teste passa só se o bloco levantar ValueError.
        # (0, 0) e (2, 0) têm um buraco no meio, então não formam uma peça só.
        with self.assertRaises(ValueError):
            PecaIrregular("separada", ((0, 0), (2, 0)), "#123456")

    def test_cor_que_nao_e_hexadecimal_e_rejeitada(self) -> None:
        for cor in ("#ZZZZZZ", "123456", "#12345", "#1234567"):
            with self.assertRaises(ValueError):
                PecaIrregular("p", ((0, 0),), cor)

    def test_peca_retangular_gira_quando_so_cabe_girada(self) -> None:
        resultado = empacotar_guloso(Chapa(10, 3), [PecaRetangular("a", 3, 10)])
        self.assertEqual(len(resultado.posicoes), 1)
        self.assertTrue(resultado.posicoes[0].girada)
        self.assertEqual(resultado.desperdicio_percentual, 0)

    def test_peca_irregular_gira_quando_so_cabe_girada(self) -> None:
        # Barra vertical de 3 células numa chapa de 3 colunas por 1 linha.
        barra = PecaIrregular("barra", ((0, 0), (0, 1), (0, 2)), "#123456")
        resultado = empacotar_irregular_guloso(Chapa(30, 10), [barra])
        self.assertEqual(len(resultado.posicoes), 1)
        self.assertEqual(resultado.posicoes[0].rotacao_graus, 90)

    def test_peca_maior_que_a_chapa_fica_nao_alocada(self) -> None:
        pecas = [PecaRetangular("grande", 20, 20), PecaRetangular("ok", 5, 5)]
        resultado = empacotar_guloso(Chapa(10, 10), pecas)
        self.assertEqual(resultado.identificadores_nao_alocados, ("grande",))
        self.assertEqual([p.identificador for p in resultado.posicoes], ["ok"])

    def test_lista_vazia_e_identificadores_repetidos(self) -> None:
        chapa = Chapa(30, 30)
        for resultado in (
            empacotar_guloso(chapa, []),
            empacotar_genetico(chapa, []),
            empacotar_irregular_guloso(chapa, []),
            empacotar_irregular_genetico(chapa, []),
        ):
            self.assertEqual(resultado.posicoes, ())
            self.assertEqual(resultado.desperdicio_percentual, 100)
        with self.assertRaises(ValueError):
            empacotar_guloso(
                chapa, [PecaRetangular("a", 1, 1), PecaRetangular("a", 2, 2)]
            )

    def test_genetico_irregular_nunca_perde_do_guloso(self) -> None:
        # Chapa pequena para o número de peças: nem tudo cabe, então a ordem
        # passa a importar.
        chapa = Chapa(100, 80)
        for semente in range(5):
            pecas = gerar_pecas_irregulares(chapa, 25, semente=semente)
            guloso = empacotar_irregular_guloso(chapa, pecas)
            genetico = empacotar_irregular_genetico(chapa, pecas, semente=semente)
            conferir_resultado(self, genetico)
            self.assertGreaterEqual(genetico.area_usada, guloso.area_usada)

    def test_varias_chapas(self) -> None:
        # Cada peça vai para a primeira chapa em que couber. Por isso, no
        # guloso, a 1ª chapa recebe exatamente o que receberia sozinha, e as
        # outras só acrescentam área.
        chapa = Chapa(200, 150)
        retangulares = gerar_pecas_retangulares(chapa, semente=4, carga_percentual=300)
        irregulares = gerar_pecas_irregulares(chapa, semente=4, carga_percentual=300)
        for funcao, pecas in (
            (empacotar_guloso, retangulares),
            (empacotar_irregular_guloso, irregulares),
        ):
            uma = funcao(chapa, pecas)
            for quantidade in (2, 3):
                varias = funcao(chapa, pecas, quantidade_chapas=quantidade)
                conferir_resultado(self, varias)
                self.assertEqual(varias.area_disponivel, quantidade * chapa.area)
                self.assertEqual(
                    [p.identificador for p in varias.posicoes if p.chapa == 0],
                    [p.identificador for p in uma.posicoes],
                )
                self.assertGreater(varias.area_usada, uma.area_usada)
                self.assertEqual(
                    len(varias.posicoes) + len(varias.identificadores_nao_alocados), len(pecas)
                )
        genetico = empacotar_irregular_genetico(
            chapa, irregulares, quantidade_chapas=2, tamanho_populacao=6, geracoes=3
        )
        conferir_resultado(self, genetico)
        guloso = empacotar_irregular_guloso(chapa, irregulares, quantidade_chapas=2)
        self.assertGreaterEqual(genetico.area_usada, guloso.area_usada)
        # A carga passa a ser relativa à área de todas as chapas.
        pecas = gerar_pecas_retangulares(chapa, semente=1, carga_percentual=100, quantidade_chapas=2)
        self.assertLessEqual(sum(p.area for p in pecas), 2 * chapa.area)
        self.assertGreater(sum(p.area for p in pecas), chapa.area)
        with self.assertRaises(ValueError):
            empacotar_guloso(chapa, retangulares, quantidade_chapas=0)

    def test_espelhamento_adiciona_orientacoes(self) -> None:
        # Forma assimétrica (um "P"): o espelho dela não é obtido só girando,
        # então liberar o espelhamento precisa aumentar as orientações.
        forma =((0, 0), (1, 0), (2, 0), (0, 1), (1, 1))
        sem_espelho = _orientacoes(forma, False)
        com_espelho = _orientacoes(forma, True)
        self.assertGreater(len(com_espelho), len(sem_espelho))
        self.assertTrue(any(espelhada for _, _, espelhada in com_espelho))

    def test_algoritmos_irregulares_respeitam_a_malha_e_as_cores(self) -> None:
        chapa = Chapa(120, 100)
        pecas = gerar_pecas_irregulares(chapa, 12, semente=12)
        resultados = (
            empacotar_irregular_guloso(
                chapa, pecas, tamanho_celula_mm=10, permitir_espelhamento=True
            ),
            empacotar_irregular_genetico(
                chapa,
                pecas,
                tamanho_celula_mm=10,
                permitir_espelhamento=True,
                semente=12,
                tamanho_populacao=8,
                geracoes=5,
            ),
        )
        for resultado in resultados:
            conferir_resultado(self, resultado)
            self.assertTrue(all(posicao.cor.startswith("#") for posicao in resultado.posicoes))
            self.assertEqual(
                len(resultado.posicoes) + len(resultado.identificadores_nao_alocados),
                len(pecas),
            )

    def test_genetico_repete_resultado_com_a_mesma_semente(self) -> None:
        chapa = Chapa(100, 80)
        pecas = gerar_pecas_retangulares(chapa, 15, semente=8)
        guloso = empacotar_guloso(chapa, pecas)
        primeiro = empacotar_genetico(
            chapa, pecas, semente=11, tamanho_populacao=8, geracoes=6
        )
        segundo = empacotar_genetico(
            chapa, pecas, semente=11, tamanho_populacao=8, geracoes=6
        )
        self.assertEqual(primeiro.posicoes, segundo.posicoes)
        # O genético parte da ordem do guloso e nunca descarta o melhor, então
        # ele pode empatar, mas nunca perder.
        self.assertGreaterEqual(primeiro.area_usada, guloso.area_usada)

    def test_todas_as_pecas_tem_cor_e_ela_chega_ao_resultado(self) -> None:
        chapa = Chapa(200, 150)
        retangulares = gerar_pecas_retangulares(chapa, 15, semente=3)
        irregulares = gerar_pecas_irregulares(chapa, 15, semente=3)
        for pecas, resultado in (
            (retangulares, empacotar_guloso(chapa, retangulares)),
            (irregulares, empacotar_irregular_guloso(chapa, irregulares)),
        ):
            cores = {peca.identificador: peca.cor for peca in pecas}
            # Peças seguidas não repetem a cor.
            self.assertTrue(all(a.cor != b.cor for a, b in zip(pecas, pecas[1:])))
            self.assertTrue(resultado.posicoes)
            for posicao in resultado.posicoes:
                self.assertEqual(posicao.cor, cores[posicao.identificador])

    def test_preenchimento_total_gera_retangulos_na_malha(self) -> None:
        # É o grupo de controle do benchmark: com 100% de preenchimento, cada
        # peça ocupa a sua caixa envolvente inteira.
        pecas = gerar_pecas_irregulares(
            Chapa(300, 200), 20, semente=5, preenchimento=(1.0, 1.0)
        )
        for peca in pecas:
            self.assertEqual(
                peca.area_em_celulas,
                peca.largura_em_celulas * peca.altura_em_celulas,
            )
        with self.assertRaises(ValueError):
            gerar_pecas_irregulares(Chapa(300, 200), 1, preenchimento=(0.8, 0.5))

    def test_geracao_por_carga_nao_ultrapassa_o_alvo(self) -> None:
        chapa = Chapa(300, 200)
        menor = gerar_pecas_retangulares(chapa, semente=1, carga_percentual=100)
        maior = gerar_pecas_retangulares(chapa, semente=1, carga_percentual=300)
        self.assertLessEqual(sum(peca.area for peca in menor), chapa.area)
        self.assertLessEqual(sum(peca.area for peca in maior), 3 * chapa.area)
        # Mesma semente: o cenário maior começa com as peças do menor.
        self.assertEqual(maior[: len(menor)], menor)
        irregulares = gerar_pecas_irregulares(chapa, semente=1, carga_percentual=150)
        area = sum(peca.area_em_celulas for peca in irregulares) * 10**2
        self.assertLessEqual(area, 1.5 * chapa.area)
        self.assertGreater(area, chapa.area)
        # É preciso informar exatamente um dos dois critérios.
        with self.assertRaises(ValueError):
            gerar_pecas_retangulares(chapa)
        with self.assertRaises(ValueError):
            gerar_pecas_retangulares(chapa, 5, carga_percentual=100)

    def test_benchmark_compara_os_dois_algoritmos_em_todos_os_modos(self) -> None:
        chapas = [Chapa(100, 100), Chapa(120, 90)]
        linhas = executar_benchmark(
            chapas, [80, 250], semente=2, tamanho_populacao=6, geracoes=3
        )
        # 3 modos x 2 chapas x 2 cargas x 2 algoritmos.
        self.assertEqual(len(linhas), 24)
        self.assertEqual(
            [linha.algoritmo for linha in linhas], ["guloso", "genetico"] * 12
        )
        self.assertEqual(
            {linha.modo for linha in linhas}, {"retangular", "irregular", "controle"}
        )
        self.assertTrue(all(0 <= linha.desperdicio_percentual <= 100 for linha in linhas))
        # As linhas vêm em pares (guloso, genético) do mesmo cenário.
        for guloso, genetico in zip(linhas[0::2], linhas[1::2]):
            self.assertEqual(guloso.carga_percentual, genetico.carga_percentual)
            self.assertEqual(guloso.quantidade_pecas, genetico.quantidade_pecas)
            # O gerador para antes de ultrapassar a carga pedida.
            self.assertLessEqual(guloso.carga_percentual, guloso.carga_alvo_percentual)
            self.assertLessEqual(
                genetico.desperdicio_percentual, guloso.desperdicio_percentual
            )


class TestesBuscaAleatoria(unittest.TestCase):
    """A busca aleatória é o controle do genético: mesmo decodificador, mesmo
    número de avaliações, ordens sorteadas em vez de evoluídas."""

    def test_orcamento_igual_ao_do_genetico(self) -> None:
        # População inicial + 22 filhos por geração (2 passam por elitismo).
        self.assertEqual(avaliacoes_do_genetico(24, 40), 24 + 40 * 22)
        self.assertEqual(avaliacoes_do_genetico(2, 5), 2)

    def test_nunca_perde_do_guloso_e_repete_com_a_mesma_semente(self) -> None:
        chapa = Chapa(100, 80)
        for semente in range(3):
            retangulares = gerar_pecas_retangulares(chapa, 15, semente=semente)
            irregulares = gerar_pecas_irregulares(chapa, 25, semente=semente)
            for guloso, aleatorio, pecas in (
                (empacotar_guloso, empacotar_aleatorio, retangulares),
                (empacotar_irregular_guloso, empacotar_irregular_aleatorio, irregulares),
            ):
                primeiro = aleatorio(chapa, pecas, semente=semente, avaliacoes=30)
                segundo = aleatorio(chapa, pecas, semente=semente, avaliacoes=30)
                conferir_resultado(self, primeiro)
                self.assertEqual(primeiro.posicoes, segundo.posicoes)
                # A primeira ordem avaliada é a do guloso.
                self.assertGreaterEqual(primeiro.area_usada, guloso(chapa, pecas).area_usada)
                um_so = aleatorio(chapa, pecas, semente=semente, avaliacoes=1)
                self.assertEqual(um_so.area_usada, guloso(chapa, pecas).area_usada)

    def test_parte_da_mesma_populacao_inicial_do_genetico(self) -> None:
        # Com tantas avaliações quanto a população, a busca aleatória avalia
        # exatamente a população inicial do genético e fica com a melhor dela.
        chapa = Chapa(100, 80)
        for semente in range(3):
            pecas = gerar_pecas_retangulares(chapa, 20, semente=semente)
            historico: list[GeracaoGenetico] = []
            empacotar_genetico(
                chapa, pecas, semente=semente, tamanho_populacao=10, geracoes=1,
                historico=historico,
            )
            aleatorio = empacotar_aleatorio(chapa, pecas, semente=semente, avaliacoes=10)
            self.assertEqual(aleatorio.area_usada, historico[0].areas_alocadas[0])

    def test_lista_vazia_e_orcamento_invalido(self) -> None:
        chapa = Chapa(50, 50)
        self.assertEqual(empacotar_aleatorio(chapa, []).desperdicio_percentual, 100)
        self.assertEqual(empacotar_irregular_aleatorio(chapa, []).desperdicio_percentual, 100)
        with self.assertRaises(ValueError):
            empacotar_aleatorio(chapa, [PecaRetangular("a", 5, 5)], avaliacoes=0)

    def test_benchmark_com_repeticoes_e_busca_aleatoria(self) -> None:
        linhas = executar_benchmark(
            [Chapa(100, 100)], [250], semente=3, tamanho_populacao=6, geracoes=3,
            repeticoes=2, com_aleatoria=True,
        )
        # 2 repetições x 3 modos x 1 chapa x 1 carga x 3 algoritmos.
        self.assertEqual(len(linhas), 18)
        self.assertEqual(
            [linha.algoritmo for linha in linhas], ["guloso", "genetico", "aleatoria"] * 6
        )
        self.assertEqual({linha.semente for linha in linhas}, {3, 3 + PASSO_SEMENTE})
        for guloso, _, aleatoria in zip(linhas[0::3], linhas[1::3], linhas[2::3]):
            self.assertEqual(guloso.quantidade_pecas, aleatoria.quantidade_pecas)
            self.assertLessEqual(
                aleatoria.desperdicio_percentual, guloso.desperdicio_percentual
            )
        with self.assertRaises(ValueError):
            executar_benchmark([Chapa(100, 100)], [100], repeticoes=0)

        # A conferência refaz também a busca aleatória e acha os mesmos valores.
        conferidas, divergencias = conferir([asdict(linha) for linha in linhas])
        self.assertEqual(conferidas, 18)
        self.assertEqual(divergencias, [])

        if not TEM_SCIPY:
            self.skipTest("o resumo estatístico precisa da SciPy (pip install scipy)")

        # O resumo junta as 2 repetições de cada modo e carga.
        resumo = resumir_estatisticas([asdict(linha) for linha in linhas])
        self.assertEqual(len(resumo), 3)
        for item in resumo:
            self.assertEqual(item["instancias"], 2)
            self.assertTrue(item["tem_aleatoria"])
            self.assertEqual(
                item["genetico_vence_aleatoria"]
                + item["genetico_empata_aleatoria"]
                + item["genetico_perde_aleatoria"],
                2,
            )

        # A tabela LaTeX do artigo: cabeçalho e uma linha por modo e carga,
        # com um \midrule depois do cabeçalho e outro entre modos.
        latex = formatar_estatisticas_latex(resumo)
        self.assertTrue(latex.splitlines()[1].startswith("\\begin{tabular}"))
        self.assertEqual(latex.count("\\midrule"), 3)
        self.assertEqual(latex.count(" \\\\"), 1 + 3)

    @unittest.skipUnless(TEM_SCIPY, "os testes estatísticos precisam da SciPy")
    def test_testes_pareados(self) -> None:
        # Tudo empatado: os testes não se aplicam.
        self.assertEqual(_testes_pareados([1.0, 2.0, 3.0], [1.0, 2.0, 3.0]), (None, None))
        # O testado fica abaixo do baseline em todas as 12 instâncias, com
        # folgas diferentes: os dois testes acusam a diferença.
        baseline = [10.0 + i for i in range(12)]
        testados = [b - 1 - 0.1 * i for i, b in enumerate(baseline)]
        p_t, p_wilcoxon = _testes_pareados(baseline, testados)
        self.assertLess(p_t, 0.01)
        # Wilcoxon exato com 12 diferenças do mesmo sinal: 2 x (1/2)^12.
        self.assertAlmostEqual(p_wilcoxon, 2 / 2**12)
        # Bilaterais: trocar a ordem não muda os valores-p.
        p_t_trocado, p_wilcoxon_trocado = _testes_pareados(testados, baseline)
        self.assertAlmostEqual(p_t_trocado, p_t)
        self.assertAlmostEqual(p_wilcoxon_trocado, p_wilcoxon)


if __name__ == "__main__":
    unittest.main()
