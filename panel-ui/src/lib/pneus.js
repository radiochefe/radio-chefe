

export const KPA_POR_PSI = 6.89476;

export function voltasComPneus(voltas) {
  return (voltas || []).filter((v) => Array.isArray(v.pneus) && v.pneus.length === 4);
}

export function itensDosPneus(voltas, trechos) {
  const lista = voltasComPneus(voltas).map((v) => ({ ...v, chave: `v${v.n}`, ordem: v.n }));
  const extras = voltasComPneus(trechos).map((x, i) => ({ ...x, trecho: true, chave: `t${i}`, ordem: x.depois + 0.5 + i / 1000 }));
  return [...lista, ...extras].sort((a, b) => a.ordem - b.ordem);
}

function mediana(xs) {
  const a = xs.filter((x) => x != null).sort((p, q) => p - q);
  if (!a.length) return null;
  const m = Math.floor(a.length / 2);
  return a.length % 2 ? a[m] : (a[m - 1] + a[m]) / 2;
}

export const FAIXAS = { frio: 55, morno: 70, quente: 90, muito: 105 };

export function faixa(temp) {
  if (temp == null) return null;
  if (temp < FAIXAS.frio) return "frio";
  if (temp < FAIXAS.morno) return "morno";
  if (temp < FAIXAS.quente) return "ok";
  if (temp < FAIXAS.muito) return "quente";
  return "muito";
}

export function tanque(volta) {
  const q = volta?.tanque;
  if (q?.ini == null) return null;
  const r = (x) => Math.round(x * 10) / 10;
  const [tinha, ficou] = (q.box || [0, 0]).map(r);
  return { ini: r(q.ini), fim: r(q.fim), box: ficou > tinha ? { tinha, pos: r(ficou - tinha), ficou } : null };
}

export const psi = (kpa) => (kpa == null ? null : kpa / KPA_POR_PSI);

export function extremos(pneus) {
  const med = pneus.map((p) => mediana([p[0], p[1], p[2]]));
  const idx = med.map((m, i) => [m, i]).filter(([m]) => m != null).sort((a, b) => a[0] - b[0]);
  if (idx.length < 2) return null;
  return { frio: idx[0][1], quente: idx[idx.length - 1][1], diferenca: idx[idx.length - 1][0] - idx[0][0] };
}

export function asas(classe, carro) {
  const x = `${classe || ""} ${carro || ""}`.toLowerCase();

  const prototipo = /lmdh|hypercar|lmp|gtp|prototipo|protótipo|dpi|group[ _-]?c/.test(x) || /^p[1-4]/i.test((classe || "").trim());
  const traseira = prototipo || /gt3|gt4|gte|gt1|gt2|gt open|sprint ?race|stock car|stockcar|cup|carrera/.test(x);
  return { traseira, prototipo };
}

export function passagensDoBox(eventos, pista) {
  const out = [];
  let entrou = null, deve = false, fora = null;
  for (const e of eventos || []) {
    if (e.tipo === "punicao" && e.detalhe === "drive-through") deve = true;
    if (e.tipo === "abandono" && entrou) fora = { t: entrou.t, voltaEntrou: entrou.volta, voltaSaiu: e.volta, abandonou: true };
    if (e.tipo === "box_entrada") entrou = e;
    if (e.tipo !== "box_saida" || !entrou) continue;
    let d = null;
    try { d = JSON.parse(e.detalhe); } catch {  }

    const pagou = Boolean(d && deve && !d.parado_s);
    if (pagou) deve = false;
    const [a, v, s] = d?.onde || [];
    if (pista > 0 && a != null && s != null) {
      const de = (m) => (((m - a) % pista) + pista) % pista;
      const total = de(s), linha = pista - a, vaga = v == null || !d.parado_s ? null : de(v);
      if (total >= 40 && total < 3000 && (vaga == null || vaga <= total)) {
        out.push({ t: entrou.t, voltaEntrou: entrou.volta, voltaSaiu: e.volta, parado: d.parado_s || null, litros: d.litros || null,
          pneus: d.pneus || [], servicos: d.servicos || null, consertou: d.consertou || [], composto: d.composto || null,
          pista: d.pit_lane_s || null, pagou, total, linha: linha <= total * 1.05 ? Math.min(linha, total) : null, vaga });
      }
    }
    entrou = null;
  }
  if (fora) {
    const x = out.find((p) => p.vaga != null) || out[0];
    out.push({ ...fora, parado: null, litros: null, pneus: [], servicos: null, consertou: [], pista: null, pagou: false,
      total: x?.total ?? null, linha: x?.linha ?? null, vaga: x?.vaga ?? null });
  }
  return out;
}

