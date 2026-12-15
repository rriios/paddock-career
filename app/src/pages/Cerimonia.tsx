// Cerimônia de fim de temporada ("Gala do Paddock").
import { useEffect, useState } from "react";
import type { AppCtx } from "../App";
import { compacto, get, post, type Ceremony, type Premio } from "../lib/api";

const ETAPAS = ["Abertura", "Retrospectiva", "Prêmios", "Avaliação da equipe", "Encerramento"] as const;

export function CerimoniaBanner({ ctx, onIr }: { ctx: AppCtx; onIr: () => void }) {
  const c = ctx.active!;
  const [vista, setVista] = useState<boolean | null>(null);
  useEffect(() => {
    if (!c.finished) return;
    get<Ceremony>(`/api/careers/${c.id}/ceremony`).then((d) => setVista(d.vista)).catch(() => {});
  }, [c.id, c.finished, c.updated_at]);
  if (!c.finished || vista === null) return null;
  return (
    <div className="press-banner gala-banner">
      <div>
        <div className="eyebrow" style={{ marginBottom: 4 }}>Gala do Paddock · {c.season_year}</div>
        <b>{vista ? "Reveja a noite de premiação da temporada." : "A noite de premiação da temporada está pronta."}</b>
      </div>
      <div className="spacer" />
      <button className="btn primary" data-nav onClick={onIr}>{vista ? "Rever a cerimônia" : "Abrir a cerimônia"}</button>
    </div>
  );
}

export function Cerimonia({ ctx }: { ctx: AppCtx }) {
  const c = ctx.active!;
  const [d, setD] = useState<Ceremony | null>(null);
  const [erro, setErro] = useState<string | null>(null);
  const [passo, setPasso] = useState(0);
  const [revelados, setRevelados] = useState(0);

  useEffect(() => {
    get<Ceremony>(`/api/careers/${c.id}/ceremony`)
      .then((x) => {
        setD(x);
        if (x.vista) setRevelados(x.premios.length);
      })
      .catch((e) => setErro((e as Error).message));
  }, [c.id, c.updated_at]);

  if (erro) return <p className="muted">{erro}</p>;
  if (!d) return null;

  const fim = passo === ETAPAS.length - 1;
  const avancar = async () => {
    if (passo === 2 && revelados < d.premios.length) {
      setRevelados(revelados + 1);
      return;
    }
    if (!fim) setPasso(passo + 1);
    if (passo + 1 === ETAPAS.length - 1 && !d.vista) {
      await post(`/api/careers/${c.id}/ceremony/seen`).catch(() => {});
      setD({ ...d, vista: true });
    }
  };
  const proxima = async () => {
    try {
      await post(`/api/careers/${c.id}/next-season`);
      await ctx.refresh();
      ctx.toast("Nova temporada iniciada");
    } catch (e) {
      setErro((e as Error).message);
    }
  };
  const textoBotao =
    passo === 2 && revelados < d.premios.length
      ? revelados === 0
        ? "Revelar o primeiro prêmio"
        : "Próximo prêmio"
      : `Seguir: ${ETAPAS[passo + 1] ?? ""}`;

  return (
    <div className="gala">
      <div className="gala-steps">
        {ETAPAS.map((e, i) => (
          <button
            key={e}
            data-nav
            className={`gala-step ${i === passo ? "active" : ""} ${i < passo ? "done" : ""}`}
            onClick={() => (d.vista || i <= passo ? setPasso(i) : undefined)}
          >
            {i + 1}. {e}
          </button>
        ))}
      </div>

      {passo === 0 && <Abertura d={d} />}
      {passo === 1 && <Retrospectiva d={d} />}
      {passo === 2 && <Premios d={d} revelados={revelados} />}
      {passo === 3 && <AvaliacaoEquipe d={d} />}
      {passo === 4 && <Encerramento d={d} />}

      <div className="row" style={{ marginTop: 18 }}>
        {passo > 0 && (
          <button className="btn" data-nav onClick={() => setPasso(passo - 1)}>Voltar</button>
        )}
        {!fim && (
          <button className="btn primary" data-nav data-autofocus onClick={avancar}>{textoBotao}</button>
        )}
        {fim && d.proxima_temporada && c.id === ctx.active?.id && (
          <button className="btn primary" data-nav data-autofocus onClick={proxima}>Seguir para {d.ano + 1}</button>
        )}
      </div>
      <p className="muted" style={{ fontSize: 12, marginTop: 14, lineHeight: 1.5 }}>
        Números e prêmios saem só das sessões capturadas da carreira. Votação, falas do chefe de equipe e reações são
        ficção do Paddock, com o critério de cada prêmio à mostra.
      </p>
    </div>
  );
}

