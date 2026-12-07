<script>

  import { api } from "../lib/api.svelte.js";
  import Icon from "../lib/Icon.svelte";
  import { t } from "../lib/i18n.svelte.js";
  import { data, tipo as nomeTipo, pista, pos, soTempo } from "../lib/fmt.js";

  let info = $state(null);
  let tipo = $state("erro");
  let mensagem = $state("");
  let contato = $state("");
  let diag = $state(true);
  let verDiag = $state(false);
  let resultado = $state(null);
  let enviando = $state(false);

  let escolhidas = $state([]);
  let textoDiag = $state("");
  let verTodas = $state(false);

  api("feedback_info").then((i) => {
    info = i;
    textoDiag = i.diagnostico;
    if (i.corridas?.length) escolher(i.corridas[0].id);
  });

  async function atualizarDiag() {
    textoDiag = await api("feedback_diagnostico", escolhidas);
  }

  function escolher(id) {
    if (escolhidas.includes(id)) escolhidas = escolhidas.filter((x) => x !== id);
    else if (escolhidas.length < (info?.max_corridas ?? 3)) escolhidas = [...escolhidas, id];
    atualizarDiag();
  }

  const TIPOS = [["erro", "alerta"], ["sugestao", "raio"], ["elogio", "estrela"], ["outro", "feedback"]];

  async function enviar() {
    enviando = true;
    resultado = await api("feedback_enviar", tipo, mensagem, contato, diag, escolhidas);
    enviando = false;
    if (resultado.ok && !resultado.falhou) mensagem = "";
    if (info && resultado.pendentes !== undefined) info.pendentes = resultado.pendentes;
  }

  let reenvio = $state(null);
  async function reenviar() {
    enviando = true;
    reenvio = await api("feedback_reenviar");
    enviando = false;
    if (info) info.pendentes = reenvio.pendentes;
  }
</script>

