// Coletiva de imprensa, redes sociais e hall da fama.
import { useEffect, useState } from "react";
import type { AppCtx } from "../App";
import {
  compacto,
  get,
  post,
  type Hall,
  type HallAll,
  type Press,
  type PressList,
  type Relacao,
  type Repercussao,
  type SocialFeed,
  type SocialPost,
  type Tom,
} from "../lib/api";

const TOM: Record<Tom, string> = {
  diplomatica: "Diplomática",
  confiante: "Confiante",
  polemica: "Polêmica",
};

function sinal(n: number) {
  return n > 0 ? `+${n}` : String(n);
}

// ---------------------------------------------------------------- coletiva

export function ColetivaBanner({ ctx, onIr }: { ctx: AppCtx; onIr: () => void }) {
  const c = ctx.active!;
  const [p, setP] = useState<Press | null>(null);
  useEffect(() => {
    get<PressList>(`/api/careers/${c.id}/press`).then((d) => setP(d.pendente)).catch(() => {});
  }, [c.id, c.updated_at]);
  if (!p) return null;
  const faltam = p.perguntas.filter((q) => q.escolha === null).length;
  return (
    <div className="press-banner">
      <div>
        <div className="eyebrow" style={{ marginBottom: 4 }}>Sala de imprensa · {p.gp_name}</div>
        <b>A imprensa está te esperando: {faltam} {faltam === 1 ? "pergunta" : "perguntas"}.</b>
      </div>
      <div className="spacer" />
      <button className="btn primary" data-nav onClick={onIr}>Ir para a coletiva</button>
    </div>
  );
}

