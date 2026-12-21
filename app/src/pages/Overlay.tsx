import { useEffect, useState } from "react";
import { Movimento } from "../components/Corrida";
import { sobrenome } from "../lib/corrida";
import { get, gap, type Engenheiro, type Overlay as OverlayData } from "../lib/api";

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
  const eng = o.ao_vivo ? o.engenheiro : null;
  // página sem dado agora cai na próxima que tem
  const camp = o.ao_vivo ? o.campeonato : null;
  const paginas = ["corrida", ...(eng ? ["estrategia"] : []), ...(camp ? ["campeonato"] : [])];
  const pagina = paginas.includes(o.pagina) ? o.pagina : "corrida";
  const estrategia = pagina === "estrategia";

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
      {eng && <AlertaCombustivel eng={eng} />}

      {estrategia ? (
        <Estrategia eng={eng!} volta={o.volta} />
      ) : pagina === "campeonato" ? (
        <Campeonato c={camp!} />
      ) : (
        <>
      {j && (
        <div style={{ marginBottom: 8 }}>
          <div className="ov-line"><span className="muted">Largou</span><b>P{j.grid_pos || "-"}</b></div>
          <div className="ov-line"><span className="muted">Gap p/ frente</span><b>{gap(j.gap_frente_ms)}</b></div>
          <div className="ov-line"><span className="muted">Pneu</span><b>{j.pneu} · {j.pneu_voltas} voltas</b></div>
          {eng && eng.pneu.estado !== "medindo" && (
            <div className="ov-line">
              <span className="muted">Pneu até {eng.pneu.limite}%</span>
              <b className={`ov-${eng.pneu.estado}`}>{eng.pneu.estado === "fim" ? "no limite" : `volta ${eng.pneu.volta_limite}`}</b>
            </div>
          )}
          {j.punicao_s > 0 && <div className="ov-line"><span className="muted">Punição</span><b style={{ color: "var(--fail)" }}>+{j.punicao_s}s</b></div>}
          {camp && (
            <div className="ov-line">
              <span className="muted">Campeonato agora</span>
              <b>P{camp.pos} <Movimento pos={camp.pos} antes={camp.pos_antes} /></b>
            </div>
          )}
          {o.rival?.pos != null && (
            <div className="ov-line">
              <span className="muted">Rival · {o.rival.piloto.split(" ").slice(-1)[0]}</span>
              <b className={o.rival.pos > j.pos ? "ov-ok" : "ov-atencao"}>
                P{o.rival.pos}
                {o.rival.diferenca_ms != null && ` · ${o.rival.diferenca_ms >= 0 ? "+" : "-"}${(Math.abs(o.rival.diferenca_ms) / 1000).toFixed(1)}s`}
              </b>
            </div>
          )}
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

        </>
      )}

      {paginas.length > 1 && (
        <div className="ov-dots">
          {paginas.map((p) => <span key={p} className={p === pagina ? "on" : ""} />)}
        </div>
      )}

      {pagina === "corrida" && o.palpite?.p1 && (
        <div className="muted" style={{ fontSize: 11, marginTop: 8 }}>
          Seu palpite: {[o.palpite.p1, o.palpite.p2, o.palpite.p3].filter(Boolean).join(" · ")}
        </div>
      )}

      {o.conquistas_novas.map((c) => (
        <div key={c} className="ov-toast">🏆 {c}</div>
      ))}
      {o.noticias_urgentes?.map((n) => (
        <div key={n} className="ov-toast urgente">URGENTE · {n}</div>
      ))}
    </div>
  );
}

// Página 3: o campeonato se a corrida acabasse com as posições de agora.
function Campeonato({ c }: { c: NonNullable<OverlayData["campeonato"]> }) {
  return (
    <div style={{ marginBottom: 8 }}>
      <div className="eyebrow" style={{ fontSize: 10, margin: "6px 0 2px" }}>Se acabasse agora</div>
      {c.perto.map((p) => (
        <div key={p.piloto} className="ov-line">
          <span className={p.jogador ? "" : "muted"}>P{p.pos} {sobrenome(p.piloto)} <Movimento pos={p.pos} antes={p.pos_antes} /></span>
          <b>{p.pontos}{p.ganho ? <span className="ov-ok"> +{p.ganho}</span> : null}</b>
        </div>
      ))}
    </div>
  );
}

