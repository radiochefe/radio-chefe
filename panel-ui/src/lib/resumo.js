

import { acertoDoCarro } from "./acerto.js";
import { oQueDecidiu } from "./estrategia.js";
import * as F from "./fmt.js";
import { t } from "./i18n.svelte.js";

const s1 = (v) => F.numero(v, { minimumFractionDigits: 1, maximumFractionDigits: 1 });

export const limpas = (voltas) => voltas.filter((v) => v.tempo > 0 && v.valida && !v.pit && !v.primeira && v.verde !== 0);

export function resumoDoEngenheiro(sessao, voltas, { multiclasse = false, classificacao = [], eventos = [], curvas = [] } = {}) {
  const pontos = [];
  const pos = (v) => (multiclasse && v.posicao_classe ? v.posicao_classe : v.posicao);
  const largou = multiclasse ? sessao.largada_classe || sessao.largada : sessao.largada;
  const chegou = multiclasse ? sessao.chegada_classe || sessao.chegada : sessao.chegada;

  if (sessao.abandono) {

    const feitas = voltas.length || sessao.voltas || 0;
    pontos.push({ chave: "resultado", texto: feitas ? t(feitas === 1 ? "res.abandono1" : "res.abandono", { v: feitas }) : t("res.abandono0") });
  } else if (largou && chegou) {
    const n = largou - chegou;
    let texto = n > 0 ? t(n === 1 ? "res.ganhou1" : "res.ganhou", { l: F.pos(largou), c: F.pos(chegou), n })
      : n < 0 ? t(n === -1 ? "res.perdeu1" : "res.perdeu", { l: F.pos(largou), c: F.pos(chegou), n: -n })
      : t("res.manteve", { c: F.pos(chegou) });
    let pior = null;
    for (let i = 1; i < voltas.length; i++) {
      const a = pos(voltas[i - 1]), b = pos(voltas[i]);
      if (a && b && b - a >= 2 && (!pior || b - a > pior.n)) pior = { v: voltas[i].n, n: b - a, pit: voltas[i].pit || voltas[i - 1].pit };
    }
    if (pior) texto += " " + t(pior.pit ? "res.pior_box" : "res.pior", { v: pior.v, n: pior.n });
    pontos.push({ chave: "resultado", texto });
  }

  pontos.push(...oQueDecidiu(sessao, voltas, { multiclasse, classificacao, eventos, curvas }));

  const boas = limpas(voltas);
  if (boas.length >= 3) {
    const melhor = Math.min(...boas.map((v) => v.tempo));
    const media = boas.reduce((a, v) => a + v.tempo, 0) / boas.length;
    let texto = t("res.ritmo", { media: F.tempo(media), dif: s1(media - melhor), melhor: F.tempo(melhor), n: boas.length });
    if (sessao.melhor_sessao && sessao.melhor_volta) {
      const d = sessao.melhor_volta - sessao.melhor_sessao;
      texto += " " + (d <= 0.0005 ? t("res.vmr") : t("res.da_vmr", { d: s1(d) }));
    }
    pontos.push({ chave: "ritmo", texto });
  }

  const comSetores = boas.filter((v) => (v.setores || []).length === 3 && v.setores.every((x) => x > 0));
  if (comSetores.length >= 3) {
    const setor = [0, 1, 2].map((i) => {
      const xs = comSetores.map((v) => v.setores[i]);
      const melhor = Math.min(...xs);
      return { n: i + 1, melhor, perda: xs.reduce((a, x) => a + x, 0) / xs.length - melhor };
    });
    const pior = setor.reduce((a, b) => (b.perda > a.perda ? b : a));
    const ideal = setor.reduce((a, x) => a + x.melhor, 0);
    const melhorVolta = Math.min(...boas.map((v) => v.tempo));
    let texto = t("res.setor", { n: pior.n, dif: s1(pior.perda) });
    if (melhorVolta - ideal >= 0.05) texto += " " + t("res.ideal", { ideal: F.tempo(ideal), d: s1(melhorVolta - ideal) });
    pontos.push({ chave: "melhorar", texto });
  }

  const acerto = acertoDoCarro(voltas);
  if (acerto) pontos.push({ chave: "acerto", texto: acerto });
  return pontos;
}