export function Coletiva({ ctx }: { ctx: AppCtx }) {
  const c = ctx.active!;
  const [dados, setDados] = useState<PressList | null>(null);
  const [erro, setErro] = useState<string | null>(null);
  const carregar = () => get<PressList>(`/api/careers/${c.id}/press`).then(setDados);
  useEffect(() => {
    carregar();
  }, [c.id, c.updated_at]);

  const responder = async (p: Press, qid: number, opcao: number) => {
    setErro(null);
    try {
      const novo = await post<Press>(`/api/careers/${c.id}/press/${p.id}/answer`, { pergunta: qid, opcao });
      if (novo.status === "respondida") ctx.toast("Coletiva encerrada. A repercussão já está nas notícias e nas redes.");
      await carregar();
      await ctx.refresh();
    } catch (e) {
      setErro((e as Error).message);
    }
  };
  const pular = async (p: Press) => {
    setErro(null);
    try {
      await post(`/api/careers/${c.id}/press/${p.id}/skip`);
      ctx.toast("Você saiu sem falar com a imprensa.");
      await carregar();
      await ctx.refresh();
    } catch (e) {
      setErro((e as Error).message);
    }
  };

  if (!dados) return null;
  const p = dados.pendente;
  const total = dados.tons.diplomatica + dados.tons.confiante + dados.tons.polemica;

  return (
    <div className="grid-2" style={{ gridTemplateColumns: "1.6fr 1fr" }}>
      <div>
        {p ? (
          <SalaDeImprensa p={p} onResponder={responder} onPular={pular} />
        ) : dados.historico[0]?.repercussao ? (
          <RepercussaoPanel h={dados.historico[0]} r={dados.historico[0].repercussao} />
        ) : (
          <div className="panel">
            <h2 className="section" style={{ marginTop: 0 }}>Sala de imprensa vazia</h2>
            <p className="muted">A próxima coletiva abre quando a corrida da etapa terminar.</p>
          </div>
        )}
        {erro && <p className="error">{erro}</p>}

        {dados.historico.length > 0 && <h2 className="section">Coletivas anteriores</h2>}
        {dados.historico.map((h) => (
          <div key={h.id} className="panel press-hist">
            <div className="row" style={{ justifyContent: "space-between" }}>
              <b>Etapa {h.round} · {h.gp_name}</b>
              <span className="muted" style={{ fontSize: 12 }}>
                {h.status === "pulada" ? `Não compareceu · reputação ${sinal(h.rep_delta)}` : "Respondida"}
              </span>
            </div>
            {h.perguntas
              .filter((q) => q.escolha !== null)
              .map((q) => (
                <div key={q.id} className="press-qa">
                  <div className="muted">{q.jornalista} ({q.veiculo}): {q.pergunta}</div>
                  <div>
                    <span className={`tom ${q.tom}`}>{TOM[q.tom!]}</span> “{q.resposta}”
                  </div>
                </div>
              ))}
          </div>
        ))}
      </div>

      <div>
        <div className="panel">
          <h2 className="section" style={{ marginTop: 0 }}>Você e a imprensa</h2>
          <div className="stat-cards" style={{ gridTemplateColumns: "1fr 1fr" }}>
            <div className="stat-card">
              <b style={{ color: dados.ajuste_reputacao >= 0 ? "var(--ok)" : "var(--fail)" }}>{sinal(dados.ajuste_reputacao)}</b>
              <span>Reputação na temporada</span>
            </div>
            <div className="stat-card"><b>{total}</b><span>Respostas</span></div>
          </div>
          {total > 0 && (
            <div className="tom-bar">
              {(["diplomatica", "confiante", "polemica"] as Tom[]).map((t) =>
                dados.tons[t] ? (
                  <div key={t} className={`tom-fill ${t}`} style={{ flex: dados.tons[t] }} title={`${TOM[t]}: ${dados.tons[t]}`}>
                    {TOM[t]} {dados.tons[t]}
                  </div>
                ) : null,
              )}
            </div>
          )}
          <p className="muted" style={{ fontSize: 12, lineHeight: 1.5, marginTop: 12 }}>
            Respostas diplomáticas agradam a equipe e o paddock. As polêmicas viram manchete e engajam a torcida, mas
            custam reputação, e a reputação pesa nas propostas de contrato. Faltar à coletiva também custa. Perguntas
            saem só do que aconteceu na corrida; jornalistas e veículos são fictícios.
          </p>
        </div>
        <Relacoes lista={dados.relacoes} />
        <div className="panel" style={{ marginTop: 16 }}>
          <h2 className="section" style={{ marginTop: 0 }}>Sala de imprensa</h2>
          {dados.jornalistas.map((j) => (
            <div key={j.nome} className="row" style={{ justifyContent: "space-between", fontSize: 14, padding: "4px 0" }}>
              <span><b>{j.nome}</b> <span className="muted">· {j.veiculo}</span></span>
              <span className="tag">{ESPEC[j.especialidade] ?? j.especialidade}</span>
            </div>
          ))}
        </div>
      </div>
    </div>
  );
}

const ESPEC: Record<string, string> = {
  tecnica: "Técnica",
  campeonato: "Campeonato",
  mercado: "Mercado",
  bastidor: "Bastidores",
};

const EFEITO: Record<string, string> = {
  atrito: "Atrito aberto",
  encerrado: "Polêmica encerrada",
  interesse: "Interesse aquecido",
  lealdade: "Lealdade declarada",
};

function RepercussaoPanel({ h, r }: { h: Press; r: Repercussao }) {
  return (
    <div className="panel press-room">
      <div className="eyebrow">Repercussão · Etapa {h.round} · {h.gp_name}</div>
      <div className="stat-cards" style={{ gridTemplateColumns: "repeat(3, 1fr)", marginTop: 10 }}>
        <div className="stat-card">
          <b style={{ color: r.reputacao >= 0 ? "var(--ok)" : "var(--fail)" }}>{sinal(r.reputacao)}</b>
          <span>Reputação</span>
        </div>
        <div className="stat-card">
          <b style={{ color: r.seguidores >= 0 ? "var(--ok)" : "var(--fail)" }}>
            {r.seguidores >= 0 ? "+" : ""}{compacto(r.seguidores)}
          </b>
          <span>Seguidores</span>
        </div>
        <div className="stat-card"><b>{r.posts}</b><span>Reações nas redes</span></div>
      </div>
      {r.manchetes.length > 0 && (
        <>
          <h2 className="section">Virou notícia</h2>
          {r.manchetes.map((m) => <div key={m} className="press-qa">📰 {m}</div>)}
        </>
      )}
      {r.relacoes.length > 0 && (
        <>
          <h2 className="section">Relações</h2>
          {r.relacoes.map((x, i) => (
            <div key={i} className="press-qa">
              <b>{x.alvo}</b> · {EFEITO[x.efeito] ?? x.efeito}
              {x.intensidade && x.intensidade > 1 ? ` (${x.intensidade}ª vez)` : ""}
            </div>
          ))}
        </>
      )}
      <p className="muted" style={{ fontSize: 12, marginTop: 12 }}>A próxima coletiva abre quando a corrida da etapa terminar.</p>
    </div>
  );
}

