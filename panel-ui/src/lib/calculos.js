

export const PASSO_M = 20;

export function tempoAcumulado(tr) {
  const mapa = new Map();
  let acc = 0;
  for (let i = 0; i < tr.d.length; i++) {
    const v = Math.max(tr.v[i], 5) / 3.6;
    const passo = (i ? tr.d[i] - tr.d[i - 1] : tr.d[i]) * PASSO_M;
    acc += passo / v;
    mapa.set(tr.d[i], { v: tr.v[i], a: tr.a[i], f: tr.f[i], t: acc });
  }
  return mapa;
}

export function limitesSetores(mapa, setores) {
  if (!setores || setores.length < 3 || !setores.every((s) => s > 0) || !mapa.size) return null;
  const pontos = [...mapa.entries()];
  const fim = pontos[pontos.length - 1][0] * PASSO_M;
  const ate = (corte) => {
    const p = pontos.find(([, x]) => x.t >= corte);
    return p ? p[0] * PASSO_M : null;
  };
  const d1 = ate(setores[0]);
  const d2 = ate(setores[0] + setores[1]);
  if (d1 == null || d2 == null) return null;
  return [[0, d1], [d1, d2], [d2, fim]];
}

export function ritmoMedio(voltas) {
  if (voltas.length < 2) return null;
  const boas = voltas.filter((v) => !v.pit && !v.primeira);
  const base = (boas.length ? boas : voltas).map((v) => v.tempo).sort((a, b) => a - b);
  return base[Math.floor(base.length / 2)];
}

const MOLHOU = 1.03;
export function ritmosDaCorrida(voltas, molhadas, sc = []) {
  const boas = voltas.filter((v) => !v.pit && !v.primeira && !sc.some(([a, b]) => v.n >= a && v.n <= b));
  const de = (vs) => (vs.length < 2 ? null : ritmoMedio(vs));
  const antes = boas.filter((v) => v.n < Math.min(...molhadas)).map((v) => v.tempo);
  const seco = antes.length ? Math.min(...antes) * MOLHOU : 0;

  const noSeco = boas.filter((v) => !molhadas.has(v.n) || v.tempo < seco);
  const secoR = molhadas.size && noSeco.length < boas.length ? de(noSeco) : null, chuvaR = de(boas.filter((v) => molhadas.has(v.n) && v.tempo >= seco));

  const geral = secoR && chuvaR ? (secoR * noSeco.length + chuvaR * (boas.length - noSeco.length)) / boas.length : null;
  return { geral, seco: secoR, chuva: chuvaR, economia: de(boas.filter((v) => v.tanque?.poupou && !molhadas.has(v.n))) };
}

const CHOVENDO = 0.28;

export const parouNaChuva = (paradas, voltas) => (paradas || []).find((n) => n >= Math.min(...(voltas || []).filter((v) => v.chuva >= CHOVENDO).map((v) => v.n))) ?? 0;

export function porCondicao(voltas, molhadas, trocou = 0) {
  const primeira = Math.min(...molhadas);
  const antes = voltas.filter((v) => v.n < primeira && v.tempo > 0 && !v.pit && !v.primeira).map((v) => v.tempo);
  const lenta = antes.length ? Math.min(...antes) * MOLHOU : 0;
  return { seco: voltas.filter((v) => !molhadas.has(v.n) || v.tempo < lenta),

    chuva: voltas.filter((v) => molhadas.has(v.n) && molhadas.has(v.n - 1) && v.tempo >= lenta && v.n > trocou && (v.chuva ?? 1) >= CHOVENDO) };
}

export function maisRapidaNaChuva(linhas, voltas) {
  const chovia = new Set((voltas || []).filter((v) => v.chuva >= CHOVENDO).map((v) => v.n));
  const vale = (n) => chovia.has(n) && chovia.has(n - 1);
  let melhor = null;
  for (const l of linhas || []) {
    const dele = l.voce ? (voltas || []).map((v) => [v.n, v.tempo, v.pit, v.valida, 0, 0, v.setores]) : l.voltas_det || [];
    const trocou = parouNaChuva(l.paradas, voltas);
    for (const [n, tempo, pit, valida, , , setores] of dele)
      if (n > trocou && vale(n) && tempo > 0 && !pit && valida && (!melhor || tempo < melhor.tempo)) melhor = { nome: l.nome, tempo, n, setores: setores?.length === 3 && setores.every((x) => x > 0) ? setores : null };
  }
  return melhor;
}

export const lados = (xs) => xs.map(([a, b]) => [a - 1, b]);
export const ladosDaChuva = (xs, outras = []) => xs.map(([a, b]) => [a === b || outras.some(([, y]) => y === a - 1) ? a - 1 : a, b]);

export function sobra(ini, fim, pedacos) {
  const out = [];
  let de = ini;
  for (const [a, b] of [...pedacos].sort((x, y) => x[0] - y[0])) { if (a > de) out.push([de, a]); de = Math.max(de, b); }
  if (fim > de) out.push([de, fim]);
  return out;
}

