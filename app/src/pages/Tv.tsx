// Modo TV: janela própria, em tela cheia na segunda tela. Só leitura.

import { useEffect } from "react";
import { native } from "../lib/native";
import { gapTorre, porTempo, useComunicados, useLive, type Live } from "../lib/corrida";
import { Comunicados, Faixa, MapaPista, Pneu } from "../components/Corrida";

export default function Tv() {
  const d = useLive();
  useEffect(() => {
    const tecla = (e: KeyboardEvent) => e.key === "Escape" && native.closeTv();
    window.addEventListener("keydown", tecla);
    return () => window.removeEventListener("keydown", tecla);
  }, []);
  return (
    <div className="tv">
      {d?.ativo ? (
        <Transmissao d={d} />
      ) : (
        <div className="tv-espera">
          <div className="display">Pad<span>dock</span> TV</div>
          <p className="muted">A transmissão começa quando você entrar numa sessão no F1 25.</p>
        </div>
      )}
      <button className="tv-fechar" onClick={() => native.closeTv()}>Fechar TV (Esc)</button>
    </div>
  );
}

function Transmissao({ d }: { d: Live }) {
  const eventos = useComunicados(d.session_uid, 5);
  const tempo = porTempo(d.categoria);
  return (
    <>
      <header className="tv-topo">
        <b className="tv-pista">{d.pista}</b>
        <span className="tv-sessao">{d.sessao}</span>
        {d.safety_car && <span className="rc-sc">{d.safety_car} na pista</span>}
        <div className="spacer" />
        {(d.previsao ?? []).slice(0, 3).map((p, i) => (
          <span key={i} className="tv-clima">
            {p.minutos === 0 ? "agora" : `+${p.minutos} min`} <b>{p.clima}</b> <span className={p.chuva >= 50 ? "chuva" : ""}>{p.chuva}%</span>
          </span>
        ))}
        {!tempo && <b className="tv-volta">{d.volta ?? "-"}{d.total_voltas ? `/${d.total_voltas}` : ""}</b>}
      </header>
      <main className="tv-corpo">
        <div className="tv-torre" style={{ gridTemplateRows: `repeat(${Math.max(d.torre.length, 20)}, 1fr)` }}>
          {d.torre.map((c, i) => (
            <div key={c.idx} className={`tv-linha ${c.idx === d.player_idx ? "eu" : ""}`}>
              <b className="tv-pos">{tempo ? i + 1 : c.pos}</b>
              <Faixa cor={c.cor} />
              <span className="tv-nome">
                {c.piloto}
                {c.punicao_s > 0 && <em>+{c.punicao_s}s</em>}
              </span>
              <span>{c.pit ? <b className="ov-ok">BOX</b> : <Pneu tipo={c.pneu} />}</span>
              <span className="tv-gap">{gapTorre(c, i, d.torre, d.categoria)}</span>
            </div>
          ))}
        </div>
        <div className="tv-lado">
          <div className="tv-mapa"><MapaPista trackId={d.track_id} carros={d.mapa} jogador={d.player_idx} /></div>
          <div className="tv-direcao">
            <h2 className="section">Direção de prova</h2>
            <Comunicados lista={eventos} />
          </div>
        </div>
      </main>
    </>
  );
}
