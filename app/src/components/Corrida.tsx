// Peças usadas tanto no Race Control quanto na TV.

import { useEffect, useMemo, useState } from "react";
import { get } from "../lib/api";
import { corLegivel, type Comunicado, type PontoMapa, type Previsao } from "../lib/corrida";

// letras do HUD do jogo: soft, medium, hard, intermediate, wet
const PNEU: Record<string, [string, string]> = {
  macio: ["S", "macio"],
  medio: ["M", "médio"],
  duro: ["H", "duro"],
  intermediario: ["I", "intermediário"],
  chuva: ["W", "chuva"],
};
export const nomePneu = (p: string) => PNEU[p]?.[1] ?? p;

export function Pneu({ tipo }: { tipo: string }) {
  if (!PNEU[tipo]) return <span className="muted">-</span>;
  return <span className={`pneu ${tipo}`} title={nomePneu(tipo)}>{PNEU[tipo][0]}</span>;
}

export function Faixa({ cor }: { cor?: string }) {
  return <span className="faixa" style={{ background: corLegivel(cor) }} />;
}

export function Clima({ previsao }: { previsao: Previsao[] }) {
  return (
    <div className="clima">
      {previsao.map((p, i) => (
        <div key={i} className={p.chuva >= 50 ? "molhado" : ""}>
          <span className="muted">{p.minutos === 0 ? "agora" : `+${p.minutos} min`}</span>
          <b>{p.clima}</b>
          <span className="muted">chuva {p.chuva}% · pista {p.pista_c}°</span>
        </div>
      ))}
    </div>
  );
}

export function Comunicados({ lista }: { lista: Comunicado[] }) {
  if (!lista.length) return <p className="muted">Nenhum comunicado nesta sessão.</p>;
  return (
    <>
      {lista.map((e) => (
        <div key={e.id} className={`comunicado ${e.severity}`}>
          <b>{e.headline}</b>
          <span className="muted">{e.body}</span>
        </div>
      ))}
    </>
  );
}

/** Posições ganhas ou perdidas no campeonato em relação a antes da corrida. */
export function Movimento({ pos, antes }: { pos: number; antes: number | null }) {
  if (antes == null || antes === pos) return <span className="mov muted">=</span>;
  const subiu = antes > pos;
  return <span className={`mov ${subiu ? "ov-ok" : "ov-fim"}`}>{subiu ? "▲" : "▼"}{Math.abs(antes - pos)}</span>;
}

const W = 800;
const PAD = 40;

/** Traçado aprendido da pista com os carros em cima. */
export function MapaPista({ trackId, carros, jogador }: { trackId: number; carros: PontoMapa[]; jogador: number }) {
  const [tracado, setTracado] = useState<[number, number][] | null>(null);
  useEffect(() => {
    let vivo = true;
    let t: ReturnType<typeof setTimeout>;
    setTracado(null);
    const buscar = () =>
      get<{ pontos: [number, number][] }>(`/api/tracks/${trackId}/map`)
        .then((r) => {
          if (vivo) setTracado(r.pontos);
        })
        // pista nova: o mapa nasce quando o jogador fecha uma volta limpa
        .catch(() => {
          if (vivo) t = setTimeout(buscar, 15000);
        });
    buscar();
    return () => {
      vivo = false;
      clearTimeout(t);
    };
  }, [trackId]);

  const g = useMemo(() => {
    if (!tracado?.length) return null;
    const xs = tracado.map((p) => p[0]);
    const zs = tracado.map((p) => p[1]);
    const minX = Math.min(...xs);
    const minZ = Math.min(...zs);
    const k = (W - PAD * 2) / Math.max(Math.max(...xs) - minX, 1);
    const h = (Math.max(...zs) - minZ) * k + PAD * 2;
    const px = (x: number) => PAD + (x - minX) * k;
    // Z cresce pro outro lado na tela
    const pz = (z: number) => h - PAD - (z - minZ) * k;
    return { h, px, pz, linha: tracado.map((p) => `${px(p[0]).toFixed(1)},${pz(p[1]).toFixed(1)}`).join(" ") };
  }, [tracado]);

  if (!g) return <p className="muted">O mapa desta pista aparece depois da sua primeira volta completa nela.</p>;
  // o jogador por último, pra nunca ficar embaixo de outro carro
  const ordem = [...carros].sort((a, b) => Number(a.idx === jogador) - Number(b.idx === jogador) || b.pos - a.pos);
  return (
    <svg className="mapa" viewBox={`0 0 ${W} ${g.h.toFixed(0)}`} role="img" aria-label="Posição dos carros na pista">
      <polygon points={g.linha} className="mapa-pista" />
      {ordem.map((c) => (
        <g key={c.idx} className="mapa-carro" style={{ transform: `translate(${g.px(c.x)}px, ${g.pz(c.z)}px)` }}>
          <title>{c.piloto}</title>
          <circle r={c.idx === jogador ? 13 : 10} fill={corLegivel(c.cor)} className={c.idx === jogador ? "eu" : ""} />
          <text y={4} textAnchor="middle">{c.pos}</text>
        </g>
      ))}
    </svg>
  );
}
