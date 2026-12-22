import { useEffect, useRef, useState } from "react";
import type { AppCtx } from "../App";
import { get, lapTime } from "../lib/api";
import { native, salvarTexto, type MonitorInfo } from "../lib/native";
import { useAutoFocus } from "../lib/nav";
import { corLegivel, gapTorre, porTempo, useComunicados, useLive, type Comunicado, type Live } from "../lib/corrida";
import { Clima, Comunicados, Faixa, MapaPista, nomePneu, Pneu } from "../components/Corrida";
import { LinhasPorVolta } from "../components/Graficos";

export default function RaceControl({ ctx, sessao }: { ctx: AppCtx; sessao?: string }) {
  const [aba, setAba] = useState<"vivo" | "gps">(sessao ? "gps" : "vivo");
  useAutoFocus(aba);
  return (
    <>
      <div className="row" style={{ justifyContent: "space-between", alignItems: "flex-end" }}>
        <div>
          <div className="eyebrow">Direção de prova</div>
          <h1 className="display page-title">Race Control</h1>
        </div>
        <AbrirTv ctx={ctx} />
      </div>
      <div className="tabs">
        {([["vivo", "Ao vivo"], ["gps", "Fins de semana"]] as const).map(([id, nome]) => (
          <button key={id} data-nav data-autofocus={id === aba ? true : undefined} className={`tab ${id === aba ? "active" : ""}`} onClick={() => setAba(id)}>
            {nome}
          </button>
        ))}
      </div>
      {aba === "vivo" ? <AoVivo /> : <FinsDeSemana ctx={ctx} sessao={sessao} />}
    </>
  );
}

// ---------------------------------------------------------------- modo TV

const CHAVE_MONITOR = "paddock.tv.monitor";
const JANELA = "janela";

function AbrirTv({ ctx }: { ctx: AppCtx }) {
  const [monitores, setMonitores] = useState<MonitorInfo[]>([]);
  const [alvo, setAlvo] = useState(JANELA);
  useEffect(() => {
    native
      .listMonitors()
      .then((l) => {
        if (!l) return;
        setMonitores(l);
        const salvo = localStorage.getItem(CHAVE_MONITOR);
        if (salvo === JANELA || l.some((m) => m.nome === salvo)) setAlvo(salvo!);
        // sem escolha salva: a segunda tela, se existir; o principal é o do jogo
        else setAlvo(l.find((m) => !m.principal)?.nome ?? JANELA);
      })
      .catch(() => {});
  }, []);

  const abrir = async () => {
    try {
      await native.openTv(alvo === JANELA ? null : alvo);
    } catch (e) {
      ctx.toast(`Não deu para abrir a TV: ${e}`);
    }
  };

  return (
    <div className="row" style={{ marginBottom: 20 }}>
      <select
        className="input"
        data-nav
        aria-label="Onde abrir a TV"
        value={alvo}
        onChange={(e) => {
          setAlvo(e.target.value);
          localStorage.setItem(CHAVE_MONITOR, e.target.value);
        }}
      >
        <option value={JANELA}>Em janela</option>
        {monitores.map((m, i) => (
          <option key={m.nome} value={m.nome}>
            Monitor {i + 1} · {m.largura}×{m.altura}
            {m.principal ? " (principal)" : ""}
          </option>
        ))}
      </select>
      <button className="btn primary" data-nav onClick={abrir}>Abrir modo TV</button>
    </div>
  );
}

// ---------------------------------------------------------------- ao vivo

function AoVivo() {
  const d = useLive();
  const eventos = useComunicados(d?.ativo ? d.session_uid : undefined, 40);
  if (!d) return null;
  if (!d.ativo)
    return (
      <div className="panel">
        <b>Nenhuma sessão rolando agora.</b>
        <p className="muted" style={{ marginBottom: 0 }}>Entre numa sessão no F1 25 com a telemetria ligada e a torre aparece sozinha.</p>
      </div>
    );
  return <Torre d={d} eventos={eventos} />;
}

const nivelDano = (v: number) => (v >= 60 ? "ov-fim" : v >= 25 ? "ov-atencao" : "muted");

