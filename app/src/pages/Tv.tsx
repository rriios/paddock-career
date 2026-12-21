// Modo TV: janela própria, em tela cheia na segunda tela. Só leitura.
// O backend diz a fase: antes da corrida, grid, pista ou pós-corrida.

import { useEffect, useRef, useState } from "react";
import { get, lapTime, type Briefing, type LinhaCampeonato } from "../lib/api";
import { native } from "../lib/native";
import { corLegivel, gapTorre, porTempo, useComunicados, type Live, type Previsao } from "../lib/corrida";
import { Clima, Comunicados, Faixa, MapaPista, Movimento, Pneu } from "../components/Corrida";

interface Cartao {
  id: string;
  tipo: string;
  rotulo: string;
  titulo: string;
  texto: string;
  cor?: string | null;
  urgente: boolean;
}

interface Pre {
  grid: { pos: number; piloto: string; equipe: string; jogador: boolean; cor?: string }[];
  origem_grid: "jogo" | "quali" | null;
  previsao: Previsao[];
  briefing: Briefing | null;
}

interface Pos {
  pista: string;
  sessao: string;
  gp: string | null;
  resultado: { pos: number; piloto: string; equipe: string; grid: number | null; pontos: number; fora: boolean; melhor_ms: number; jogador: boolean; cor?: string }[];
  manchetes: { id: number; categoria: string; manchete: string; texto: string; veiculo: string | null }[];
  campeonato: LinhaCampeonato[] | null;
}

interface TvData {
  fase: "espera" | "pre" | "grid" | "pista" | "pos";
  live: Live | null;
  rival: string | null;
  campeonato: { pilotos: LinhaCampeonato[] } | null;
  cartoes: Cartao[];
  pre: Pre | null;
  pos: Pos | null;
}

