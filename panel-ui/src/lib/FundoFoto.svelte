<script>

  let { foto, sombra = true } = $props();
</script>

{#if foto?.src}<span class="fundo-foto" aria-hidden="true" data-teste="fundo-foto">
  <img src={foto.src} alt="" draggable="false" style:object-position="{foto.x}% {foto.y}%" style:transform="scale({foto.z})" style:transform-origin="{foto.x}% {foto.y}%" />
  {#if sombra}<i></i>{/if}</span>{/if}

<style>
  .fundo-foto { position: absolute !important; inset: 0; overflow: hidden; border-radius: inherit; }
  .fundo-foto ~ :global(*) { text-shadow: 0 1px 3px rgb(0 0 0 / 0.75); }
  img { width: 100%; height: 100%; object-fit: cover; display: block; }
  i { position: absolute; inset: 0; background: linear-gradient(90deg, rgb(0 0 0 / 0.78), rgb(0 0 0 / 0.52) 55%, rgb(0 0 0 / 0.18)); }
</style>