function Relacoes({ lista }: { lista: Relacao[] }) {
  if (!lista.length) return null;
  return (
    <div className="panel" style={{ marginTop: 16 }}>
      <h2 className="section" style={{ marginTop: 0 }}>Relações no paddock</h2>
      {lista.map((x) => (
        <div key={x.id} className="row" style={{ justifyContent: "space-between", fontSize: 14, padding: "4px 0" }}>
          <span>
            <b>{x.alvo}</b> <span className="muted">· desde a etapa {x.round_inicio}</span>
          </span>
          <span className={`tag rel ${x.status} i${Math.min(x.intensidade, 3)}`}>{x.estado}</span>
        </div>
      ))}
      <p className="muted" style={{ fontSize: 12, marginTop: 8, lineHeight: 1.5 }}>
        Provocar alguém na coletiva ou nas redes abre um atrito: ele responde, a imprensa cobra a réplica e o duelo real
        na pista vira assunto. Uma resposta diplomática encerra.
      </p>
    </div>
  );
}

function SalaDeImprensa({
  p,
  onResponder,
  onPular,
}: {
  p: Press;
  onResponder: (p: Press, qid: number, opcao: number) => Promise<void>;
  onPular: (p: Press) => Promise<void>;
}) {
  const atual = p.perguntas.find((q) => q.escolha === null);
  const feitas = p.perguntas.filter((q) => q.escolha !== null);
  const [enviando, setEnviando] = useState(false);
  const escolher = async (qid: number, i: number) => {
    setEnviando(true);
    await onResponder(p, qid, i);
    setEnviando(false);
  };
  return (
    <div className="panel press-room">
      <div className="eyebrow">Coletiva de imprensa · Etapa {p.round}</div>
      <h2 className="display" style={{ fontSize: 40, margin: "4px 0 14px" }}>{p.gp_name}</h2>
      {feitas.map((q) => (
        <div key={q.id} className="press-qa">
          <div className="muted">{q.jornalista} ({q.veiculo}): {q.pergunta}</div>
          <div>
            <span className={`tom ${q.tom}`}>{TOM[q.tom!]}</span> “{q.resposta}”
            <span className="efeito">Reputação {sinal(q.rep_delta)} · Torcida {sinal(q.fas_delta)}</span>
          </div>
        </div>
      ))}
      {atual && (
        <>
          <div className="press-question">
            <div className="press-who">
              {atual.jornalista} <span className="muted">· {atual.veiculo}</span>
              <span className="muted" style={{ marginLeft: "auto" }}>
                Pergunta {atual.ordem + 1} de {p.perguntas.length}
              </span>
            </div>
            <div className="press-q">“{atual.pergunta}”</div>
          </div>
          <div className="press-options">
            {atual.opcoes.map((o, i) => (
              <button
                key={i}
                className={`press-option ${o.tom}`}
                data-nav
                data-autofocus={i === 0 ? true : undefined}
                disabled={enviando}
                onClick={() => escolher(atual.id, i)}
              >
                <span className={`tom ${o.tom}`}>{TOM[o.tom]}</span>
                <span>{o.texto}</span>
              </button>
            ))}
          </div>
          <button className="btn" data-nav style={{ marginTop: 14 }} disabled={enviando} onClick={() => onPular(p)}>
            Sair sem falar com a imprensa
          </button>
        </>
      )}
    </div>
  );
}

