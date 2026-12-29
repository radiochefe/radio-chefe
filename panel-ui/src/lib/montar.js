

const outroTempo = (a, b) => { const d = Math.abs(a - b) % 1; return d > 0.0015 && d < 0.9985; };
const chave = (n) => (n || "").trim().toLowerCase();

function numerar(linhas) {
  const cheias = linhas.filter((l) => chave(l.nome));
  if (cheias.every((l, i) => l.pos > (i ? cheias[i - 1].pos : 0))) return cheias.map((l) => ({ ...l }));
  let antes = 0;
  return cheias.map((l) => ({ ...l, pos: (antes += 1 + (l.vagas || 0)) }));
}

const trocados = (a, novos) => novos.filter((n) => a.some((l) => chave(l.nome) === chave(n.nome) && l.pos !== n.pos)).length;

export function outroPedaco(linhas, novos) {
  const a = numerar(linhas);
  if (!a.length || !novos.length) return null;
  const onde = new Map(a.map((l) => [chave(l.nome), l]));
  const pares = novos.filter((n) => onde.has(chave(n.nome))).map((n) => [onde.get(chave(n.nome)), n]);
  const comNumero = a.some((l) => l.lida) && novos.some((n) => n.lida);

  const comTempo = pares.filter(([x, y]) => x.melhor && y.melhor && (!comNumero || x.pos === y.pos));
  if (comTempo.filter(([x, y]) => outroTempo(x.melhor, y.melhor)).length > 0.3 * comTempo.length) return null;

  const copia = pares.length === novos.length && pares.length === a.length && pares.every(([x, y]) => x.pos === y.pos);
  if (copia && a.length < 6 && !comTempo.length) return null;
  const fim = a.at(-1).pos;
  if (comNumero) {

    if (trocados(a, novos) > 0.2 * Math.min(a.length, novos.length)) return null;
    const batem = pares.filter(([x, y]) => x.pos === y.pos).length;
    const choque = novos.filter((n) => !onde.has(chave(n.nome)) && a.some((l) => l.pos === n.pos)).length;
    if (choque > 0.3 * (choque + batem)) return null;

    return novos[0].pos - fim > 6 || a[0].pos - novos.at(-1).pos > 6 ? null : novos;
  }
  const mover = (d) => novos.map((n) => ({ ...n, pos: n.pos + d }));
  if (!pares.length) return novos.some((n) => n.lida) ? novos : novos.length < a[0].pos ? novos : mover(fim + 1 - novos[0].pos);

  const n = pares.length, iguais = (x, y) => x.length === n && x.every((l, i) => chave(l.nome) === chave(y[i].nome));
  if (iguais(novos.slice(0, n), a.slice(-n))) return mover(a[a.length - n].pos - novos[0].pos);
  if (iguais(novos.slice(-n), a.slice(0, n))) return mover(a[0].pos - novos[novos.length - n].pos);
  return null;
}

export function juntarPrints(linhas, novos) {
  const antes = numerar(linhas), pedaco = outroPedaco(linhas, novos);
  const tem = (nome) => antes.some((l) => chave(l.nome) === chave(nome));

  const vaga = (n) => pedaco && n.lida && !antes.some((l) => l.pos === n.pos);
  for (const n of pedaco || []) {
    const l = vaga(n) && antes.find((x) => chave(x.nome) === chave(n.nome));
    if (l?.lido && !tem(l.lido) && (!n.lido || chave(n.lido) === chave(n.nome))) l.nome = l.lido;
  }
  const faltam = (pedaco || novos).map((n) => (vaga(n) && tem(n.nome) && n.lido && !tem(n.lido) ? { ...n, nome: n.lido } : n)).filter((n) => !tem(n.nome));
  const batem = faltam.filter((n) => antes.some((l) => l.pos === n.pos)).length;

  const repetiu = !!pedaco || novos.length > faltam.length;
  const fim = antes.at(-1)?.pos || 0;
  const entra = !batem ? faltam : repetiu ? faltam.filter((n) => !antes.some((l) => l.pos === n.pos)) : faltam.map((n, i) => ({ ...n, pos: fim + i + 1 }));
  for (const l of antes) {
    if (l.auto) l.volta = l.auto = false;
    const n = novos.find((x) => chave(x.nome) === chave(l.nome));
    if (n) { l.melhor ||= n.melhor; l.classe ||= n.classe; }
  }
  const tudo = [...antes, ...entra].sort((a, b) => a.pos - b.pos).slice(0, 60);
  const sobra = 1 - (tudo[0]?.pos ?? 1);
  return sobra > 0 ? tudo.map((l) => ({ ...l, pos: l.pos + sobra })) : tudo;
}

