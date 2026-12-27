<script module>

  export const emTexto = (f) => new Promise((ok, erro) => {
    const r = new FileReader();
    r.onload = () => ok(r.result);
    r.onerror = () => erro(r.error);
    r.readAsDataURL(f);
  });
  export const ehDoc = (f) => !f.type.startsWith("image/");
  export const DOCUMENTOS = ".pdf,application/pdf,.docx,.xlsx,.csv,.tsv,.txt,.md";
  export const IMAGENS = "image/png,image/jpeg,image/webp,image/bmp";
  const cabe = (f, aceita) => aceita.split(",").some((a) => (a.startsWith(".") ? f.name.toLowerCase().endsWith(a) : f.type === a));
</script>

<script>

  import Icon from "./Icon.svelte";
  let { aceita = IMAGENS, varios = false, texto, dica = "", receber, ocupado = false, colar = false, pequeno = false, teste, texto_colado = null } = $props();
  let campo, sobre = $state(false);
  function entregar(lista) {

    const fs = [...lista].filter((f) => cabe(f, aceita)).sort((a, b) => a.name.localeCompare(b.name, undefined, { numeric: true }));
    if (fs.length && !ocupado) receber(varios ? fs : fs.slice(0, 1));
  }
  function colou(e) {
    if (!colar || !e.clipboardData) return;
    const digitando = e.target.closest?.("input,textarea,[contenteditable]");
    if (!e.clipboardData.files.length) {
      const t = e.clipboardData.getData("text/plain");
      if (texto_colado && !digitando && !ocupado && t.trim()) { e.preventDefault(); texto_colado(t); }
      return;
    }
    e.preventDefault();
    entregar(e.clipboardData.files);
  }
</script>

<svelte:window onpaste={colou} />
<input type="file" accept={aceita} multiple={varios} bind:this={campo} hidden onchange={(e) => { entregar(e.target.files); e.target.value = ""; }} data-teste={teste} />
<button type="button" class={pequeno ? "btn mini" : "solta"} class:sobre disabled={ocupado} onclick={() => campo.click()}
  ondragover={(e) => { e.preventDefault(); sobre = true; }} ondragleave={() => (sobre = false)} ondrop={(e) => { e.preventDefault(); sobre = false; entregar(e.dataTransfer.files); }}>
  <Icon nome="imagem" tamanho={pequeno ? 14 : 22} /><span>{texto}{#if dica}<small>{dica}</small>{/if}</span></button>

<style>
  .solta { width: 100%; box-sizing: border-box; display: flex; align-items: center; justify-content: center; gap: 14px; padding: 18px; border: 1.5px dashed var(--border-strong); border-radius: 13px; background: transparent; color: var(--text-primary); font: inherit; font-size: 14.5px; text-align: left; cursor: pointer; }
  .solta:hover, .sobre { border-color: var(--cor, var(--brand)); background: var(--surface-2); }
  .solta:disabled { opacity: 0.55; cursor: default; }
  small { display: block; color: var(--text-muted); font-size: 12.5px; }
</style>