<div class="tela">
  <div class="cabeca">
    <div>
      <h1>{t("menu.feedback")}</h1>
      <div class="sub">{t("fb.sub")}</div>
    </div>
  </div>

  <div class="grade">
    <div class="card">
      <h2><Icon nome="feedback" tamanho={14} />{t("fb.mensagem")}</h2>
      <div class="tipos">
        {#each TIPOS as [id, icone]}
          <button class="tipo" class:ativo={tipo === id} onclick={() => (tipo = id)}><Icon nome={icone} tamanho={16} />{t(`fb.tipo.${id}`)}</button>
        {/each}
      </div>
      <textarea placeholder={t(`fb.dica.${tipo}`)} bind:value={mensagem} rows="7"></textarea>
      <input type="text" placeholder={t("fb.contato")} bind:value={contato} />
      <label class="check"><input type="checkbox" bind:checked={diag} /> {t("fb.diag")}
        <button class="link" onclick={() => (verDiag = !verDiag)}>{verDiag ? t("fb.esconder") : t("fb.ver")}</button></label>
      {#if diag && info?.corridas?.length}
        <div class="corridas">
          <div class="rotulo">{t("fb.qual_corrida", { n: info.max_corridas })}</div>
          {#each (verTodas ? info.corridas : info.corridas.slice(0, 6)) as c (c.id)}
            {@const marcada = escolhidas.includes(c.id)}
            <button class="corrida" class:marcada disabled={!marcada && escolhidas.length >= info.max_corridas}
                    onclick={() => escolher(c.id)}>
              <input type="checkbox" checked={marcada} tabindex="-1" />
              <span class="quando">{data(c.inicio)}</span>
              <span class="onde">{pista(c.pista)}</span>
              <span class="tipo-c">{nomeTipo(c.tipo)}</span>
              <span class="pos">{c.chegada && !soTempo(c.tipo) ? pos(c.chegada) : ""}</span>
            </button>
          {/each}
          {#if info.corridas.length > 6}
            <button class="link" onclick={() => (verTodas = !verTodas)}>{verTodas ? t("fb.menos_corridas") : t("fb.mais_corridas")}</button>
          {/if}
          {#if !escolhidas.length}<div class="muted pequeno">{t("fb.sem_corrida")}</div>{/if}
        </div>
      {/if}
      {#if verDiag && info}<pre class="diag">{textoDiag}</pre>{/if}
      <div class="acoes">
        <button class="btn primario" disabled={enviando || mensagem.trim().length < 5} onclick={enviar}>
          <Icon nome="enviar" tamanho={15} />{enviando ? t("fb.abrindo") : t("fb.enviar")}</button>
        {#if resultado}
          {#if !resultado.ok}<span class="erro">{resultado.erro}</span>
          {:else if resultado.falhou}<span class="aviso">{resultado.erro}</span>
          {:else if resultado.enviado}<span class="ok"><Icon nome="check" tamanho={15} />{t("fb.abriu", { numero: resultado.numero })}
            {#if resultado.reenviados}{t("fb.reenviados", { n: resultado.reenviados })}{/if}</span>
          {:else}<span class="ok"><Icon nome="check" tamanho={15} />{t("fb.guardado")}</span>{/if}
        {/if}
      </div>
      {#if info?.configurado && info.pendentes > 0}
        <div class="acoes">
          <span class="aviso">{t("fb.pendentes", { n: info.pendentes })}</span>
          <button class="btn" disabled={enviando} onclick={reenviar}>{t("fb.reenviar")}</button>
        </div>
      {/if}
      {#if reenvio}
        <div class="acoes">{#if reenvio.ok}<span class="ok">{t("fb.reenviou", { n: reenvio.enviados })}</span>
          {:else}<span class="aviso">{reenvio.erro}</span>{/if}</div>
      {/if}
    </div>

    <div class="card lado">
      <h2><Icon nome="info" tamanho={14} />{t("fb.como")}</h2>
      <ul>
        <li>{@html t("fb.como1_html")}</li>
        <li>{@html t("fb.como2_html")}</li>
        <li>{@html t("fb.como3_html")}</li>
        <li>{@html t("fb.como4_html")}</li>
      </ul>
      {#if info && !info.configurado}
        <div class="nota"><Icon nome="alerta" tamanho={15} />{t("fb.preparando")}</div>
      {/if}
    </div>
  </div>
</div>

<style>
  .grade { display: grid; grid-template-columns: minmax(0, 1.6fr) minmax(280px, 1fr); gap: 14px; align-items: start; }
  .tipos { display: flex; gap: 8px; flex-wrap: wrap; margin-bottom: 12px; }
  .tipo { display: inline-flex; align-items: center; gap: 7px; padding: 8px 14px; border-radius: 10px; cursor: pointer;
          background: var(--surface-2); border: 1px solid var(--border-strong); color: var(--text-secondary); }
  .tipo.ativo { border-color: var(--brand); color: var(--text-primary); box-shadow: 0 0 0 3px var(--ring); }
  .tipo.ativo :global(.icone) { color: var(--brand-2); }
  textarea, input[type="text"] { width: 100%; margin-bottom: 10px; }
  .check { display: flex; gap: 8px; align-items: center; color: var(--text-secondary); }
  .link { background: none; border: 0; color: var(--series-1); cursor: pointer; padding: 0; font-size: 13px; }
  .diag { background: var(--page); border: 1px solid var(--border); border-radius: 9px; padding: 10px 12px; font-size: 11.5px;
          color: var(--text-secondary); max-height: 200px; overflow: auto; white-space: pre-wrap; margin: 10px 0 0; }
  .corridas { display: grid; gap: 5px; margin: 10px 0 0 26px; }
  .rotulo { font-size: 12.5px; color: var(--text-secondary); margin-bottom: 2px; }
  .corrida { display: grid; grid-template-columns: 18px 118px minmax(0, 1fr) 110px 44px; gap: 10px; align-items: center;
             text-align: left; padding: 7px 10px; border-radius: 9px; cursor: pointer; font-size: 13px;
             background: var(--surface-2); border: 1px solid var(--border); color: var(--text-secondary); }
  .corrida.marcada { border-color: var(--brand); color: var(--text-primary); }
  .corrida:disabled { opacity: .45; cursor: default; }
  .corrida input { pointer-events: none; margin: 0; }
  .onde { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
  .pos { text-align: right; font-variant-numeric: tabular-nums; }
  .pequeno { font-size: 12px; }
  .acoes { display: flex; gap: 14px; align-items: center; margin-top: 16px; flex-wrap: wrap; }
  .ok { display: inline-flex; gap: 6px; align-items: center; color: var(--good-text); }
  .erro { color: var(--critical); }
  .aviso { color: var(--warning); }
  .lado ul { margin: 0; padding-left: 18px; color: var(--text-secondary); line-height: 1.6; display: grid; gap: 8px; }
  .lado b { color: var(--text-primary); }
  code { background: var(--surface-2); padding: 1px 6px; border-radius: 4px; }
  .nota { display: flex; gap: 8px; align-items: flex-start; margin-top: 16px; padding: 10px 12px; border-radius: 9px; font-size: 12.5px;
          color: var(--warning); background: color-mix(in srgb, var(--warning) 8%, transparent);
          border: 1px solid color-mix(in srgb, var(--warning) 30%, transparent); }
</style>