export default function Tv() {
  const [d, setD] = useState<TvData | null>(null);
  useEffect(() => {
    let vivo = true;
    const tick = () =>
      get<TvData>("/api/tv")
        .then((r) => {
          if (vivo) setD(r);
        })
        .catch(() => {}); // backend reiniciando: segura a última imagem
    tick();
    const t = setInterval(tick, 1000);
    const tecla = (e: KeyboardEvent) => e.key === "Escape" && native.closeTv();
    window.addEventListener("keydown", tecla);
    return () => {
      vivo = false;
      clearInterval(t);
      window.removeEventListener("keydown", tecla);
    };
  }, []);

  return (
    <div className="tv">
      {d?.fase === "pista" && d.live ? (
        <Transmissao d={d} live={d.live} />
      ) : d?.pre ? (
        <PreCorrida p={d.pre} live={d.live} />
      ) : d?.pos ? (
        <PosCorrida p={d.pos} />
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

const pts = (n: number) => `${n} ${n === 1 ? "ponto" : "pontos"}`;

/** Número que avança a cada `ms`, pra revezar o que divide o mesmo espaço. */
function useVez(ms: number): number {
  const [n, setN] = useState(0);
  useEffect(() => {
    const t = setInterval(() => setN((x) => x + 1), ms);
    return () => clearInterval(t);
  }, [ms]);
  return n;
}

// ---------------------------------------------------------------- na pista

function Transmissao({ d, live }: { d: TvData; live: Live }) {
  const eventos = useComunicados(live.session_uid, 5);
  const vez = useVez(14000);
  const tempo = porTempo(live.categoria);
  const mostraCampeonato = !!d.campeonato && vez % 2 === 1;
  return (
    <>
      <header className="tv-topo">
        <b className="tv-pista">{live.pista}</b>
        <span className="tv-sessao">{live.sessao}</span>
        {live.safety_car && <span className="rc-sc">{live.safety_car} na pista</span>}
        <div className="spacer" />
        {(live.previsao ?? []).slice(0, 3).map((p, i) => (
          <span key={i} className="tv-clima">
            {p.minutos === 0 ? "agora" : `+${p.minutos} min`} <b>{p.clima}</b> <span className={p.chuva >= 50 ? "chuva" : ""}>{p.chuva}%</span>
          </span>
        ))}
        {!tempo && <b className="tv-volta">{live.volta ?? "-"}{live.total_voltas ? `/${live.total_voltas}` : ""}</b>}
      </header>
      <main className="tv-corpo">
        <div className="tv-torre" style={{ gridTemplateRows: `repeat(${Math.max(live.torre.length, 20)}, 1fr)` }}>
          {live.torre.map((c, i) => (
            <div key={c.idx} className={`tv-linha ${c.idx === live.player_idx ? "eu" : ""}`}>
              <b className="tv-pos">{tempo ? i + 1 : c.pos}</b>
              <Faixa cor={c.cor} />
              <span className="tv-nome">
                {c.piloto}
                {c.piloto === d.rival && <span className="tv-rival">rival</span>}
                {c.punicao_s > 0 && <em>+{c.punicao_s}s</em>}
              </span>
              <span>{c.pit ? <b className="ov-ok">BOX</b> : <Pneu tipo={c.pneu} />}</span>
              <span className="tv-gap">{gapTorre(c, i, live.torre, live.categoria)}</span>
            </div>
          ))}
        </div>
        <div className="tv-lado">
          <div className="tv-mapa"><MapaPista trackId={live.track_id} carros={live.mapa} jogador={live.player_idx} /></div>
          <Destaque cartoes={d.cartoes} />
          <div className="tv-direcao">
            {mostraCampeonato ? (
              <>
                <h2 className="section">Campeonato se acabasse agora</h2>
                <TabelaCampeonato linhas={d.campeonato!.pilotos} n={8} />
              </>
            ) : (
              <>
                <h2 className="section">Direção de prova</h2>
                <Comunicados lista={eventos} />
              </>
            )}
          </div>
        </div>
      </main>
    </>
  );
}

const TEMPO_CARTAO = 7000;

/** Um cartão por vez. Urgente novo entra na frente, uma vez só; sem urgente,
 *  brigas e rival revezam com os números sempre atualizados. */
function Destaque({ cartoes }: { cartoes: Cartao[] }) {
  const vistos = useRef(new Set<string>());
  const giro = useRef(0);
  const noAr = useRef<{ c: Cartao; desde: number } | null>(null);
  const [c, setC] = useState<Cartao | null>(null);

  useEffect(() => {
    const agora = Date.now();
    const a = noAr.current;
    const vencido = !a || agora - a.desde >= TEMPO_CARTAO;
    const fresco = a && cartoes.find((x) => x.id === a.c.id);
    const urgente = cartoes.filter((x) => x.urgente && !vistos.current.has(x.id)).slice(-1)[0];
    if (urgente && (vencido || !a.c.urgente)) {
      vistos.current.add(urgente.id);
      noAr.current = { c: urgente, desde: agora };
    } else if (!vencido && (fresco || a.c.urgente)) {
      // urgente fica o tempo dele mesmo que o evento já tenha saído da lista
      noAr.current = { ...a, c: fresco ?? a.c };
    } else {
      const outros = cartoes.filter((x) => !x.urgente);
      noAr.current = outros.length ? { c: outros[giro.current++ % outros.length], desde: agora } : null;
    }
    setC(noAr.current?.c ?? null);
  }, [cartoes]);

  if (!c) return null;
  return (
    <div key={c.id} className={`tv-cartao ${c.tipo}`} style={{ borderLeftColor: c.cor ? corLegivel(c.cor) : undefined }}>
      <span className="tv-rotulo">{c.rotulo}</span>
      <b>{c.titulo}</b>
      <span>{c.texto}</span>
    </div>
  );
}

/** Os primeiros da tabela; se você está fora deles, entra no lugar do último. */
function TabelaCampeonato({ linhas, n }: { linhas: LinhaCampeonato[]; n: number }) {
  const eu = linhas.find((l) => l.jogador);
  const lista = eu && eu.pos > n ? [...linhas.slice(0, n - 1), eu] : linhas.slice(0, n);
  return (
    <div className="tv-camp">
      {lista.map((l) => (
        <div key={l.piloto} className={l.jogador ? "eu" : ""}>
          <b className="tv-pos">{l.pos}</b>
          <Faixa cor={l.cor} />
          <span className="tv-nome">{l.piloto}</span>
          <Movimento pos={l.pos} antes={l.pos_antes} />
          <span className="ov-ok">{l.ganho ? `+${l.ganho}` : ""}</span>
          <b className="tv-gap">{l.pontos}</b>
        </div>
      ))}
    </div>
  );
}

// ---------------------------------------------------------------- antes da corrida

function PreCorrida({ p, live }: { p: Pre; live: Live | null }) {
  const b = p.briefing;
  const etapa = b?.etapa;
  const ultimo = b?.historico?.slice(-1)[0]?.corrida;
  const r = b?.rival;
  const camp = b?.campeonato;
  return (
    <>
      <header className="tv-topo">
        <b className="tv-pista">{etapa?.gp_name ?? live?.pista}</b>
        <span className="tv-sessao">{live ? "No grid, esperando a largada" : `Etapa ${etapa?.round}`}</span>
      </header>
      <main className="tv-corpo">
        <div className="tv-pre">
          {p.grid.length > 0 ? (
            <>
              <h2 className="section">{p.origem_grid === "jogo" ? "Grid de largada" : "Resultado da quali"}</h2>
              <div className="tv-grid" style={{ gridTemplateRows: `repeat(${Math.ceil(p.grid.length / 2)}, 1fr)` }}>
                {p.grid.map((g) => (
                  <div key={g.piloto} className={g.jogador ? "eu" : ""}>
                    <b className="tv-pos">{g.pos}</b>
                    <Faixa cor={g.cor} />
                    <span className="tv-nome">{g.piloto}</span>
                  </div>
                ))}
              </div>
            </>
          ) : (
            <div className="tv-capa">
              <div className="eyebrow">Próxima etapa</div>
              <div className="display">{etapa?.gp_name}</div>
              <p className="muted">O grid aparece aqui depois da quali.</p>
            </div>
          )}
        </div>
        <div className="tv-lado tv-info">
          {p.previsao.length > 0 && (
            <section><h2 className="section">Previsão</h2><Clima previsao={p.previsao.slice(0, 4)} /></section>
          )}
          {r && (
            <section>
              <h2 className="section">Seu rival</h2>
              <b className="tv-grande">{r.piloto}</b>
              <p>{r.equipe}. {pts(r.pontos)} contra {r.seus_pontos} seus.</p>
              <p className="muted">Corridas: você {r.placar.corrida.voce} x {r.placar.corrida.rival}. Quali: você {r.placar.quali.voce} x {r.placar.quali.rival}.</p>
            </section>
          )}
          {camp && (
            <section>
              <h2 className="section">Você no campeonato</h2>
              <b className="tv-grande">P{camp.pos} · {pts(camp.pontos)}</b>
              {camp.frente && <p>{camp.frente.piloto} está {pts(camp.frente.diferenca)} à frente.</p>}
              {camp.atras && <p>{camp.atras.piloto} está {pts(-camp.atras.diferenca)} atrás.</p>}
            </section>
          )}
          {b && (b.meta_posicao || b.melhor_volta_ms || ultimo) && (
            <section>
              <h2 className="section">Nesta pista</h2>
              {b.meta_posicao && <p>A equipe espera P{b.meta_posicao} ou melhor.</p>}
              {ultimo && <p>Na última vez: {ultimo.dnf ? "abandono" : `P${ultimo.posicao}`}.</p>}
              {b.melhor_volta_ms && <p>Sua melhor volta: {lapTime(b.melhor_volta_ms)}.</p>}
            </section>
          )}
        </div>
      </main>
    </>
  );
}

// ---------------------------------------------------------------- depois da corrida

function PosCorrida({ p }: { p: Pos }) {
  const podio = p.resultado.filter((r) => r.pos <= 3);
  const eu = p.resultado.find((r) => r.jogador);
  const ganho = eu?.grid ? eu.grid - eu.pos : 0;
  return (
    <>
      <header className="tv-topo">
        <b className="tv-pista">{p.gp ?? p.pista}</b>
        <span className="tv-sessao">{p.sessao}, resultado final</span>
      </header>
      <main className="tv-corpo">
        <div className="tv-pre">
          <div className="tv-podio">
            {podio.map((r) => (
              <div key={r.pos} className={`p${r.pos} ${r.jogador ? "eu" : ""}`} style={{ borderTopColor: corLegivel(r.cor) }}>
                <b className="tv-lugar">{r.pos}</b>
                <b>{r.piloto}</b>
                <span className="muted">{r.equipe}</span>
              </div>
            ))}
          </div>
          {eu && (
            <div className="tv-voce">
              <b className="tv-grande">{eu.fora ? "Você abandonou" : `Você: P${eu.pos}`}</b>
              <span>
                {eu.grid && `Largou em P${eu.grid}${eu.fora || !ganho ? "" : `, ${ganho > 0 ? "ganhou" : "perdeu"} ${Math.abs(ganho)} ${Math.abs(ganho) === 1 ? "posição" : "posições"}`}. `}
                Melhor volta {lapTime(eu.melhor_ms)}, {pts(eu.pontos)}.
              </span>
            </div>
          )}
          <div className="tv-grid" style={{ gridTemplateRows: `repeat(${Math.ceil((p.resultado.length - 3) / 2)}, 1fr)` }}>
            {p.resultado.filter((r) => r.pos > 3).map((r) => (
              <div key={r.pos} className={r.jogador ? "eu" : ""}>
                <b className="tv-pos">{r.pos}</b>
                <Faixa cor={r.cor} />
                <span className="tv-nome">{r.piloto}</span>
                <span className="muted">{r.fora ? "fora" : r.pontos ? `+${r.pontos}` : ""}</span>
              </div>
            ))}
          </div>
        </div>
        <div className="tv-lado tv-info">
          {p.manchetes.length > 0 && (
            <section>
              <h2 className="section">Manchetes</h2>
              {p.manchetes.slice(0, 4).map((m) => (
                <div key={m.id} className="tv-manchete">
                  {m.categoria === "rumor" && <span className="tag sprint">rumor{m.veiculo ? ` · ${m.veiculo}` : ""}</span>}
                  <b>{m.manchete}</b>
                </div>
              ))}
            </section>
          )}
          {p.campeonato && (
            <section>
              <h2 className="section">Campeonato depois da etapa</h2>
              <TabelaCampeonato linhas={p.campeonato} n={8} />
            </section>
          )}
        </div>
      </main>
    </>
  );
}