function Torre({ d, eventos }: { d: Live; eventos: Comunicado[] }) {
  const tempo = porTempo(d.categoria);
  return (
    <>
      <div className="rc-head">
        <span className="rc-pista">{d.pista}</span>
        <span className="tag">{d.sessao}</span>
        {d.safety_car && <span className="rc-sc">{d.safety_car} na pista</span>}
        <div className="spacer" />
        <span className="rc-volta">Volta {d.volta ?? "-"}{!tempo && d.total_voltas ? ` / ${d.total_voltas}` : ""}</span>
      </div>
      {d.previsao?.length > 0 && <Clima previsao={d.previsao} />}
      <div className="rc-grid">
        <div className="panel">
          <table className="tbl compacta">
            <thead>
              <tr>
                <th>Pos</th><th>Piloto</th><th>Pneu</th>
                <th className="dir">{tempo ? "Melhor" : "Última"}</th>
                <th className="dir">{tempo ? "Diferença" : "Gap"}</th>
                {!tempo && <><th className="dir">Asa</th><th className="dir">Motor</th><th className="dir">Paradas</th></>}
              </tr>
            </thead>
            <tbody>
              {d.torre.map((c, i) => (
                <tr key={c.idx} className={c.idx === d.player_idx ? "me" : ""}>
                  <td className="num">{tempo ? i + 1 : c.pos}</td>
                  <td>
                    <Faixa cor={c.cor} />{c.piloto}
                    {c.punicao_s > 0 && <span className="ov-fim"> +{c.punicao_s}s</span>}
                  </td>
                  <td>{c.pit ? <b className="ov-ok">BOX</b> : <><Pneu tipo={c.pneu} /> <span className="muted">{c.pneu_voltas}v</span></>}</td>
                  <td className="dir">{lapTime(tempo ? c.melhor_volta_ms : c.ultima_volta_ms)}</td>
                  <td className="dir">{tempo && gapTorre(c, i, d.torre, d.categoria) === lapTime(c.melhor_volta_ms) ? "melhor" : gapTorre(c, i, d.torre, d.categoria)}</td>
                  {!tempo && (
                    <>
                      <td className={`dir ${nivelDano(c.dano_asa)}`}>{c.dano_asa}%</td>
                      <td className={`dir ${nivelDano(c.dano_motor)}`}>{c.dano_motor}%</td>
                      <td className="dir">{c.paradas}</td>
                    </>
                  )}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        <div>
          <div className="panel"><MapaPista trackId={d.track_id} carros={d.mapa} jogador={d.player_idx} /></div>
          <div className="panel" style={{ marginTop: 16 }}>
            <h2 className="section" style={{ marginTop: 0 }}>Direção de prova</h2>
            <div className="rc-feed"><Comunicados lista={eventos} /></div>
          </div>
        </div>
      </div>
    </>
  );
}

// ---------------------------------------------------------------- fins de semana

interface SessaoGp {
  session_uid: string;
  session_type: number;
  categoria: string;
  session_label: string;
  situacao: string;
  player_idx: number | null;
}

interface Gp {
  track_id: number;
  track_name: string;
  inicio: string;
  vencedor: string | null;
  reinicios: number;
  sessoes: SessaoGp[];
}

const PONTUA = ["corrida", "sprint"];

function FinsDeSemana({ ctx, sessao }: { ctx: AppCtx; sessao?: string }) {
  const [gps, setGps] = useState<Gp[] | null>(null);
  const [aberto, setAberto] = useState<Gp | null>(null);
  const [erro, setErro] = useState(false);
  useEffect(() => {
    get<Gp[]>("/api/weekends")
      .then((l) => {
        setGps(l);
        if (sessao) setAberto(l.find((g) => g.sessoes.some((s) => s.session_uid === sessao)) ?? null);
      })
      .catch(() => setErro(true));
  }, [sessao]);
  useAutoFocus(aberto?.inicio);

  if (erro) return <p className="error">Não deu para ler as corridas gravadas. Volte e abra esta tela de novo.</p>;
  if (!gps) return null;
  if (aberto) return <DetalheGp ctx={ctx} gp={aberto} inicial={sessao} voltar={() => setAberto(null)} />;
  if (!gps.length)
    return <div className="panel muted">Nenhum fim de semana gravado ainda. Termine uma sessão no jogo com a telemetria ligada.</div>;
  return (
    <>
      {gps.map((g) => (
        <button key={g.inicio + g.track_id} className="gp-card" data-nav onClick={() => setAberto(g)}>
          <span className="tile-title">{g.track_name || "Pista desconhecida"}</span>
          <span className="muted">
            {new Date(g.inicio.replace(" ", "T") + "Z").toLocaleDateString("pt-BR")} · {g.sessoes.map((s) => s.session_label).join(", ")}
            {g.reinicios > 0 && ` · ${g.reinicios} ${g.reinicios === 1 ? "reinício" : "reinícios"}`}
          </span>
          <span className="spacer" />
          {g.vencedor && <span>Vencedor: <b>{g.vencedor}</b></span>}
        </button>
      ))}
    </>
  );
}

function DetalheGp({ ctx, gp, inicial, voltar }: { ctx: AppCtx; gp: Gp; inicial?: string; voltar: () => void }) {
  const padrao =
    gp.sessoes.find((s) => s.session_uid === inicial) ??
    gp.sessoes.find((s) => s.categoria === "corrida") ??
    gp.sessoes[gp.sessoes.length - 1];
  const [atual, setAtual] = useState(padrao);
  const [exportando, setExportando] = useState(false);
  useAutoFocus(exportando);
  if (exportando) return <Exportar ctx={ctx} gp={gp} voltar={() => setExportando(false)} />;
  return (
    <>
      <div className="row">
        <button className="btn" data-nav data-autofocus onClick={voltar}>← Todos os fins de semana</button>
        <span className="rc-pista">{gp.track_name}</span>
        <span className="spacer" />
        <button className="btn primary" data-nav onClick={() => setExportando(true)}>Exportar tudo em texto</button>
      </div>
      <div className="tabs" style={{ marginTop: 12 }}>
        {gp.sessoes.map((s) => (
          <button key={s.session_uid} data-nav className={`tab ${s === atual ? "active" : ""}`} onClick={() => setAtual(s)}>
            {s.session_label}{s.situacao === "nao_concluida" ? " (não concluída)" : ""}
          </button>
        ))}
      </div>
      <Analise key={atual.session_uid} s={atual} />
    </>
  );
}

function Exportar({ ctx, gp, voltar }: { ctx: AppCtx; gp: Gp; voltar: () => void }) {
  const [doc, setDoc] = useState<{ arquivo: string; texto: string } | null>(null);
  const [erro, setErro] = useState(false);
  const caixa = useRef<HTMLTextAreaElement>(null);
  useEffect(() => {
    get<{ arquivo: string; texto: string }>(`/api/weekends/export?uid=${gp.sessoes[0].session_uid}`)
      .then(setDoc)
      .catch(() => setErro(true));
  }, [gp]);

  const copiar = async () => {
    if (!doc) return;
    try {
      await navigator.clipboard.writeText(doc.texto);
      ctx.toast("Texto copiado. É só colar onde quiser.");
    } catch {
      caixa.current?.focus();
      caixa.current?.select();
      ctx.toast("Não deu para copiar sozinho. O texto está selecionado: aperte Ctrl+C.");
    }
  };
  const salvar = async () => {
    if (!doc) return;
    try {
      const caminho = await salvarTexto(doc.arquivo, doc.texto);
      if (caminho) ctx.toast(`Texto salvo em ${caminho}`);
    } catch (e) {
      ctx.toast(`Não deu para salvar o arquivo: ${e}`);
    }
  };

  return (
    <>
      <div className="row">
        <button className="btn" data-nav data-autofocus onClick={voltar}>← Voltar para a análise</button>
        <span className="rc-pista">{gp.track_name}</span>
        <span className="spacer" />
        <button className="btn primary" data-nav disabled={!doc} onClick={copiar}>Copiar tudo</button>
        <button className="btn" data-nav disabled={!doc} onClick={salvar}>Salvar em .txt</button>
      </div>
      {erro && <p className="error">Não deu para montar o texto. Volte e tente de novo.</p>}
      {!erro && !doc && <p className="muted">Montando o texto do fim de semana...</p>}
      {doc && (
        <>
          <p className="muted">
            Todas as sessões do fim de semana, com {doc.texto.length.toLocaleString("pt-BR")} caracteres.
          </p>
          <textarea ref={caixa} className="input exportado" readOnly value={doc.texto} aria-label="Fim de semana em texto" />
        </>
      )}
    </>
  );
}

interface Resultado {
  vehicle_idx: number;
  position: number;
  driver_name: string;
  team_name: string;
  cor?: string;
  grid_position: number;
  num_laps: number;
  points: number;
  num_pit_stops: number;
  best_lap_ms: number;
  penalties_time: number;
  result_status: string;
}
interface PilotoBase { idx: number; nome: string; equipe: string; cor?: string }
interface Dados {
  sessao: { results: Resultado[]; events: Comunicado[] };
  posicoes: { voltas: number; pilotos: (PilotoBase & { pontos: { volta: number; pos: number }[] })[] };
  ritmo: { pilotos: (PilotoBase & { voltas: { volta: number; ms: number; valida: boolean }[]; stints: { num: number; fim: number; pneu: string }[]; melhor_ms: number | null; media_ms: number | null })[] };
  setores: { pilotos: (PilotoBase & { s1: number | null; s2: number | null; s3: number | null; melhor_ms: number; ideal_ms: number | null; perdido_ms: number | null; desvio_ms: number | null; roxo: number[] })[] };
  momentos: { momentos: Comunicado[] };
  estrategia: { movimentos: { tipo: string; quem: string; sobre: string; volta_parada: number; volta_parada_rival: number; posicao_antes: number; posicao_depois: number }[] };
}

const FORA: Record<string, string> = {
  "nao terminou": "não terminou",
  abandonou: "abandonou",
  desclassificado: "desclassificado",
  "nao classificado": "não classificado",
};
const seg = (ms: number | null) => (ms == null ? "-" : (ms / 1000).toFixed(3));

function Analise({ s }: { s: SessaoGp }) {
  const [d, setD] = useState<Dados | null>(null);
  const [erro, setErro] = useState(false);
  useEffect(() => {
    let vivo = true;
    const u = `/api/sessions/${s.session_uid}`;
    Promise.all([
      get<Dados["sessao"]>(u),
      get<Dados["posicoes"]>(`${u}/positions`),
      get<Dados["ritmo"]>(`${u}/pace`),
      get<Dados["setores"]>(`${u}/sectors`),
      get<Dados["momentos"]>(`${u}/highlights`),
      get<Dados["estrategia"]>(`${u}/strategy`),
    ])
      .then(([sessao, posicoes, ritmo, setores, momentos, estrategia]) => vivo && setD({ sessao, posicoes, ritmo, setores, momentos, estrategia }))
      .catch(() => vivo && setErro(true));
    return () => {
      vivo = false;
    };
  }, [s.session_uid]);

  if (erro) return <p className="error">Não deu para ler esta sessão. Abra o fim de semana de novo.</p>;
  if (!d) return <p className="muted">Carregando a sessão...</p>;
  const corrida = PONTUA.includes(s.categoria);
  const eu = s.player_idx;
  const { results } = d.sessao;
  // no gráfico começam acesos você e os três primeiros
  const base = corrida ? results.slice(0, 3).map((r) => r.vehicle_idx) : d.ritmo.pilotos.slice(0, 3).map((p) => p.idx);
  const acesos = [...new Set([...(eu != null ? [eu] : []), ...base])];

  return (
    <div className="analise">
      <section className="panel">
        <h2 className="section">{corrida ? "Resultado final" : s.categoria === "treino" ? "Tempos do treino" : "Classificação"}</h2>
        {results.length === 0 ? (
          <p className="muted">O jogo não mandou a classificação final desta sessão. O ritmo gravado está logo abaixo.</p>
        ) : (
          <table className="tbl compacta">
            <thead>
              <tr>
                <th>Pos</th><th>Piloto</th><th>Equipe</th>
                {corrida && <><th className="dir">Grid</th><th className="dir">Voltas</th><th className="dir">Paradas</th></>}
                <th className="dir">Melhor volta</th>
                {corrida && <><th className="dir">Punição</th><th className="dir">Pontos</th></>}
              </tr>
            </thead>
            <tbody>
              {results.map((r) => (
                <tr key={r.vehicle_idx} className={r.vehicle_idx === eu ? "me" : ""}>
                  <td className="num">{r.position}</td>
                  <td><Faixa cor={r.cor} />{r.driver_name}{corrida && FORA[r.result_status] && <span className="tag">{FORA[r.result_status]}</span>}</td>
                  <td className="muted">{r.team_name}</td>
                  {corrida && <><td className="dir">{r.grid_position || "-"}</td><td className="dir">{r.num_laps}</td><td className="dir">{r.num_pit_stops}</td></>}
                  <td className="dir">{lapTime(r.best_lap_ms)}</td>
                  {corrida && <><td className="dir">{r.penalties_time ? `+${r.penalties_time}s` : "-"}</td><td className="dir"><b>{r.points}</b></td></>}
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </section>

      {corrida && (
        <>
          <section className="panel">
            <h2 className="section">Melhores momentos</h2>
            {d.momentos.momentos.length === 0 && <p className="muted">Corrida sem incidentes registrados.</p>}
            {d.momentos.momentos.map((m, i) => (
              <div key={i} className={`comunicado ${m.severity}`}><b>{m.headline}</b><span className="muted">{m.body}</span></div>
            ))}
          </section>
          <section className="panel">
            <h2 className="section">Evolução de posições</h2>
            <Posicoes d={d.posicoes} acesos={acesos} />
          </section>
          <section className="panel">
            <h2 className="section">Estratégia</h2>
            <Stints pilotos={d.ritmo.pilotos} ordem={results.map((r) => r.vehicle_idx)} />
            {d.estrategia.movimentos.map((m, i) => (
              <p key={i} style={{ margin: "10px 0 0" }}>
                <span className="tag">{m.tipo}</span> <b>{m.quem}</b> sobre {m.sobre}: parou na volta {m.volta_parada} contra {m.volta_parada_rival} e
                foi de P{m.posicao_antes} para P{m.posicao_depois}
              </p>
            ))}
            {d.estrategia.movimentos.length > 0 && (
              <p className="muted" style={{ fontSize: 12 }}>
                Leitura automática a partir das paradas e das posições. Safety car, abandono e punição também mudam a ordem.
              </p>
            )}
          </section>
        </>
      )}

      <section className="panel">
        <h2 className="section">Ritmo volta a volta</h2>
        <Ritmo pilotos={d.ritmo.pilotos} acesos={acesos} />
      </section>

      <section className="panel">
        <h2 className="section">Setores e consistência</h2>
        {d.setores.pilotos.length === 0 ? (
          <p className="muted">Nenhuma volta válida nesta sessão.</p>
        ) : (
          <>
            <table className="tbl compacta">
              <thead>
                <tr>
                  <th>Piloto</th><th className="dir">S1</th><th className="dir">S2</th><th className="dir">S3</th>
                  <th className="dir">Melhor</th><th className="dir">Ideal</th><th className="dir">Perdeu</th><th className="dir">Variação</th>
                </tr>
              </thead>
              <tbody>
                {d.setores.pilotos.map((p) => (
                  <tr key={p.idx} className={p.idx === eu ? "me" : ""}>
                    <td><Faixa cor={p.cor} />{p.nome}</td>
                    {([1, 2, 3] as const).map((n) => (
                      <td key={n} className={`dir ${p.roxo.includes(n) ? "roxo" : ""}`}>{seg(p[`s${n}`])}</td>
                    ))}
                    <td className="dir">{lapTime(p.melhor_ms)}</td>
                    <td className="dir">{lapTime(p.ideal_ms)}</td>
                    <td className="dir">{p.perdido_ms != null ? `+${seg(p.perdido_ms)}` : "-"}</td>
                    <td className="dir">{seg(p.desvio_ms)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
            <p className="muted" style={{ fontSize: 12, marginBottom: 0 }}>
              Roxo é o melhor setor da sessão. Ideal soma os três melhores setores do piloto, e Perdeu é a distância dele para
              essa volta. Variação menor quer dizer ritmo mais constante.
            </p>
          </>
        )}
      </section>

      <section className="panel">
        <h2 className="section">Comunicados</h2>
        <div className="rc-feed"><Comunicados lista={d.sessao.events} /></div>
      </section>
    </div>
  );
}

function Posicoes({ d, acesos }: { d: Dados["posicoes"]; acesos: number[] }) {
  if (!d.pilotos.length) return <p className="muted">O jogo não mandou as posições por volta desta corrida.</p>;
  const ultimo = Math.max(...d.pilotos.flatMap((p) => p.pontos.map((x) => x.pos)));
  return (
    <LinhasPorVolta
      series={d.pilotos.map((p) => ({ ...p, pontos: p.pontos.map((x) => ({ volta: x.volta, v: x.pos })) }))}
      iniciais={acesos}
      altura={420}
      dominio={[1, ultimo]}
      marcas={[1, 5, 10, 15, 20].filter((n) => n <= ultimo)}
      formato={(v) => `P${v}`}
      rotulo="Posição de cada carro por volta"
    />
  );
}

function Ritmo({ pilotos, acesos }: { pilotos: Dados["ritmo"]["pilotos"]; acesos: number[] }) {
  const tempos = pilotos.flatMap((p) => p.voltas.map((v) => v.ms).filter(Boolean)).sort((a, b) => a - b);
  if (!tempos.length) return <p className="muted">Nenhum tempo de volta gravado nesta sessão.</p>;
  // volta de box e de safety car esmagariam a escala: corta acima de 107%
  const lo = tempos[0];
  const hi = Math.max(lo + 500, tempos.filter((t) => t <= lo * 1.07).slice(-1)[0]);
  return (
    <>
      <LinhasPorVolta
        series={pilotos.map((p) => ({ ...p, pontos: p.voltas.filter((v) => v.ms && v.ms <= hi).map((v) => ({ volta: v.volta, v: v.ms })) }))}
        iniciais={acesos}
        altura={320}
        dominio={[lo, hi]}
        marcas={[0, 0.25, 0.5, 0.75, 1].map((f) => Math.round(lo + (hi - lo) * f))}
        formato={(v) => lapTime(v)}
        rotulo="Tempo de cada volta"
      />
      <p className="muted" style={{ fontSize: 12, marginBottom: 0 }}>Mais alto é mais rápido. Voltas acima de 107% da melhor, como as de box, ficam fora do gráfico.</p>
    </>
  );
}

function Stints({ pilotos, ordem }: { pilotos: Dados["ritmo"]["pilotos"]; ordem: number[] }) {
  const lugar = (i: number) => (ordem.includes(i) ? ordem.indexOf(i) : 99);
  const lista = pilotos.filter((p) => p.stints.length && p.voltas.length).sort((a, b) => lugar(a.idx) - lugar(b.idx));
  if (!lista.length) return <p className="muted">O jogo não mandou os pneus usados nesta corrida.</p>;
  const total = Math.max(...lista.flatMap((p) => p.voltas.map((v) => v.volta)));
  return (
    <div className="stints">
      {lista.map((p) => {
        const fim = Math.max(...p.voltas.map((v) => v.volta));
        let de = 0;
        return (
          <div key={p.idx} className="stint-linha">
            <span><i className="faixa" style={{ background: corLegivel(p.cor) }} />{p.nome}</span>
            <div>
              {p.stints.map((st) => {
                const ate = st.fim === 255 || st.fim === 0 ? fim : Math.min(st.fim, fim);
                const n = ate - de;
                const inicio = de + 1;
                de = Math.max(de, ate);
                return n > 0 ? (
                  <b key={st.num} className={`stint ${st.pneu}`} style={{ width: `${(n / total) * 100}%` }} title={`${nomePneu(st.pneu)}, volta ${inicio} a ${ate}`}>
                    {n / total > 0.09 ? `${nomePneu(st.pneu)} ${n}` : n}
                  </b>
                ) : null;
              })}
            </div>
          </div>
        );
      })}
    </div>
  );
}
