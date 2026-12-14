import { useEffect, useState } from "react";
import type { AppCtx } from "../App";
import {
  get,
  post,
  put,
  lapTime,
  type Achievement,
  type Briefing,
  type Challenge,
  type Prediction,
  type Records,
  type Round,
  type Standings,
} from "../lib/api";
import { useAutoFocus } from "../lib/nav";

const TABS = [
  ["visao", "Visão geral"],
  ["briefing", "Briefing"],
  ["calendario", "Calendário"],
  ["campeonato", "Campeonato"],
  ["desafios", "Desafios"],
  ["palpites", "Palpites"],
  ["recordes", "Recordes"],
  ["conquistas", "Conquistas"],
] as const;

export default function CareerPage({ ctx, tab: tabInicial }: { ctx: AppCtx; tab?: string }) {
  const [tab, setTab] = useState(tabInicial ?? "visao");
  const c = ctx.active;
  useAutoFocus(tab);
  if (!c) return <p className="muted">Nenhuma carreira ativa.</p>;

  return (
    <>
      <div className="career-head">
        <div className="number-plate" style={{ WebkitTextStrokeColor: c.team?.color }}>{c.driver_number}</div>
        <div>
          <div className="eyebrow">
            {c.team_name} · Temporada {c.season_year}
          </div>
          <h1 className="display" style={{ fontSize: 64 }}>{c.driver_name}</h1>
        </div>
        <div className="spacer" />
        <div className="kpis">
          <div className="kpi"><b>{c.stats.pontos}</b><span>Pontos</span></div>
          <div className="kpi"><b>{c.stats.vitorias}</b><span>Vitórias</span></div>
          <div className="kpi"><b>{c.stats.podios}</b><span>Pódios</span></div>
          <div className="kpi"><b>{c.stats.poles}</b><span>Poles</span></div>
          <div className="kpi"><b>{c.stats.nivel}</b><span>Nível</span></div>
        </div>
      </div>

      <div className="tabs">
        {TABS.map(([id, nome]) => (
          <button
            key={id}
            data-nav
            data-autofocus={id === tab ? true : undefined}
            className={`tab ${id === tab ? "active" : ""}`}
            onClick={() => setTab(id)}
          >
            {nome}
          </button>
        ))}
      </div>

      {tab === "visao" && <Visao ctx={ctx} />}
      {tab === "briefing" && <BriefingTab ctx={ctx} />}
      {tab === "calendario" && <Calendario ctx={ctx} />}
      {tab === "campeonato" && <Campeonato ctx={ctx} />}
      {tab === "desafios" && <Desafios ctx={ctx} />}
      {tab === "palpites" && <Palpites ctx={ctx} />}
      {tab === "recordes" && <Recordes ctx={ctx} />}
      {tab === "conquistas" && <Conquistas ctx={ctx} />}
    </>
  );
}

// ---------------------------------------------------------------- visao geral

