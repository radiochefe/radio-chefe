

const dois = (n) => String(n).padStart(2, "0");
const iso = (d) => `${d.getFullYear()}-${dois(d.getMonth() + 1)}-${dois(d.getDate())}`;
const partes = (s) => [Number(s.slice(0, 4)), Number(s.slice(5, 7)), Number(s.slice(8, 10))];
const mais = (s, n) => { const [a, m, d] = partes(s); return iso(new Date(a, m - 1, d + n)); };
const domingo = (s) => { const [a, m, d] = partes(s); return mais(s, -new Date(a, m - 1, d).getDay()); };

export const prender = (s, primeira, hoje) => (s > hoje ? hoje : primeira && s < primeira ? primeira : s);

export function noMes(ano, mes, primeira, hoje) {
  const primeiro = iso(new Date(ano, mes - 1, 1));
  return prender(primeiro.slice(0, 7) === hoje.slice(0, 7) ? hoje : primeiro, primeira, hoje);
}

export function limites(periodo, ref) {
  const [a, m] = partes(ref);
  if (periodo === "semana") return [domingo(ref), mais(domingo(ref), 6)];
  if (periodo === "mes") return [iso(new Date(a, m - 1, 1)), iso(new Date(a, m, 0))];
  return [`${a}-01-01`, `${a}-12-31`];
}

export function semanasDoMes(ref) {
  const [ini, fim] = limites("mes", ref);
  const saida = [];
  for (let de = ini; de <= fim;) {
    const sab = mais(domingo(de), 6);
    const ate = sab < fim ? sab : fim;
    saida.push({ de, ate });
    de = mais(ate, 1);
  }
  return saida;
}

export function andar(periodo, ref, n) {
  const [a, m] = partes(ref);
  if (periodo === "semana") return mais(ref, 7 * n);
  return periodo === "mes" ? iso(new Date(a, m - 1 + n, 1)) : `${a + n}-${dois(m)}-01`;
}

export function pode(periodo, ref, primeira, hoje) {
  const [de, ate] = limites(periodo, ref);
  return de <= hoje && ate >= (primeira || hoje);
}

export function anos(primeira, hoje) {
  const saida = [];
  for (let a = Number(hoje.slice(0, 4)); a >= Number((primeira || hoje).slice(0, 4)); a--) saida.push(a);
  return saida;
}

export function aoTrocar(antes, depois, ref, primeira, hoje) {
  if (!antes || !depois || !ref) return "";
  const [a, m] = partes(ref);
  return depois === "semana" || depois === "mes" ? noMes(a, m, primeira, hoje) : ref;
}

export function eixoDosMeses(yms) {
  const anos = [...new Set(yms.map((x) => x.slice(0, 4)))];
  const passo = [1, 2, 3, 6, 12].find((k) => yms.length / k <= 14) || 12;
  const aparece = yms.map((x) => (Number(x.slice(5, 7)) - 1) % passo === 0);
  const visto = new Set();
  const ano = yms.map((x, i) => (anos.length > 1 && aparece[i] && !visto.has(x.slice(0, 4)) ? (visto.add(x.slice(0, 4)), x.slice(0, 4)) : ""));
  return { centro: anos.length === 1 ? anos[0] : "", aparece, ano };
}
