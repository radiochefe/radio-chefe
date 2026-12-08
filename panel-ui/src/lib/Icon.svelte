<script>

  let { nome, tamanho = 18, traco = 1.8 } = $props();

  const P = {
    radio: "M4 10a8 8 0 0 1 16 0M7 10a5 5 0 0 1 10 0M12 10v0M12 13v8M9 21h6",
    aovivo: "M3 12h3l3-7 4 14 3-7h5",
    resumo: "M3 13h8V3H3zM13 21h8V11h-8zM13 3v6h8V3zM3 21h8v-6H3z",
    corridas: "M5 21V4M5 4h11l-2 4 2 4H5",
    comparar: "M3 17l5-5 4 3 9-9M15 6h6v6",
    pistas: "M4 15c0-6 5-10 9-10 3 0 6 2 6 5s-3 4-5 4-3 2-3 4-2 3-4 3-3-2-3-6z",
    estatisticas: "M4 20V10M10 20V4M16 20v-7M22 20H2",
    comandos: "M12 3a3 3 0 0 0-3 3v5a3 3 0 0 0 6 0V6a3 3 0 0 0-3-3zM5 11a7 7 0 0 0 14 0M12 18v3",
    configuracoes: "M12 15a3 3 0 1 0 0-6 3 3 0 0 0 0 6zM19.4 15a1.7 1.7 0 0 0 .3 1.8l.1.1a2 2 0 1 1-2.8 2.8l-.1-.1a1.7 1.7 0 0 0-1.8-.3 1.7 1.7 0 0 0-1 1.5V21a2 2 0 1 1-4 0v-.1a1.7 1.7 0 0 0-1.1-1.5 1.7 1.7 0 0 0-1.8.3l-.1.1a2 2 0 1 1-2.8-2.8l.1-.1a1.7 1.7 0 0 0 .3-1.8 1.7 1.7 0 0 0-1.5-1H3a2 2 0 1 1 0-4h.1a1.7 1.7 0 0 0 1.5-1.1 1.7 1.7 0 0 0-.3-1.8l-.1-.1a2 2 0 1 1 2.8-2.8l.1.1a1.7 1.7 0 0 0 1.8.3H9a1.7 1.7 0 0 0 1-1.5V3a2 2 0 1 1 4 0v.1a1.7 1.7 0 0 0 1 1.5 1.7 1.7 0 0 0 1.8-.3l.1-.1a2 2 0 1 1 2.8 2.8l-.1.1a1.7 1.7 0 0 0-.3 1.8V9a1.7 1.7 0 0 0 1.5 1H21a2 2 0 1 1 0 4h-.1a1.7 1.7 0 0 0-1.5 1z",
    feedback: "M21 15a2 2 0 0 1-2 2H7l-4 4V5a2 2 0 0 1 2-2h14a2 2 0 0 1 2 2zM8 9h8M8 13h5",
    ligar: "M12 3v9M6.3 7.3a8 8 0 1 0 11.4 0",
    trofeu: "M8 21h8M12 17v4M7 4h10v5a5 5 0 0 1-10 0zM7 6H4v1a3 3 0 0 0 3 3M17 6h3v1a3 3 0 0 1-3 3",
    bandeira: "M5 21V4h13l-2 4 2 4H5",
    volta: "M21 12a9 9 0 1 1-3-6.7M21 4v5h-5",
    relogio: "M12 21a9 9 0 1 0 0-18 9 9 0 0 0 0 18zM12 7v5l3 2",
    combustivel: "M4 21V5a2 2 0 0 1 2-2h7a2 2 0 0 1 2 2v16M3 21h13M15 9h2a2 2 0 0 1 2 2v5a1.5 1.5 0 0 0 3 0V8l-3-3M7 7h5",
    pneu: "M12 21a9 9 0 1 0 0-18 9 9 0 0 0 0 18zM12 16a4 4 0 1 0 0-8 4 4 0 0 0 0 8zM12 3v5M12 16v5M3 12h5M16 12h5",
    distancia: "M3 12h18M7 8l-4 4 4 4M17 8l4 4-4 4",
    mapa: "M9 4L3 6v14l6-2 6 2 6-2V4l-6 2zM9 4v14M15 6v14",
    check: "M5 12l5 5L20 7",
    alerta: "M12 9v4M12 17h0M10.3 3.9L1.8 18a2 2 0 0 0 1.7 3h17a2 2 0 0 0 1.7-3L13.7 3.9a2 2 0 0 0-3.4 0z",
    fechar: "M18 6L6 18M6 6l12 12",
    busca: "M11 19a8 8 0 1 0 0-16 8 8 0 0 0 0 16zM21 21l-4.3-4.3",
    mais: "M12 5v14M5 12h14",
    voltar: "M15 18l-6-6 6-6",
    enviar: "M22 2L11 13M22 2l-7 20-4-9-9-4z",
    volume: "M11 5L6 9H2v6h4l5 4zM15.5 8.5a5 5 0 0 1 0 7M19 5a10 10 0 0 1 0 14",
    microfone: "M12 3a3 3 0 0 0-3 3v5a3 3 0 0 0 6 0V6a3 3 0 0 0-3-3zM5 11a7 7 0 0 0 14 0M12 18v3",
    volante: "M12 21a9 9 0 1 0 0-18 9 9 0 0 0 0 18zM12 14a2 2 0 1 0 0-4 2 2 0 0 0 0 4zM3.5 10.5l6.6 1M13.9 11.5l6.6-1M12 14v7",
    usuario: "M20 21a8 8 0 0 0-16 0M12 13a5 5 0 1 0 0-10 5 5 0 0 0 0 10z",
    jogo: "M6 11h4M8 9v4M15 12h0M18 10h0M17.3 5H6.7a4 4 0 0 0-4 3.6L2 15a3 3 0 0 0 5.4 2l1.3-1.9h6.6l1.3 1.9A3 3 0 0 0 22 15l-.7-6.4a4 4 0 0 0-4-3.6z",
    raio: "M13 2L3 14h9l-1 8 10-12h-9z",
    estrela: "M12 2l3 6.5 7 .9-5.1 4.8 1.3 7L12 17.8 5.8 21.2l1.3-7L2 9.4l7-.9z",
    info: "M12 21a9 9 0 1 0 0-18 9 9 0 0 0 0 18zM12 11v6M12 7h0",
    tocar: "M7 4.5v15l12-7.5z",
    pausa: "M8 5v14M16 5v14",
    tutorial: "M12 21a9 9 0 1 0 0-18 9 9 0 0 0 0 18zM10 8.6v6.8l5.6-3.4z",
    lista: "M8 6h13M8 12h13M8 18h13M3.5 6h0M3.5 12h0M3.5 18h0",
    historico: "M3.5 12a8.5 8.5 0 1 0 2.6-6.1M3.5 4.2v4.3h4.3M12 7.5V12l3.2 2",
    podio: "M2.5 21h19M9 21V10.5h6V21M2.5 21v-6.5H9M15 21v-4.5h6.5V21M12 3.5l.9 1.8 2 .3-1.45 1.4.35 2-1.8-.95-1.8.95.35-2L9.1 5.6l2-.3z",
    sol: "M12 17a5 5 0 1 0 0-10 5 5 0 0 0 0 10zM12 1.5v2M12 20.5v2M4.6 4.6l1.4 1.4M18 18l1.4 1.4M1.5 12h2M20.5 12h2M4.6 19.4L6 18M18 6l1.4-1.4",
    lua: "M20.5 13.2A8.5 8.5 0 1 1 10.8 3.5a6.6 6.6 0 0 0 9.7 9.7z",
    sino: "M6 8a6 6 0 0 1 12 0c0 7 3 9 3 9H3s3-2 3-9M10.3 21a1.9 1.9 0 0 0 3.4 0",
    seta_cima: "M12 19V5M5 12l7-7 7 7",
    seta_baixo: "M12 5v14M19 12l-7 7-7-7",
  };
</script>

<svg class="icone" width={tamanho} height={tamanho} viewBox="0 0 24 24" fill="none" stroke="currentColor"
  stroke-width={traco} stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">
  <path d={P[nome] || P.info} />
</svg>

<style>
  .icone { flex: none; display: block; }
</style>