export function melhorVolta(voltas) {
  const ok = voltas.filter((v) => v.tempo > 0 && v.valida && !v.pit);
  return ok.length ? ok.reduce((a, b) => (b.tempo < a.tempo ? b : a)).n : null;
}

export function melhorComTracado(voltas, tracados) {
  const ok = voltas.filter((v) => tracados.includes(v.n) && v.valida && !v.pit && v.tempo > 0);
  ok.sort((a, b) => a.tempo - b.tempo);
  return ok.length ? ok[0].n : tracados[tracados.length - 1] ?? null;
}

export function melhoresSetores(linhas) {
  const out = [null, null, null];
  for (const l of linhas) {
    if (!l.setores) continue;
    for (let i = 0; i < 3; i++) {
      const s = l.setores[i];
      if (s && (!out[i] || s < out[i].tempo)) out[i] = { tempo: s, nome: l.nome };
    }
  }
  return out;
}

export function voltaIdeal(melhores) {
  return melhores.every((s) => s) ? melhores.reduce((a, s) => a + s.tempo, 0) : null;
}

export function ordenarPistas(pistas, ordem) {
  if (ordem !== "mais" && ordem !== "menos") return pistas;
  const sinal = ordem === "mais" ? -1 : 1;
  return [...pistas].sort((a, b) => sinal * ((a.km || 0) - (b.km || 0)));
}

export function ganho(l) {
  return l.largada && l.pos && !l.fora ? l.largada - l.pos : null;
}

export const simples = (s) => (s || "").normalize("NFD").replace(/[̀-ͯ]/g, "").replace(/[_:,.?!-]/g, " ").replace(/\s+/g, " ").trim().toLowerCase();

export function procurarPistas(pistas, texto, nome = (p) => p.pista, doPais = () => false) {
  const palavras = simples(texto).split(/\s+/).filter(Boolean);
  return pistas.filter((p) => {
    const alvo = simples(`${nome(p)} ${p.pista} ${p.pista_id}`);
    return palavras.every((w) => alvo.includes(w) || doPais(p, w));
  });
}

export function distanciaLider(classificacao, voltasVoce = [], classe = null) {
  const somas = [];
  for (const l of classificacao || []) {
    if (classe && l.classe && l.classe !== classe) continue;
    const det = l.voce && voltasVoce.length ? voltasVoce.map((v) => [v.n, v.tempo, !!v.pit])
      : (l.voltas_det || []).map((v) => [v[0], v[1], !!v[2]]);
    const paradas = l.paradas?.length ? new Set(l.paradas)
      : new Set(det.filter(([, , box], i) => box && !(i && det[i - 1][2])).map(([n]) => n));
    let s = 0;
    const pts = [];
    for (const [n, tempo, box] of det) {
      if (!(tempo > 0)) break;
      s += tempo;
      pts.push([n, s, box, paradas.has(n)]);
    }
    if (pts.length) somas.push({ nome: l.nome, voce: !!l.voce, pts });
  }
  if (somas.length < 2) return [];
  const lider = new Map();
  for (const p of somas) for (const [n, s] of p.pts) if (!lider.has(n) || s < lider.get(n)) lider.set(n, s);
  return somas.map((p) => ({ ...p, pts: p.pts.map(([n, s, box, parada]) => [n, Math.round((s - lider.get(n)) * 10) / 10, box, parada]) }));
}

const PEDACO = 0.15;
export function voltasSafetyCar(eventos, voltas = []) {
  const tempos = voltas.map((v) => v.tempo).filter((x) => x > 0).sort((a, b) => a - b);
  const meio = tempos[Math.floor(tempos.length / 2)];
  const tempo = (n) => voltas.find((v) => v.n === n)?.tempo || 0;
  const lenta = (n) => !meio || !tempo(n) || tempo(n) > meio * 1.15;
  const faixas = [];
  let chamou = null, encostou = null;
  const medida = (de, ate) => { const a = Math.floor(de + PEDACO) + 1; faixas.push({ voltas: [a, Math.max(a, Math.ceil(ate - PEDACO))] }); };
  const pelosTempos = (de, ate) => {
    let a = de, b = Math.max(de, ate);
    while (a < b && !lenta(a)) a++;
    while (b > a && !lenta(b)) b--;
    if (!lenta(a)) for (let n = (a = de) + 1; n <= ate; n++) if (tempo(n) > tempo(a)) a = n;
    faixas.push({ voltas: [a, Math.max(a, lenta(b) ? b : a)] });
  };
  for (const e of eventos || []) {
    if (e.tipo === "fila_sc") encostou = Number(e.detalhe);
    if (e.tipo !== "safety_car" || e.volta == null) continue;
    const [que, parte, de, ate] = String(e.detalhe || "").split(" ");
    if (que !== "saiu") { if (chamou == null) { chamou = e.volta; encostou = null; } continue; }
    if (chamou == null) continue;
    if (ate != null) medida(Number(de), Number(ate));
    else pelosTempos(chamou, parte && Number(parte) < PEDACO ? e.volta - 1 : e.volta);
    chamou = encostou = null;
  }

  if (chamou != null) { if (encostou != null) medida(encostou, Math.max(encostou, ...voltas.map((v) => v.n))); else faixas.push({ voltas: [chamou, chamou] }); }
  return faixas;
}

