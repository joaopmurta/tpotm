// Troca entre as abas "Simulação" e "Benchmark" sem recarregar a página.
// O endereço ganha #benchmark ou #simulacao, então dá para abrir direto numa aba.
"use strict";

(() => {
  const botoes = [...document.querySelectorAll("[data-aba]")];

  function mostrar(aba) {
    for (const botao of botoes) {
      const ativa = botao.dataset.aba === aba;
      botao.setAttribute("aria-selected", String(ativa));
      document.getElementById(`aba-${botao.dataset.aba}`).hidden = !ativa;
    }
    history.replaceState(null, "", `#${aba}`);
    // Avisa os scripts de cada aba (eles redesenham ao aparecer).
    document.dispatchEvent(new CustomEvent("aba-mostrada", { detail: aba }));
  }

  for (const botao of botoes) {
    botao.addEventListener("click", () => mostrar(botao.dataset.aba));
  }
  const inicial = location.hash.slice(1);
  mostrar(botoes.some((b) => b.dataset.aba === inicial) ? inicial : "simulacao");
})();
