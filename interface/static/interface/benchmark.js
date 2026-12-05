// Aba "Benchmark": carrega o CSV gerado por `python -m packing.benchmark`,
// desenha os gráficos e mostra a tabela completa.
"use strict";

(() => {
  const { el, fmt, fmtInteiro, fmtCompacto, graficoLinhas, legendaAvulsa, cssVar } = TPotm;

  const $ = (id) => document.getElementById(id);
  const MODOS = [["retangular", "Retangular"], ["controle", "Controle"], ["irregular", "Irregular"]];
  const ALGORITMOS = [["guloso", "Guloso"], ["genetico", "Genético"]];
  const nomeModo = Object.fromEntries(MODOS);
  // A busca aleatória (CSV com repetições) só aparece na tabela, não nos gráficos.
  const nomeAlgoritmo = { ...Object.fromEntries(ALGORITMOS), aleatoria: "Busca aleatória" };

  const estado = {
    carregado: false,
    arquivo: null,
    arquivos: [],
    linhas: [],
    colunas: [],
    ordenacao: { coluna: null, crescente: true },
  };

  const cores = () => ({
    guloso: cssVar("--serie-guloso"),
    genetico: cssVar("--serie-genetico"),
    retangular: cssVar("--serie-retangular"),
    controle: cssVar("--serie-controle"),
    irregular: cssVar("--serie-irregular"),
  });

  // ------------------------------------------------------------ carregar

  async function carregarDoServidor(nome) {
    $("bench-aviso").hidden = true;
    $("aba-benchmark").classList.add("carregando");
    try {
      const resposta = await fetch(`api/benchmark${nome ? `?arquivo=${encodeURIComponent(nome)}` : ""}`);
      const dados = await resposta.json();
      estado.arquivos = dados.arquivos || [];
      preencherArquivos(dados.arquivo);
      if (!resposta.ok) throw new Error(dados.erro || "Não foi possível ler o CSV.");
      usarLinhas(dados.arquivo, dados.colunas, dados.linhas);
    } catch (erro) {
      $("bench-aviso").textContent = erro.message;
      $("bench-aviso").hidden = false;
    } finally {
      $("aba-benchmark").classList.remove("carregando");
    }
  }

  function preencherArquivos(selecionado) {
    const select = $("bench-arquivo");
    select.replaceChildren(...estado.arquivos.map((nome) => el("option", { value: nome, texto: nome })));
    if (selecionado) select.value = selecionado;
  }

  // CSV simples (sem aspas), exatamente o formato que o benchmark grava.
  function lerCsv(texto) {
    const linhasTexto = texto.trim().split(/\r?\n/);
    const colunas = linhasTexto[0].split(",").map((c) => c.trim());
    const linhas = linhasTexto.slice(1).filter(Boolean).map((linha) => {
      const valores = linha.split(",");
      const registro = {};
      colunas.forEach((coluna, i) => {
        const bruto = (valores[i] ?? "").trim();
        if (bruto === "True" || bruto === "False") registro[coluna] = bruto === "True";
        else if (bruto !== "" && !Number.isNaN(Number(bruto))) registro[coluna] = Number(bruto);
        else registro[coluna] = bruto;
      });
      return registro;
    });
    return { colunas, linhas };
  }

  $("bench-arquivo").addEventListener("change", (evento) => carregarDoServidor(evento.target.value));
  $("bench-upload").addEventListener("change", async (evento) => {
    const arquivo = evento.target.files[0];
    if (!arquivo) return;
    try {
      const { colunas, linhas } = lerCsv(await arquivo.text());
      usarLinhas(`${arquivo.name} (do computador)`, colunas, linhas);
      $("bench-aviso").hidden = true;
    } catch (erro) {
      $("bench-aviso").textContent = `Não foi possível ler ${arquivo.name}.`;
      $("bench-aviso").hidden = false;
    }
  });
  for (const id of ["bench-chapa", "tabela-modo", "tabela-algoritmo"]) {
    $(id).addEventListener("change", renderizar);
  }

  function usarLinhas(nome, colunas, linhas) {
    estado.arquivo = nome;
    estado.colunas = colunas;
    estado.linhas = linhas;
    estado.ordenacao = { coluna: null, crescente: true };
    const chapas = [...new Set(linhas.filter((l) => l.largura_chapa).map((l) => `${l.largura_chapa}x${l.altura_chapa}`))];
    const selectChapa = $("bench-chapa");
    selectChapa.replaceChildren(
      el("option", { value: "media", texto: `Média das ${chapas.length} chapas` }),
      ...chapas.map((c) => el("option", { value: c, texto: `Só ${c.replace("x", " × ")} mm` }))
    );
    $("bench-origem").textContent = `${linhas.length} linhas de ${nome}`;
    renderizar();
  }

  // ------------------------------------------------------------ agregação

  function linhasFiltradas() {
    const chapa = $("bench-chapa").value;
    if (!chapa || chapa === "media") return estado.linhas;
    return estado.linhas.filter((l) => `${l.largura_chapa}x${l.altura_chapa}` === chapa);
  }

  // Média por (modo, algoritmo, carga) sobre as chapas do recorte.
  function agregar(linhas) {
    const grupos = new Map();
    for (const linha of linhas) {
      const chave = `${linha.modo}|${linha.algoritmo}|${linha.carga_alvo_percentual}`;
      if (!grupos.has(chave)) grupos.set(chave, []);
      grupos.get(chave).push(linha);
    }
    const media = (itens, coluna) => itens.reduce((soma, item) => soma + item[coluna], 0) / itens.length;
    return [...grupos.values()].map((itens) => ({
      modo: itens[0].modo,
      algoritmo: itens[0].algoritmo,
      carga: itens[0].carga_alvo_percentual,
      desperdicio: media(itens, "desperdicio_percentual"),
      pecas: media(itens, "quantidade_pecas"),
      tempo: media(itens, "tempo_ms"),
    }));
  }

  // ------------------------------------------------------------ gráficos

  const formatoCarga = (v) => `${fmtInteiro(v)}%`;

  function renderizarGraficos(agregados) {
    const c = cores();
    const cargas = [...new Set(agregados.map((a) => a.carga))].sort((a, b) => a - b);
    const ponto = (modo, algoritmo, campoX, campoY) =>
      agregados
        .filter((a) => a.modo === modo && a.algoritmo === algoritmo)
        .sort((a, b) => a[campoX] - b[campoX])
        .map((a) => ({ x: a[campoX], y: a[campoY] }));

    // 1) Desperdício por carga: um painel por modo, mesma escala nos três.
    const maximo = Math.max(...agregados.map((a) => a.desperdicio));
    $("legenda-desperdicio").replaceChildren(
      legendaAvulsa(ALGORITMOS.map(([chave, nome]) => ({ nome, cor: c[chave] })))
    );
    const paineis = $("graficos-desperdicio");
    paineis.replaceChildren(...MODOS.map(() => el("div", { classe: "painel-grafico" })));
    MODOS.forEach(([modo, nome], i) => {
      graficoLinhas(paineis.children[i], {
        titulo: nome,
        series: ALGORITMOS.map(([algoritmo, nomeAlg]) => ({
          nome: nomeAlg, cor: c[algoritmo], pontos: ponto(modo, algoritmo, "carga", "desperdicio"),
        })),
        legenda: false,
        x: { log: true, marcas: cargas, formato: formatoCarga, formatoDica: (v) => `Carga ${formatoCarga(v)}`, rotulo: "Carga (% da chapa)" },
        y: { min: 0, max: maximo, formato: (v) => `${fmt(v, 0)}%`, formatoDica: (v) => `${fmt(v)}%`, rotulo: "Desperdício" },
        altura: 230,
      });
    });

    // 2) Quanto do desperdício do guloso o genético elimina.
    const reducao = (modo) => cargas.map((carga) => {
      const g = agregados.find((a) => a.modo === modo && a.algoritmo === "guloso" && a.carga === carga);
      const e = agregados.find((a) => a.modo === modo && a.algoritmo === "genetico" && a.carga === carga);
      if (!g || !e) return null;
      return { x: carga, y: g.desperdicio > 0 ? (100 * (g.desperdicio - e.desperdicio)) / g.desperdicio : 0 };
    }).filter(Boolean);
    graficoLinhas($("grafico-reducao"), {
      titulo: "Quanto do desperdício do guloso o genético elimina",
      descricao: "100% = o genético zerou o desperdício que o guloso deixava; 0% = empate.",
      series: MODOS.map(([modo, nome]) => ({ nome, cor: c[modo], pontos: reducao(modo) })),
      x: { log: true, marcas: cargas, formato: formatoCarga, formatoDica: (v) => `Carga ${formatoCarga(v)}`, rotulo: "Carga (% da chapa)" },
      y: { min: 0, max: 100, formato: (v) => `${fmt(v, 0)}%`, formatoDica: (v) => `${fmt(v, 0)}%`, rotulo: "Redução" },
      altura: 260,
    });

    // 3) Tempo x número de peças: um painel por algoritmo, escala log-log.
    $("legenda-tempo").replaceChildren(legendaAvulsa(MODOS.map(([modo, nome]) => ({ nome, cor: c[modo] }))));
    const paineisTempo = $("graficos-tempo");
    paineisTempo.replaceChildren(...ALGORITMOS.map(() => el("div", { classe: "painel-grafico" })));
    const tempos = agregados.map((a) => a.tempo).filter((t) => t > 0);
    ALGORITMOS.forEach(([algoritmo, nome], i) => {
      graficoLinhas(paineisTempo.children[i], {
        titulo: nome,
        series: MODOS.map(([modo, nomeModo]) => ({
          nome: nomeModo, cor: c[modo], pontos: ponto(modo, algoritmo, "pecas", "tempo").filter((p) => p.y > 0),
        })),
        legenda: false,
        x: { log: true, formato: (v) => fmtCompacto(v), formatoDica: (v) => `${fmtInteiro(v)} peças (média)`, rotulo: "Número de peças" },
        y: {
          log: true, min: Math.min(...tempos), max: Math.max(...tempos),
          formato: (v) => (v >= 1000 ? `${fmtCompacto(v / 1000)} s` : `${fmtCompacto(v)} ms`),
          formatoDica: (v) => (v >= 1000 ? `${fmt(v / 1000, 1)} s` : `${fmt(v, 1)} ms`),
          rotulo: "Tempo",
        },
        altura: 230,
      });
    });
  }

  // ------------------------------------------------------------ tabela

  const COLUNAS = {
    modo: { titulo: "Modo", formato: (v) => nomeModo[v] || v },
    largura_chapa: { titulo: "Chapa (mm)", formato: (v, l) => `${v} × ${l.altura_chapa}`, num: true },
    altura_chapa: { oculta: true },
    carga_alvo_percentual: { titulo: "Carga alvo", formato: (v) => `${fmtInteiro(v)}%`, num: true },
    carga_percentual: { titulo: "Carga real", formato: (v) => `${fmt(v, 1)}%`, num: true },
    quantidade_pecas: { titulo: "Peças", formato: fmtInteiro, num: true },
    algoritmo: { titulo: "Algoritmo", formato: (v) => nomeAlgoritmo[v] || v },
    pecas_alocadas: { titulo: "Alocadas", formato: fmtInteiro, num: true },
    desperdicio_percentual: { titulo: "Desperdício", formato: (v) => `${fmt(v)}%`, num: true },
    tempo_ms: { titulo: "Tempo", formato: (v) => (v >= 1000 ? `${fmt(v / 1000, 2)} s` : `${fmt(v, 1)} ms`), num: true },
    verificacoes: { titulo: "Verificações", formato: fmtInteiro, num: true },
    semente: { titulo: "Semente", formato: String, num: true },
    populacao: { titulo: "População", formato: String, num: true },
    geracoes: { titulo: "Gerações", formato: String, num: true },
    celula_mm: { titulo: "Célula (mm)", formato: String, num: true },
    espelhamento: { titulo: "Espelhar", formato: (v) => (v ? "sim" : "não") },
  };

  function renderizarTabela(linhas) {
    const modo = $("tabela-modo").value;
    const algoritmo = $("tabela-algoritmo").value;
    let visiveis = linhas.filter(
      (l) => (modo === "todos" || l.modo === modo) && (algoritmo === "todos" || l.algoritmo === algoritmo)
    );
    const { coluna, crescente } = estado.ordenacao;
    if (coluna) {
      visiveis = [...visiveis].sort((a, b) => {
        const va = a[coluna], vb = b[coluna];
        const comparacao = typeof va === "number" && typeof vb === "number" ? va - vb : String(va).localeCompare(String(vb), "pt-BR");
        return crescente ? comparacao : -comparacao;
      });
    }
    const colunas = estado.colunas.filter((c) => !(COLUNAS[c] && COLUNAS[c].oculta));
    const cabecalho = el("tr", {}, colunas.map((c) => {
      const info = COLUNAS[c] || {};
      const ordenada = estado.ordenacao.coluna === c;
      const botao = el("button", {
        type: "button",
        classe: "ordenar",
        texto: `${info.titulo || c}${ordenada ? (crescente ? " ↑" : " ↓") : ""}`,
        onclick: () => {
          estado.ordenacao = { coluna: c, crescente: ordenada ? !crescente : true };
          renderizarTabela(linhasFiltradas());
        },
      });
      return el("th", {
        classe: info.num ? "num" : "",
        "aria-sort": ordenada ? (crescente ? "ascending" : "descending") : "none",
      }, botao);
    }));
    const corpo = el("tbody", {}, visiveis.map((linha) =>
      el("tr", { classe: linha.algoritmo === "genetico" ? "linha-genetico" : "" }, colunas.map((c) => {
        const info = COLUNAS[c] || {};
        const valor = linha[c];
        const texto = info.formato ? info.formato(valor, linha) : typeof valor === "number" ? fmt(valor, Number.isInteger(valor) ? 0 : 2) : String(valor);
        return el("td", { classe: info.num || typeof valor === "number" ? "num" : "", texto });
      }))
    ));
    $("tabela-benchmark").replaceChildren(el("thead", {}, cabecalho), corpo);
    $("tabela-contagem").textContent = `${visiveis.length} de ${linhas.length} linhas`;
  }

  // ------------------------------------------------------------ geral

  function renderizar() {
    const linhas = linhasFiltradas();
    const formatoNovo = estado.colunas.includes("carga_alvo_percentual");
    $("bench-graficos").hidden = !formatoNovo;
    $("bench-formato-antigo").hidden = formatoNovo;
    if (formatoNovo && linhas.length) renderizarGraficos(agregar(linhas));
    renderizarTabela(linhas);
  }

  document.addEventListener("aba-mostrada", (evento) => {
    if (evento.detail !== "benchmark") return;
    if (!estado.carregado) {
      estado.carregado = true;
      carregarDoServidor();
    } else {
      renderizar();
    }
  });

  let espera = null;
  window.addEventListener("resize", () => {
    clearTimeout(espera);
    espera = setTimeout(() => {
      if (!$("aba-benchmark").hidden && estado.linhas.length) renderizar();
    }, 150);
  });
})();
