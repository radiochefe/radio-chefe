

export function bytesParaApagar(meses, marcados, gravacoes, detalhes) {
  return (meses || [])
    .filter((m) => marcados.includes(m.mes))
    .reduce((soma, m) => soma + (gravacoes ? (m.grav_bytes || 0) - (m.fica_grav || 0) : 0)
      + (detalhes ? (m.det_bytes || 0) - (m.fica_det || 0) : 0), 0);
}
