// Funções compartilhadas pelas duas abas: formatação de números, criação de
// elementos e um gráfico de linhas em SVG feito à mão (sem bibliotecas, para
// a interface funcionar mesmo sem internet).
"use strict";

const TPotm = (() => {
  const NS = "http://www.w3.org/2000/svg";

  // ------------------------------------------------------------ formatação
  const fmt = (valor, casas = 2) =>
    Number(valor).toLocaleString("pt-BR", {
      minimumFractionDigits: casas,
      maximumFractionDigits: casas,
    });
  const fmtInteiro = (valor) => Math.round(valor).toLocaleString("pt-BR");
  const fmtCompacto = (valor) =>
    new Intl.NumberFormat("pt-BR", { notation: "compact", maximumFractionDigits: 1 }).format(valor);

  // ------------------------------------------------------------ elementos
  // Cria um elemento HTML. Texto sempre entra por textContent (nunca
  // innerHTML), então nada vindo de um CSV vira código na página.
  function el(tag, atributos = {}, filhos = []) {
    const elemento = document.createElement(tag);
    for (const [nome, valor] of Object.entries(atributos)) {
      if (valor === null || valor === undefined || valor === false) continue;
      if (nome === "texto") elemento.textContent = valor;
      else if (nome === "classe") elemento.className = valor;
      else if (nome.startsWith("on")) elemento.addEventListener(nome.slice(2), valor);
      else elemento.setAttribute(nome, valor === true ? "" : valor);
    }
    for (const filho of [].concat(filhos)) {
      if (filho === null || filho === undefined) continue;
      elemento.append(typeof filho === "string" ? document.createTextNode(filho) : filho);
    }
    return elemento;
  }

  function svg(tag, atributos = {}) {
    const elemento = document.createElementNS(NS, tag);
    for (const [nome, valor] of Object.entries(atributos)) {
      if (nome === "texto") elemento.textContent = valor;
      else elemento.setAttribute(nome, valor);
    }
    return elemento;
  }

  const cssVar = (nome) => getComputedStyle(document.documentElement).getPropertyValue(nome).trim();

  // ------------------------------------------------------------ escalas
  function escala(dominio, faixa, log) {
    const [d0, d1] = log ? dominio.map(Math.log10) : dominio;
    const [f0, f1] = faixa;
    const converter = (v) => {
      const t = ((log ? Math.log10(v) : v) - d0) / (d1 - d0 || 1);
      return f0 + t * (f1 - f0);
    };
    return converter;
  }

  // Marcas "redondas" para um eixo linear: 0, 5, 10, 15...
  function marcasLineares(min, max, quantidade = 4) {
    const passoBruto = (max - min) / quantidade || 1;
    const potencia = 10 ** Math.floor(Math.log10(passoBruto));
    const passo = [1, 2, 2.5, 5, 10].map((m) => m * potencia).find((p) => p >= passoBruto);
    const marcas = [];
    for (let v = Math.ceil(min / passo) * passo; v <= max + passo * 1e-9; v += passo) {
      marcas.push(Number(v.toFixed(10)));
    }
    return marcas;
  }

  function marcasLog(min, max) {
    const marcas = [];
    for (let e = Math.floor(Math.log10(min)); e <= Math.ceil(Math.log10(max)); e++) {
      for (const m of [1, 2, 5]) {
        const v = m * 10 ** e;
        if (v >= min * 0.999 && v <= max * 1.001) marcas.push(v);
      }
    }
    // Com muitas marcas, fica só com as potências de 10.
    return marcas.length > 7 ? marcas.filter((v) => Math.log10(v) % 1 === 0) : marcas;
  }

  // ------------------------------------------------------------ gráfico
  // Gráfico de linhas: legenda, mira vertical com dica ao passar o mouse
  // (ou com as setas do teclado) e um botão para ver os mesmos dados em tabela.
  //
  // config = {
  //   titulo, descricao,
  //   series: [{ nome, cor, pontos: [{ x, y }] }],
  //   x: { log, marcas, formato, formatoDica, rotulo },
  //   y: { log, min, max, formato, formatoDica, rotulo },
  //   altura, referencias: [{ y, rotulo, cor }], pontosExtras: [{ x, y }],
  //   legenda (padrão true), aoClicar(x), marcadorX
  // }
  function graficoLinhas(alvo, config) {
    alvo.replaceChildren();
    alvo.classList.add("grafico");
    const figura = el("figure", { classe: "figura" });
    const cabecalho = el("div", { classe: "figura-cabecalho" });
    const titulos = el("div", {}, [
      config.titulo ? el("figcaption", { classe: "figura-titulo", texto: config.titulo }) : null,
      config.descricao ? el("p", { classe: "figura-descricao", texto: config.descricao }) : null,
    ]);
    const botaoTabela = el("button", {
      type: "button",
      classe: "botao-discreto",
      texto: "Ver tabela",
      "aria-expanded": "false",
    });
    cabecalho.append(titulos, botaoTabela);
    figura.append(cabecalho);

    const series = config.series.filter((s) => s.pontos.length);
    if (config.legenda !== false && series.length > 1) {
      figura.append(legenda(series, config.referencias));
    }

    const area = el("div", { classe: "figura-area" });
    figura.append(area);
    const tabela = el("div", { classe: "figura-tabela", hidden: true });
    figura.append(tabela);
    alvo.append(figura);

    botaoTabela.addEventListener("click", () => {
      const abrir = tabela.hidden;
      tabela.hidden = !abrir;
      botaoTabela.textContent = abrir ? "Ver gráfico" : "Ver tabela";
      botaoTabela.setAttribute("aria-expanded", String(abrir));
      area.hidden = abrir;
      if (abrir) tabela.replaceChildren(tabelaDosDados(series, config));
    });

    if (!series.length) {
      area.append(el("p", { classe: "vazio", texto: "Sem dados para este recorte." }));
      return { atualizarMarcador() {} };
    }

    const largura = Math.max(260, area.clientWidth || alvo.clientWidth || 480);
    const altura = config.altura || 240;
    const margem = { esquerda: 52, direita: 18, topo: 12, base: config.x.rotulo ? 44 : 30 };

    const todosX = [...new Set(series.flatMap((s) => s.pontos.map((p) => p.x)))].sort((a, b) => a - b);
    const todosY = series.flatMap((s) => s.pontos.map((p) => p.y))
      .concat((config.pontosExtras || []).map((p) => p.y))
      .concat((config.referencias || []).map((r) => r.y));
    const xMin = config.x.min ?? Math.min(...todosX);
    const xMax = config.x.max ?? Math.max(...todosX);
    let yMin = config.y.min ?? Math.min(...todosY);
    let yMax = config.y.max ?? Math.max(...todosY);
    if (!config.y.log) {
      yMin = Math.min(0, yMin);
      const marcas = marcasLineares(yMin, yMax || 1);
      yMax = Math.max(yMax, marcas[marcas.length - 1]);
    } else {
      yMin = 10 ** Math.floor(Math.log10(yMin));
      yMax = 10 ** Math.ceil(Math.log10(yMax));
    }
    // A margem esquerda cresce com o texto das marcas do eixo y ("100 ms"),
    // para o título do eixo nunca encostar nelas.
    const marcasY = config.y.log ? marcasLog(yMin, yMax) : marcasLineares(yMin, yMax);
    const formatoY = config.y.formato || ((v) => fmtCompacto(v));
    const maiorMarca = Math.max(...marcasY.map((v) => formatoY(v).length));
    margem.esquerda = Math.round(maiorMarca * 6.6 + (config.y.rotulo ? 30 : 14));
    const larguraPlot = largura - margem.esquerda - margem.direita;
    const alturaPlot = altura - margem.topo - margem.base;
    const ex = escala([xMin, xMax === xMin ? xMin + 1 : xMax], [margem.esquerda, margem.esquerda + larguraPlot], config.x.log);
    const ey = escala([yMin, yMax], [margem.topo + alturaPlot, margem.topo], config.y.log);

    const raiz = svg("svg", {
      viewBox: `0 0 ${largura} ${altura}`,
      width: largura,
      height: altura,
      role: "img",
      "aria-label": config.titulo || "gráfico",
      tabindex: "0",
    });

    // Grade horizontal (linhas finas e discretas) e marcas do eixo y.
    for (const valor of marcasY) {
      const y = ey(valor);
      raiz.append(svg("line", { x1: margem.esquerda, x2: margem.esquerda + larguraPlot, y1: y, y2: y, class: "grade" }));
      raiz.append(svg("text", { x: margem.esquerda - 8, y: y + 4, class: "marca marca-y", texto: formatoY(valor) }));
    }
    raiz.append(svg("line", {
      x1: margem.esquerda, x2: margem.esquerda + larguraPlot,
      y1: margem.topo + alturaPlot, y2: margem.topo + alturaPlot, class: "eixo",
    }));
    const marcasX = config.x.marcas || (config.x.log ? marcasLog(xMin, xMax) : marcasLineares(xMin, xMax, 6));
    const formatoX = config.x.formato || ((v) => fmtCompacto(v));
    // Rótulos do eixo x que ficariam colados no anterior são pulados (a
    // dica e a tabela continuam mostrando todos os valores).
    let ultimoFim = -Infinity;
    for (const valor of marcasX) {
      const texto = formatoX(valor);
      const meiaLargura = (texto.length * 6.2) / 2;
      if (ex(valor) - meiaLargura < ultimoFim + 6) continue;
      ultimoFim = ex(valor) + meiaLargura;
      raiz.append(svg("text", {
        x: ex(valor), y: margem.topo + alturaPlot + 18, class: "marca marca-x", texto,
      }));
    }
    if (config.x.rotulo) {
      raiz.append(svg("text", {
        x: margem.esquerda + larguraPlot / 2, y: altura - 6, class: "rotulo-eixo", texto: config.x.rotulo,
      }));
    }
    if (config.y.rotulo) {
      raiz.append(svg("text", {
        x: 12, y: margem.topo + alturaPlot / 2, class: "rotulo-eixo",
        transform: `rotate(-90 12 ${margem.topo + alturaPlot / 2})`, texto: config.y.rotulo,
      }));
    }

    for (const referencia of config.referencias || []) {
      const y = ey(referencia.y);
      raiz.append(svg("line", {
        x1: margem.esquerda, x2: margem.esquerda + larguraPlot, y1: y, y2: y,
        stroke: referencia.cor, "stroke-width": 1.5, class: "referencia",
      }));
    }

    // Pontos de contexto (ex.: cada indivíduo da população), atrás das linhas.
    for (const ponto of config.pontosExtras || []) {
      raiz.append(svg("circle", { cx: ex(ponto.x), cy: ey(ponto.y), r: 2.5, class: "ponto-extra" }));
    }

    for (const serie of series) {
      const d = serie.pontos.map((p, i) => `${i ? "L" : "M"}${ex(p.x).toFixed(1)},${ey(p.y).toFixed(1)}`).join("");
      raiz.append(svg("path", { d, fill: "none", stroke: serie.cor, class: "linha" }));
      if (serie.pontos.length <= 12) {
        for (const p of serie.pontos) {
          raiz.append(svg("circle", { cx: ex(p.x), cy: ey(p.y), r: 4, fill: serie.cor, class: "marcador" }));
        }
      }
    }

    // Marcador vertical (ex.: geração selecionada).
    const marcador = svg("line", { y1: margem.topo, y2: margem.topo + alturaPlot, class: "marcador-x" });
    raiz.append(marcador);
    const atualizarMarcador = (x) => {
      if (x === null || x === undefined) {
        marcador.setAttribute("visibility", "hidden");
        return;
      }
      marcador.setAttribute("visibility", "visible");
      marcador.setAttribute("x1", ex(x));
      marcador.setAttribute("x2", ex(x));
    };
    atualizarMarcador(config.marcadorX);

    // Mira + dica: a área de captura cobre o gráfico todo, então o mouse não
    // precisa acertar a linha; a mira "gruda" no x mais próximo.
    const mira = svg("line", { y1: margem.topo, y2: margem.topo + alturaPlot, class: "mira", visibility: "hidden" });
    raiz.append(mira);
    const captura = svg("rect", {
      x: margem.esquerda - 6, y: margem.topo, width: larguraPlot + 12, height: alturaPlot,
      fill: "transparent", class: config.aoClicar ? "captura clicavel" : "captura",
    });
    raiz.append(captura);
    area.append(raiz);
    const dica = el("div", { classe: "dica", hidden: true, role: "status" });
    area.append(dica);

    let indiceAtual = -1;
    const mostrar = (indice) => {
      indiceAtual = indice;
      const x = todosX[indice];
      const px = ex(x);
      mira.setAttribute("x1", px);
      mira.setAttribute("x2", px);
      mira.setAttribute("visibility", "visible");
      const linhas = (config.dicaLinhas ? config.dicaLinhas(x) : series.map((s) => {
        const ponto = s.pontos.find((p) => p.x === x);
        return ponto ? { nome: s.nome, cor: s.cor, valor: (config.y.formatoDica || formatoY)(ponto.y) } : null;
      })).filter(Boolean);
      dica.replaceChildren(
        el("div", { classe: "dica-titulo", texto: (config.x.formatoDica || formatoX)(x) }),
        ...linhas.map((linha) =>
          el("div", { classe: "dica-linha" }, [
            el("span", { classe: "chave-linha", style: `background:${linha.cor}` }),
            el("strong", { texto: linha.valor }),
            el("span", { classe: "dica-nome", texto: linha.nome }),
          ])
        )
      );
      dica.hidden = false;
      const escalaTela = area.clientWidth / largura || 1;
      const esquerda = px * escalaTela + 14;
      dica.style.left = `${Math.min(esquerda, area.clientWidth - dica.offsetWidth - 4)}px`;
      dica.style.top = `${margem.topo}px`;
    };
    const esconder = () => {
      mira.setAttribute("visibility", "hidden");
      dica.hidden = true;
    };
    const indiceMaisProximo = (evento) => {
      const caixa = raiz.getBoundingClientRect();
      const px = ((evento.clientX - caixa.left) / caixa.width) * largura;
      let melhor = 0;
      todosX.forEach((x, i) => {
        if (Math.abs(ex(x) - px) < Math.abs(ex(todosX[melhor]) - px)) melhor = i;
      });
      return melhor;
    };
    captura.addEventListener("pointermove", (evento) => mostrar(indiceMaisProximo(evento)));
    captura.addEventListener("pointerleave", esconder);
    if (config.aoClicar) {
      captura.addEventListener("click", (evento) => config.aoClicar(todosX[indiceMaisProximo(evento)]));
    }
    raiz.addEventListener("keydown", (evento) => {
      if (evento.key !== "ArrowRight" && evento.key !== "ArrowLeft") return;
      evento.preventDefault();
      const passo = evento.key === "ArrowRight" ? 1 : -1;
      const proximo = Math.max(0, Math.min(todosX.length - 1, (indiceAtual < 0 ? 0 : indiceAtual + passo)));
      mostrar(proximo);
      if (config.aoClicar) config.aoClicar(todosX[proximo]);
    });
    raiz.addEventListener("blur", esconder);

    return { atualizarMarcador };
  }

  function legenda(series, referencias = []) {
    const lista = el("ul", { classe: "legenda" });
    for (const serie of series) {
      lista.append(el("li", {}, [el("span", { classe: "chave-linha", style: `background:${serie.cor}` }), serie.nome]));
    }
    for (const referencia of referencias || []) {
      if (!referencia.rotulo) continue;
      lista.append(el("li", {}, [el("span", { classe: "chave-linha", style: `background:${referencia.cor}` }), referencia.rotulo]));
    }
    return lista;
  }

  // Legenda avulsa (para gráficos pequenos lado a lado que compartilham cores).
  function legendaAvulsa(itens) {
    return legenda(itens);
  }

  function tabelaDosDados(series, config) {
    const xs = [...new Set(series.flatMap((s) => s.pontos.map((p) => p.x)))].sort((a, b) => a - b);
    const formatoX = config.x.formatoDica || config.x.formato || ((v) => String(v));
    const formatoY = config.y.formatoDica || config.y.formato || ((v) => fmt(v));
    const tabela = el("table", { classe: "tabela compacta" });
    tabela.append(el("thead", {}, el("tr", {}, [
      el("th", { texto: config.x.rotulo || "x" }),
      ...series.map((s) => el("th", { classe: "num", texto: s.nome })),
    ])));
    const corpo = el("tbody");
    for (const x of xs) {
      corpo.append(el("tr", {}, [
        el("td", { texto: formatoX(x) }),
        ...series.map((s) => {
          const ponto = s.pontos.find((p) => p.x === x);
          return el("td", { classe: "num", texto: ponto ? formatoY(ponto.y) : "—" });
        }),
      ]));
    }
    tabela.append(corpo);
    return el("div", { classe: "rolagem-tabela" }, tabela);
  }

  return { fmt, fmtInteiro, fmtCompacto, el, svg, cssVar, graficoLinhas, legendaAvulsa };
})();
