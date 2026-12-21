import type { AppCtx } from "../App";
import { useAutoFocus } from "../lib/nav";

function iniciais(nome: string) {
  return nome
    .split(" ")
    .filter(Boolean)
    .slice(0, 2)
    .map((p) => p[0]?.toUpperCase())
    .join("");
}

export default function Home({ ctx }: { ctx: AppCtx }) {
  const c = ctx.active;
  useAutoFocus(c?.id);

  const atalho = (tab: string) => () => (c ? ctx.go({ name: "career", tab }) : ctx.go({ name: "new" }));

  return (
    <>
      <section className="hero">
        <div className="eyebrow">Sua carreira na F1, contada pela telemetria</div>
        <h1 className="display hero-title">
          Pad<span>dock</span>
        </h1>
      </section>

      <div className="pills">
        <button className="pill" data-nav onClick={atalho("desafios")}>Desafios</button>
        <button className="pill" data-nav onClick={atalho("palpites")}>Palpites</button>
        <button className="pill" data-nav onClick={atalho("recordes")}>Recordes</button>
        <button className="pill" data-nav onClick={atalho("conquistas")}>Conquistas</button>
        <button className="pill" data-nav onClick={atalho("campeonato")}>Campeonato</button>
        <button className="pill" data-nav onClick={atalho("coletiva")}>Coletiva</button>
        <button className="pill" data-nav onClick={atalho("redes")}>Redes</button>
        <button className="pill" data-nav onClick={atalho("hall")}>Hall da fama</button>
      </div>

      <div className="tiles">
        <button
          className="tile primary"
          data-nav
          data-autofocus
          disabled={!c}
          onClick={() => c && ctx.go({ name: "career" })}
        >
          <div className="row" style={{ justifyContent: "space-between", position: "relative", zIndex: 1 }}>
            <span className={`badge ${c ? "" : "ghost"}`}>{c ? "CONTINUAR" : "SEM CARREIRA"}</span>
            {c && (
              <div className="kpis">
                <div className="kpi"><b>{c.stats.titulos}</b><span>Títulos</span></div>
                <div className="kpi"><b>{c.stats.vitorias}</b><span>Vitórias</span></div>
                <div className="kpi"><b>{c.stats.podios}</b><span>Pódios</span></div>
                <div className="kpi"><b>{c.stats.pontos}</b><span>Pontos</span></div>
              </div>
            )}
          </div>
          {c ? (
            <div className="driver-row">
              <div className="avatar" style={{ borderColor: c.team?.color }}>{iniciais(c.driver_name)}</div>
              <div>
                <div className="tile-title" style={{ fontSize: 52 }}>{c.driver_name}</div>
                <div className="tile-sub">
                  {c.team_name} · {c.season_year} ·{" "}
                  {c.finished
                    ? c.champion
                      ? "Campeão da temporada"
                      : "Temporada encerrada"
                    : `Etapa ${c.current_round}/${c.total_rounds} · próximo: ${c.next_round?.gp_name ?? "-"}`}
                </div>
              </div>
            </div>
          ) : (
            <div style={{ position: "relative", zIndex: 1 }}>
              <div className="tile-title">Nenhuma carreira ativa</div>
              <div className="tile-sub">Crie uma nova ou carregue um save.</div>
            </div>
          )}
        </button>

        <button className="tile" data-nav onClick={() => ctx.go({ name: "racecontrol" })}>
          <div className="ico">◉</div>
          <div>
            <div className="tile-title">Race Control</div>
            <div className="tile-sub">{ctx.live ? "Sessão ao vivo agora" : "Ao vivo, análise das corridas e modo TV"}</div>
          </div>
        </button>

        <button className="tile" data-nav onClick={() => ctx.go({ name: "new" })}>
          <div className="ico">＋</div>
          <div>
            <div className="tile-title">Nova carreira</div>
            <div className="tile-sub">Temporada 2025 ou 2026</div>
          </div>
        </button>

        <button className="tile" data-nav onClick={() => ctx.go({ name: "load" })}>
          <div className="ico">▤</div>
          <div>
            <div className="tile-title">Carregar carreira</div>
            <div className="tile-sub">Seus saves ou um arquivo .json</div>
          </div>
        </button>

        <button className="tile" data-nav onClick={() => ctx.go({ name: "settings" })}>
          <div className="ico">⚙</div>
          <div>
            <div className="tile-title">Configurações</div>
            <div className="tile-sub">Telemetria, overlay, volante</div>
          </div>
        </button>
      </div>
    </>
  );
}