export function corridaDoPrint(corridas, novos) {
  const servem = corridas.filter((c) => c.linhas.length && outroPedaco(c.linhas, novos)).map((c) => [trocados(numerar(c.linhas), novos), c]);
  const menos = Math.min(...servem.map(([n]) => n));
  return servem.findLast(([n]) => n === menos)?.[1];
}

export function buracos(linhas) {
  const out = [];
  let antes = 0;
  if (linhas.some((l) => l.lida)) for (const l of linhas) { if (l.pos > antes + 1) out.push([antes + 1, l.pos - 1]); antes = l.pos; }
  return out;
}

export function etapasFaltando(usadas, base = 0) {
  const tem = new Set(usadas), fim = Math.max(base, ...usadas), out = [];
  for (let n = base + 1; n < fim; n++) if (!tem.has(n)) out.push(n);
  return out;
}

function mesmoResultado(a, b) {
  const x = numerar(a), y = numerar(b), nomes = new Map(x.map((l) => [chave(l.nome), l]));
  const tempos = y.filter((l) => l.melhor && nomes.get(chave(l.nome))?.melhor);
  if (tempos.filter((l) => outroTempo(l.melhor, nomes.get(chave(l.nome)).melhor)).length > 0.3 * tempos.length) return false;
  const maior = Math.max(x.length, y.length);
  if (tempos.length > 0.5 * maior) return true;
  return y.filter((l, i) => chave(l.nome) === chave(x[i]?.nome)).length >= 0.8 * maior;
}

export function encaixarCorridas(atuais, novas, quais = [], nova = () => ({ linhas: [] })) {
  const out = [...atuais], usadas = new Set();
  novas.forEach((c, i) => {
    const q = quais[i];
    const cheia = (x) => x?.linhas.length > 0;
    let j = out.findIndex((x) => cheia(x) && !usadas.has(x) && mesmoResultado(x.linhas, c.linhas));
    if (j < 0 && q) {
      j = q - 1;
      while (out.length < q) out.push(nova());
      if (cheia(out[j]) && out[j].qual !== q) out.push(out[j]);
    } else if (j < 0) j = out.findIndex((x) => !cheia(x));
    if (j < 0) j = out.length;
    out[j] = { ...c, qual: q || null };
    usadas.add(out[j]);
  });
  const numerada = out.some((x) => x.qual);
  return out.filter((x) => x.linhas.length || (numerada && atuais.length)).slice(0, 5);
}

export function acertarNomes(corridas, certos = []) {
  const vezes = new Map(), presos = new Set(certos.map(chave));
  for (const l of corridas.flat()) {
    if (!l.lido) { presos.add(chave(l.nome)); continue; }
    const v = vezes.get(l.nome) || vezes.set(l.nome, new Map()).get(l.nome);
    v.set(l.lido, (v.get(l.lido) || 0) + 1);
  }
  const existe = new Set(corridas.flat().map((l) => chave(l.nome))), troca = {};
  for (const [nome, v] of vezes) {
    const [melhor] = [...v].sort((a, b) => b[1] - a[1])[0];
    if (melhor !== nome && !presos.has(chave(nome)) && !existe.has(chave(melhor))) { troca[nome] = melhor; existe.add(chave(melhor)); }
  }
  for (const l of corridas.flat()) if (troca[l.nome]) l.nome = troca[l.nome];
  return corridas;
}

export function etapaDoDocumento(etapas, r, por) {
  const livre = etapas.find((e) => !e.corridas.some((c) => c.linhas.length))?.n ?? null;
  const dias = (a, b) => (a && b ? Math.abs(new Date(a.slice(0, 10)) - new Date(b.slice(0, 10))) / 864e5 : 0);
  const com = (e) => e.doc && e.corridas.some((c) => c.linhas.length);
  if (r.etapa) {
    const e = etapas.find((x) => x.n === r.etapa);
    return e && com(e) && dias(e.data, r.data) > 3 ? { n: livre, quais: r.quais } : { n: r.etapa, quais: r.quais };
  }

  const q = r.corridas.length === 1 && r.quais?.[0];
  if (q && (por === 1 || q > por)) return { n: q, quais: [null] };
  const mesma = r.data && etapas.find((e) => com(e) && e.data?.slice(0, 10) === r.data && (!r.nome || chave(e.nome) === chave(r.nome)));
  return { n: mesma ? mesma.n : livre, quais: r.quais };
}

export function quantasPorEtapa(etapas) {
  const ns = etapas.filter((e) => e.doc).map((e) => e.corridas.filter((c) => c.linhas.length).length).filter(Boolean);
  const vezes = (n) => ns.filter((x) => x === n).length;
  return Math.min(3, ns.reduce((a, n) => (vezes(n) > vezes(a) || (vezes(n) === vezes(a) && n > a) ? n : a), 0));
}
