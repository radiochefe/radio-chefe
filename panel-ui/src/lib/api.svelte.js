
function pronto() {
  return new Promise((resolve) => {
    if (window.pywebview && window.pywebview.api) resolve();
    else window.addEventListener("pywebviewready", () => resolve(), { once: true });
  });
}

export async function api(nome, ...args) {
  await pronto();
  return window.pywebview.api[nome](...args);
}

export const comparacao = $state({ voltas: window.__comparacaoInicial || [] });

export function comparar(sessao, n) {
  if (!comparacao.voltas.some((v) => v[0] === sessao && v[1] === n)) {
    comparacao.voltas = [...comparacao.voltas, [sessao, n]].slice(-4);
  }
}