// ---------------------------------------------------------------- redes sociais

const AUTOR: Record<SocialPost["tipo_autor"], string> = {
  fa: "Torcedor",
  torcida: "Página",
  jornalista: "Imprensa",
  equipe: "Equipe",
  piloto: "Piloto",
  jogador: "Você",
};

function iniciais(nome: string) {
  return nome
    .split(/[ ·]+/)
    .filter(Boolean)
    .slice(0, 2)
    .map((p) => p[0]?.toUpperCase())
    .join("");
}

export function PostCard({ p, compacto: comp }: { p: SocialPost; compacto?: boolean }) {
  return (
    <div className={`post ${p.humor} ${comp ? "compacto" : ""}`}>
      <div className={`post-av ${p.tipo_autor}`}>{iniciais(p.autor)}</div>
      <div style={{ minWidth: 0 }}>
        <div className="post-head">
          <b>{p.autor}</b>
          {p.handle && <span className="muted">{p.handle}</span>}
          <span className={`post-tipo ${p.tipo_autor}`}>{AUTOR[p.tipo_autor]}</span>
          <span className="muted">· etapa {p.round}</span>
        </div>
        <div className="post-txt">
          {p.texto}{" "}
          {p.hashtags && <span className="post-tags">{p.hashtags}</span>}
        </div>
        {!comp && (
          <div className="post-meta">
            ♥ {compacto(p.curtidas)} · ⟲ {compacto(p.repostagens)}
          </div>
        )}
      </div>
    </div>
  );
}

export function RedesMini({ ctx, onIr }: { ctx: AppCtx; onIr: () => void }) {
  const c = ctx.active!;
  const [feed, setFeed] = useState<SocialFeed | null>(null);
  useEffect(() => {
    get<SocialFeed>(`/api/careers/${c.id}/social`).then(setFeed).catch(() => {});
  }, [c.id, c.updated_at]);
  if (!feed || !feed.posts.length) return null;
  return (
    <div className="panel" style={{ marginTop: 16 }}>
      <div className="row" style={{ justifyContent: "space-between" }}>
        <h2 className="section" style={{ margin: 0 }}>Nas redes</h2>
        <span className="muted" style={{ fontSize: 12 }}>{compacto(feed.perfil.seguidores)} seguidores</span>
      </div>
      <div style={{ marginTop: 10 }}>
        {feed.posts.slice(0, 3).map((p) => <PostCard key={p.id} p={p} compacto />)}
      </div>
      <button className="btn" data-nav onClick={onIr} style={{ marginTop: 6 }}>Ver tudo</button>
    </div>
  );
}