function Abertura({ d }: { d: Ceremony }) {
  const campeao = d.premios.find((p) => p.codigo === "campeao");
  const constr = d.premios.find((p) => p.codigo === "construtores");
  return (
    <div className="panel gala-hero">
      <div className="eyebrow">{d.nome} · Temporada {d.ano}</div>
      <h2 className="display" style={{ fontSize: 64, margin: "8px 0" }}>
        {d.campeao_jogador ? "Campeão do mundo" : d.posicao ? `P${d.posicao} no campeonato` : "Temporada encerrada"}
      </h2>
      <p style={{ fontSize: 18 }}>
        #{d.numero} {d.piloto} · {d.equipe} · {d.pontos} pontos
        {d.posicao_equipe ? ` · equipe em P${d.posicao_equipe} nos construtores` : ""}
      </p>
      <div className="podio-final">
        {d.top3.map((p) => (
          <div key={p.piloto} className={`podio-lugar p${p.pos} ${p.jogador ? "eu" : ""}`}>
            <span className="podio-pos">P{p.pos}</span>
            <b>{p.piloto}</b>
            <span className="muted">{p.equipe} · {p.pontos} pts</span>
          </div>
        ))}
      </div>
      {campeao && constr && (
        <p className="muted" style={{ marginTop: 14 }}>
          Campeão: {campeao.vencedor} ({campeao.detalhe}). Construtores: {constr.vencedor} ({constr.detalhe}).
        </p>
      )}
    </div>
  );
}

function GraficoPosicao({ serie }: { serie: Ceremony["evolucao"] }) {
  const [foco, setFoco] = useState<number | null>(null);
  if (serie.length < 2) return null;
  const W = 560, H = 180, ml = 34, mr = 12, mt = 12, mb = 26;
  const maxPos = Math.max(...serie.map((s) => s.pos), 3);
  const x = (i: number) => ml + (i * (W - ml - mr)) / (serie.length - 1);
  const y = (p: number) => mt + ((p - 1) * (H - mt - mb)) / Math.max(1, maxPos - 1);
  const linhas = Array.from(new Set([1, Math.ceil(maxPos / 2), maxPos]));
  const f = foco !== null ? serie[foco] : null;
  return (
    <div style={{ position: "relative" }}>
      <svg viewBox={`0 0 ${W} ${H}`} style={{ width: "100%", height: "auto" }} role="img"
        aria-label="Posição no campeonato depois de cada etapa">
        {linhas.map((p) => (
          <g key={p}>
            <line x1={ml} x2={W - mr} y1={y(p)} y2={y(p)} stroke="var(--line)" strokeWidth={1} />
            <text x={ml - 6} y={y(p) + 4} textAnchor="end" fontSize={11} fill="var(--muted)">P{p}</text>
          </g>
        ))}
        <polyline fill="none" stroke="var(--accent)" strokeWidth={2} strokeLinejoin="round"
          points={serie.map((s, i) => `${x(i)},${y(s.pos)}`).join(" ")} />
        {foco !== null && (
          <line x1={x(foco)} x2={x(foco)} y1={mt} y2={H - mb} stroke="var(--muted)" strokeWidth={1} strokeDasharray="3 3" />
        )}
        {serie.map((s, i) => (
          <g key={s.round} onMouseEnter={() => setFoco(i)} onMouseLeave={() => setFoco(null)}>
            <rect x={x(i) - 12} y={mt} width={24} height={H - mt - mb} fill="transparent" />
            <circle cx={x(i)} cy={y(s.pos)} r={foco === i ? 6 : 4} fill="var(--accent)" stroke="var(--card)" strokeWidth={2} />
          </g>
        ))}
        <text x={ml} y={H - 6} fontSize={11} fill="var(--muted)">{serie[0].gp}</text>
        <text x={W - mr} y={H - 6} fontSize={11} fill="var(--muted)" textAnchor="end">{serie[serie.length - 1].gp}</text>
      </svg>
      {f && (
        <div className="chart-tip" style={{ left: `${(x(foco!) / W) * 100}%` }}>
          <b>{f.gp}</b> · P{f.pos} · {f.pontos} pts
        </div>
      )}
    </div>
  );
}

