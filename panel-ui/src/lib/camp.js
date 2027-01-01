

export const MAIS_REGRAS = { contam: 0, quali_mais: [], volta_top: 0, participacao: 0, participacao_quem: "todos", convidado_passa: false, desempate: ["posicoes"] };

export const maisRegras = (r) => [r.contam, r.quali_mais.length, r.volta_top, r.participacao, r.convidado_passa, r.desempate.join() !== "posicoes"].filter(Boolean).length;

export function trocaDesempate(ordem, i, k) {
  const nova = [...ordem];
  if (k) nova[i] = k; else nova.splice(i, 1);
  return nova.length ? nova : ["posicoes"];
}

export function confronto(tabela, a, b) {
  const x = tabela.linhas.find((l) => l.nome === a), y = tabela.linhas.find((l) => l.nome === b);
  if (!x || !y) return null;
  const r = { corrida: [0, 0], largada: [0, 0], pontos: [x.pontos, y.pontos], vitorias: [x.vitorias, y.vitorias], podios: [x.podios, y.podios], etapas: [] };
  x.etapas.forEach((ea, i) => {
    const eb = y.etapas[i];
    r.etapas.push([ea, eb]);
    if (!ea || !eb) return;
    const fim = (e) => (e.dsq ? 1000 : e.pos);
    if (fim(ea) !== fim(eb)) r.corrida[fim(ea) < fim(eb) ? 0 : 1]++;
    if (ea.largada && eb.largada && ea.largada !== eb.largada) r.largada[ea.largada < eb.largada ? 0 : 1]++;
  });
  return r;
}

export const noGrafico = (linhas, n = 6) => linhas.filter((l, i) => i < n || l.voce);

export const CORES = { vermelho: "#c8372d", azul: "#1f6fc4", verde: "#157f5b", laranja: "#a35f0b", roxo: "#6d45b8", grafite: "#4a5568" };

export const MODELOS = {
  f1: [25, 18, 15, 12, 10, 8, 6, 4, 2, 1],
  motogp: [25, 20, 16, 13, 11, 10, 9, 8, 7, 6, 5, 4, 3, 2, 1],
  indy: [50, 40, 35, 32, 30, 28, 26, 24, 22, 20, 19, 18, 17, 16, 15, 14, 13, 12, 11, 10, 9, 8, 7, 6, 5],
};

export const modeloDe = (pontos) => Object.keys(MODELOS).find((k) => MODELOS[k].join() === pontos.join()) || null;

export function pontuamAte(pontos, n) {
  const out = pontos.slice(0, n);
  while (out.length < n) out.push(Math.max(1, (out.at(-1) ?? 2) - 1));
  return out;
}

export function etapasVazias(feitas, previstas) {
  const ate = Math.min(Math.max(previstas, feitas + 1), Math.max(8, feitas + 2));
  return Array.from({ length: Math.max(0, ate - feitas - 1) }, (_, i) => feitas + 2 + i);
}

export function lerLista(texto) {
  const out = [];
  for (const l of (texto || "").split(/\r?\n/)) {
    const cels = l.split("\t").map((x) => x.replace(/^\s*P?\d{1,2}\s*(?:[º°ª]|st\b|nd\b|rd\b|th\b)?\s*[.):|\-–]?\s+/i, "").trim());
    const nome = cels.find((x) => /\p{L}/u.test(x))?.replace(/\s+/g, " ").slice(0, 60);
    if (nome && !out.some((x) => x.toLowerCase() === nome.toLowerCase())) out.push(nome);
  }
  return out.slice(0, 60);
}

export function marcarVolta(linhas, porClasse = false) {
  const dizer = (l) => (porClasse ? l.classe || "" : "");
  for (const k of new Set(linhas.map(dizer))) {
    const grupo = linhas.filter((l) => dizer(l) === k);
    if (grupo.some((l) => l.volta) || !grupo.length || grupo.some((l) => !l.melhor && !l.fora && !l.dsq)) continue;
    const melhor = Math.min(...grupo.filter((l) => l.melhor && !l.dsq).map((l) => l.melhor));
    const donos = grupo.filter((l) => l.melhor === melhor && !l.dsq);
    if (donos.length === 1) donos[0].volta = donos[0].auto = true;
  }
  return linhas;
}

export function acertarClasses(corridas) {
  const chave = (x) => (x || "").toLowerCase().replace(/[^a-z0-9]/g, ""), vezes = {};
  for (const l of corridas.flat()) if (chave(l.classe)) { const v = (vezes[chave(l.classe)] ||= {}); v[l.classe] = (v[l.classe] || 0) + 1; }
  const certa = Object.fromEntries(Object.entries(vezes).filter(([, v]) => Object.values(v).reduce((a, b) => a + b) > 1)
    .map(([k, v]) => [k, Object.entries(v).sort((a, b) => b[1] - a[1])[0][0]]));
  for (const l of corridas.flat()) l.classe = certa[chave(l.classe)] || "";
  return Object.values(certa);
}

export const agendaDe = (regras) => Array.from({ length: regras.etapas_previstas || regras.calendario?.length || 0 },
  (_, i) => ({ nome: "", data: "", corridas: 0, pontos: 1, bonus: 1, descarta: true, ...regras.calendario?.[i] }));

export const corridasDa = (regras, n) => regras.calendario?.[n - 1]?.corridas || regras.corridas_por_etapa || 1;

export function comVagas(pilotos) {
  let antes = 0;
  return pilotos.map((p) => { const pos = p.pos > antes ? p.pos : antes + 1, vagas = pos - antes - 1; antes = pos; return { ...p, pos, vagas }; });
}

export function porRodada(rodadas) {
  const out = new Map();
  rodadas.forEach(([n], i) => out.set(n, [...(out.get(n) || []), i]));
  return [...out].map(([n, quais]) => ({ n, quais }));
}

export const numeroDa = (rodada) => (rodada ? (rodada[2] > 1 ? `${rodada[0]}.${rodada[1]}` : `${rodada[0]}`) : "");

export function vespera(etapas, hoje = new Date(), cheio = false) {
  const suas = cheio ? [] : etapas.filter((e) => !e.manual && e.data).map((e) => e.data).sort();
  const d = suas.length ? new Date(`${suas[0].slice(0, 10)}T12:00:00`) : new Date(hoje);
  if (suas.length) d.setDate(d.getDate() - 1);
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;
}

export const iniciais = (nome) => nome.trim().split(/\s+/).filter((p) => p.length > 2 || /^[A-Z0-9]/.test(p)).slice(0, 2).map((p) => [...p][0]).join("").toUpperCase() || [...nome.trim()][0]?.toUpperCase() || "";

const VARIANTE = /extern|outer|intern[ao]\b|inner|hist[oó]r|classic|cl[aá]ssic|alternat|curt[ao]|short|club|national|nacional|kart|bend|junior|indy|oval|nordschleife|horas|hours|chicane|revers|stadium|rally|19\d\d|200\d|201[0-5]/i;

export function pistaPeloNome(pistas, nome, limpo) {
  const n = limpo(nome);
  if (!n) return null;
  return pistas.find((p) => limpo(p.pista) === n)
    || pistas.find((p) => limpo(p.pista).startsWith(`${n} `) && !VARIANTE.test(limpo(p.pista).slice(n.length))) || null;
}

export function semTabela(regras, i) {
  const nova = (n = 0) => (n === i + 1 ? 0 : n > i + 1 ? n - 1 : n);
  return { tabelas: regras.tabelas.filter((_, j) => j !== i), calendario: regras.calendario.map((e) => ({ ...e, tabela: nova(e.tabela) })) };
}
