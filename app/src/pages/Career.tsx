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
  type Dificuldade,
  type Oferta,
  type Rival,
  type SeasonSummary,
  type NewsCategoria,
  type NewsItem,
  type NewsList,
  type Prediction,
  type PressList,
  type SeasonInfo,
  type Records,
  type Round,
  type Classificacao,
  type LinhaClassificacao,
  type Standings,
  type Etapa,
  type GameGrid,
  type GameTrack,
} from "../lib/api";
import { useAutoFocus } from "../lib/nav";
import { Coletiva, ColetivaBanner, HallDaFama, Redes, RedesMini } from "./Midia";
import { Cerimonia, CerimoniaBanner } from "./Cerimonia";
import { CalendarEditor } from "./GridJogo";

const TABS = [
  ["visao", "Visão geral"],
  ["briefing", "Briefing"],
  ["noticias", "Notícias"],
  ["temporada", "Temporada"],
  ["contratos", "Contratos"],
  ["coletiva", "Coletiva"],
  ["redes", "Redes"],
  ["calendario", "Calendário"],
  ["campeonato", "Campeonato"],
  ["desafios", "Desafios"],
  ["palpites", "Palpites"],
  ["recordes", "Recordes"],
  ["conquistas", "Conquistas"],
  ["hall", "Hall da fama"],
  ["cerimonia", "Gala"],
] as const;

export default function CareerPage({ ctx, tab: tabInicial }: { ctx: AppCtx; tab?: string }) {
  const [tab, setTab] = useState(tabInicial ?? "visao");
  const c = ctx.active;
  const [naoLidas, setNaoLidas] = useState(0);
  const [coletiva, setColetiva] = useState(false);
  const [galaNova, setGalaNova] = useState(false);
  useAutoFocus(tab);
  useEffect(() => {
    if (!c) return;
    get<NewsList>(`/api/careers/${c.id}/news`).then((n) => setNaoLidas(n.nao_lidas)).catch(() => {});
    get<PressList>(`/api/careers/${c.id}/press`).then((p) => setColetiva(!!p.pendente)).catch(() => {});
    if (c.finished)
      get<{ vista: boolean }>(`/api/careers/${c.id}/ceremony`).then((g) => setGalaNova(!g.vista)).catch(() => {});
    else setGalaNova(false);
  }, [c?.id, c?.updated_at, tab]);
  useEffect(() => {
    if (c && tab === "cerimonia" && !c.finished) setTab("visao");
  }, [c?.finished, tab]);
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
        {TABS.filter(([id]) => id !== "cerimonia" || c.finished).map(([id, nome]) => (
          <button
            key={id}
            data-nav
            data-autofocus={id === tab ? true : undefined}
            className={`tab ${id === tab ? "active" : ""}`}
            onClick={() => setTab(id)}
          >
            {nome}
            {id === "noticias" && naoLidas > 0 && tab !== "noticias" && <span className="badge">{naoLidas}</span>}
            {id === "coletiva" && coletiva && tab !== "coletiva" && <span className="badge">!</span>}
            {id === "cerimonia" && galaNova && tab !== "cerimonia" && <span className="badge">!</span>}
          </button>
        ))}
      </div>

      {tab === "visao" && <Visao ctx={ctx} irPara={setTab} />}
      {tab === "briefing" && <BriefingTab ctx={ctx} />}
      {tab === "noticias" && <Noticias ctx={ctx} onLidas={() => setNaoLidas(0)} irPara={setTab} />}
      {tab === "coletiva" && <Coletiva ctx={ctx} />}
      {tab === "redes" && <Redes ctx={ctx} />}
      {tab === "temporada" && <Temporada ctx={ctx} />}
      {tab === "contratos" && <Contratos ctx={ctx} />}
      {tab === "calendario" && <Calendario ctx={ctx} />}
      {tab === "campeonato" && <Campeonato ctx={ctx} />}
      {tab === "desafios" && <Desafios ctx={ctx} />}
      {tab === "palpites" && <Palpites ctx={ctx} />}
      {tab === "recordes" && <Recordes ctx={ctx} />}
      {tab === "conquistas" && <Conquistas ctx={ctx} />}
      {tab === "hall" && <HallDaFama ctx={ctx} />}
      {tab === "cerimonia" && c.finished ? <Cerimonia ctx={ctx} /> : null}
    </>
  );
}

// ---------------------------------------------------------------- visao geral