function Retrospectiva({ d }: { d: Ceremony }) {
  const s = d.stats;
  return (
    <div className="grid-2" style={{ gridTemplateColumns: "1.4fr 1fr" }}>
      <div>
        <div className="stat-cards" style={{ marginBottom: 16 }}>
          <div className="stat-card"><b>{s.corridas}</b><span>Corridas</span></div>
          <div className="stat-card"><b>{s.vitorias}</b><span>Vitórias</span></div>
          <div className="stat-card"><b>{s.podios}</b><span>Pódios</span></div>
          <div className="stat-card"><b>{s.poles}</b><span>Poles</span></div>
          <div className="stat-card"><b>{s.voltas_rapidas}</b><span>Voltas rápidas</span></div>
          <div className="stat-card"><b>{s.abandonos}</b><span>Abandonos</span></div>
        </div>
        <div className="panel">
          <h2 className="section" style={{ marginTop: 0 }}>Sua posição no campeonato, etapa a etapa</h2>
          {d.evolucao.length >= 2 ? (
            <>
              <GraficoPosicao serie={d.evolucao} />
              <details style={{ marginTop: 8 }}>
                <summary className="muted" style={{ fontSize: 12, cursor: "pointer" }}>Ver tabela</summary>
                <table className="tbl" style={{ marginTop: 6 }}>
                  <thead><tr><th>Etapa</th><th>GP</th><th>Pos</th><th>Pts</th></tr></thead>
                  <tbody>
                    {d.evolucao.map((e) => (
                      <tr key={e.round}><td>{e.round}</td><td>{e.gp}</td><td className="num">P{e.pos}</td><td className="num">{e.pontos}</td></tr>
                    ))}
                  </tbody>
                </table>
              </details>
            </>
          ) : (
            <p className="muted">Precisa de pelo menos duas corridas capturadas.</p>
          )}
        </div>
      </div>
      <div>
        {d.melhor_corrida && (
          <div className="panel">
            <div className="eyebrow">Melhor corrida</div>
            <h3 style={{ margin: "6px 0" }}>P{d.melhor_corrida.pos} no {d.melhor_corrida.gp}</h3>
            {d.melhor_corrida.grid ? <span className="muted">Largou em P{d.melhor_corrida.grid}</span> : null}
          </div>
        )}
        {d.rival && (
          <div className="panel" style={{ marginTop: 16 }}>
            <div className="eyebrow">Rival da temporada</div>
            <h3 style={{ margin: "6px 0" }}>{d.rival.piloto}</h3>
            <span className="muted">
              Corridas {d.rival.placar.corrida.voce} a {d.rival.placar.corrida.rival} · Quali {d.rival.placar.quali.voce} a{" "}
              {d.rival.placar.quali.rival}
            </span>
          </div>
        )}
        {d.momentos.length > 0 && (
          <div className="panel" style={{ marginTop: 16 }}>
            <h2 className="section" style={{ marginTop: 0 }}>Momentos do ano</h2>
            {d.momentos.map((m, i) => (
              <div key={i} className={`moment ${m.tipo}`}>
                <div className="moment-ico">★</div>
                <div><b>{m.titulo}</b><div className="muted" style={{ fontSize: 13 }}>{m.texto}</div></div>
              </div>
            ))}
          </div>
        )}
      </div>
    </div>
  );
}