function Visao({ ctx }: { ctx: AppCtx }) {
  const c = ctx.active!;
  const [desafios, setDesafios] = useState<Challenge[]>([]);
  const [tabela, setTabela] = useState<Standings | null>(null);
  const [manual, setManual] = useState(false);
  const [erro, setErro] = useState<string | null>(null);

  useEffect(() => {
    get<Challenge[]>(`/api/careers/${c.id}/rounds/${c.current_round}/challenges`).then(setDesafios);
    get<Standings>(`/api/careers/${c.id}/standings`).then(setTabela);
  }, [c.id, c.current_round, c.updated_at]);

  const pular = async () => {
    setErro(null);
    try {
      await post(`/api/careers/${c.id}/rounds/${c.current_round}/skip`);
      await ctx.refresh();
    } catch (e) {
      setErro((e as Error).message);
    }
  };

  const próxima = async () => {
    try {
      await post(`/api/careers/${c.id}/next-season`);
      await ctx.refresh();
      ctx.toast("Nova temporada iniciada");
    } catch (e) {
      setErro((e as Error).message);
    }
  };

  const eu = tabela?.pilotos.find((p) => p.jogador);

  return (
    <div className="grid-2" style={{ gridTemplateColumns: "1.3fr 1fr" }}>
      <div>
        {c.finished ? (
          <div className="panel">
            <div className="eyebrow">Temporada encerrada</div>
            <h2 className="display" style={{ fontSize: 56, margin: "6px 0" }}>
              {c.champion ? "Campeão do mundo" : `P${eu?.pos ?? "-"} no campeonato`}
            </h2>
            <p className="muted">{c.stats.pontos} pontos, {c.stats.vitorias} vitórias, {c.stats.podios} pódios.</p>
            {c.season_year < 2026 && (
              <button className="btn primary" data-nav onClick={próxima}>Seguir para 2026</button>
            )}
          </div>
        ) : (
          <div className="panel">
            <div className="eyebrow">Etapa {c.current_round} de {c.total_rounds}</div>
            <h2 className="display" style={{ fontSize: 56, margin: "6px 0" }}>{c.next_round?.gp_name}</h2>
            {c.next_round?.has_sprint ? <span className="tag sprint">fim de semana com sprint</span> : null}
            <p className="muted" style={{ lineHeight: 1.6 }}>
              Jogue o fim de semana no F1 25 com a captura ligada. Quali, sprint e corrida entram aqui sozinhos e a
              etapa fecha quando a corrida termina. Etapa simulada pelo jogo ou sem telemetria? Lance o resultado a
              mão ou pule.
            </p>
            <div className="row">
              <button className="btn" data-nav onClick={() => setManual((v) => !v)}>Lançar resultado</button>
              <button className="btn" data-nav onClick={pular}>Pular etapa</button>
            </div>
            {manual && <ManualForm ctx={ctx} onDone={() => setManual(false)} />}
            {erro && <p className="error">{erro}</p>}
          </div>
        )}

        <h2 className="section">Desafios da etapa</h2>
        {desafios.map((d) => <ChallengeRow key={d.id} d={d} />)}
      </div>

      <div className="panel">
        <h2 className="section" style={{ marginTop: 0 }}>Campeonato</h2>
        <MiniTabela tabela={tabela} />
        <div className="stat-cards" style={{ marginTop: 16 }}>
          <div className="stat-card"><b>{c.stats.xp}</b><span>XP de desafios</span></div>
          <div className="stat-card"><b>{c.stats.voltas_rapidas}</b><span>Voltas rápidas</span></div>
          <div className="stat-card"><b>{c.stats.abandonos}</b><span>Abandonos</span></div>
        </div>
      </div>
    </div>
  );
}

function ManualForm({ ctx, onDone }: { ctx: AppCtx; onDone: () => void }) {
  const c = ctx.active!;
  const [pos, setPos] = useState(10);
  const [grid, setGrid] = useState(10);
  const [vr, setVr] = useState(false);
  const [dnf, setDnf] = useState(false);
  const [erro, setErro] = useState<string | null>(null);

  const enviar = async () => {
    try {
      await post(`/api/careers/${c.id}/rounds/${c.current_round}/manual`, {
        position: pos,
        grid,
        fastest_lap: vr,
        dnf,
      });
      await ctx.refresh();
      onDone();
    } catch (e) {
      setErro((e as Error).message);
    }
  };

  return (
    <div style={{ marginTop: 16 }}>
      <div className="grid-2">
        <div className="field">
          <label>Chegada</label>
          <input className="input" data-nav type="number" min={1} max={22} value={pos} onChange={(e) => setPos(+e.target.value)} />
        </div>
        <div className="field">
          <label>Largada</label>
          <input className="input" data-nav type="number" min={1} max={22} value={grid} onChange={(e) => setGrid(+e.target.value)} />
        </div>
      </div>
      <div className="row">
        <button className={`btn ${vr ? "primary" : ""}`} data-nav onClick={() => setVr(!vr)}>Volta mais rápida</button>
        <button className={`btn ${dnf ? "primary" : ""}`} data-nav onClick={() => setDnf(!dnf)}>Abandonou</button>
        <button className="btn primary" data-nav onClick={enviar}>Salvar resultado</button>
      </div>
      {erro && <p className="error">{erro}</p>}
      <p className="muted" style={{ fontSize: 12 }}>Resultado manual conta pros seus numeros e desafios, mas não gera a tabela dos outros pilotos.</p>
    </div>
  );
}