// Página 2: o que o engenheiro mede volta a volta.
function Estrategia({ eng, volta }: { eng: Engenheiro; volta: number | null }) {
  const p = eng.pneu;
  const c = eng.combustivel;
  const medindo = <b className="muted">medindo…</b>;
  return (
    <div style={{ marginBottom: 8 }}>
      <div className="eyebrow" style={{ fontSize: 10, margin: "6px 0 2px" }}>Pneu</div>
      <div className="ov-line"><span className="muted">Desgaste</span><b>{p.desgaste != null ? `${Math.round(p.desgaste)}%` : "-"}</b></div>
      <div className="ov-line"><span className="muted">Por volta</span>{p.por_volta != null ? <b>{p.por_volta.toFixed(1)}%</b> : medindo}</div>
      <div className="ov-line">
        <span className="muted">Chega a {p.limite}%</span>
        {p.estado === "medindo" ? medindo : (
          <b className={`ov-${p.estado}`}>
            {p.estado === "fim" ? "agora" : `volta ${p.volta_limite} (${p.voltas_ate_limite} v)`}
          </b>
        )}
      </div>

      {eng.janela_pit && (
        <>
          <div className="eyebrow" style={{ fontSize: 10, margin: "8px 0 2px" }}>Janela de pit do jogo</div>
          <div className="ov-line">
            <span className="muted">Ideal · última</span>
            <b>
              {eng.janela_pit.ideal ?? "-"} · {eng.janela_pit.ultima ?? "-"}
              {volta && eng.janela_pit.ultima && volta > eng.janela_pit.ultima ? " (passou)" : ""}
            </b>
          </div>
        </>
      )}

      {c && (
        <>
          <div className="eyebrow" style={{ fontSize: 10, margin: "8px 0 2px" }}>Combustível</div>
          <div className="ov-line"><span className="muted">Consumo</span>{c.por_volta != null ? <b>{c.por_volta.toFixed(2)} kg/volta</b> : medindo}</div>
          <div className="ov-line"><span className="muted">Dá para</span>{c.voltas_no_tanque != null ? <b>{c.voltas_no_tanque} de {c.voltas_faltando} voltas</b> : medindo}</div>
          {c.sobra_voltas != null && (
            <div className="ov-line">
              <span className="muted">{c.sobra_voltas < 0 ? "Falta" : "Sobra"}</span>
              <b className={`ov-${c.estado}`}>{Math.abs(c.sobra_voltas).toFixed(1)} volta</b>
            </div>
          )}
          {c.estado === "falta" && c.alvo_por_volta != null && (
            <div className="ov-line"><span className="muted">Meta de consumo</span><b className="ov-falta">{c.alvo_por_volta.toFixed(2)} kg/volta</b></div>
          )}
        </>
      )}
    </div>
  );
}

// Aviso que aparece em qualquer página quando o combustível não fecha a corrida.
function AlertaCombustivel({ eng }: { eng: Engenheiro }) {
  const c = eng.combustivel;
  if (!c || (c.estado !== "falta" && c.estado !== "apertado") || c.sobra_voltas == null) return null;
  const falta = c.estado === "falta";
  return (
    <div className="ov-toast" style={{ background: falta ? "var(--fail)" : "#ffcc00", marginTop: 0, marginBottom: 8 }}>
      {falta
        ? `Combustível: falta ${Math.abs(c.sobra_voltas).toFixed(1)} volta. Economize até ${c.alvo_por_volta?.toFixed(2)} kg/volta`
        : `Combustível apertado: sobra ${c.sobra_voltas.toFixed(1)} volta`}
    </div>
  );
}