function PremioCard({ p }: { p: Premio }) {
  return (
    <div className={`premio ${p.jogador ? "meu" : ""}`}>
      <div className="eyebrow">{p.titulo}</div>
      <h3 className="display" style={{ fontSize: 34, margin: "4px 0" }}>{p.vencedor}</h3>
      <div className="muted">{p.equipe !== p.vencedor ? `${p.equipe} · ` : ""}{p.detalhe}</div>
      {p.finalistas.length > 0 && (
        <div className="finalistas">
          {p.finalistas.map((f, i) => (
            <span key={f.piloto}>{i + 1}º {f.piloto} ({f.nota.toFixed(1).replace(".", ",")})</span>
          ))}
        </div>
      )}
      <div className="premio-crit">{p.criterio}</div>
    </div>
  );
}

function Premios({ d, revelados }: { d: Ceremony; revelados: number }) {
  const ordem = [...d.premios.filter((p) => p.codigo !== "campeao" && p.codigo !== "construtores"),
    ...d.premios.filter((p) => p.codigo === "construtores" || p.codigo === "campeao")];
  const meus = d.premios.filter((p) => p.jogador && p.codigo !== "construtores").length;
  return (
    <>
      <p className="muted">
        {revelados < ordem.length
          ? `${ordem.length - revelados} ${ordem.length - revelados === 1 ? "prêmio" : "prêmios"} para revelar.`
          : `Você levou ${meus} ${meus === 1 ? "prêmio" : "prêmios"} nesta noite.`}
      </p>
      <div className="premios-grid">
        {ordem.slice(0, revelados).map((p) => <PremioCard key={p.codigo} p={p} />)}
        {ordem.slice(revelados).map((p) => (
          <div key={p.codigo} className="premio oculto">
            <div className="eyebrow">{p.titulo}</div>
            <h3 className="display" style={{ fontSize: 34, margin: "4px 0" }}>?</h3>
          </div>
        ))}
      </div>
    </>
  );
}

function AvaliacaoEquipe({ d }: { d: Ceremony }) {
  const a = d.avaliacao;
  const rep = a.reputacao;
  return (
    <div className="grid-2" style={{ gridTemplateColumns: "1fr 1fr" }}>
      <div className="panel">
        <div className="eyebrow">Avaliação da {d.equipe}</div>
        <div className="nota-grande">{a.nota.toFixed(1).replace(".", ",")}</div>
        <h3 style={{ margin: "0 0 10px" }}>{a.veredito}</h3>
        <blockquote className="fala">“{a.fala}”<span>{a.fala_autor} (ficção)</span></blockquote>
        <table className="tbl" style={{ marginTop: 12 }}>
          <tbody>
            <tr><td>Metas da equipe (50%)</td><td className="num">{a.componentes.metas}</td></tr>
            <tr><td>Resultado x carro (30%)</td><td className="num">{a.componentes.desempenho}</td></tr>
            <tr><td>Duelo com o companheiro (20%)</td><td className="num">{a.componentes.companheiro}</td></tr>
          </tbody>
        </table>
      </div>
      <div>
        <div className="panel">
          <h2 className="section" style={{ marginTop: 0 }}>Metas</h2>
          {a.metas.map((m) => (
            <div key={m.titulo} className={`challenge ${m.status === "cumprida" ? "ok" : m.status === "falhou" ? "fail" : ""}`}>
              <div>
                <b>{m.titulo}</b>
                <div className="muted" style={{ fontSize: 12 }}>{m.tipo === "principal" ? "Meta principal" : "Bônus"}</div>
              </div>
              <span className="tag">{m.status}</span>
            </div>
          ))}
        </div>
        <div className="panel" style={{ marginTop: 16 }}>
          <div className="eyebrow">Reputação no paddock</div>
          <h3 style={{ margin: "6px 0" }}>
            {rep.valor} · {rep.nivel}
            {rep.anterior !== null && (
              <span className="muted" style={{ fontSize: 14 }}> ({rep.valor - rep.anterior >= 0 ? "+" : ""}{rep.valor - rep.anterior} no ano)</span>
            )}
          </h3>
          {d.propostas.length > 0 ? (
            <p className="muted" style={{ margin: 0 }}>
              Propostas para {d.ano + 1}: {d.propostas.map((p) => `${p.equipe}${p.tipo === "renovacao" ? " (renovação)" : ""}`).join(", ")}.
              Veja na aba Contratos.
            </p>
          ) : (
            <p className="muted" style={{ margin: 0 }}>Nenhuma proposta chegou para {d.ano + 1}.</p>
          )}
        </div>
      </div>
    </div>
  );
}