function ChallengeRow({ d }: { d: Challenge }) {
  return (
    <div className={`challenge ${d.status}`}>
      <div className="st">{d.status === "ok" ? "✓" : d.status === "fail" ? "✕" : ""}</div>
      <div>
        <b>{d.title}</b>
        <div className="muted" style={{ fontSize: 12 }}>Etapa {d.round}</div>
      </div>
      <div className="xp">+{d.xp} XP</div>
    </div>
  );
}

function MiniTabela({ tabela, completa }: { tabela: Standings | null; completa?: boolean }) {
  if (!tabela) return null;
  if (!tabela.pilotos.length) return <p className="muted">A tabela aparece depois da primeira corrida com telemetria.</p>;
  const linhas = completa ? tabela.pilotos : tabela.pilotos.slice(0, 10);
  const eu = tabela.pilotos.find((p) => p.jogador);
  if (!completa && eu && !linhas.includes(eu)) linhas.push(eu);
  return (
    <table className="tbl">
      <thead>
        <tr><th>Pos</th><th>Piloto</th><th>Equipe</th><th>V</th><th>Pod</th><th>Pts</th></tr>
      </thead>
      <tbody>
        {linhas.map((p) => (
          <tr key={p.piloto} className={p.jogador ? "me" : ""}>
            <td className="num">{p.pos}</td>
            <td>{p.piloto}</td>
            <td className="muted">{p.equipe}</td>
            <td>{p.vitorias}</td>
            <td>{p.podios}</td>
            <td className="num">{p.pontos}</td>
          </tr>
        ))}
      </tbody>
    </table>
  );
}

// ---------------------------------------------------------------- briefing

function fmtPos(r?: { posicao: number; dnf: boolean }) {
  if (!r) return "-";
  return r.dnf ? "DNF" : `P${r.posicao}`;
}

