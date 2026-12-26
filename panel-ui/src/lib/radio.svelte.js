
import { api } from "./api.svelte.js";

export const radio = $state({ ligado: false, ligando: false, ocupado: false, erro: "", estado: "", status: null, sessoes: null,
  pendente: false });

export async function atualizar() {
  try {
    const r = await api("radio_estado");
    radio.ligado = r.ligado;
    if (!r.ligado) radio.pendente = false;
    radio.status = r.status || null;
    radio.sessoes = r.sessoes ?? null;

    if (radio.ligando && !r.ligando) radio.ocupado = false;
    radio.ligando = !!r.ligando;
    if (radio.ligando) radio.ocupado = true;
  } catch {

  }
}

export async function ligar() {
  radio.ocupado = true;
  radio.erro = "";
  const r = await api("radio_ligar");
  radio.ligado = r.ligado;
  radio.erro = r.erro || "";
  radio.ligando = !!r.ligando;
  radio.ocupado = radio.ligando;
}

export async function desligar() {
  radio.ocupado = true;
  const r = await api("radio_desligar");
  radio.ligado = r.ligado;
  radio.ocupado = false;
}

let timer = null;
export function vigiar() {
  if (timer) return;
  atualizar();
  timer = setInterval(atualizar, 1000);
}
