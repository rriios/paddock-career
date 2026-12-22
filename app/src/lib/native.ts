// Ponte com o lado nativo (Tauri). Fora do Tauri (vite no navegador) vira no-op,
// pra dar pra desenvolver a interface sem compilar o app.

import { invoke } from "@tauri-apps/api/core";
import { listen, type UnlistenFn } from "@tauri-apps/api/event";

export const isTauri = () => typeof window !== "undefined" && "__TAURI_INTERNALS__" in window;

async function call<T>(cmd: string, args?: Record<string, unknown>): Promise<T | null> {
  if (!isTauri()) return null;
  return invoke<T>(cmd, args);
}

export interface MonitorInfo {
  nome: string;
  largura: number;
  altura: number;
  principal: boolean;
}

export const native = {
  setOverlayEnabled: (enabled: boolean) => call<void>("set_overlay_enabled", { enabled }),
  toggleOverlay: () => call<boolean>("toggle_overlay"),
  gameRunning: () => call<boolean>("game_running"),
  saveTextFile: (defaultName: string, contents: string) =>
    call<string | null>("save_text_file", { defaultName, contents }),
  openTextFile: () => call<string | null>("open_text_file"),
  openUrl: (url: string) =>
    isTauri() ? call<void>("open_url", { url }) : Promise.resolve(void window.open(url, "_blank")),
  listMonitors: () => call<MonitorInfo[]>("list_monitors"),
  openTv: (monitor: string | null) =>
    isTauri() ? call<void>("open_tv", { monitor }) : Promise.resolve(void window.open("#/tv", "_blank")),
  closeTv: () => call<void>("close_tv"),
  dataDir: () => call<string>("data_dir_cmd"),
  quit: () => call<void>("quit_app"),
};

export function onGameStatus(cb: (running: boolean) => void): () => void {
  if (!isTauri()) return () => {};
  let un: UnlistenFn | null = null;
  let vivo = true;
  listen<boolean>("game-status", (e) => cb(e.payload)).then((u) => {
    if (vivo) un = u;
    else u();
  });
  return () => {
    vivo = false;
    un?.();
  };
}

/** Salva um texto em arquivo. Devolve o caminho, ou null se a pessoa cancelou. */
export async function salvarTexto(nome: string, texto: string): Promise<string | null> {
  if (isTauri()) return native.saveTextFile(nome, texto);
  const a = document.createElement("a");
  a.href = URL.createObjectURL(new Blob([texto], { type: "text/plain" }));
  a.download = nome;
  a.click();
  return nome;
}
