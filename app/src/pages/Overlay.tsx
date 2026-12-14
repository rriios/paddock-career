import { useEffect, useState } from "react";
import { get, gap, type Overlay as OverlayData } from "../lib/api";

// Janela transparente por cima do jogo. Não recebe clique (o Rust liga
// ignore_cursor_events), entao e só leitura e atualiza sozinha.
export default function Overlay() {
  const [o, setO] = useState<OverlayData | null>(null);

  useEffect(() => {
    let vivo = true;
    const tick = async () => {
      try {
        const d = await get<OverlayData>("/api/career/overlay");
        if (vivo) setO(d);
      } catch {
        /* backend ainda subindo */
      }
    };
    tick();
    const t = setInterval(tick, 1000);
    return () => {
      vivo = false;
      clearInterval(t);
    };
  }, []);

  if (!o?.carreira) return null;
  const j = o.jogador;

  return (
    <div className="ov">
      <div className="ov-head">
        <div className="ov-pos">{j ? `P${j.pos}` : `#${o.carreira.numero}`}</div>
        <div>
          <div style={{ fontWeight: 800 }}>{o.etapa?.gp_name ?? "Temporada encerrada"}</div>
          <div className="muted" style={{ fontSize: 12 }}>
            {o.ao_vivo
              ? `${o.sessao ?? ""}${o.volta && o.total_voltas ? ` · volta ${o.volta}/${o.total_voltas}` : ""}`
              : `Etapa ${o.etapa?.round ?? "-"} · aguardando sessão`}
          </div>
        </div>
      </div>

      {o.safety_car && <div className="ov-toast" style={{ background: "#ffcc00" }}>{o.safety_car.toUpperCase()}</div>}

      {j && (
        <div style={{ marginBottom: 8 }}>
          <div className="ov-line"><span className="muted">Largou</span><b>P{j.grid_pos || "-"}</b></div>
          <div className="ov-line"><span className="muted">Gap p/ frente</span><b>{gap(j.gap_frente_ms)}</b></div>
          <div className="ov-line"><span className="muted">Pneu</span><b>{j.pneu} · {j.pneu_voltas} voltas</b></div>
          {j.punicao_s > 0 && <div className="ov-line"><span className="muted">Punição</span><b style={{ color: "var(--fail)" }}>+{j.punicao_s}s</b></div>}
        </div>
      )}

      <div className="eyebrow" style={{ fontSize: 10, margin: "6px 0 2px" }}>Desafios</div>
      {o.desafios.map((d, i) => {
        const estado = d.status !== "pending" ? d.status : d.ao_vivo === true ? "ok" : d.ao_vivo === false ? "fail" : "";
        return (
          <div key={i} className={`ov-ch ${estado}`}>
            <span className="s">{estado === "ok" ? "✓" : estado === "fail" ? "✕" : "•"}</span>
            <span>{d.title}</span>
          </div>
        );
      })}

      {o.palpite?.p1 && (
        <div className="muted" style={{ fontSize: 11, marginTop: 8 }}>
          Seu palpite: {[o.palpite.p1, o.palpite.p2, o.palpite.p3].filter(Boolean).join(" · ")}
        </div>
      )}

      {o.conquistas_novas.map((c) => (
        <div key={c} className="ov-toast">🏆 {c}</div>
      ))}
    </div>
  );
}
