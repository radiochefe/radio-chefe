
function pronto() {
  return new Promise((resolve) => {
    if (window.pywebview && window.pywebview.api) resolve();
    else window.addEventListener("pywebviewready", () => resolve(), { once: true });
  });
}

const DE_NOVO = new Set(["inicio", "corrida", "eventos", "pistas", "pista", "estatisticas", "filtros", "comandos", "configuracoes",
  "campeonatos", "campeonato", "campeonatos_da_corrida"]);

export async function api(nome, ...args) {
  await pronto();
  try {
    return await window.pywebview.api[nome](...args);
  } catch (erro) {
    if (!DE_NOVO.has(nome)) throw erro;
    await new Promise((r) => setTimeout(r, 400));
    return window.pywebview.api[nome](...args);
  }
}

export const comparacao = $state({ voltas: window.__comparacaoInicial || [] });

export function comparar(sessao, n) {
  if (!comparacao.voltas.some((v) => v[0] === sessao && v[1] === n)) {
    comparacao.voltas = [...comparacao.voltas, [sessao, n]].slice(-4);
  }
}