function BriefingTab({ ctx }: { ctx: AppCtx }) {
  const c = ctx.active!;
  const [b, setB] = useState<Briefing | null>(null);
  useEffect(() => {
    let vivo = true;
    const carregar = () =>
      get<Briefing>(`/api/careers/${c.id}/briefing`).then((d) => vivo && setB(d)).catch(() => {});
    carregar();
    // a previsão do tempo só chega com o jogo na pista: atualiza enquanto a aba estiver aberta
    const t = setInterval(carregar, 5000);
    return () => {
      vivo = false;
      clearInterval(t);
    };
  }, [c.id, c.updated_at]);

  if (!b) return null;
  if (!b.etapa) return <p className="muted">Temporada encerrada. O briefing volta na próxima etapa.</p>;
  const camp = b.campeonato;

  return (
    <div className="grid-2" style={{ gridTemplateColumns: "1.2fr 1fr" }}>
      <div>
        <div className="panel">
          <div className="eyebrow">Etapa {b.etapa.round} · briefing</div>
          <h2 className="display" style={{ fontSize: 48, margin: "6px 0" }}>{b.etapa.gp_name}</h2>
          {b.etapa.has_sprint ? <span className="tag sprint">fim de semana com sprint</span> : null}
          <div className="stat-cards" style={{ marginTop: 14 }}>
            <div className="stat-card"><b>P{b.meta_posicao}</b><span>Meta da equipe</span></div>
            <div className="stat-card"><b>{lapTime(b.melhor_volta_ms)}</b><span>Sua melhor volta aqui</span></div>
            {b.clima?.dificuldade_ia ? (
              <div className="stat-card"><b>{b.clima.dificuldade_ia}</b><span>Dificuldade da IA</span></div>
            ) : null}
          </div>
        </div>

        <h2 className="section">Previsão do tempo</h2>
        {b.clima?.previsao.length ? (
          <table className="tbl">
            <thead><tr><th>Em</th><th>Clima</th><th>Chuva</th><th>Pista</th><th>Ar</th></tr></thead>
            <tbody>
              {b.clima.previsao.map((f) => (
                <tr key={f.minutos}>
                  <td className="num">{f.minutos ? `+${f.minutos} min` : "agora"}</td>
                  <td>{f.clima}</td>
                  <td className="num">{f.chuva}%</td>
                  <td className="num">{f.pista_c}°C</td>
                  <td className="num">{f.ar_c}°C</td>
                </tr>
              ))}
            </tbody>
          </table>
        ) : (
          <p className="muted">
            O jogo só manda a previsão quando você entra numa sessão dessa pista. Abra o treino ou a quali e ela
            aparece aqui sozinha.
          </p>
        )}

        <h2 className="section">Desafios da etapa</h2>
        {b.desafios?.map((d) => <ChallengeRow key={d.id} d={d} />)}
      </div>

      <div>
        <div className="panel">
          <h2 className="section" style={{ marginTop: 0 }}>Campeonato</h2>
          {camp ? (
            <table className="tbl">
              <tbody>
                {camp.frente && (
                  <tr><td className="muted">À frente</td><td>{camp.frente.piloto}</td><td className="num">+{camp.frente.diferenca} pts</td></tr>
                )}
                <tr className="me"><td className="num">P{camp.pos}</td><td>Você</td><td className="num">{camp.pontos} pts</td></tr>
                {camp.atras && (
                  <tr><td className="muted">Atrás</td><td>{camp.atras.piloto}</td><td className="num">{camp.atras.diferenca} pts</td></tr>
                )}
              </tbody>
            </table>
          ) : (
            <p className="muted">A tabela aparece depois da primeira corrida com telemetria.</p>
          )}

          <h2 className="section">Seu histórico aqui</h2>
          {b.historico?.length ? (
            <table className="tbl">
              <thead><tr><th>Ano</th><th>Quali</th><th>Sprint</th><th>Corrida</th></tr></thead>
              <tbody>
                {b.historico.map((h) => (
                  <tr key={h.ano}>
                    <td className="num">{h.ano}</td>
                    <td>{fmtPos(h.quali)}</td>
                    <td>{fmtPos(h.sprint)}</td>
                    <td>{fmtPos(h.corrida)}{h.corrida?.grid ? <span className="muted"> de P{h.corrida.grid}</span> : null}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          ) : (
            <p className="muted">Primeira vez nessa pista na carreira.</p>
          )}

          {b.estrategia_anterior && (
            <>
              <h2 className="section">Sua última estratégia aqui</h2>
              <p>
                {b.estrategia_anterior.stints
                  .map((s) => `${s.pneu}${s.ate_volta ? ` até a volta ${s.ate_volta}` : ""}`)
                  .join(" → ")}
                <span className="muted"> ({b.estrategia_anterior.voltas} voltas)</span>
              </p>
            </>
          )}

          <h2 className="section">Seu palpite</h2>
          {b.palpite?.p1 ? (
            <p>
              Pódio: {[b.palpite.p1, b.palpite.p2, b.palpite.p3].filter(Boolean).join(", ")}
              {b.palpite.pole && <><br />Pole: {b.palpite.pole}</>}
            </p>
          ) : (
            <p className="muted">Sem palpite ainda. Faça na aba Palpites antes da quali.</p>
          )}
        </div>
      </div>
    </div>
  );
}

// ---------------------------------------------------------------- calendário

function Calendario({ ctx }: { ctx: AppCtx }) {
  const c = ctx.active!;
  const [rounds, setRounds] = useState<Round[]>([]);
  useEffect(() => {
    get<Round[]>(`/api/careers/${c.id}/calendar`).then(setRounds);
  }, [c.id, c.updated_at]);

  return (
    <div>
      {rounds.map((r) => {
        const corrida = r.results?.corrida;
        const sprint = r.results?.sprint;
        const quali = r.results?.quali;
        const atual = r.round === c.current_round && !c.finished;
        return (
          <div key={r.round} className={`round-card ${atual ? "current" : ""} ${r.status}`} data-nav tabIndex={0}>
            <div className="round-n">{String(r.round).padStart(2, "0")}</div>
            <div>
              <b>{r.gp_name}</b>
              {r.has_sprint ? <span className="tag sprint">sprint</span> : null}
              {atual && <span className="tag">próxima</span>}
              {r.status === "skipped" && <span className="tag">pulada</span>}
              <div className="muted" style={{ fontSize: 12, marginTop: 4 }}>
                {quali && `Quali P${quali.position} · `}
                {sprint && `Sprint P${sprint.position} (${sprint.points} pts) · `}
                {corrida &&
                  (corrida.dnf
                    ? "Corrida: abandono"
                    : `Corrida P${corrida.position} de P${corrida.grid ?? "-"} · ${corrida.points} pts${corrida.fastest_lap ? " · volta rápida" : ""}`)}
                {corrida?.source === "manual" && " · lançado a mão"}
              </div>
            </div>
            <div className="round-n" style={{ fontSize: 34, color: corrida && !corrida.dnf && corrida.position! <= 3 ? "var(--accent-2)" : undefined }}>
              {corrida ? (corrida.dnf ? "DNF" : `P${corrida.position}`) : ""}
            </div>
          </div>
        );
      })}
    </div>
  );
}

// ---------------------------------------------------------------- campeonato

function Campeonato({ ctx }: { ctx: AppCtx }) {
  const c = ctx.active!;
  const [t, setT] = useState<Standings | null>(null);
  useEffect(() => {
    get<Standings>(`/api/careers/${c.id}/standings`).then(setT);
  }, [c.id, c.updated_at]);
  return (
    <div className="grid-2" style={{ gridTemplateColumns: "1.5fr 1fr" }}>
      <div className="panel">
        <h2 className="section" style={{ marginTop: 0 }}>Pilotos</h2>
        <MiniTabela tabela={t} completa />
      </div>
      <div className="panel">
        <h2 className="section" style={{ marginTop: 0 }}>Construtores</h2>
        <table className="tbl">
          <thead><tr><th>Pos</th><th>Equipe</th><th>V</th><th>Pts</th></tr></thead>
          <tbody>
            {t?.construtores.map((e) => (
              <tr key={e.equipe} className={e.equipe === c.team_name ? "me" : ""}>
                <td className="num">{e.pos}</td><td>{e.equipe}</td><td>{e.vitorias}</td><td className="num">{e.pontos}</td>
              </tr>
            ))}
          </tbody>
        </table>
        <p className="muted" style={{ fontSize: 12, marginTop: 12 }}>
          Conta só as corridas que você jogou com a captura ligada. As etapas que o jogo simula não chegam pela
          telemetria.
        </p>
      </div>
    </div>
  );
}

// ---------------------------------------------------------------- desafios

function Desafios({ ctx }: { ctx: AppCtx }) {
  const c = ctx.active!;
  const [lista, setLista] = useState<Challenge[]>([]);
  useEffect(() => {
    get<Challenge[]>(`/api/careers/${c.id}/challenges`).then((l) => setLista([...l].reverse()));
  }, [c.id, c.updated_at]);
  const ok = lista.filter((d) => d.status === "ok").length;
  const fechados = lista.filter((d) => d.status !== "pending").length;
  return (
    <>
      <div className="stat-cards" style={{ marginBottom: 16 }}>
        <div className="stat-card"><b>{ok}</b><span>Concluídos</span></div>
        <div className="stat-card"><b>{fechados ? Math.round((ok / fechados) * 100) : 0}%</b><span>Aproveitamento</span></div>
        <div className="stat-card"><b>{c.stats.xp}</b><span>XP</span></div>
        <div className="stat-card"><b>{c.stats.nivel}</b><span>Nível</span></div>
      </div>
      {lista.map((d) => <ChallengeRow key={d.id} d={d} />)}
    </>
  );
}

// ---------------------------------------------------------------- palpites

function Palpites({ ctx }: { ctx: AppCtx }) {
  const c = ctx.active!;
  const [atual, setAtual] = useState<Partial<Prediction>>({});
  const [opcoes, setOpcoes] = useState<string[]>([]);
  const [historico, setHistorico] = useState<Prediction[]>([]);
  const [msg, setMsg] = useState<string | null>(null);
  const [erro, setErro] = useState<string | null>(null);

  useEffect(() => {
    get<{ palpite: Prediction | null; opcoes: string[] }>(
      `/api/careers/${c.id}/rounds/${c.current_round}/prediction`,
    ).then((r) => {
      setAtual(r.palpite ?? {});
      setOpcoes(r.opcoes);
    });
    get<Prediction[]>(`/api/careers/${c.id}/predictions`).then((l) => setHistorico(l.filter((p) => p.score !== null).reverse()));
  }, [c.id, c.current_round, c.updated_at]);

  const salvar = async () => {
    setErro(null);
    try {
      await put(`/api/careers/${c.id}/rounds/${c.current_round}/prediction`, atual);
      setMsg("Palpite salvo. Ele e pontuado quando a corrida terminar.");
    } catch (e) {
      setErro((e as Error).message);
    }
  };

  const campo = (k: keyof Prediction, label: string) => (
    <div className="field">
      <label>{label}</label>
      <select
        className="input"
        data-nav
        value={(atual[k] as string) ?? ""}
        onChange={(e) => setAtual({ ...atual, [k]: e.target.value || null })}
      >
        <option value="">-</option>
        {opcoes.map((o) => <option key={o} value={o}>{o}</option>)}
      </select>
    </div>
  );

  return (
    <div className="grid-2">
      <div className="panel">
        <h2 className="section" style={{ marginTop: 0 }}>{c.next_round?.gp_name}</h2>
        {c.finished ? (
          <p className="muted">Temporada encerrada.</p>
        ) : (
          <>
            {campo("pole", "Pole position (3 pts)")}
            <div className="grid-3">
              {campo("p1", "Vencedor")}
              {campo("p2", "P2")}
              {campo("p3", "P3")}
            </div>
            {campo("fastest_lap", "Volta mais rápida (3 pts)")}
            <p className="muted" style={{ fontSize: 12 }}>Posição exata no pódio vale 5, piloto no pódio fora de ordem vale 2. Pole só pode ser trocada antes da quali.</p>
            <button className="btn primary" data-nav onClick={salvar}>Salvar palpite</button>
            {msg && <p className="ok-text">{msg}</p>}
            {erro && <p className="error">{erro}</p>}
          </>
        )}
      </div>
      <div className="panel">
        <h2 className="section" style={{ marginTop: 0 }}>Histórico</h2>
        {!historico.length && <p className="muted">Nenhum palpite pontuado ainda.</p>}
        {historico.map((p) => (
          <div key={p.round} className="round-card" style={{ gridTemplateColumns: "50px 1fr auto" }}>
            <div className="round-n" style={{ fontSize: 22 }}>{p.round}</div>
            <div className="muted" style={{ fontSize: 12 }}>
              Pódio real: {[p.detail?.p1?.real, p.detail?.p2?.real, p.detail?.p3?.real].filter(Boolean).join(", ") || "-"}
              <br />Seu: {[p.p1, p.p2, p.p3].filter(Boolean).join(", ") || "-"}
            </div>
            <div className="round-n" style={{ fontSize: 28, color: "var(--accent-2)" }}>{p.score}</div>
          </div>
        ))}
      </div>
    </div>
  );
}

// ---------------------------------------------------------------- recordes

function Recordes({ ctx }: { ctx: AppCtx }) {
  const c = ctx.active!;
  const [r, setR] = useState<Records | null>(null);
  useEffect(() => {
    get<Records>(`/api/careers/${c.id}/records`).then(setR);
  }, [c.id, c.updated_at]);
  if (!r) return null;
  return (
    <>
      <div className="stat-cards">
        <div className="stat-card">
          <b>{r.melhor_chegada ? `P${r.melhor_chegada.posicao}` : "-"}</b>
          <span>Melhor chegada {r.melhor_chegada && `· ${r.melhor_chegada.gp}`}</span>
        </div>
        <div className="stat-card">
          <b>{r.melhor_largada ? `P${r.melhor_largada.posicao}` : "-"}</b>
          <span>Melhor largada {r.melhor_largada && `· ${r.melhor_largada.gp}`}</span>
        </div>
        <div className="stat-card">
          <b>{r.maior_recuperacao ? `+${r.maior_recuperacao.ganho}` : "-"}</b>
          <span>Maior recuperação {r.maior_recuperacao && `· ${r.maior_recuperacao.gp}`}</span>
        </div>
        <div className="stat-card"><b>{r.pontos_palpites}</b><span>Pontos em palpites</span></div>
        <div className="stat-card"><b>{c.stats.vitorias_sprint}</b><span>Vitórias em sprint</span></div>
      </div>
      <h2 className="section">Sua melhor volta por GP</h2>
      <table className="tbl">
        <thead><tr><th>GP</th><th>Melhor volta</th></tr></thead>
        <tbody>
          {r.voltas_por_pista.map((v) => (
            <tr key={v.gp_name}><td>{v.gp_name}</td><td className="num">{lapTime(v.ms)}</td></tr>
          ))}
        </tbody>
      </table>
      {!r.voltas_por_pista.length && <p className="muted">Aparece depois da primeira sessão com telemetria.</p>}
    </>
  );
}

// ---------------------------------------------------------------- conquistas

const ICONES: Record<string, string> = {
  estreia: "🏁", primeiros_pontos: "➕", primeiro_podio: "🍾", primeira_vitoria: "🏆",
  primeira_pole: "⏱", volta_rapida: "🟣", hat_trick: "🎩", vitoria_sprint: "⚡",
  recuperação: "📈", cinco_vitorias: "👑", dez_podios: "🥂", cem_pontos: "💯",
  pontos_seguidos: "📊", limpo: "🧼", companheiro: "🔧", desafios_10: "🎯",
  desafios_etapa: "✨", profeta: "🔮", temporada_completa: "🗓", campeão: "🌍",
  sem_abandono: "🛡",
};

function Conquistas({ ctx }: { ctx: AppCtx }) {
  const c = ctx.active!;
  const [lista, setLista] = useState<Achievement[]>([]);
  useEffect(() => {
    get<Achievement[]>(`/api/careers/${c.id}/achievements`).then(setLista);
  }, [c.id, c.updated_at]);
  const feitas = lista.filter((a) => a.unlocked).length;
  return (
    <>
      <p className="muted">{feitas} de {lista.length} desbloqueadas</p>
      <div className="ach-grid">
        {lista.map((a) => (
          <div key={a.code} className={`ach ${a.unlocked ? "" : "locked"}`} data-nav tabIndex={0}>
            <div className="ach-ico">{ICONES[a.code] ?? "★"}</div>
            <b>{a.title}</b>
            <div className="muted" style={{ fontSize: 12 }}>{a.description}</div>
            {a.unlocked && a.round && <div style={{ fontSize: 11, marginTop: 6, color: "var(--accent-2)" }}>Etapa {a.round}</div>}
          </div>
        ))}
      </div>
    </>
  );
}