function Visao({ ctx, irPara }: { ctx: AppCtx; irPara: (t: string) => void }) {
  const c = ctx.active!;
  const [desafios, setDesafios] = useState<Challenge[]>([]);
  const [tabela, setTabela] = useState<Standings | null>(null);
  const [noticias, setNoticias] = useState<NewsItem[]>([]);
  const [manual, setManual] = useState(false);
  const [erro, setErro] = useState<string | null>(null);

  useEffect(() => {
    get<Challenge[]>(`/api/careers/${c.id}/rounds/${c.current_round}/challenges`).then(setDesafios);
    get<Standings>(`/api/careers/${c.id}/standings`).then(setTabela);
    get<NewsList>(`/api/careers/${c.id}/news`).then((n) => setNoticias(n.noticias.slice(0, 3)));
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
            <div className="row">
              <button className="btn primary" data-nav onClick={() => irPara("cerimonia")}>Gala do Paddock</button>
              <button className="btn" data-nav onClick={próxima}>Seguir para {c.season_year + 1}</button>
            </div>
          </div>
        ) : (
          <div className="panel">
            {c.next_round ? (
              <>
                <div className="eyebrow">Etapa {c.current_round} de {c.total_rounds}</div>
                <h2 className="display" style={{ fontSize: 56, margin: "6px 0" }}>{c.next_round.gp_name}</h2>
                {c.next_round.has_sprint ? <span className="tag sprint">fim de semana com sprint</span> : null}
                {c.next_round.results?.sprint && (
                  <span className="tag sprint">
                    sprint: {c.next_round.results.sprint.dnf ? "abandono" : `P${c.next_round.results.sprint.position}`} ·{" "}
                    {c.next_round.results.sprint.points} pts
                  </span>
                )}
                <p className="muted" style={{ lineHeight: 1.6 }}>
                  Jogue o fim de semana no F1 25 com a captura ligada. Quali, sprint e corrida entram aqui sozinhos e a
                  etapa fecha quando a corrida termina. Etapa simulada pelo jogo ou sem telemetria? Lance o resultado a
                  mão ou pule.
                </p>
                <div className="row">
                  <button className="btn" data-nav onClick={() => setManual((v) => !v)}>Lançar resultado</button>
                  <button className="btn" data-nav onClick={pular}>Pular etapa</button>
                </div>
              </>
            ) : (
              <>
                <div className="eyebrow">Etapa {c.current_round} · calendário livre</div>
                <h2 className="display" style={{ fontSize: 56, margin: "6px 0" }}>Próximo fim de semana</h2>
                <p className="muted" style={{ lineHeight: 1.6 }}>
                  Corra o próximo fim de semana no F1 25: a etapa nasce sozinha com a pista que você correr. Quer fechar o
                  ano? Encerre a temporada na aba Calendário.
                </p>
              </>
            )}
            {manual && c.next_round && (
              <ResultadoEditor
                ctx={ctx}
                rnd={c.current_round}
                kindInicial={c.next_round.has_sprint && !c.next_round.results?.sprint ? "sprint" : "corrida"}
                onClose={() => setManual(false)}
              />
            )}
            {erro && <p className="error">{erro}</p>}
          </div>
        )}

        <h2 className="section">Desafios da etapa</h2>
        {desafios.map((d) => <ChallengeRow key={d.id} d={d} />)}

        {noticias.length > 0 && (
          <>
            <h2 className="section">Últimas do paddock</h2>
            {noticias.map((n) => <NewsCard key={n.id} n={n} compacta />)}
          </>
        )}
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

// ---------------------------------------------------------------- lançar / editar resultado

type Kind = "corrida" | "sprint";

/** Classificação completa de uma sprint ou corrida: a ordem da lista é a
 * chegada; cada piloto tem largada e abandono. Serve pra lançar a etapa atual
 * (sem telemetria ou simulada pelo jogo) e pra corrigir uma etapa já corrida. */
export function ResultadoEditor({
  ctx,
  rnd,
  kindInicial,
  onClose,
}: {
  ctx: AppCtx;
  rnd: number;
  kindInicial: Kind;
  onClose: () => void;
}) {
  const c = ctx.active!;
  const [kind, setKind] = useState<Kind>(kindInicial);
  const [cl, setCl] = useState<Classificacao | null>(null);
  const [linhas, setLinhas] = useState<LinhaClassificacao[]>([]);
  const [vr, setVr] = useState(false);
  const [erro, setErro] = useState<string | null>(null);
  const [salvando, setSalvando] = useState(false);

  useEffect(() => {
    setErro(null);
    setCl(null);
    get<Classificacao>(`/api/careers/${c.id}/rounds/${rnd}/classificacao/${kind}`)
      .then((d) => {
        setCl(d);
        setLinhas(d.linhas);
        setVr(d.volta_rapida);
      })
      .catch((e) => setErro((e as Error).message));
  }, [c.id, rnd, kind]);

  const mudar = (i: number, campo: Partial<LinhaClassificacao>) =>
    setLinhas((ls) => ls.map((l, j) => (j === i ? { ...l, ...campo } : l)));
  const mover = (i: number, d: number) =>
    setLinhas((ls) => {
      const j = i + d;
      if (j < 0 || j >= ls.length) return ls;
      const n = [...ls];
      [n[i], n[j]] = [n[j], n[i]];
      return n;
    });
  const remover = (i: number) => setLinhas((ls) => ls.filter((_, j) => j !== i));
  const adicionar = () =>
    setLinhas((ls) => [...ls, { piloto: "", equipe: cl?.equipes[0] ?? "", largada: null, dnf: false, jogador: false }]);
  const largadaNaOrdem = () => setLinhas((ls) => ls.map((l, i) => ({ ...l, largada: i + 1 })));

  const salvar = async () => {
    setErro(null);
    setSalvando(true);
    try {
      await put(`/api/careers/${c.id}/rounds/${rnd}/classificacao/${kind}`, {
        linhas: linhas.map((l) => ({ ...l, largada: l.largada || null })),
        volta_rapida: vr,
      });
      await ctx.refresh();
      const fechou = kind === "corrida" && cl?.status === "pending";
      ctx.toast(fechou ? "Resultado lançado, etapa encerrada" : kind === "sprint" ? "Sprint salva" : "Resultado corrigido");
      if (kind === "sprint" && cl?.status === "pending") setKind("corrida");
      else onClose();
    } catch (e) {
      setErro((e as Error).message);
    } finally {
      setSalvando(false);
    }
  };

  const equipes = cl ? Array.from(new Set([...cl.equipes, ...linhas.map((l) => l.equipe).filter(Boolean)])) : [];
  const tabs: Kind[] = cl?.has_sprint || kind === "sprint" ? ["sprint", "corrida"] : ["corrida"];

  return (
    <div style={{ marginTop: 16 }}>
      <div className="row" style={{ alignItems: "center" }}>
        {tabs.map((k) => (
          <button key={k} className={`btn ${kind === k ? "primary" : ""}`} data-nav onClick={() => setKind(k)}>
            {k === "sprint" ? "Sprint" : "Corrida"}
          </button>
        ))}
        {cl && !cl.has_sprint && kind === "corrida" && (
          <button className="btn" data-nav onClick={() => setKind("sprint")}>Teve sprint</button>
        )}
        {cl && (
          <span className="muted" style={{ fontSize: 12 }}>
            {cl.gp} ·{" "}
            {cl.origem === "telemetria"
              ? "capturado pela telemetria"
              : cl.origem === "manual"
                ? "lançado a mão"
                : "grid da carreira, ainda sem resultado"}
          </span>
        )}
      </div>
      {cl && (
        <>
          <p className="muted" style={{ fontSize: 12, lineHeight: 1.5 }}>
            A ordem da lista é a chegada: use ↑ ↓ pra mover os pilotos. Largada é a posição no grid de largada.
            {cl.status === "done"
              ? " Etapa já corrida: salvar corrige campeonato, notícias e prêmios."
              : kind === "sprint"
                ? " A sprint não fecha a etapa."
                : " Salvar a corrida fecha a etapa."}
          </p>
          <table className="tbl resultado-editor">
            <thead>
              <tr><th>Cheg.</th><th>Piloto</th><th>Equipe</th><th>Larg.</th><th>Abandono</th><th></th></tr>
            </thead>
            <tbody>
              {linhas.map((l, i) => (
                <tr key={i} className={l.jogador ? "me" : ""}>
                  <td className="num">{i + 1}</td>
                  <td>
                    {l.jogador ? (
                      <b>{l.piloto}</b>
                    ) : (
                      <input className="input" data-nav value={l.piloto} placeholder="Piloto" onChange={(e) => mudar(i, { piloto: e.target.value })} />
                    )}
                  </td>
                  <td>
                    <select className="input" data-nav value={l.equipe} onChange={(e) => mudar(i, { equipe: e.target.value })}>
                      {equipes.map((eq) => <option key={eq} value={eq}>{eq}</option>)}
                    </select>
                  </td>
                  <td style={{ width: 80 }}>
                    <input
                      className="input"
                      data-nav
                      type="number"
                      min={1}
                      max={linhas.length}
                      value={l.largada ?? ""}
                      onChange={(e) => mudar(i, { largada: e.target.value ? +e.target.value : null })}
                    />
                  </td>
                  <td>
                    <button className={`btn ${l.dnf ? "primary" : ""}`} data-nav onClick={() => mudar(i, { dnf: !l.dnf })}>
                      {l.dnf ? "DNF" : "-"}
                    </button>
                  </td>
                  <td style={{ whiteSpace: "nowrap" }}>
                    <button className="btn" data-nav onClick={() => mover(i, -1)} disabled={i === 0}>↑</button>
                    <button className="btn" data-nav onClick={() => mover(i, 1)} disabled={i === linhas.length - 1}>↓</button>
                    {!l.jogador && <button className="btn" data-nav onClick={() => remover(i)}>✕</button>}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
          <div className="row" style={{ marginTop: 12 }}>
            <button className="btn" data-nav onClick={adicionar}>Adicionar piloto</button>
            <button className="btn" data-nav onClick={largadaNaOrdem}>Largada = ordem da lista</button>
            <button className={`btn ${vr ? "primary" : ""}`} data-nav onClick={() => setVr(!vr)}>Minha volta mais rápida</button>
          </div>
          <div className="row" style={{ marginTop: 12 }}>
            <button className="btn primary" data-nav onClick={salvar} disabled={salvando}>
              {kind === "sprint" ? "Salvar sprint" : "Salvar corrida"}
            </button>
            <button className="btn" data-nav onClick={onClose}>Fechar</button>
          </div>
        </>
      )}
      {erro && <p className="error">{erro}</p>}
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
            {b.dificuldade?.sugerida != null ? (
              <div className="stat-card"><b>{b.dificuldade.sugerida}</b><span>IA sugerida</span></div>
            ) : null}
          </div>
          {b.dificuldade && <p className="muted" style={{ fontSize: 13, lineHeight: 1.5, marginBottom: 0 }}>{b.dificuldade.motivo}</p>}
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

          {b.rival && (
            <>
              <h2 className="section">Rival da temporada</h2>
              <RivalResumo r={b.rival} />
            </>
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

          {b.noticias?.length ? (
            <>
              <h2 className="section">Últimas do paddock</h2>
              {b.noticias.map((n) => <NewsCard key={n.id} n={n} compacta />)}
            </>
          ) : null}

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

// ---------------------------------------------------------------- temporada

function RivalResumo({ r }: { r: Rival }) {
  const diff = r.seus_pontos - r.pontos;
  return (
    <>
      <p style={{ margin: "0 0 8px" }}>
        <b>{r.piloto}</b> <span className="muted">· {r.equipe} · P{r.pos ?? "-"}, {r.pontos} pts</span>
        <br />
        <span className={diff >= 0 ? "ok-text" : "error"}>
          {diff >= 0 ? `Você está ${diff} pts à frente` : `Você está ${-diff} pts atrás`}
        </span>
      </p>
      <table className="tbl">
        <thead><tr><th></th><th>Você</th><th>Rival</th></tr></thead>
        <tbody>
          <tr><td className="muted">Quali</td><td className="num">{r.placar.quali.voce}</td><td className="num">{r.placar.quali.rival}</td></tr>
          <tr><td className="muted">Corrida</td><td className="num">{r.placar.corrida.voce}</td><td className="num">{r.placar.corrida.rival}</td></tr>
        </tbody>
      </table>
    </>
  );
}

const META_ST: Record<string, string> = { aberta: "em andamento", cumprida: "cumprida", falhou: "não cumprida" };

function Temporada({ ctx }: { ctx: AppCtx }) {
  const c = ctx.active!;
  const [s, setS] = useState<SeasonSummary | null>(null);
  useEffect(() => {
    get<SeasonSummary>(`/api/careers/${c.id}/season`).then(setS).catch(() => {});
  }, [c.id, c.updated_at]);
  if (!s) return null;
  const rep = s.reputacao;
  const d = rep.detalhe;

  return (
    <div className="grid-2" style={{ gridTemplateColumns: "1.2fr 1fr" }}>
      <div>
        <div className="panel">
          <div className="eyebrow">Metas da {c.team_name} para {c.season_year}</div>
          {s.metas.map((m) => (
            <div key={m.id} className={`challenge ${m.status === "cumprida" ? "ok" : m.status === "falhou" ? "fail" : ""}`}>
              <div className="st">{m.status === "cumprida" ? "✓" : m.status === "falhou" ? "✕" : m.tipo === "principal" ? "★" : "+"}</div>
              <div style={{ flex: 1 }}>
                <b>{m.titulo}</b>
                <div className="muted" style={{ fontSize: 12 }}>
                  {m.tipo === "principal" ? "Meta principal" : "Bônus"} · {META_ST[m.status]}
                  {m.status === "aberta" && m.atual != null && <> · agora: {fmtMeta(m)} · {m.no_ritmo ? "no ritmo" : "abaixo do ritmo"}</>}
                </div>
              </div>
            </div>
          ))}
        </div>

        <h2 className="section">Rival da temporada</h2>
        {s.rival ? (
          <div className="panel"><RivalResumo r={s.rival} /></div>
        ) : (
          <p className="muted">O rival aparece depois da segunda corrida com telemetria: o piloto mais perto de você na tabela (o companheiro não conta).</p>
        )}

        <h2 className="section">Dificuldade da IA</h2>
        <DificuldadeCard d={s.dificuldade} />
      </div>

      <div>
        <div className="panel">
          <div className="eyebrow">Reputação no paddock</div>
          <h2 className="display" style={{ fontSize: 64, margin: "6px 0 0" }}>{rep.valor}</h2>
          <p style={{ marginTop: 0 }}><b>{rep.nivel}</b></p>
          <div className="rep-bar"><span style={{ width: `${rep.valor}%` }} /></div>
          {d.corridas ? (
            <table className="tbl" style={{ marginTop: 14 }}>
              <tbody>
                <tr><td>Resultado x carro</td><td className="num">{d.desempenho}/40</td></tr>
                <tr><td>Duelo com o companheiro</td><td className="num">{d.companheiro}/20</td></tr>
                <tr><td>Metas da equipe</td><td className="num">{d.metas}/25</td></tr>
                <tr><td>Disciplina</td><td className="num">{d.disciplina}/15</td></tr>
                {rep.coletiva ? <tr><td>Coletivas</td><td className="num">{rep.coletiva > 0 ? "+" : ""}{rep.coletiva}</td></tr> : null}
              </tbody>
            </table>
          ) : null}
          <p className="muted" style={{ fontSize: 12, lineHeight: 1.5, marginTop: 12 }}>
            {rep.anterior != null
              ? `Começou o ano em ${rep.anterior}. A temporada atual pesa ${Math.round(rep.peso_temporada * 100)}%.`
              : `Estreante começa em ${rep.base}. A temporada pesa mais a cada corrida, até 8.`}{" "}
            No fim do ano, é ela que decide quais equipes mandam proposta: top {">"}= 75, meio do grid {">"}= 50, fundo {">"}= 25.
          </p>
        </div>
      </div>
    </div>
  );
}

function fmtMeta(m: { code: string; atual: number | null; alvo: number }) {
  if (m.atual == null) return "-";
  if (m.code === "campeonato") return `P${m.atual}`;
  if (m.code === "companheiro") return m.atual > 0 ? `+${m.atual} no duelo` : `${m.atual} no duelo`;
  if (m.code === "rival") return m.atual > 0 ? `${m.atual} posições à frente` : `${-m.atual} posições atrás`;
  if (m.code === "sem_abandono") return `${m.atual} abandono(s)`;
  return `${m.atual} de ${m.alvo}`;
}

function DificuldadeCard({ d }: { d: Dificuldade | null }) {
  if (!d) return <p className="muted">Temporada encerrada.</p>;
  return (
    <div className="panel">
      <div className="eyebrow">{d.pista}</div>
      {d.sugerida != null ? (
        <div className="stat-cards" style={{ marginTop: 10 }}>
          <div className="stat-card"><b>{d.atual}</b><span>IA usada</span></div>
          <div className="stat-card"><b>{d.sugerida}</b><span>Sugerida</span></div>
          <div className="stat-card"><b>P{d.ritmo_pos}</b><span>Seu ritmo dava</span></div>
        </div>
      ) : null}
      <p className="muted" style={{ fontSize: 13, lineHeight: 1.5, marginBottom: 0 }}>{d.motivo}</p>
    </div>
  );
}

// ---------------------------------------------------------------- contratos

const OFERTA_ST: Record<string, string> = {
  aberta: "aguardando você",
  assinada: "assinada · esperando o jogo",
  recusada: "recusada",
  cumprida: "confirmada pela telemetria",
  quebrada: "contrato quebrado",
  expirada: "expirou",
};

function Contratos({ ctx }: { ctx: AppCtx }) {
  const c = ctx.active!;
  const [s, setS] = useState<SeasonSummary | null>(null);
  const [aberta, setAberta] = useState<number | null>(null);
  const [erro, setErro] = useState<string | null>(null);
  const carregar = () => get<SeasonSummary>(`/api/careers/${c.id}/season`).then(setS).catch(() => {});
  useEffect(() => {
    carregar();
  }, [c.id, c.updated_at]);

  const decidir = async (o: Oferta, acao: "assinar" | "recusar" | "reabrir") => {
    setErro(null);
    try {
      await post(`/api/careers/${c.id}/offers/${o.id}`, { acao });
      if (acao === "assinar") ctx.toast(`Pré-contrato com a ${o.equipe}. Agora é com você no jogo.`);
      await carregar();
    } catch (e) {
      setErro((e as Error).message);
    }
  };

  const desfazer = async () => {
    setErro(null);
    try {
      await post(`/api/careers/${c.id}/team-change/undo`);
      await ctx.refresh();
      ctx.toast("Troca desfeita");
    } catch (e) {
      setErro((e as Error).message);
    }
  };

  if (!s) return null;
  const ultimaTroca = s.trocas.find((t) => !t.desfeita);

  return (
    <div className="grid-2" style={{ gridTemplateColumns: "1.4fr 1fr" }}>
      <div>
        <div className="eyebrow" style={{ marginBottom: 10 }}>Caixa de entrada do empresário</div>
        {s.propostas.length === 0 && (
          <p className="muted">
            Nenhuma proposta ainda. Elas chegam no fim da temporada, conforme a sua reputação e as metas da equipe.
          </p>
        )}
        {s.propostas.map((o) => (
          <div key={o.id} className={`news ${o.tipo === "renovacao" ? "fato" : "futuro"} email`}>
            <div className="meta">
              <span>{o.tipo === "renovacao" ? "Renovação" : "Proposta"} · para {o.para_ano}</span>
              <span className={`selo ${o.status}`}>{OFERTA_ST[o.status]}</span>
            </div>
            <b className="manchete" style={{ cursor: "pointer" }} onClick={() => setAberta(aberta === o.id ? null : o.id)}>
              {o.equipe}: {o.anos} ano(s) · {o.papel === "primeiro" ? "1º piloto" : "2º piloto"} · US$ {o.salario_mi.toFixed(1)} mi/ano
            </b>
            {aberta === o.id && <p style={{ whiteSpace: "pre-line" }}>{o.email}</p>}
            <div className="row" style={{ marginTop: 10 }}>
              <button className="btn" data-nav onClick={() => setAberta(aberta === o.id ? null : o.id)}>
                {aberta === o.id ? "Fechar e-mail" : "Ler e-mail"}
              </button>
              {(o.status === "aberta" || o.status === "recusada") && (
                <button className="btn primary" data-nav onClick={() => decidir(o, "assinar")}>Assinar</button>
              )}
              {o.status === "aberta" && <button className="btn" data-nav onClick={() => decidir(o, "recusar")}>Recusar</button>}
              {o.status === "assinada" && <button className="btn" data-nav onClick={() => decidir(o, "reabrir")}>Voltar atrás</button>}
            </div>
          </div>
        ))}
        {erro && <p className="error">{erro}</p>}
      </div>

      <div>
        <div className="panel">
          <h2 className="section" style={{ marginTop: 0 }}>Como funciona</h2>
          <p className="muted" style={{ fontSize: 13, lineHeight: 1.6 }}>
            Assinar aqui é opcional, só para a história. A troca de verdade você faz no F1 25. Quando você aparecer
            com o carro novo em qualquer sessão de uma etapa da carreira, o Paddock reconhece pela telemetria,
            registra a troca e publica a notícia oficial. Assinou com uma equipe e apareceu em outra? Vira quebra de
            contrato. O Paddock nunca troca você de equipe sozinho.
          </p>
        </div>

        <div className="panel" style={{ marginTop: 16 }}>
          <h2 className="section" style={{ marginTop: 0 }}>Trocas de equipe</h2>
          {s.trocas.length ? (
            <table className="tbl">
              <tbody>
                {s.trocas.map((t) => (
                  <tr key={t.id} style={t.desfeita ? { opacity: 0.4 } : undefined}>
                    <td className="num">Etapa {t.round}</td>
                    <td>{t.de} → {t.para}</td>
                    <td className="muted">{t.desfeita ? "desfeita" : "telemetria"}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          ) : (
            <p className="muted">Nenhuma troca nesta temporada. Você está na {c.team_name}.</p>
          )}
          {ultimaTroca && (
            <>
              <p className="muted" style={{ fontSize: 12, lineHeight: 1.5 }}>
                Correu com outra equipe fora da carreira (corrida rápida, por exemplo) na mesma pista? Desfaça aqui.
              </p>
              <button className="btn danger" data-nav onClick={desfazer}>
                Não foi troca: voltar para a {ultimaTroca.de}
              </button>
            </>
          )}
        </div>
      </div>
    </div>
  );
}

// ---------------------------------------------------------------- notícias

const FILTROS: [NewsCategoria | "", string][] = [
  ["", "Tudo"],
  ["fato", "Fatos"],
  ["rumor", "Rumores"],
  ["futuro", "Seu futuro"],
  ["oficial", "Oficial"],
];

const CATEGORIA: Record<NewsCategoria, string> = {
  fato: "Fato",
  rumor: "Rumor",
  futuro: "Seu futuro",
  oficial: "Oficial",
};

const CONF: Record<string, string> = { alta: "confiável", media: "meio a meio", baixa: "fofoca" };

const STATUS: Record<string, string> = {
  aberto: "em aberto",
  confirmado: "confirmado",
  nao_confirmado: "não se confirmou",
};

function NewsCard({ n, compacta, nova }: { n: NewsItem; compacta?: boolean; nova?: boolean }) {
  return (
    <div className={`news ${n.categoria} ${compacta ? "compacta" : ""} ${nova ? "nova" : ""}`}>
      <div className="meta">
        {n.urgente ? <span className="selo urgente">Urgente</span> : null}
        <span>{n.tipo === "declaracao" ? "Declaração" : CATEGORIA[n.categoria]}</span>
        {n.round ? <span>· etapa {n.round}</span> : null}
        {n.veiculo && (
          <span>
            · {n.veiculo} <span className={`conf ${n.confiabilidade}`}>({CONF[n.confiabilidade ?? ""]})</span>
          </span>
        )}
        {n.status && n.status !== "aberto" && <span className={`selo ${n.status}`}>{STATUS[n.status]}</span>}
      </div>
      <b className="manchete">{n.manchete}</b>
      {!compacta && n.texto && <p>{n.texto}</p>}
    </div>
  );
}

function Noticias({ ctx, onLidas, irPara }: { ctx: AppCtx; onLidas: () => void; irPara: (tab: string) => void }) {
  const c = ctx.active!;
  const [filtro, setFiltro] = useState<NewsCategoria | "">("");
  const [dados, setDados] = useState<NewsList | null>(null);
  const [novas, setNovas] = useState<Set<number>>(new Set());

  const carregar = () =>
    get<NewsList>(`/api/careers/${c.id}/news${filtro ? `?categoria=${filtro}` : ""}`).then(setDados);

  useEffect(() => {
    carregar();
  }, [c.id, c.updated_at, filtro]);

  // marca como lidas ao abrir, mas destaca as que eram novas
  useEffect(() => {
    get<NewsList>(`/api/careers/${c.id}/news`).then(async (d) => {
      setNovas(new Set(d.noticias.filter((n) => !n.lida).map((n) => n.id)));
      if (d.nao_lidas) {
        await post(`/api/careers/${c.id}/news/read`);
        onLidas();
      }
    });
  }, [c.id, c.updated_at]);

  return (
    <div className="grid-2" style={{ gridTemplateColumns: "1.6fr 1fr" }}>
      <div>
        <CerimoniaBanner ctx={ctx} onIr={() => irPara("cerimonia")} />
        <ColetivaBanner ctx={ctx} onIr={() => irPara("coletiva")} />
        <div className="news-filters">
          {FILTROS.map(([id, nome]) => (
            <button key={id} data-nav className={`btn ${filtro === id ? "primary" : ""}`} onClick={() => setFiltro(id)}>
              {nome}
            </button>
          ))}
        </div>
        {dados?.noticias.length ? (
          dados.noticias.map((n) => <NewsCard key={n.id} n={n} nova={novas.has(n.id)} />)
        ) : (
          <p className="muted">Nada por aqui ainda. As notícias saem quando cada etapa fecha.</p>
        )}
      </div>

      <div>
        <div className="panel">
          <h2 className="section" style={{ marginTop: 0 }}>Aconteceu no jogo</h2>
          <p className="muted" style={{ fontSize: 13, lineHeight: 1.5 }}>
            Reuniões secretas e propostas ficam só dentro do F1 25, a telemetria não manda. Registre aqui e o
            paddock fica sabendo. Se a troca acontecer de verdade, o grid do jogo confirma.
          </p>
          <EventoJogo ctx={ctx} onFeito={carregar} />
        </div>

        <RedesMini ctx={ctx} onIr={() => irPara("redes")} />

        <div className="panel" style={{ marginTop: 16 }}>
          <h2 className="section" style={{ marginTop: 0 }}>Placar dos veículos</h2>
          <table className="tbl">
            <thead><tr><th>Veículo</th><th>Acertou</th><th>Errou</th><th>Aberto</th></tr></thead>
            <tbody>
              {dados?.placar.map((p) => (
                <tr key={p.veiculo}>
                  <td>
                    {p.veiculo}
                    <div className={`conf ${p.confiabilidade}`} style={{ fontSize: 11 }}>{CONF[p.confiabilidade]}</div>
                  </td>
                  <td className="num">{p.confirmados}</td>
                  <td className="num">{p.nao_confirmados}</td>
                  <td className="num">{p.abertos}</td>
                </tr>
              ))}
            </tbody>
          </table>
          <p className="muted" style={{ fontSize: 12, marginTop: 12, lineHeight: 1.5 }}>
            Rumores e veículos são ficção do Paddock, gerados a partir dos seus resultados. Fatos e notícias oficiais
            saem só do que a telemetria capturou. O Paddock não troca ninguém de equipe: quem decide é o jogo.
          </p>
        </div>
      </div>
    </div>
  );
}

const EVENTOS = [
  ["reuniao_secreta", "Reunião secreta"],
  ["proposta", "Proposta de contrato"],
  ["renovacao", "Conversa de renovação"],
] as const;

function EventoJogo({ ctx, onFeito }: { ctx: AppCtx; onFeito: () => void }) {
  const c = ctx.active!;
  const [equipes, setEquipes] = useState<string[]>([]);
  const [tipo, setTipo] = useState<string>("reuniao_secreta");
  const [equipe, setEquipe] = useState("");
  const [erro, setErro] = useState<string | null>(null);

  useEffect(() => {
    get<SeasonInfo[]>("/api/career/seasons").then((ss) => {
      const nomes = ss.find((s) => s.year === c.season_year)?.teams.map((t) => t.name) ?? [];
      setEquipes(nomes);
    });
  }, [c.season_year]);

  const renovacao = tipo === "renovacao";
  const opcoes = equipes.filter((e) => e !== c.team_name);
  const escolhida = renovacao ? c.team_name : equipe || opcoes[0] || "";

  const enviar = async () => {
    setErro(null);
    try {
      const n = await post<NewsItem>(`/api/careers/${c.id}/news/game-event`, { tipo, equipe: escolhida });
      ctx.toast(`Publicado: ${n.manchete}`);
      onFeito();
    } catch (e) {
      setErro((e as Error).message);
    }
  };

  return (
    <>
      <div className="field">
        <label>O que aconteceu</label>
        <select className="input" data-nav value={tipo} onChange={(e) => setTipo(e.target.value)}>
          {EVENTOS.map(([id, nome]) => <option key={id} value={id}>{nome}</option>)}
        </select>
      </div>
      {!renovacao && (
        <div className="field">
          <label>Com qual equipe</label>
          <select className="input" data-nav value={escolhida} onChange={(e) => setEquipe(e.target.value)}>
            {opcoes.map((e) => <option key={e} value={e}>{e}</option>)}
          </select>
        </div>
      )}
      <button className="btn primary" data-nav onClick={enviar} disabled={!escolhida}>Registrar</button>
      {erro && <p className="error">{erro}</p>}
    </>
  );
}

// ---------------------------------------------------------------- calendário

function Calendario({ ctx }: { ctx: AppCtx }) {
  const c = ctx.active!;
  const [rounds, setRounds] = useState<Round[]>([]);
  const [editando, setEditando] = useState<{ inicio: number; etapas: Etapa[] } | null>(null);
  const [resultado, setResultado] = useState<{ rnd: number; kind: Kind } | null>(null);
  const [pistas, setPistas] = useState<GameTrack[]>([]);
  const [erro, setErro] = useState<string | null>(null);
  useEffect(() => {
    get<Round[]>(`/api/careers/${c.id}/calendar`).then(setRounds);
  }, [c.id, c.updated_at]);

  const abrirEditor = async () => {
    setErro(null);
    const [{ primeira }, g] = await Promise.all([
      get<{ primeira: number }>(`/api/careers/${c.id}/calendar/editable`),
      get<GameGrid>("/api/game/grid"),
    ]);
    setPistas(g.pistas);
    setEditando({
      inicio: primeira,
      etapas: rounds
        .filter((r) => r.round >= primeira && r.track_id !== null)
        .map((r) => ({ gp: r.gp_name, track_id: r.track_id as number, sprint: !!r.has_sprint })),
    });
  };

  const salvar = async () => {
    if (!editando) return;
    setErro(null);
    try {
      setRounds(await put<Round[]>(`/api/careers/${c.id}/calendar`, { etapas: editando.etapas }));
      setEditando(null);
      await ctx.refresh();
      ctx.toast("Calendário atualizado");
    } catch (e) {
      setErro((e as Error).message);
    }
  };

  const encerrar = async () => {
    setErro(null);
    try {
      await post(`/api/careers/${c.id}/finish`);
      await ctx.refresh();
      ctx.toast("Temporada encerrada");
    } catch (e) {
      setErro((e as Error).message);
    }
  };

  if (editando)
    return (
      <div className="panel">
        <h2 className="section" style={{ marginTop: 0 }}>Editar calendário</h2>
        <p className="muted" style={{ fontSize: 13 }}>
          {editando.inicio > 1
            ? `As etapas 1 a ${editando.inicio - 1} já têm corrida e ficam como estão. Daqui pra frente você muda à vontade.`
            : "Nenhuma etapa corrida ainda: o calendário inteiro pode mudar."}
        </p>
        <CalendarEditor etapas={editando.etapas} pistas={pistas} inicio={editando.inicio} onChange={(e) => setEditando({ ...editando, etapas: e })} />
        {erro && <div className="error">{erro}</div>}
        <div className="row" style={{ marginTop: 14 }}>
          <button className="btn primary" data-nav onClick={salvar}>Salvar calendário</button>
          <button className="btn" data-nav onClick={() => setEditando(null)}>Cancelar</button>
        </div>
      </div>
    );

  if (resultado)
    return (
      <div className="panel">
        <h2 className="section" style={{ marginTop: 0 }}>Resultado da etapa {resultado.rnd}</h2>
        <ResultadoEditor ctx={ctx} rnd={resultado.rnd} kindInicial={resultado.kind} onClose={() => setResultado(null)} />
      </div>
    );

  return (
    <div>
      {!c.finished && (
        <div className="row" style={{ marginBottom: 12 }}>
          <button className="btn" data-nav onClick={abrirEditor}>Editar calendário</button>
          {(c.calendario_livre || rounds.some((r) => r.status === "done")) && (
            <button className="btn" data-nav onClick={encerrar}>Encerrar temporada</button>
          )}
          {c.calendario_livre ? (
            <span className="muted" style={{ fontSize: 12 }}>Calendário livre: cada fim de semana numa pista nova vira etapa.</span>
          ) : null}
        </div>
      )}
      {erro && <div className="error">{erro}</div>}
      {rounds.length === 0 && <p className="muted">Nenhuma etapa ainda. Corra um fim de semana no jogo.</p>}
      {rounds.map((r) => {
        const corrida = r.results?.corrida;
        const sprint = r.results?.sprint;
        const quali = r.results?.quali;
        const shootout = r.results?.shootout;
        const atual = r.round === c.current_round && !c.finished;
        const uid = corrida?.session_uid ?? sprint?.session_uid ?? quali?.session_uid ?? shootout?.session_uid;
        const editavel = r.status === "done" || (atual && r.status === "pending");
        return (
          <div key={r.round} className={`round-card ${atual ? "current" : ""} ${r.status}`} data-nav tabIndex={0}>
            <div className="round-n">{String(r.round).padStart(2, "0")}</div>
            <div>
              <b>{r.gp_name}</b>
              {r.has_sprint ? <span className="tag sprint">sprint</span> : null}
              {atual && <span className="tag">próxima</span>}
              {r.status === "skipped" && <span className="tag">pulada</span>}
              <div className="muted" style={{ fontSize: 12, marginTop: 4 }}>
                {[
                  shootout && `Shootout P${shootout.position}`,
                  sprint && (sprint.dnf ? "Sprint: abandono" : `Sprint P${sprint.position} de P${sprint.grid ?? "-"} (${sprint.points} pts)`),
                  quali && `Quali P${quali.position}`,
                  corrida &&
                    (corrida.dnf
                      ? "Corrida: abandono"
                      : `Corrida P${corrida.position} de P${corrida.grid ?? "-"} · ${corrida.points} pts${corrida.fastest_lap ? " · volta rápida" : ""}`),
                ]
                  .filter(Boolean)
                  .join(" · ")}
                {corrida?.source === "manual" && " · lançado a mão"}
              </div>
              {(editavel || uid) && (
                <div className="row" style={{ marginTop: 8 }}>
                  {uid && (
                    <button className="btn" data-nav onClick={() => {
                      // a volta cai no Calendário, não na Visão geral
                      ctx.go({ name: "career", tab: "calendario" });
                      ctx.go({ name: "racecontrol", sessao: uid });
                    }}>
                      Ver análise
                    </button>
                  )}
                  {editavel && (r.has_sprint || sprint) && (
                    <button className="btn" data-nav onClick={() => setResultado({ rnd: r.round, kind: "sprint" })}>
                      {sprint ? "Editar sprint" : "Lançar sprint"}
                    </button>
                  )}
                  {editavel && (corrida || r.status === "done") && (
                    <button className="btn" data-nav onClick={() => setResultado({ rnd: r.round, kind: "corrida" })}>
                      Editar corrida
                    </button>
                  )}
                </div>
              )}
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
