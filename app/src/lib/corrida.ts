// Tipos e contas das telas de corrida (Race Control e TV).

import { useEffect, useState } from "react";
import { get, lapTime } from "./api";

export interface CarroLive {
  idx: number;
  pos: number;
  grid_pos: number;
  piloto: string;
  equipe: string;
  cor?: string;
  numero: number | null;
  volta: number;
  ultima_volta_ms: number;
  melhor_volta_ms: number;
  gap_lider_ms: number;
  gap_frente_ms: number;
  pit: number;
  paradas: number;
  punicao_s: number;
  pneu: string;
  pneu_voltas: number;
  pneu_desgaste: number;
  dano_asa: number;
  dano_motor: number;
  status: string;
}

export interface PontoMapa {
  idx: number;
  pos: number;
  x: number;
  z: number;
  piloto: string;
  equipe: string;
  cor?: string;
}

export interface Previsao {
  minutos: number;
  clima: string;
  chuva: number;
  pista_c: number;
  ar_c: number;
}

export interface Live {
  ativo: boolean;
  session_uid: string;
  track_id: number;
  pista: string;
  sessao: string;
  categoria: string;
  player_idx: number;
  volta: number | null;
  total_voltas: number;
  safety_car: string;
  previsao: Previsao[];
  torre: CarroLive[];
  mapa: PontoMapa[];
}

export interface Comunicado {
  id: number;
  lap: number | null;
  code: string;
  headline: string;
  body: string;
  severity: "info" | "aviso" | "grave" | "bom";
}

/** Retrato da sessão, lido a cada segundo. null = ainda não respondeu. */
export function useLive(): Live | { ativo: false } | null {
  const [d, setD] = useState<Live | { ativo: false } | null>(null);
  useEffect(() => {
    let vivo = true;
    const tick = () =>
      get<Live>("/api/live")
        .then((r) => vivo && setD(r))
        .catch(() => vivo && setD({ ativo: false }));
    tick();
    const t = setInterval(tick, 1000);
    return () => {
      vivo = false;
      clearInterval(t);
    };
  }, []);
  return d;
}

/** Direção de prova da sessão atual, do mais novo pro mais velho. */
export function useComunicados(uid: string | undefined, limite: number): Comunicado[] {
  const [l, setL] = useState<Comunicado[]>([]);
  useEffect(() => {
    setL([]);
    if (!uid) return;
    let vivo = true;
    const tick = () =>
      get<Comunicado[]>(`/api/feed?limit=${limite}&session_uid=${uid}`)
        .then((r) => vivo && setL(r))
        .catch(() => {});
    tick();
    const t = setInterval(tick, 2000);
    return () => {
      vivo = false;
      clearInterval(t);
    };
  }, [uid, limite]);
  return l;
}

/** Na corrida o gap é pro líder; fora dela, a diferença pra melhor volta. */
export const porTempo = (categoria: string) => categoria !== "corrida" && categoria !== "sprint";

export function gapTorre(c: CarroLive, i: number, torre: CarroLive[], categoria: string): string {
  if (porTempo(categoria)) {
    if (!c.melhor_volta_ms) return "sem tempo";
    const melhor = Math.min(...torre.map((x) => x.melhor_volta_ms || Infinity));
    if (c.melhor_volta_ms === melhor) return lapTime(c.melhor_volta_ms);
    return `+${((c.melhor_volta_ms - melhor) / 1000).toFixed(3)}`;
  }
  if (c.status !== "ativo" && c.status !== "terminou") return "fora";
  if (i === 0) return "líder";
  if (!c.gap_lider_ms) return "-";
  if (c.gap_lider_ms >= 60000) return `+${lapTime(c.gap_lider_ms)}`;
  return `+${(c.gap_lider_ms / 1000).toFixed(3)}`;
}

/** Cor da equipe clareada o bastante pra aparecer no fundo escuro. */
export function corLegivel(hex: string | undefined): string {
  const m = /^#([0-9a-f]{6})$/i.exec(hex ?? "");
  if (!m) return "#8a8f98";
  let [r, g, b] = [0, 2, 4].map((i) => parseInt(m[1].slice(i, i + 2), 16));
  const luz = () => (0.2126 * r + 0.7152 * g + 0.0722 * b) / 255;
  for (let i = 0; i < 12 && luz() < 0.34; i++) [r, g, b] = [r, g, b].map((v) => Math.round(v + (255 - v) * 0.12));
  return `rgb(${r}, ${g}, ${b})`;
}

export const sobrenome = (nome: string) => nome.trim().split(" ").slice(-1)[0];