export function Redes({ ctx }: { ctx: AppCtx }) {
  const c = ctx.active!;
  const [feed, setFeed] = useState<SocialFeed | null>(null);
  const [filtro, setFiltro] = useState<string>("");
  const [enviando, setEnviando] = useState(false);
  const carregar = () => get<SocialFeed>(`/api/careers/${c.id}/social`).then(setFeed);
  useEffect(() => {
    carregar();
  }, [c.id, c.updated_at]);
  const postar = async (opcao: string) => {
    setEnviando(true);
    try {
      const r = await post<{ delta: number }>(`/api/careers/${c.id}/social/post`, { opcao });
      ctx.toast(`Post publicado: ${r.delta >= 0 ? "+" : ""}${compacto(r.delta)} seguidores`);
      await carregar();
    } catch (e) {
      ctx.toast((e as Error).message);
    }
    setEnviando(false);
  };
  if (!feed) return null;
  const posts = feed.posts.filter((p) => !filtro || p.tipo_autor === filtro || p.hashtags.split(" ").includes(filtro));
  const ultimo = feed.historico[feed.historico.length - 1];
  const variacao = feed.historico.slice(-6).reverse();
  return (
    <div className="grid-2" style={{ gridTemplateColumns: "1.6fr 1fr" }}>
      <div>
        {feed.meu_post && (
          <div className="panel meu-post">
            <div className="eyebrow">Seu post sobre o {feed.meu_post.gp}</div>
            <div className="press-options">
              {feed.meu_post.opcoes.map((o) => (
                <button key={o.id} className={`press-option ${o.id === "provocar" ? "polemica" : ""}`} data-nav
                  disabled={enviando} onClick={() => postar(o.id)}>
                  <span className="tag">Alcance {o.alcance}</span>
                  <span>{o.texto}</span>
                </button>
              ))}
            </div>
            <p className="muted" style={{ fontSize: 12, margin: "8px 0 0" }}>
              Um post por etapa. Provocar rende mais seguidores, mas abre um atrito que volta na próxima corrida.
            </p>
          </div>
        )}
        <div className="news-filters">
          {[["", "Tudo"], ["jogador", "Você"], ["fa", "Torcida"], ["jornalista", "Imprensa"], ["piloto", "Pilotos"], ["equipe", "Equipes"]].map(
            ([id, nome]) => (
              <button key={id} data-nav className={`btn ${filtro === id ? "primary" : ""}`} onClick={() => setFiltro(id)}>
                {nome}
              </button>
            ),
          )}
          {filtro.startsWith("#") && (
            <button className="btn primary" data-nav onClick={() => setFiltro("")}>{filtro} ✕</button>
          )}
        </div>
        {posts.length ? (
          posts.map((p) => <PostCard key={p.id} p={p} />)
        ) : (
          <p className="muted">Ninguém postou nada ainda. A torcida aparece quando a primeira corrida fechar.</p>
        )}
      </div>

      <div>
        <div className="panel">
          <div className="eyebrow">{feed.rede}</div>
          <div className="row" style={{ marginTop: 8 }}>
            <div className="avatar" style={{ borderColor: c.team?.color }}>{iniciais(feed.perfil.nome)}</div>
            <div>
              <b style={{ fontSize: 18 }}>{feed.perfil.nome}</b>
              <div className="muted">{feed.perfil.handle} · {feed.perfil.equipe}</div>
            </div>
          </div>
          <div className="stat-cards" style={{ gridTemplateColumns: "1fr 1fr", marginTop: 14 }}>
            <div className="stat-card"><b>{compacto(feed.perfil.seguidores)}</b><span>Seguidores</span></div>
            <div className="stat-card">
              <b style={{ color: (ultimo?.delta ?? 0) >= 0 ? "var(--ok)" : "var(--fail)" }}>
                {ultimo ? `${ultimo.delta >= 0 ? "+" : ""}${compacto(ultimo.delta)}` : "0"}
              </b>
              <span>Última variação</span>
            </div>
          </div>
          {variacao.length > 0 && (
            <table className="tbl" style={{ marginTop: 12 }}>
              <tbody>
                {variacao.map((h, i) => (
                  <tr key={i}>
                    <td className="muted" style={{ fontSize: 12 }}>{h.motivo}</td>
                    <td style={{ textAlign: "right", color: h.delta >= 0 ? "var(--ok)" : "var(--fail)" }}>
                      {h.delta >= 0 ? "+" : ""}{compacto(h.delta)}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
        </div>

        <div className="panel" style={{ marginTop: 16 }}>
          <div className="row" style={{ justifyContent: "space-between" }}>
            <h2 className="section" style={{ margin: 0 }}>Termômetro da torcida</h2>
            <b>{feed.termometro.rotulo}</b>
          </div>
          <div className="termo"><div className="termo-fill" style={{ width: `${feed.termometro.atual}%` }} /></div>
          <div className="termo-serie">
            {feed.termometro.por_etapa.slice(-12).map((e) => (
              <div key={e.round} title={`Etapa ${e.round}: ${e.valor}/100`} style={{ height: `${Math.max(6, e.valor)}%` }} />
            ))}
          </div>
          <p className="muted" style={{ fontSize: 12, margin: "6px 0 0" }}>Humor dos posts de torcedores e páginas, etapa a etapa (0 a 100).</p>
        </div>

        {feed.em_alta.length > 0 && (
          <div className="panel" style={{ marginTop: 16 }}>
            <h2 className="section" style={{ marginTop: 0 }}>Em alta</h2>
            {feed.em_alta.map((t, i) => (
              <button key={t.tag} className="trend" data-nav onClick={() => setFiltro(t.tag)}>
                <span className="muted">{i + 1}</span>
                <b>{t.tag}</b>
                <span className="muted" style={{ marginLeft: "auto" }}>{compacto(t.curtidas)} curtidas</span>
              </button>
            ))}
          </div>
        )}
        <p className="muted" style={{ fontSize: 12, marginTop: 12, lineHeight: 1.5 }}>
          Rede social fictícia do Paddock. Perfis, posts e números são ficção gerada a partir dos seus resultados e das
          suas respostas na coletiva.
        </p>
      </div>
    </div>
  );
}

// ---------------------------------------------------------------- hall da fama

const ICONE: Record<string, string> = {
  estreia: "▶",
  pontos: "＋",
  podio: "◆",
  vitoria: "★",
  pole: "◎",
  volta_rapida: "⏱",
  hat_trick: "✦",
  remontada: "↗",
  marco: "◉",
  equipe: "⇄",
  titulo: "🏆",
  frase: "❝",
  premio: "🎖",
};

export function HallDaFama({ ctx }: { ctx: AppCtx }) {
  const c = ctx.active!;
  const [modo, setModo] = useState<"carreira" | "todas">("carreira");
  const [h, setH] = useState<Hall | null>(null);
  const [todas, setTodas] = useState<HallAll | null>(null);
  useEffect(() => {
    if (modo === "carreira") get<Hall>(`/api/careers/${c.id}/hall`).then(setH);
    else get<HallAll>("/api/hall").then(setTodas);
  }, [c.id, c.updated_at, modo]);

  return (
    <>
      <div className="news-filters">
        <button className={`btn ${modo === "carreira" ? "primary" : ""}`} data-nav onClick={() => setModo("carreira")}>
          Esta carreira
        </button>
        <button className={`btn ${modo === "todas" ? "primary" : ""}`} data-nav onClick={() => setModo("todas")}>
          Todas as carreiras
        </button>
      </div>
      {modo === "carreira" && h && <HallCarreira h={h} />}
      {modo === "todas" && todas && <HallTodas d={todas} />}
    </>
  );
}

function HallCarreira({ h }: { h: Hall }) {
  const t = h.totais;
  return (
    <>
      <div className="stat-cards" style={{ marginBottom: 16 }}>
        <div className="stat-card hall-gold"><b>{t.titulos}</b><span>Títulos</span></div>
        <div className="stat-card"><b>{t.vitorias}</b><span>Vitórias</span></div>
        <div className="stat-card"><b>{t.podios}</b><span>Pódios</span></div>
        <div className="stat-card"><b>{t.poles}</b><span>Poles</span></div>
        <div className="stat-card"><b>{t.voltas_rapidas}</b><span>Voltas rápidas</span></div>
        <div className="stat-card"><b>{t.pontos}</b><span>Pontos</span></div>
        <div className="stat-card"><b>{t.corridas}</b><span>Corridas</span></div>
        <div className="stat-card"><b>{t.temporadas}</b><span>Temporadas</span></div>
        <div className="stat-card hall-gold"><b>{t.premios}</b><span>Prêmios da gala</span></div>
      </div>

      <div className="grid-2" style={{ gridTemplateColumns: "1.4fr 1fr" }}>
        <div>
          <div className="panel">
            <h2 className="section" style={{ marginTop: 0 }}>Temporada a temporada</h2>
            <table className="tbl">
              <thead>
                <tr><th>Ano</th><th>Equipe</th><th>Pos</th><th>V</th><th>Pód</th><th>Poles</th><th>Pts</th></tr>
              </thead>
              <tbody>
                {h.temporadas.map((s) => (
                  <tr key={s.career_id} className={s.campeao ? "me" : ""}>
                    <td className="num">{s.ano}</td>
                    <td>
                      {s.equipe}
                      {s.campeao && " 🏆"}
                      {!s.terminada && <span className="tag">em andamento</span>}
                      {s.premios.length > 0 && <div className="muted" style={{ fontSize: 12 }}>🎖 {s.premios.join(", ")}</div>}
                    </td>
                    <td className="num">{s.posicao ? `P${s.posicao}` : "-"}</td>
                    <td>{s.vitorias}</td>
                    <td>{s.podios}</td>
                    <td>{s.poles}</td>
                    <td className="num">{s.pontos}</td>
                  </tr>
                ))}
              </tbody>
            </table>
            <p className="muted" style={{ fontSize: 12, marginTop: 10 }}>
              Equipes: {h.equipes.join(" → ")} · {compacto(h.seguidores)} seguidores
            </p>
          </div>

          <div className="panel" style={{ marginTop: 16 }}>
            <h2 className="section" style={{ marginTop: 0 }}>Momentos marcantes</h2>
            {h.momentos.length ? (
              <div className="timeline">
                {[...h.momentos].reverse().map((m, i) => (
                  <div key={i} className={`moment ${m.tipo}`}>
                    <div className="moment-ico">{ICONE[m.tipo] ?? "•"}</div>
                    <div>
                      <b>{m.titulo}</b>
                      <div className="muted" style={{ fontSize: 13 }}>
                        {m.texto} <span style={{ opacity: 0.7 }}>· {m.ano}</span>
                      </div>
                    </div>
                  </div>
                ))}
              </div>
            ) : (
              <p className="muted">A história começa na primeira corrida.</p>
            )}
          </div>
        </div>

        <div className="panel">
          <h2 className="section" style={{ marginTop: 0 }}>Recordes da carreira</h2>
          {h.recordes.length ? (
            h.recordes.map((r) => (
              <div key={r.titulo} className="record-row">
                <div>
                  <b>{r.titulo}</b>
                  <div className="muted" style={{ fontSize: 12 }}>{r.detalhe}</div>
                </div>
                <div className="record-val">{r.valor}</div>
              </div>
            ))
          ) : (
            <p className="muted">Sem recordes ainda.</p>
          )}
          <p className="muted" style={{ fontSize: 12, marginTop: 12, lineHeight: 1.5 }}>
            Soma todas as temporadas desta carreira, só com as corridas capturadas ou lançadas por você.
          </p>
        </div>
      </div>
    </>
  );
}

function HallTodas({ d }: { d: HallAll }) {
  const g = d.geral;
  return (
    <>
      <div className="stat-cards" style={{ marginBottom: 16 }}>
        <div className="stat-card hall-gold"><b>{g.titulos}</b><span>Títulos</span></div>
        <div className="stat-card"><b>{g.vitorias}</b><span>Vitórias</span></div>
        <div className="stat-card"><b>{g.podios}</b><span>Pódios</span></div>
        <div className="stat-card"><b>{g.poles}</b><span>Poles</span></div>
        <div className="stat-card"><b>{g.pontos}</b><span>Pontos</span></div>
        <div className="stat-card"><b>{g.corridas}</b><span>Corridas</span></div>
        <div className="stat-card"><b>{g.temporadas}</b><span>Temporadas</span></div>
      </div>
      <div className="panel">
        <h2 className="section" style={{ marginTop: 0 }}>Suas carreiras</h2>
        <table className="tbl">
          <thead>
            <tr><th>Piloto</th><th>Anos</th><th>Equipes</th><th>Títulos</th><th>V</th><th>Pód</th><th>Pts</th></tr>
          </thead>
          <tbody>
            {d.carreiras.map((c) => (
              <tr key={c.raiz}>
                <td><b>#{c.numero} {c.piloto}</b></td>
                <td>{c.anos[0]}{c.anos.length > 1 ? `–${c.anos[c.anos.length - 1]}` : ""}</td>
                <td>{c.equipes.join(" → ")}</td>
                <td className="num">{c.totais.titulos}</td>
                <td>{c.totais.vitorias}</td>
                <td>{c.totais.podios}</td>
                <td className="num">{c.totais.pontos}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </>
  );
}
