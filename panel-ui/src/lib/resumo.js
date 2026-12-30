

import { acertoDoCarro } from "./acerto.js";
import { CHUVA_VOLTA, parouNaChuva, porCondicao, ritmosDaCorrida, voltasSafetyCar } from "./calculos.js";
import { oQueDecidiu } from "./estrategia.js";
import * as F from "./fmt.js";
import { t } from "./i18n.svelte.js";

const s1 = (v) => F.numero(v, { minimumFractionDigits: 1, maximumFractionDigits: 1 });

export const limpas = (voltas) => voltas.filter((v) => v.tempo > 0 && v.valida && !v.pit && !v.primeira && v.verde !== 0);

export function resumoDoEngenheiro(sessao, voltas, { multiclasse = false, classificacao = [], eventos = [], curvas = [], molhadas = null } = {}) {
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

  const molhou = new Set(molhadas ?? voltas.filter((v) => v.chuva >= CHUVA_VOLTA).map((v) => v.n));
  const partes = porCondicao(boas, molhou, parouNaChuva(classificacao.find((l) => l.voce)?.paradas, voltas));
  const ritmos = ritmosDaCorrida(voltas.filter((v) => v.tempo > 0), molhou, voltasSafetyCar(eventos, voltas).map((x) => x.voltas));
  const grupos = [["", partes.seco], ["_chuva", partes.chuva]].filter(([, vs]) => vs.length >= 3);
  if (boas.length >= 3) {
    const melhor = (vs) => Math.min(...vs.map((v) => v.tempo));
    let texto;
    if (ritmos.geral) {
      const parte = (k, r, vs) => (vs.length && r - melhor(vs) >= 0.05 ? t(`res.ritmo_${k}`, { media: F.tempo(r), dif: s1(r - melhor(vs)), melhor: F.tempo(melhor(vs)) })
        : t(`res.ritmo_${k}_so`, { media: F.tempo(r) }));
      texto = [t("res.ritmo_geral", { media: F.tempo(ritmos.geral) }), parte("seco", ritmos.seco, partes.seco), parte("chuva", ritmos.chuva, partes.chuva)].join(" ");
    } else {
      const media = boas.reduce((a, v) => a + v.tempo, 0) / boas.length;
      texto = t("res.ritmo", { media: F.tempo(media), dif: s1(media - melhor(boas)), melhor: F.tempo(melhor(boas)), n: boas.length });
    }
    if (sessao.melhor_sessao && sessao.melhor_volta) {
      const d = sessao.melhor_volta - sessao.melhor_sessao;
      texto += " " + (d <= 0.0005 ? t("res.vmr") : t("res.da_vmr", { d: s1(d) }));
    }
    pontos.push({ chave: "ritmo", texto });
  }

  const lugares = grupos.map(([k, vs]) => {
    const comSetores = vs.filter((v) => (v.setores || []).length === 3 && v.setores.every((x) => x > 0));
    if (comSetores.length < 3) return null;
    const setor = [0, 1, 2].map((i) => {
      const xs = comSetores.map((v) => v.setores[i]);
      const melhor = Math.min(...xs);
      return { n: i + 1, melhor, perda: xs.reduce((a, x) => a + x, 0) / xs.length - melhor };
    });
    const pior = setor.reduce((a, b) => (b.perda > a.perda ? b : a));
    const ideal = setor.reduce((a, x) => a + x.melhor, 0);
    return { k, pior, ideal, melhorVolta: Math.min(...vs.map((v) => v.tempo)) };
  }).filter(Boolean);
  if (lugares.length) {
    const { k, pior, ideal, melhorVolta } = lugares.reduce((a, b) => (b.pior.perda > a.pior.perda ? b : a));
    let texto = t(k ? "res.setor_chuva" : "res.setor", { n: pior.n, dif: s1(pior.perda) });
    if (melhorVolta - ideal >= 0.05) texto += " " + t("res.ideal", { ideal: F.tempo(ideal), d: s1(melhorVolta - ideal) });
    pontos.push({ chave: "melhorar", texto });
  }

  const acerto = acertoDoCarro(voltas);
  if (acerto) pontos.push({ chave: "acerto", texto: acerto });
  return pontos;
}