export function semSobrepor(outras, fica) {
  return outras.flatMap(([a, b]) => {
    const livres = [];
    for (let n = a; n <= b; n++) if (!fica.some(([x, y]) => n >= x && n <= y)) livres.push(n);
    return livres.reduce((out, n) => { const u = out.at(-1); if (u && u[1] === n - 1) u[1] = n; else out.push([n, n]); return out; }, []);
  });
}

export const CHUVA_VOLTA = 0.12;
export const voltasComChuva = (voltas) => voltasSeguidas(voltas, (v) => v.chuva >= CHUVA_VOLTA);

const ENCHARCOU = 0.28, SECOU_C = 70, SECOU = 1.03;
export function voltasAindaMolhadas(voltas) {
  const vs = voltas || [], ini = vs.find((v) => v.chuva >= ENCHARCOU)?.n;
  if (ini == null) return [];
  const antes = vs.filter((v) => v.n < ini && v.tempo > 0 && !v.pit && !v.primeira && v.chuva < CHUVA_VOLTA).map((v) => v.tempo);
  const seco = antes.length ? Math.min(...antes) * SECOU : null;
  let molhada = false;
  return voltasSeguidas(vs, (v) => {
    if (v.chuva >= CHUVA_VOLTA) { molhada ||= v.n >= ini; return false; }
    if (!molhada) return false;
    const graus = (v.pneus || []).slice(0, 4).map((p) => p?.[0]).filter((x) => x != null);
    const quente = graus.length === 4 && graus.reduce((a, b) => a + b, 0) / 4 >= SECOU_C;
    if (seco ? !v.pit && v.tempo > 0 && v.tempo <= seco : v.pit || quente) molhada = false;
    return molhada;
  });
}

export const voltasEconomizando = (voltas) => voltasSeguidas(voltas, (v) => v.tanque?.poupou);
function voltasSeguidas(voltas, vale) {
  const out = [];
  for (const v of voltas || []) {
    if (!vale(v)) continue;
    const ult = out[out.length - 1];
    if (ult && ult[1] === v.n - 1) ult[1] = v.n; else out.push([v.n, v.n]);
  }
  return out;
}

export function resumoDistancia(pts, faixas = [], posicoes = []) {
  const noSC = (n) => faixas.some(({ voltas: [a, b] }) => n >= a && n <= b);
  let pior = null;
  for (let i = 1; i < pts.length; i++) {
    const [n, g, box] = pts[i];
    if (box || pts[i - 1][2] || noSC(n)) continue;
    const perdeu = Math.round((g - pts[i - 1][1]) * 10) / 10;
    if (perdeu > 0.5 && (!pior || perdeu > pior.s)) pior = { n, s: perdeu };
  }
  let recuperou = null;
  if (posicoes.length > 1) {
    const ruim = posicoes.slice(1).reduce((m, p) => (p[1] >= m[1] ? p : m), posicoes[1]);
    const fim = posicoes[posicoes.length - 1][1];
    if (fim < ruim[1]) recuperou = { de: ruim[1], ate: fim };
  }
  return { lider: pts.filter((p) => p[1] === 0).length, pior, fim: pts.length ? pts[pts.length - 1][1] : null, recuperou };
}

export function posicoesDeTodos(classificacao, voltasVoce = [], classe = null) {
  const out = [];
  for (const l of classificacao || []) {
    if (classe && l.classe && l.classe !== classe) continue;
    const det = l.voce && voltasVoce.length
      ? voltasVoce.map((v) => [v.n, classe ? v.posicao_classe : v.posicao])
      : (l.voltas_det || []).map((v) => [v[0], classe ? v[5] : v[4]]);
    const pts = det.filter(([n, p]) => n != null && p);
    if (!pts.length) continue;
    out.push({ nome: l.nome, voce: !!l.voce, fora: !!l.fora, largada: l.largada ?? null, pts });
  }

  out.forEach((p, i) => { p.chegada = i + 1; });
  const comLargada = out.filter((p) => p.largada).sort((a, b) => a.largada - b.largada);
  comLargada.forEach((p, i) => { p.largadaGrupo = i + 1; p.pts = [[0, i + 1], ...p.pts]; });
  return out;
}

export function duracaoDaProva(s, voltas, classificacao) {
  if (s.tipo !== "corrida") {
    const total = (new Date(s.fim) - new Date(s.inicio)) / 1000;
    return total > 0 ? { s: total, ate: "sessao" } : null;
  }
  const soma = (ts, n) => (n > 0 && ts.length === n && ts.every((x) => x > 0) ? ts.reduce((a, b) => a + b, 0) : null);
  const minha = soma((voltas || []).map((v) => v.tempo), s.voltas);
  if (s.abandono) return minha && { s: minha, ate: "abandono" };
  const p1 = (classificacao || []).find((x) => x.pos === 1);
  const dele = p1 ? soma((p1.voltas_det || []).map((v) => v[1]), p1.voltas) : null;
  const total = dele ?? minha;
  return total && { s: total, ate: "fim" };
}
