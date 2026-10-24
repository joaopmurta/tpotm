// Aba "Simulação": envia o formulário, recebe o passo a passo do algoritmo
// e o reproduz desenhando na chapa.
//
// COMO FUNCIONA
// O servidor devolve uma lista de `passos` (o "registro" anotado pelo
// algoritmo em packing/algoritmos.py). Aqui cada passo vira um ou mais
// QUADROS de animação. Cada quadro guarda só o necessário para ser desenhado
// sozinho (quantas peças já estão colocadas, qual tentativa mostrar, o texto),
// então dá para avançar, voltar ou pular para qualquer ponto.
//
// A simulação abre no último quadro (o resultado final, que já aparece nos
// números do topo) e convida o usuário a reproduzir desde o começo.
"use strict";

(() => {
  const { el, fmt, fmtInteiro, fmtCompacto, graficoLinhas, cssVar } = TPotm;
  const configuracao = JSON.parse(document.getElementById("configuracao").textContent);

  // Quantos quadros, no máximo, para mostrar uma varredura da malha. Uma
  // varredura pode testar centenas de posições; mostramos uma amostra
  // espaçada delas, sempre incluindo a primeira e a última.
  const QUADROS_POR_VARREDURA = 14;

  const $ = (id) => document.getElementById(id);
  const form = $("form-simulacao");
  const botaoSimular = $("botao-simular");
  const avisoForm = $("aviso-form");
  const areaSimulacao = $("area-simulacao");
  const palco = $("palco");
  const tela = $("tela");
  const ctx = tela.getContext("2d");

  const estado = {
    dados: null,
    pecas: new Map(),
    quadros: [],
    colocadas: [],
    ordem: [],
    destino: new Map(),
    indice: 0,
    temporizador: null,
    visao: "passos",
    geracao: 0,
    temporizadorEvolucao: null,
    grafico: null,
    versao: 0,
  };

  // ================================================================ formulário

  function atualizarCampos() {
    const modo = form.modo.value;
    const algoritmo = form.algoritmo.value;
    const criterio = form.criterio.value;
    for (const bloco of form.querySelectorAll("[data-so-malha]")) bloco.hidden = modo === "retangular";
    for (const bloco of form.querySelectorAll("[data-so-genetico]")) bloco.hidden = algoritmo !== "genetico";
    const [minimo, maximo] = configuracao.limites[criterio];
    form.valor.min = minimo;
    form.valor.max = maximo;
    const variasChapas = Number(form.chapas.value) > 1;
    $("rotulo-valor").textContent = criterio === "carga"
      ? (variasChapas ? "Carga (% da área das chapas)" : "Carga (% da chapa)")
      : "Quantidade de peças";
    $("aviso-tempo").hidden = !(algoritmo === "genetico" && modo !== "retangular");
  }

  form.addEventListener("change", (evento) => {
    if (evento.target.name === "criterio") {
      form.valor.value = form.criterio.value === "carga" ? 150 : 20;
    }
    atualizarCampos();
  });

  form.addEventListener("submit", async (evento) => {
    evento.preventDefault();
    pararTudo();
    const parametros = new URLSearchParams(new FormData(form));
    if (!form.espelhar.checked) parametros.set("espelhar", "nao");
    avisoForm.hidden = true;
    botaoSimular.disabled = true;
    botaoSimular.textContent = "Calculando…";
    areaSimulacao.classList.add("carregando");
    try {
      const resposta = await fetch(`api/simular?${parametros}`);
      const dados = await resposta.json();
      if (!resposta.ok) throw new Error(dados.erro || "Erro ao simular.");
      carregar(dados);
    } catch (erro) {
      avisoForm.textContent = erro.message;
      avisoForm.hidden = false;
    } finally {
      botaoSimular.disabled = false;
      botaoSimular.textContent = "Simular";
      areaSimulacao.classList.remove("carregando");
    }
  });

  // ================================================================ quadros

  const numeroDaPeca = (id) => Number(String(id).replace(/\D+/g, "")) || id;
  const descreverPeca = (peca) =>
    estado.dados.malha
      ? `${peca.id} (${peca.celulas.length} células)`
      : `${peca.id} (${peca.largura} × ${peca.altura} mm)`;
  const descreverOrientacao = (passo) => (passo.espelhada ? `${passo.rotacao}°, espelhada` : `${passo.rotacao}°`);

  // O "selo" é a etiqueta colorida antes do texto: diz de relance o que
  // aconteceu no passo (cabe, não cabe, colocada...).
  const SELOS = {
    peca: { texto: "Próxima peça", tipo: "neutro" },
    cabe: { texto: "Cabe", tipo: "ok" },
    melhor: { texto: "Melhor até agora", tipo: "ok" },
    naoCabe: { texto: "Não cabe", tipo: "erro" },
    colide: { texto: "Colide", tipo: "erro" },
    colocada: { texto: "Colocada", tipo: "colocada" },
    fora: { texto: "Fica de fora", tipo: "fora" },
    fim: { texto: "Resultado", tipo: "colocada" },
  };

  const AVISO_TODAS_CABEM =
    "Todas as peças couberam já no guloso, então o genético não tinha como melhorar: o empate é obrigatório. Para comparar os dois, use mais peças (carga acima de 100%).";

  function montarQuadros(dados) {
    // Com várias chapas, o texto diz em qual chapa a tentativa acontece.
    const naChapa = (passo) => ((dados.chapa.quantidade || 1) > 1 ? `Chapa ${passo.chapa + 1}: ` : "");
    const quadros = [];
    const colocadas = [];
    const ordem = [];
    const destino = new Map();
    let atual = null;
    let posicaoNaOrdem = -1;
    const base = () => ({ colocadas: colocadas.length, peca: atual, ordem: posicaoNaOrdem });
    const malha = dados.malha;

    quadros.push({
      ...base(),
      tipo: "inicio",
      texto: malha
        ? `Chapa vazia, dividida em ${malha.colunas} × ${malha.linhas} células de ${malha.celula_mm} mm.`
        : "Chapa vazia. As peças serão tentadas na ordem da fila abaixo.",
    });

    dados.passos.forEach((passo, indicePasso) => {
      const peca = estado.pecas.get(passo.peca);
      // Na malha, depois de uma varredura sem sucesso pode vir outra (a peça
      // gira) ou o descarte; olhar o passo seguinte deixa o texto mais claro.
      const seguinte = dados.passos[indicePasso + 1];
      const vaiGirar = seguinte && seguinte.tipo === "varredura" && seguinte.peca === passo.peca;
      switch (passo.tipo) {
        case "peca": {
          atual = passo.peca;
          posicaoNaOrdem = passo.posicao_na_ordem;
          ordem.push(passo.peca);
          quadros.push({
            ...base(),
            tipo: "peca",
            selo: SELOS.peca,
            texto: `${descreverPeca(peca)}, ${posicaoNaOrdem + 1}ª de ${dados.pecas.length} na fila.`,
          });
          break;
        }
        case "tentativa": {
          // Retangular: a peça é testada no canto de cada espaço livre.
          const giro = passo.girada ? " girada" : "";
          const [, , ew, eh] = passo.espaco;
          let selo;
          let texto;
          if (!passo.cabe) {
            selo = SELOS.naoCabe;
            texto = `${naChapa(passo)}no ponto (${passo.x}, ${passo.y}) há ${ew} × ${eh} mm livres; a peça${giro} precisa de ${passo.largura} × ${passo.altura}.`;
          } else if (passo.melhor_ate_agora) {
            selo = SELOS.melhor;
            texto = `${naChapa(passo)}no ponto (${passo.x}, ${passo.y}) a peça${giro} cabe, sobrando ${passo.sobras[0]} e ${passo.sobras[1]} mm. É o encaixe mais justo até agora.`;
          } else {
            selo = SELOS.cabe;
            texto = `${naChapa(passo)}no ponto (${passo.x}, ${passo.y}) a peça${giro} cabe, mas fica mais folgada (sobra ${passo.sobras[0]} mm) que a melhor opção.`;
          }
          texto = texto.charAt(0).toUpperCase() + texto.slice(1);
          quadros.push({
            ...base(),
            tipo: "tentativa",
            selo,
            sobreposicao: {
              tipo: "retangulo", x: passo.x, y: passo.y, largura: passo.largura, altura: passo.altura,
              cabe: passo.cabe, melhor: passo.melhor_ate_agora, chapa: passo.chapa,
            },
            texto,
          });
          break;
        }
        case "varredura": {
          // Malha: a peça varre a chapa linha por linha até achar lugar.
          const prefixo = (dados.chapa.quantidade || 1) > 1
            ? `Chapa ${passo.chapa + 1}, orientação ${descreverOrientacao(passo)}`
            : `Orientação ${descreverOrientacao(passo)}`;
          if (passo.posicoes_validas === 0) {
            quadros.push({
              ...base(),
              tipo: "varredura",
              selo: SELOS.naoCabe,
              texto: `${prefixo}: com ${passo.largura} × ${passo.altura} células, a peça não cabe nem na chapa vazia.${vaiGirar ? " Tenta girar." : ""}`,
            });
            break;
          }
          const porLinha = malha.colunas - passo.largura + 1;
          const total = passo.tentativas;
          const amostra = new Set();
          const quantidade = Math.min(total, QUADROS_POR_VARREDURA);
          for (let k = 0; k < quantidade; k++) {
            amostra.add(quantidade === 1 ? total : Math.round(1 + ((total - 1) * k) / (quantidade - 1)));
          }
          for (const tentativa of [...amostra].sort((a, b) => a - b)) {
            const indice = tentativa - 1;
            const x = indice % porLinha;
            const y = Math.floor(indice / porLinha);
            const achou = passo.encontrada && tentativa === total;
            let selo;
            let texto;
            if (achou) {
              selo = SELOS.cabe;
              texto = `${prefixo}: a posição (${x}, ${y}) está livre. Encontrada na ${fmtInteiro(tentativa)}ª tentativa.`;
            } else if (tentativa === total) {
              selo = SELOS.naoCabe;
              texto = `${prefixo}: nenhuma das ${fmtInteiro(passo.posicoes_validas)} posições serve.${vaiGirar ? " Tenta girar." : ""}`;
            } else {
              selo = SELOS.colide;
              texto = `${prefixo}: varrendo linha por linha; na posição (${x}, ${y}) a peça bate em outra (tentativa ${fmtInteiro(tentativa)}).`;
            }
            quadros.push({
              ...base(),
              tipo: "varredura",
              selo,
              sobreposicao: { tipo: "celulas", x, y, celulas: passo.celulas, cabe: achou, chapa: passo.chapa },
              texto,
            });
          }
          break;
        }
        case "colocar": {
          const cor = peca.cor;
          colocadas.push(malha
            ? { tipo: "celulas", x: passo.x, y: passo.y, celulas: passo.celulas, cor, id: passo.peca, chapa: passo.chapa }
            : { tipo: "retangulo", x: passo.x, y: passo.y, largura: passo.largura, altura: passo.altura, cor, id: passo.peca, chapa: passo.chapa });
          destino.set(passo.peca, "colocada");
          let detalhe = "";
          if (malha) detalhe = passo.rotacao || passo.espelhada ? `, orientação ${descreverOrientacao(passo)}` : "";
          else detalhe = passo.girada ? ", girada 90°" : "";
          quadros.push({
            ...base(),
            tipo: "colocar",
            selo: SELOS.colocada,
            texto: malha
              ? `${naChapa(passo)}${passo.peca} vai para a célula (${passo.x}, ${passo.y})${detalhe}.`
              : `${naChapa(passo)}${passo.peca} vai para o ponto (${passo.x}, ${passo.y}) mm${detalhe}, o encaixe mais justo encontrado.`,
          });
          break;
        }
        case "descartar": {
          destino.set(passo.peca, "descartada");
          quadros.push({ ...base(), tipo: "descartar", selo: SELOS.fora, texto: `${passo.peca}: ${passo.motivo}` });
          break;
        }
        default:
          // "espacos" (lista de espaços livres do MaxRects) não é desenhado.
          break;
      }
    });
    const resultado = dados.resultado;
    atual = null;
    posicaoNaOrdem = dados.pecas.length;
    quadros.push({
      ...base(),
      tipo: "fim",
      selo: SELOS.fim,
      texto: `${resultado.pecas_alocadas} de ${resultado.total_pecas} peças colocadas, desperdício de ${fmt(resultado.desperdicio_percentual)}% da chapa.` +
        (dados.genetico && dados.genetico.guloso_alocou_todas ? ` ${AVISO_TODAS_CABEM}` : ""),
    });
    return { quadros, colocadas, ordem, destino };
  }

  // ================================================================ desenho

  // Geometria do desenho. Com várias chapas, elas ficam lado a lado ou uma
  // abaixo da outra, o que permitir desenhá-las maiores.
  const geo = { escala: 1, margem: 14, dpr: 1, chapas: 1, ladoALado: true, espaco: 22, rotulo: 0 };
  const cores = {};
  function lerCores() {
    for (const nome of ["chapa", "chapa-borda", "grade-malha", "sobra", "tinta", "ok", "erro", "destaque"]) {
      cores[nome] = cssVar(`--sim-${nome}`);
    }
  }

  function ajustarTela() {
    if (!estado.dados) return;
    const { largura, altura } = estado.dados.chapa;
    const k = estado.dados.chapa.quantidade || 1;
    const disponivel = Math.max(240, palco.clientWidth);
    const alturaMaxima = Math.max(280, Math.min(600, window.innerHeight * 0.62));
    const m = geo.margem;
    const rotulo = k > 1 ? 18 : 0;
    const espaco = geo.espaco;
    const escalaLado = Math.min(
      (disponivel - 2 * m - (k - 1) * espaco) / (k * largura),
      (alturaMaxima - 2 * m - rotulo) / altura
    );
    const escalaPilha = Math.min(
      (disponivel - 2 * m) / largura,
      (alturaMaxima * 1.6 - 2 * m - k * rotulo - (k - 1) * espaco) / (k * altura)
    );
    const ladoALado = k === 1 || escalaLado >= escalaPilha;
    const escala = ladoALado ? escalaLado : escalaPilha;
    const w = Math.round(
      ladoALado ? k * largura * escala + (k - 1) * espaco + 2 * m : largura * escala + 2 * m
    );
    const h = Math.round(
      ladoALado ? altura * escala + rotulo + 2 * m : k * (altura * escala + rotulo) + (k - 1) * espaco + 2 * m
    );
    const dpr = window.devicePixelRatio || 1;
    tela.width = Math.round(w * dpr);
    tela.height = Math.round(h * dpr);
    tela.style.width = `${w}px`;
    tela.style.height = `${h}px`;
    Object.assign(geo, { escala, dpr, chapas: k, ladoALado, rotulo });
    estado.versao++;
  }

  // Coordenadas em mm (ou em células) de uma chapa -> pixels na tela.
  function origem(chapa) {
    const { largura, altura } = estado.dados.chapa;
    if (geo.ladoALado) return [geo.margem + chapa * (largura * geo.escala + geo.espaco), geo.margem + geo.rotulo];
    return [geo.margem, geo.margem + geo.rotulo + chapa * (altura * geo.escala + geo.rotulo + geo.espaco)];
  }
  const pxX = (mm, chapa = 0) => origem(chapa)[0] + mm * geo.escala;
  const pxY = (mm, chapa = 0) => origem(chapa)[1] + mm * geo.escala;
  const tamanhoCelula = () => estado.dados.malha.celula_mm * geo.escala;
  const pxCelulaX = (celula, chapa = 0) => pxX(celula * estado.dados.malha.celula_mm, chapa);
  const pxCelulaY = (celula, chapa = 0) => pxY(celula * estado.dados.malha.celula_mm, chapa);

  function desenharChapa(c) {
    for (let chapa = 0; chapa < geo.chapas; chapa++) desenharUmaChapa(c, chapa);
  }

  function desenharUmaChapa(c, chapa) {
    const { largura, altura } = estado.dados.chapa;
    if (geo.chapas > 1) {
      c.save();
      c.fillStyle = cores.tinta;
      c.font = "600 12px system-ui, -apple-system, 'Segoe UI', sans-serif";
      c.textBaseline = "bottom";
      c.fillText(`Chapa ${chapa + 1}`, pxX(0, chapa), pxY(0, chapa) - 4);
      c.restore();
    }
    c.fillStyle = cores.chapa;
    c.fillRect(pxX(0, chapa), pxY(0, chapa), largura * geo.escala, altura * geo.escala);
    const malha = estado.dados.malha;
    if (malha) {
      // Faixas da borda que não comportam uma célula inteira: viram sobra.
      const usadaL = malha.colunas * malha.celula_mm;
      const usadaA = malha.linhas * malha.celula_mm;
      c.fillStyle = cores.sobra;
      if (usadaL < largura) c.fillRect(pxX(usadaL, chapa), pxY(0, chapa), (largura - usadaL) * geo.escala, altura * geo.escala);
      if (usadaA < altura) c.fillRect(pxX(0, chapa), pxY(usadaA, chapa), usadaL * geo.escala, (altura - usadaA) * geo.escala);
      if (tamanhoCelula() >= 5) {
        c.strokeStyle = cores["grade-malha"];
        c.lineWidth = 1;
        c.beginPath();
        for (let i = 1; i < malha.colunas; i++) {
          const x = Math.round(pxCelulaX(i, chapa)) + 0.5;
          c.moveTo(x, pxY(0, chapa));
          c.lineTo(x, pxY(usadaA, chapa));
        }
        for (let j = 1; j < malha.linhas; j++) {
          const y = Math.round(pxCelulaY(j, chapa)) + 0.5;
          c.moveTo(pxX(0, chapa), y);
          c.lineTo(pxX(usadaL, chapa), y);
        }
        c.stroke();
      }
    }
    c.strokeStyle = cores["chapa-borda"];
    c.lineWidth = 1.5;
    c.strokeRect(pxX(0, chapa), pxY(0, chapa), largura * geo.escala, altura * geo.escala);
  }

  function contornoCelulas(c, celulas, ox, oy, chapa) {
    const conjunto = new Set(celulas.map(([x, y]) => `${x},${y}`));
    const t = tamanhoCelula();
    c.beginPath();
    for (const [x, y] of celulas) {
      const esquerda = pxCelulaX(ox + x, chapa);
      const topo = pxCelulaY(oy + y, chapa);
      if (!conjunto.has(`${x},${y - 1}`)) { c.moveTo(esquerda, topo); c.lineTo(esquerda + t, topo); }
      if (!conjunto.has(`${x},${y + 1}`)) { c.moveTo(esquerda, topo + t); c.lineTo(esquerda + t, topo + t); }
      if (!conjunto.has(`${x - 1},${y}`)) { c.moveTo(esquerda, topo); c.lineTo(esquerda, topo + t); }
      if (!conjunto.has(`${x + 1},${y}`)) { c.moveTo(esquerda + t, topo); c.lineTo(esquerda + t, topo + t); }
    }
    c.stroke();
  }

  function desenharPeca(c, peca, opcoes = {}) {
    c.save();
    c.globalAlpha = opcoes.alfa ?? 1;
    c.fillStyle = peca.cor;
    c.strokeStyle = opcoes.contorno || cores.tinta;
    c.lineWidth = opcoes.espessura || 1;
    if (opcoes.tracejado) c.setLineDash([5, 4]);
    const chapa = peca.chapa || 0;
    if (peca.tipo === "retangulo") {
      const x = pxX(peca.x, chapa), y = pxY(peca.y, chapa), w = peca.largura * geo.escala, h = peca.altura * geo.escala;
      c.fillRect(x, y, w, h);
      c.globalAlpha = 1;
      c.strokeRect(x + 0.5, y + 0.5, Math.max(0, w - 1), Math.max(0, h - 1));
    } else {
      const t = tamanhoCelula();
      for (const [dx, dy] of peca.celulas) c.fillRect(pxCelulaX(peca.x + dx, chapa), pxCelulaY(peca.y + dy, chapa), t, t);
      c.globalAlpha = 1;
      contornoCelulas(c, peca.celulas, peca.x, peca.y, chapa);
    }
    c.restore();
  }

  // Número da peça no centro dela (no irregular, na célula mais próxima do
  // centro), quando houver espaço para o texto.
  function rotularPeca(c, peca, id) {
    let cx;
    let cy;
    const chapa = peca.chapa || 0;
    if (peca.tipo === "retangulo") {
      const w = peca.largura * geo.escala;
      const h = peca.altura * geo.escala;
      if (w < 18 || h < 13) return;
      cx = pxX(peca.x, chapa) + w / 2;
      cy = pxY(peca.y, chapa) + h / 2;
    } else {
      const t = tamanhoCelula();
      if (t < 12) return;
      const mx = peca.celulas.reduce((s, [x]) => s + x, 0) / peca.celulas.length;
      const my = peca.celulas.reduce((s, [, y]) => s + y, 0) / peca.celulas.length;
      const [bx, by] = peca.celulas.reduce((melhor, celula) =>
        (celula[0] - mx) ** 2 + (celula[1] - my) ** 2 < (melhor[0] - mx) ** 2 + (melhor[1] - my) ** 2 ? celula : melhor);
      cx = pxCelulaX(peca.x + bx, chapa) + t / 2;
      cy = pxCelulaY(peca.y + by, chapa) + t / 2;
    }
    c.save();
    c.fillStyle = cores.tinta;
    c.font = "600 11px system-ui, -apple-system, 'Segoe UI', sans-serif";
    c.textAlign = "center";
    c.textBaseline = "middle";
    c.fillText(String(numeroDaPeca(id)), cx, cy);
    c.restore();
  }

  // As peças já colocadas mudam pouco de um quadro para o outro; elas ficam
  // numa camada guardada (cache) que só recebe as peças novas.
  const camada = { tela: document.createElement("canvas"), n: -1, versao: -1, ocupadas: new Set() };
  function camadaDasColocadas(n) {
    if (camada.versao !== estado.versao || n < camada.n) {
      camada.tela.width = tela.width;
      camada.tela.height = tela.height;
      const c = camada.tela.getContext("2d");
      c.setTransform(geo.dpr, 0, 0, geo.dpr, 0, 0);
      desenharChapa(c);
      camada.n = 0;
      camada.versao = estado.versao;
      camada.ocupadas = new Set();
    }
    const c = camada.tela.getContext("2d");
    for (let i = camada.n; i < n; i++) {
      const peca = estado.colocadas[i];
      desenharPeca(c, peca);
      rotularPeca(c, peca, peca.id);
      if (peca.tipo === "celulas") {
        for (const [dx, dy] of peca.celulas) camada.ocupadas.add(`${peca.chapa}:${peca.x + dx},${peca.y + dy}`);
      }
    }
    camada.n = n;
    return camada;
  }

  function limparTela() {
    ctx.setTransform(1, 0, 0, 1, 0, 0);
    ctx.clearRect(0, 0, tela.width, tela.height);
  }

  function desenharQuadro() {
    const quadro = estado.quadros[estado.indice];
    if (!quadro) return;
    limparTela();
    const base = camadaDasColocadas(quadro.colocadas);
    ctx.drawImage(base.tela, 0, 0);
    ctx.setTransform(geo.dpr, 0, 0, geo.dpr, 0, 0);

    const s = quadro.sobreposicao;
    if (s) {
      const peca = estado.pecas.get(quadro.peca);
      const forma = s.tipo === "retangulo"
        ? { tipo: "retangulo", x: s.x, y: s.y, largura: s.largura, altura: s.altura, cor: peca.cor, chapa: s.chapa }
        : { tipo: "celulas", x: s.x, y: s.y, celulas: s.celulas, cor: peca.cor, chapa: s.chapa };
      desenharPeca(ctx, forma, {
        alfa: s.cabe ? 0.75 : 0.4,
        contorno: s.cabe ? cores.ok : cores.erro,
        espessura: s.melhor ? 3 : 2,
        tracejado: !s.cabe,
      });
      if (s.tipo === "celulas" && !s.cabe) {
        // Pinta de vermelho as células que batem em peças já colocadas.
        ctx.save();
        ctx.fillStyle = cores.erro;
        ctx.globalAlpha = 0.6;
        const t = tamanhoCelula();
        for (const [dx, dy] of s.celulas) {
          if (base.ocupadas.has(`${s.chapa}:${s.x + dx},${s.y + dy}`)) {
            ctx.fillRect(pxCelulaX(s.x + dx, s.chapa), pxCelulaY(s.y + dy, s.chapa), t, t);
          }
        }
        ctx.restore();
      }
    }
    if (quadro.tipo === "colocar") {
      desenharPeca(ctx, estado.colocadas[quadro.colocadas - 1], { alfa: 0, contorno: cores.destaque, espessura: 3 });
    }
    atualizarPainelPassos(quadro);
  }

  // ================================================================ painéis

  function montarFila(ordem) {
    const fila = $("fila");
    fila.replaceChildren(
      ...ordem.map((id) => {
        const peca = estado.pecas.get(id);
        return el("span", {
          classe: "ficha pendente",
          style: `--cor:${peca.cor}`,
          title: descreverPeca(peca),
          "data-id": id,
          texto: String(numeroDaPeca(id)),
        });
      })
    );
  }

  function atualizarFila(statusPorPosicao) {
    const fichas = $("fila").children;
    for (let i = 0; i < fichas.length; i++) {
      const status = statusPorPosicao(i, fichas[i].dataset.id);
      if (fichas[i].dataset.status !== status) {
        fichas[i].className = `ficha ${status}`;
        fichas[i].dataset.status = status;
      }
    }
  }

  function mostrarSelo(selo) {
    const elemento = $("selo");
    elemento.hidden = !selo;
    if (!selo) return;
    elemento.textContent = selo.texto;
    elemento.className = `selo selo-${selo.tipo}`;
  }

  function atualizarPainelPassos(quadro) {
    const ultimo = estado.quadros.length - 1;
    const noFim = estado.indice === ultimo;
    mostrarSelo(quadro.selo);
    $("narracao").textContent = noFim && !$("convite").hidden
      ? `${quadro.texto} Clique em "Ver o passo a passo" para acompanhar como o algoritmo chegou aqui.`
      : quadro.texto;
    const anteriores = [];
    for (let i = estado.indice - 1; i >= 0 && anteriores.length < 3; i--) {
      if (estado.quadros[i].tipo !== "varredura" || anteriores.length === 0) anteriores.push(estado.quadros[i].texto);
    }
    $("historico").replaceChildren(...(noFim ? [] : anteriores.map((texto) => el("li", { texto }))));
    $("progresso").value = estado.indice;
    const total = estado.dados.pecas.length;
    $("contador").textContent = quadro.tipo === "inicio"
      ? "Início"
      : noFim ? "Resultado final" : `Peça ${Math.min(quadro.ordem + 1, total)} de ${total}`;
    atualizarFila((i, id) => {
      if (i < quadro.ordem) return estado.destino.get(id) || "pendente";
      if (i === quadro.ordem) {
        if (quadro.tipo === "colocar") return "colocada";
        if (quadro.tipo === "descartar") return "descartada";
        return "atual";
      }
      return "pendente";
    });
    $("proxima-peca").disabled = noFim;
    $("peca-anterior").disabled = estado.indice === 0;
  }

  function mostrarMetricas(dados) {
    const r = dados.resultado;
    const tiles = [
      ["Peças alocadas", `${r.pecas_alocadas} de ${r.total_pecas}`],
      ["Desperdício", `${fmt(r.desperdicio_percentual)}%`],
      ["Carga gerada", `${fmt(r.carga_percentual, 0)}%`],
      ["Verificações", fmtCompacto(r.verificacoes)],
      ["Tempo", r.tempo_ms >= 1000 ? `${fmt(r.tempo_ms / 1000, 1)} s` : `${fmt(r.tempo_ms, 1)} ms`],
    ];
    if (dados.genetico) {
      tiles.splice(2, 0, ["Desperdício do guloso", `${fmt(dados.genetico.desperdicio_guloso)}%`]);
    }
    $("metricas").replaceChildren(
      ...tiles.map(([rotulo, valor]) =>
        el("div", { classe: "tile" }, [el("span", { classe: "tile-rotulo", texto: rotulo }), el("strong", { classe: "tile-valor", texto: valor })])
      )
    );
  }

  // Conteúdo do cartão (i) ao lado do título "Passo a passo".
  function explicar(dados) {
    const p = dados.parametros;
    const itens = [];
    if (p.modo === "retangular") {
      itens.push(["Como a peça é encaixada",
        "A peça é testada no canto de cada espaço livre da chapa, em pé e girada. Entre as tentativas que cabem, vence a mais justa: a que deixa a menor sobra num dos lados (critério Best Short Side Fit)."]);
    } else {
      itens.push(["Como a peça é encaixada",
        `A chapa é uma malha de ${dados.malha.colunas} × ${dados.malha.linhas} células de ${dados.malha.celula_mm} mm. A peça varre a chapa linha por linha, da esquerda para a direita, e para na primeira posição sem colisão. Ela só gira se não couber em lugar nenhum na posição atual.`]);
    }
    itens.push(["Cores na chapa",
      p.modo === "retangular"
        ? "Contorno verde: a peça cabe naquele ponto (mais grosso quando é a melhor opção até agora). Vermelho tracejado: não cabe. Contorno escuro: a peça que acabou de ser colocada."
        : "Contorno verde: posição livre. Vermelho tracejado: a peça colide, e as células vermelhas mostram onde. Contorno escuro: a peça que acabou de ser colocada."]);
    if (p.algoritmo === "guloso") {
      itens.push(["Guloso", "A fila é fixa, da maior para a menor peça. Cada peça é decidida uma única vez, sem voltar atrás."]);
    } else {
      itens.push(["Genético",
        `O encaixe é o mesmo do guloso; o que muda é a ordem da fila. O genético mantém ${p.populacao} ordens diferentes e, por ${p.geracoes} gerações, cruza e muta as melhores. Em Evolução, cada ponto do gráfico é uma ordem; em Passo a passo, você vê o encaixe da melhor ordem encontrada.`]);
    }
    itens.push(["Navegação", "Reproduzir mostra tudo do começo. Peça anterior e Próxima peça (ou as setas do teclado) pulam de peça em peça."]);
    $("info-palco").replaceChildren(
      el("dl", {}, itens.flatMap(([titulo, texto]) => [el("dt", { texto: titulo }), el("dd", { texto })]))
    );
  }

  // ================================================================ exportar

  // Salva a chapa como PNG, com uma legenda embaixo (útil para o relatório).
  function baixarImagem() {
    const d = estado.dados;
    const p = d.parametros;
    const r = d.resultado;
    const nomeModo = p.modo === "retangular" ? "Retangular" : "Irregular";
    const nomeAlgoritmo = p.algoritmo === "guloso" ? "Guloso" : "Genético";
    const k = d.chapa.quantidade || 1;
    const descricaoChapa = k > 1 ? `${k} chapas de ${d.chapa.largura} × ${d.chapa.altura} mm` : `Chapa ${d.chapa.largura} × ${d.chapa.altura} mm`;
    const linhas = [`${descricaoChapa} · ${nomeModo} · ${nomeAlgoritmo} · semente ${p.semente}`];
    let desperdicio = r.desperdicio_percentual;
    let alocadas = r.pecas_alocadas;
    let sufixo = "resultado";
    if (estado.visao === "evolucao") {
      const geracao = d.genetico.geracoes[estado.geracao];
      desperdicio = geracao.melhor;
      alocadas = d.genetico.layouts[geracao.layout].posicoes.length;
      sufixo = `geracao-${estado.geracao}`;
      linhas.push(`Melhor indivíduo da geração ${estado.geracao}`);
    } else if (estado.indice < estado.quadros.length - 1) {
      sufixo = `passo-${estado.indice}`;
      linhas.push(`Passo intermediário (${$("contador").textContent.toLowerCase()})`);
    }
    if (sufixo === "resultado" || estado.visao === "evolucao") {
      const area = (k * d.chapa.largura * d.chapa.altura * (100 - desperdicio)) / 100;
      linhas.push(
        `Área ocupada ${fmtInteiro(area)} mm² (${fmt(100 - desperdicio)}%) · ` +
        `${alocadas} de ${r.total_pecas} peças · desperdício ${fmt(desperdicio)}%`
      );
    }
    const alturaLinha = 20 * geo.dpr;
    const saida = document.createElement("canvas");
    saida.width = tela.width;
    saida.height = tela.height + alturaLinha * linhas.length + 14 * geo.dpr;
    const c = saida.getContext("2d");
    c.fillStyle = cssVar("--superficie");
    c.fillRect(0, 0, saida.width, saida.height);
    c.drawImage(tela, 0, 0);
    c.fillStyle = cssVar("--texto");
    c.font = `${13 * geo.dpr}px system-ui, -apple-system, 'Segoe UI', sans-serif`;
    c.textBaseline = "top";
    linhas.forEach((linha, i) => c.fillText(linha, geo.margem * geo.dpr, tela.height + i * alturaLinha));
    saida.toBlob((blob) => {
      const endereco = URL.createObjectURL(blob);
      const link = el("a", { href: endereco, download: `chapa-${p.modo}-${p.algoritmo}-${sufixo}.png` });
      document.body.append(link);
      link.click();
      link.remove();
      setTimeout(() => URL.revokeObjectURL(endereco), 1000);
    });
  }
  $("baixar-imagem").addEventListener("click", baixarImagem);

  // ================================================================ reprodução

  // Velocidade de 0 a 10 vira passos por segundo numa escala exponencial:
  // 0 ≈ 1,5 passo/s (bem devagar) e 10 ≈ 75 passos/s (rápido).
  const passosPorSegundo = () => 1.5 * 50 ** (Number($("velocidade").value) / 10);

  function irPara(indice) {
    estado.indice = Math.max(0, Math.min(estado.quadros.length - 1, indice));
    desenharQuadro();
  }

  function esconderConvite() {
    $("convite").hidden = true;
  }

  function pararTudo() {
    pararReproducao();
    pararEvolucao();
  }

  function pararReproducao() {
    clearInterval(estado.temporizador);
    estado.temporizador = null;
    $("tocar").textContent = "▶ Reproduzir";
    $("tocar").setAttribute("aria-pressed", "false");
  }

  function iniciarReproducao() {
    $("tocar").textContent = "⏸ Pausar";
    $("tocar").setAttribute("aria-pressed", "true");
    estado.temporizador = setInterval(() => {
      if (estado.indice >= estado.quadros.length - 1) {
        pararReproducao();
        return;
      }
      irPara(estado.indice + 1);
    }, 1000 / passosPorSegundo());
  }

  function tocar() {
    if (estado.temporizador) {
      pararReproducao();
      return;
    }
    esconderConvite();
    if (estado.indice >= estado.quadros.length - 1) irPara(0);
    iniciarReproducao();
  }

  // Quadro onde começa a peça em que o quadro `indice` está (ou o início).
  function inicioDaPeca(indice) {
    let i = indice;
    while (i > 0 && estado.quadros[i].tipo !== "peca") i--;
    return i;
  }

  function proximaPeca() {
    esconderConvite();
    let i = estado.indice + 1;
    while (i < estado.quadros.length - 1 && estado.quadros[i].tipo !== "peca") i++;
    irPara(i);
  }

  function pecaAnterior() {
    esconderConvite();
    const ultimo = estado.quadros.length - 1;
    // No resultado final, "anterior" volta para o começo da última peça.
    const alvo = estado.indice === ultimo ? inicioDaPeca(ultimo) : inicioDaPeca(inicioDaPeca(estado.indice) - 1);
    irPara(alvo);
  }

  $("tocar").addEventListener("click", tocar);
  $("convite").addEventListener("click", () => { esconderConvite(); irPara(0); iniciarReproducao(); });
  $("proxima-peca").addEventListener("click", () => { pararReproducao(); proximaPeca(); });
  $("peca-anterior").addEventListener("click", () => { pararReproducao(); pecaAnterior(); });
  $("progresso").addEventListener("input", (evento) => {
    pararReproducao();
    esconderConvite();
    irPara(Number(evento.target.value));
  });
  $("velocidade").addEventListener("input", () => {
    $("velocidade-valor").textContent = $("velocidade").value;
    if (estado.temporizador) { pararReproducao(); iniciarReproducao(); }
  });

  document.addEventListener("keydown", (evento) => {
    if (!estado.dados || $("aba-simulacao").hidden || estado.visao !== "passos") return;
    const alvo = evento.target instanceof Element ? evento.target : null;
    // Campos de texto e controles deslizantes usam as setas por conta própria.
    if (alvo && alvo.closest("input, select, textarea")) return;
    // Espaço num botão já "clica" nele; não reproduzir/pausar por cima disso.
    if (evento.key === " " && alvo && alvo.closest("button")) return;
    if (evento.key === "ArrowRight") { pararReproducao(); proximaPeca(); }
    else if (evento.key === "ArrowLeft") { pararReproducao(); pecaAnterior(); }
    else if (evento.key === " ") { evento.preventDefault(); tocar(); }
  });

  // ================================================================ evolução (genético)

  function mostrarVisao(visao) {
    estado.visao = visao;
    pararTudo();
    for (const botao of document.querySelectorAll("[data-visao]")) {
      botao.setAttribute("aria-selected", String(botao.dataset.visao === visao));
    }
    const passos = visao === "passos";
    $("titulo-palco").textContent = passos ? "Passo a passo" : "Evolução";
    $("controles-passos").hidden = !passos;
    $("painel-passos").hidden = !passos;
    $("controles-evolucao").hidden = passos;
    $("painel-evolucao").hidden = passos;
    $("painel-evolucao-texto").hidden = passos;
    for (const item of document.querySelectorAll("[data-so-passos]")) item.hidden = !passos;
    $("titulo-fila").textContent = passos
      ? "Fila de peças, na ordem em que são tentadas"
      : "Cromossomo do melhor indivíduo: a ordem que ele propõe";
    if (passos) {
      // Abre no resultado final, com o convite para reproduzir.
      montarFila(estado.ordem);
      $("fila").dataset.layout = "";
      $("convite").hidden = false;
      irPara(estado.quadros.length - 1);
    } else {
      $("convite").hidden = true;
      desenharGrafico();
      selecionarGeracao(estado.geracao);
    }
  }
  for (const botao of document.querySelectorAll("[data-visao]")) {
    botao.addEventListener("click", () => mostrarVisao(botao.dataset.visao));
  }

  function desenharGrafico() {
    const g = estado.dados.genetico;
    const corMelhor = cssVar("--serie-genetico");
    const corMedia = cssVar("--serie-contexto");
    const corGuloso = cssVar("--serie-guloso");
    estado.grafico = graficoLinhas($("grafico-evolucao"), {
      titulo: "Desperdício por geração",
      descricao: "Cada ponto é um indivíduo (uma ordem das peças). Clique para ver a geração.",
      series: [
        { nome: "Melhor indivíduo", cor: corMelhor, pontos: g.geracoes.map((x) => ({ x: x.numero, y: x.melhor })) },
        { nome: "Média da população", cor: corMedia, pontos: g.geracoes.map((x) => ({ x: x.numero, y: x.media })) },
      ],
      pontosExtras: g.geracoes.flatMap((x) => x.desperdicios.map((y) => ({ x: x.numero, y }))),
      referencias: [{ y: g.desperdicio_guloso, rotulo: "Guloso (mesmas peças)", cor: corGuloso }],
      x: { rotulo: "Geração", formato: (v) => String(v), formatoDica: (v) => `Geração ${v}` },
      y: { rotulo: "Desperdício (%)", formato: (v) => `${fmt(v, 0)}%`, formatoDica: (v) => `${fmt(v)}%` },
      altura: 230,
      marcadorX: estado.geracao,
      dicaLinhas: (x) => {
        const geracao = g.geracoes[x];
        return [
          { nome: "melhor", cor: corMelhor, valor: `${fmt(geracao.melhor)}%` },
          { nome: "média", cor: corMedia, valor: `${fmt(geracao.media)}%` },
          { nome: "pior", cor: corMedia, valor: `${fmt(Math.max(...geracao.desperdicios))}%` },
        ];
      },
      aoClicar: (x) => { pararEvolucao(); selecionarGeracao(x); },
    });
  }

  function selecionarGeracao(numero) {
    const g = estado.dados.genetico;
    estado.geracao = Math.max(0, Math.min(g.geracoes.length - 1, numero));
    const geracao = g.geracoes[estado.geracao];
    const layout = g.layouts[geracao.layout];
    $("geracao").value = estado.geracao;
    $("geracao-valor").textContent = `Geração ${estado.geracao} de ${g.geracoes.length - 1}`;
    if (estado.grafico) estado.grafico.atualizarMarcador(estado.geracao);

    limparTela();
    ctx.setTransform(geo.dpr, 0, 0, geo.dpr, 0, 0);
    desenharChapa(ctx);
    const malha = estado.dados.malha;
    for (const posicao of layout.posicoes) {
      const peca = malha ? { tipo: "celulas", ...posicao } : { tipo: "retangulo", ...posicao };
      desenharPeca(ctx, peca);
      rotularPeca(ctx, peca, posicao.peca);
    }

    const anterior = estado.geracao > 0 ? g.geracoes[estado.geracao - 1].layout : geracao.layout;
    const mudou = anterior !== geracao.layout;
    const diferenca = g.desperdicio_guloso - geracao.melhor;
    $("narracao-evolucao").textContent =
      `Geração ${estado.geracao}: o melhor indivíduo desperdiça ${fmt(geracao.melhor)}% ` +
      `(guloso: ${fmt(g.desperdicio_guloso)}%${diferenca > 0.005 ? `, ${fmt(diferenca)} pontos a menos` : ", empate"}). ` +
      `Média da população: ${fmt(geracao.media)}%.` +
      (mudou ? " Nesta geração surgiu uma ordem melhor." : "") +
      (g.guloso_alocou_todas ? ` ${AVISO_TODAS_CABEM}` : "");

    if ($("fila").dataset.layout !== String(geracao.layout)) {
      montarFila(layout.ordem);
      $("fila").dataset.layout = String(geracao.layout);
    }
    const colocadas = new Set(layout.posicoes.map((p) => p.peca));
    atualizarFila((i, id) => (colocadas.has(id) ? "colocada" : "descartada"));
  }

  function pararEvolucao() {
    clearInterval(estado.temporizadorEvolucao);
    estado.temporizadorEvolucao = null;
    $("tocar-evolucao").textContent = "▶ Reproduzir gerações";
    $("tocar-evolucao").setAttribute("aria-pressed", "false");
  }

  $("tocar-evolucao").addEventListener("click", () => {
    if (estado.temporizadorEvolucao) {
      pararEvolucao();
      return;
    }
    const ultima = estado.dados.genetico.geracoes.length - 1;
    if (estado.geracao >= ultima) selecionarGeracao(0);
    $("tocar-evolucao").textContent = "⏸ Pausar";
    $("tocar-evolucao").setAttribute("aria-pressed", "true");
    estado.temporizadorEvolucao = setInterval(() => {
      if (estado.geracao >= ultima) {
        pararEvolucao();
        return;
      }
      selecionarGeracao(estado.geracao + 1);
    }, 350);
  });
  $("geracao").addEventListener("input", (evento) => { pararEvolucao(); selecionarGeracao(Number(evento.target.value)); });

  // ================================================================ carregar

  function carregar(dados) {
    lerCores();
    estado.dados = dados;
    estado.pecas = new Map(dados.pecas.map((p) => [p.id, p]));
    Object.assign(estado, montarQuadros(dados));
    estado.geracao = dados.genetico ? dados.genetico.geracoes.length - 1 : 0;

    $("simulacao-vazia").hidden = true;
    $("simulacao-conteudo").hidden = false;
    mostrarMetricas(dados);
    explicar(dados);
    $("progresso").max = estado.quadros.length - 1;
    $("seletor-visao").hidden = !dados.genetico;
    if (dados.genetico) $("geracao").max = dados.genetico.geracoes.length - 1;
    ajustarTela();
    mostrarVisao(dados.genetico ? "evolucao" : "passos");
  }

  function redesenhar() {
    ajustarTela();
    if (estado.visao === "passos") desenharQuadro();
    else { desenharGrafico(); selecionarGeracao(estado.geracao); }
  }

  let esperaRedimensionar = null;
  window.addEventListener("resize", () => {
    clearTimeout(esperaRedimensionar);
    esperaRedimensionar = setTimeout(() => {
      if (estado.dados && !$("aba-simulacao").hidden) redesenhar();
    }, 150);
  });
  document.addEventListener("aba-mostrada", (evento) => {
    if (evento.detail === "simulacao" && estado.dados) redesenhar();
  });

  // Preenche o formulário com os padrões e já roda um primeiro exemplo.
  for (const [nome, valor] of Object.entries(configuracao.padrao)) {
    const campo = form.elements[nome];
    if (!campo) continue;
    if (campo instanceof RadioNodeList) campo.value = String(valor);
    else if (campo.type === "checkbox") campo.checked = Boolean(valor);
    else campo.value = valor;
  }
  for (const nome of ["largura", "altura", "chapas", "semente", "celula_mm", "populacao", "geracoes"]) {
    const [minimo, maximo] = configuracao.limites[nome];
    form.elements[nome].min = minimo;
    form.elements[nome].max = maximo;
  }
  $("velocidade-valor").textContent = $("velocidade").value;
  atualizarCampos();
  form.requestSubmit();
})();