function Encerramento({ d }: { d: Ceremony }) {
  const t = d.coletiva.tons;
  const r = d.redes;
  return (
    <div className="grid-2" style={{ gridTemplateColumns: "1fr 1fr" }}>
      <div>
        {d.frase_do_ano && (
          <div className="panel">
            <div className="eyebrow">Frase do ano</div>
            <blockquote className="fala">“{d.frase_do_ano.texto}”<span>Coletiva do {d.frase_do_ano.gp}, para {d.frase_do_ano.jornalista} ({d.frase_do_ano.veiculo})</span></blockquote>
            <p className="muted" style={{ margin: 0 }}>Virou manchete: {d.frase_do_ano.manchete}</p>
          </div>
        )}
        <div className="panel" style={{ marginTop: d.frase_do_ano ? 16 : 0 }}>
          <h2 className="section" style={{ marginTop: 0 }}>Você e a imprensa</h2>
          <p style={{ margin: 0 }}>
            {d.coletiva.respondidas} coletivas respondidas, {d.coletiva.puladas} puladas. Tom: {t.diplomatica} diplomáticas,{" "}
            {t.confiante} confiantes, {t.polemica} polêmicas. Efeito na reputação: {d.coletiva.ajuste_reputacao >= 0 ? "+" : ""}
            {d.coletiva.ajuste_reputacao}.
          </p>
          {d.relacoes.length > 0 && (
            <div style={{ marginTop: 10 }}>
              {d.relacoes.map((x) => (
                <div key={x.id} className="row" style={{ justifyContent: "space-between", fontSize: 14 }}>
                  <span>{x.alvo}</span><span className={`tag rel ${x.status}`}>{x.estado}</span>
                </div>
              ))}
            </div>
          )}
        </div>
      </div>
      <div className="panel">
        <h2 className="section" style={{ marginTop: 0 }}>Nas redes</h2>
        <div className="stat-cards" style={{ gridTemplateColumns: "1fr 1fr" }}>
          <div className="stat-card"><b>{compacto(r.fim)}</b><span>Seguidores</span></div>
          <div className="stat-card">
            <b style={{ color: r.delta >= 0 ? "var(--ok)" : "var(--fail)" }}>{r.delta >= 0 ? "+" : ""}{compacto(r.delta)}</b>
            <span>No ano</span>
          </div>
        </div>
        {r.humor_medio !== null && <p className="muted">Humor médio da torcida: {r.humor_medio}/100.</p>}
        {r.post_do_ano && (
          <>
            <div className="eyebrow" style={{ marginTop: 10 }}>Post mais curtido do ano</div>
            <div className="post compacto" style={{ marginTop: 6 }}>
              <div style={{ minWidth: 0 }}>
                <div className="post-head"><b>{r.post_do_ano.autor}</b><span className="muted">· ♥ {compacto(r.post_do_ano.curtidas)}</span></div>
                <div className="post-txt">{r.post_do_ano.texto}</div>
              </div>
            </div>
          </>
        )}
      </div>
    </div>
  );
}