export function tempoPerdido(p, voltas) {
  const por = new Map((voltas || []).map((v) => [v.n, v]));
  const dela = p.voltaEntrou === p.voltaSaiu ? [p.voltaEntrou] : [p.voltaEntrou, p.voltaSaiu];
  const vs = dela.map((n) => por.get(n));
  if (vs.some((v) => !v || !(v.tempo > 0) || v.verde === 0 || v.n === 1)) return null;
  const perto = (voltas || []).filter((v) => v.n > 1 && v.tempo > 0 && !v.pit && v.verde !== 0 && !dela.includes(v.n)
    && Math.abs(v.n - p.voltaEntrou) <= 5).map((v) => v.tempo).sort((a, b) => a - b);
  if (perto.length < 2) return null;
  const m = perto.length >> 1, ritmo = perto.length % 2 ? perto[m] : (perto[m - 1] + perto[m]) / 2;
  const x = vs.reduce((s, v) => s + v.tempo, 0) - ritmo * vs.length;
  return x > 0 ? x : null;
}

export function tipoDoComposto(nome) {
  const x = (nome || "").toLowerCase();
  const TIPOS = [["inter", /interm/], ["chuva", /chuva|wet|rain|molhad/], ["macio", /maci|soft/], ["medio", /m[eé]di/], ["duro", /dur[oa]|hard/]];
  return TIPOS.find(([, r]) => r.test(x))?.[0] || "slick";
}

export function comBoxes(lista, eventos, corrida, pista) {
  const passagens = passagensDoBox(eventos, pista);
  if (!passagens.length) return lista;
  const trechos = lista.filter((v) => v.trecho && v.t != null);
  const inteira = (p) => (p.vaga == null ? "passou" : "parou");
  return lista.map((v) => {
    if (!corrida) {
      const p = v.trecho && passagens.find((x) => trechos.filter((y) => y.t <= x.t).at(-1) === v);
      const depois = (x) => x.vaga != null && x.linha != null && x.vaga > x.linha;
      if (p && v.fim === "box") return { ...v, box: { ...p, fase: depois(p) && trechos[trechos.indexOf(v) + 1]?.saida ? "entrou" : inteira(p) } };
      const vinha = v.trecho && v.saida && trechos[trechos.indexOf(v) - 1];
      const q = vinha?.fim === "box" && passagens.find((x) => depois(x) && trechos.filter((y) => y.t <= x.t).at(-1) === vinha);
      return q ? { ...v, box: { ...q, fase: "parou" } } : v;
    }
    const daqui = passagens.filter((x) => x.voltaEntrou === v.n || x.voltaSaiu === v.n);
    const p = daqui.find((x) => x.abandonou) || daqui.find((x) => x.vaga != null) || daqui[0];
    if (!p) return v;
    if (p.abandonou) return { ...v, box: { ...p, fase: "abandonou" } };
    if (p.voltaEntrou === p.voltaSaiu) return { ...v, box: { ...p, fase: inteira(p) } };
    const antes = p.vaga != null && (p.linha == null || p.vaga < p.linha);
    const fase = p.vaga == null ? "passou" : v.n === p.voltaEntrou ? (antes ? "parou" : "entrou") : antes ? "saiu" : "parou";

    return { ...v, box: { ...p, fase, ...(fase === "passou" ? { corta: v.n === p.voltaEntrou ? "ate" : "desde" } : {}) } };
  });
}
