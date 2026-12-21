import { useEffect, useState } from "react";
import type { AppCtx } from "../App";
import { API, get, post, put, type ButtonEvents, type RadioStatus, type Settings, type TelemetryStatus } from "../lib/api";
import { native } from "../lib/native";
import { useAutoFocus } from "../lib/nav";
import { GridDoJogoPanel } from "./GridJogo";

function Captura({ c }: { c: NonNullable<TelemetryStatus["captura"]> }) {
  let texto: string;
  let ok = false;
  if (c.erro) texto = `Captura parada. ${c.erro}`;
  else if (!c.escutando) texto = "Captura iniciando...";
  else if (c.formato_ok === false)
    texto = `O jogo está mandando no formato ${c.formato}. O Paddock lê 2025 e 2026: troque o UDP Format no jogo.`;
  else if (c.recebendo) {
    ok = true;
    texto = `Recebendo telemetria na porta ${c.porta}${c.compartilhada ? " (compartilhada)" : ""} (formato ${c.formato}).`;
  } else texto = `Escutando na porta ${c.porta}. Nenhum pacote chegando agora (normal com o jogo fechado ou no menu).`;
  return (
    <p>
      <span className={ok ? "ok-text" : c.erro || c.formato_ok === false ? "error" : "muted"}>{texto}</span>
      {c.repasse.length > 0 && (
        <span className="muted" style={{ display: "block", fontSize: 12 }}>
          Repassando para {c.repasse.join(", ")}
          {c.repasse_erros > 0 ? ` (${c.repasse_erros} falhas de envio)` : ""}
        </span>
      )}
    </p>
  );
}

function RadioPanel({ ligado, onLigar }: { ligado: boolean; onLigar: (v: boolean) => void }) {
  const [r, setR] = useState<RadioStatus | null>(null);
  const [pasta, setPasta] = useState("");
  const [msg, setMsg] = useState<{ ok: boolean; texto: string } | null>(null);
  const [ocupado, setOcupado] = useState(false);
  const carregar = () => get<RadioStatus>("/api/radio").then(setR).catch(() => {});
  useEffect(() => {
    carregar();
  }, []);

  const fazer = async (acao: () => Promise<string | null>) => {
    setMsg(null);
    setOcupado(true);
    try {
      const texto = await acao();
      if (texto) setMsg({ ok: true, texto });
    } catch (e) {
      setMsg({ ok: false, texto: (e as Error).message });
    }
    setOcupado(false);
  };
  const importar = () =>
    fazer(async () => {
      const x = await post<{ frases: number; nomes: number }>("/api/radio/importar", { origem: pasta || null });
      await carregar();
      return `Importado: ${x.frases} falas e ${x.nomes} nomes de pilotos.`;
    });

  if (!r) return null;
  return (
    <>
      <h2 className="section">Rádio do engenheiro</h2>
      <p className="muted" style={{ lineHeight: 1.6 }}>
        O engenheiro fala durante a corrida com os áudios do seu CrewChief: posições, bandeiras, box, punições, pneu,
        combustível e gap. Sem áudio para um aviso, ele fica em silêncio. Se você corre com o CrewChief aberto, deixe
        desligado para os dois não falarem juntos.
      </p>
      <p className={r.frases ? "ok-text" : "muted"}>
        {r.frases
          ? `${r.frases} falas e ${r.nomes} nomes de pilotos importados.`
          : r.crewchief
            ? `CrewChief encontrado em ${r.crewchief}. Falta importar os áudios.`
            : "Não encontrei os áudios do CrewChief. Informe a pasta Sounds dele."}
      </p>
      {!r.crewchief && (
        <div className="field">
          <label>Pasta Sounds do CrewChief</label>
          <input className="input" data-nav value={pasta} placeholder={"C:\\...\\CrewChiefV4\\Sounds"} onChange={(e) => setPasta(e.target.value)} />
        </div>
      )}
      <div className="row">
        <button className={`btn ${ligado ? "primary" : ""}`} data-nav disabled={!r.frases && !ligado} onClick={() => onLigar(!ligado)}>
          Rádio {ligado ? "ligado" : "desligado"}
        </button>
        <button className="btn" data-nav disabled={ocupado || (!r.crewchief && !pasta)} onClick={importar}>
          {ocupado ? "Copiando..." : r.frases ? "Importar de novo" : "Importar áudios"}
        </button>
        {r.frases > 0 && (
          <button className="btn" data-nav disabled={ocupado} onClick={() => fazer(async () => (await post("/api/radio/testar"), null))}>Testar</button>
        )}
      </div>
      {msg && <p className={msg.ok ? "ok-text" : "error"}>{msg.texto}</p>}
    </>
  );
}

export default function SettingsPage({ ctx }: { ctx: AppCtx }) {
  const [s, setS] = useState<Settings | null>(null);
  const [tele, setTele] = useState<TelemetryStatus | null>(null);
  const [msg, setMsg] = useState<string | null>(null);
  const [erro, setErro] = useState<string | null>(null);
  const [pasta, setPasta] = useState<string | null>(null);
  const [ultimoBotao, setUltimoBotao] = useState<number | null>(null);
  useAutoFocus(!!s);

  const carregar = async () => {
    setS(await get<Settings>("/api/system/settings"));
    setTele(await get<TelemetryStatus>("/api/system/telemetry"));
  };
  useEffect(() => {
    carregar();
    native.dataDir().then(setPasta);
  }, [ctx.gameRunning]);

  // mostra o último botão UDP Action que chegou, pra testar o mapeamento
  useEffect(() => {
    const t = setInterval(() => {
      get<ButtonEvents>("/api/system/buttons?since=0")
        .then((r) => setUltimoBotao(r.ultimo?.acao ?? null))
        .catch(() => {});
    }, 700);
    return () => clearInterval(t);
  }, []);

  // estado da captura (porta, formato, recebendo ou nao) sempre atualizado
  useEffect(() => {
    const t = setInterval(() => {
      get<TelemetryStatus>("/api/system/telemetry").then(setTele).catch(() => {});
    }, 4000);
    return () => clearInterval(t);
  }, []);

  const salvar = async (patch: Partial<Settings>) => {
    let novo: Settings;
    try {
      novo = await put<Settings>("/api/system/settings", patch);
    } catch (e) {
      setErro((e as Error).message);
      return;
    }
    setErro(null);
    setS(novo);
    if (patch.udp_porta !== undefined || patch.udp_repassar !== undefined || patch.udp_compartilhar !== undefined) {
      // a captura reabre a porta sozinha; da um respiro e mostra o resultado
      setTimeout(() => get<TelemetryStatus>("/api/system/telemetry").then(setTele).catch(() => {}), 800);
    }
    if (patch.overlay_ativo !== undefined) native.setOverlayEnabled(novo.overlay_ativo === "1");
  };

  const configurar = async () => {
    setErro(null);
    setMsg(null);
    try {
      const r = await post<{ mensagem: string }>("/api/system/telemetry/configure");
      setMsg(r.mensagem);
      carregar();
    } catch (e) {
      setErro((e as Error).message);
    }
  };

  if (!s) return null;
  const sim = (v: string) => v === "1";

  return (
    <>
      <div className="eyebrow">Configurações</div>
      <h1 className="display page-title">Box</h1>

      <div className="grid-2">
        <div className="panel">
          <h2 className="section" style={{ marginTop: 0 }}>Telemetria do F1 25</h2>
          {tele && (
            <>
              <p>
                <span className={tele.ok ? "ok-text" : "error"}>{tele.mensagem}</span>
              </p>
              {tele.caminho && <p className="muted" style={{ fontSize: 12, wordBreak: "break-all" }}>{tele.caminho}</p>}
              {tele.pendente && Object.keys(tele.pendente).length > 0 && (
                <table className="tbl" style={{ marginBottom: 14 }}>
                  <thead><tr><th>Opção</th><th>Hoje</th><th>Precisa</th></tr></thead>
                  <tbody>
                    {Object.entries(tele.pendente).map(([k, v]) => (
                      <tr key={k}><td>{k}</td><td>{v.atual}</td><td>{v.desejado}</td></tr>
                    ))}
                  </tbody>
                </table>
              )}
              <div className="row">
                <button className="btn primary" data-nav onClick={configurar} disabled={!tele.config_encontrada || tele.ok}>
                  Configurar automaticamente
                </button>
                <button className="btn" data-nav onClick={carregar}>Verificar de novo</button>
              </div>
              {tele.jogo_aberto && <p className="muted">Feche o jogo para o Paddock ajustar o arquivo.</p>}
              {tele.captura && <Captura c={tele.captura} />}
            </>
          )}
          {msg && <p className="ok-text">{msg}</p>}
          {erro && <p className="error">{erro}</p>}
          <p className="muted" style={{ fontSize: 12, lineHeight: 1.6 }}>
            Pelo menu do jogo: Opções › Configurações › Telemetria. UDP ligado, Broadcast desligado, IP 127.0.0.1,
            porta {s.udp_porta}, taxa 20Hz e formato <b>2026</b> (com o pacote 2026) ou <b>2025</b>. No PS5/Xbox, use o
            IP deste PC.
          </p>
          <div className="field">
            <label>Porta UDP do Paddock</label>
            <input
              className="input"
              data-nav
              type="number"
              value={s.udp_porta}
              onChange={(e) => setS({ ...s, udp_porta: e.target.value })}
              onBlur={() => salvar({ udp_porta: s.udp_porta })}
            />
          </div>
          <div className="field">
            <label>Repassar a telemetria para (SimHub, CrewChief...)</label>
            <input
              className="input"
              data-nav
              placeholder="ex.: 20778, 20779"
              value={s.udp_repassar}
              onChange={(e) => setS({ ...s, udp_repassar: e.target.value })}
              onBlur={() => salvar({ udp_repassar: s.udp_repassar })}
            />
          </div>
          <p className="muted" style={{ fontSize: 12, lineHeight: 1.6 }}>
            O jogo só manda pra uma porta, e dois programas não podem dividir a mesma. Deixe o jogo mandando pro Paddock
            e coloque aqui a porta de cada outro programa (configure a mesma porta lá nele). O Paddock entrega uma cópia
            exata de cada pacote. Porta sozinha = este PC; outro PC: <code>ip:porta</code>.
          </p>
          <div className="row">
            <button
              className={`btn ${sim(s.udp_compartilhar) ? "primary" : ""}`}
              data-nav
              onClick={() => salvar({ udp_compartilhar: sim(s.udp_compartilhar) ? "0" : "1" })}
            >
              Compartilhar porta (modo broadcast): {sim(s.udp_compartilhar) ? "ligado" : "desligado"}
            </button>
          </div>
          <p className="muted" style={{ fontSize: 12, lineHeight: 1.6 }}>
            Alternativa ao repasse: o Paddock divide a porta {s.udp_porta} com os outros programas. Só funciona direito com
            o <b>UDP Broadcast ligado no jogo</b>: em broadcast cada pacote chega inteiro em todos. Com o broadcast
            desligado, o Windows sorteia cada pacote pra um programa só e todo mundo perde dado. Os outros programas
            também precisam aceitar porta compartilhada; se um deles prende a porta só pra ele, use o repasse.
            {sim(s.udp_compartilhar) && " \"Configurar automaticamente\" agora liga o Broadcast no jogo."}
          </p>
        </div>

        <div className="panel">
          <h2 className="section" style={{ marginTop: 0 }}>Overlay no jogo</h2>
          <p className="muted" style={{ lineHeight: 1.6 }}>
            Painel transparente por cima do F1 25 com posição, pneu, combustível, desafios da etapa e conquistas. Aparece sozinho
            quando o jogo abre. Atalho: <span className="key">Ctrl+Shift+O</span>. Use o jogo em{" "}
            <b>tela cheia sem borda</b>: em tela cheia exclusiva o Windows não deixa nada por cima.
          </p>
          <div className="row">
            <button className={`btn ${sim(s.overlay_ativo) ? "primary" : ""}`} data-nav onClick={() => salvar({ overlay_ativo: sim(s.overlay_ativo) ? "0" : "1" })}>
              Overlay {sim(s.overlay_ativo) ? "ligado" : "desligado"}
            </button>
            <button className="btn" data-nav onClick={() => native.toggleOverlay()}>Mostrar/esconder agora</button>
          </div>

          <h2 className="section">Botões do volante</h2>
          <p className="muted" style={{ lineHeight: 1.6 }}>
            No F1 25, em Controles, mapeie um botão do volante ou do controle como <b>UDP Action</b> (de 1 a 12). O
            jogo avisa o Paddock pela telemetria quando você aperta, sem precisar do teclado.
          </p>
          <div className="grid-2">
            {([
              ["botao_overlay", "Mostrar/esconder overlay"],
              ["botao_pagina", "Trocar página do overlay"],
            ] as const).map(([k, label]) => (
              <div className="field" key={k}>
                <label>{label}</label>
                <select className="input" data-nav value={s[k]} onChange={(e) => salvar({ [k]: e.target.value })}>
                  <option value="0">Desligado</option>
                  {Array.from({ length: 12 }, (_, i) => i + 1).map((n) => (
                    <option key={n} value={String(n)}>UDP Action {n}</option>
                  ))}
                </select>
              </div>
            ))}
          </div>
          <p className="muted" style={{ fontSize: 12 }}>
            Último botão recebido: {ultimoBotao ? <b>UDP Action {ultimoBotao}</b> : "nenhum ainda (aperte com o jogo aberto)"}
          </p>

          <h2 className="section">Engenheiro</h2>
          <div className="field">
            <label>Desgaste em que o pneu acaba (%)</label>
            <input
              className="input"
              data-nav
              type="number"
              min={30}
              max={100}
              value={s.limite_pneu}
              onChange={(e) => setS({ ...s, limite_pneu: e.target.value })}
              onBlur={async () => {
                setErro(null);
                try {
                  await salvar({ limite_pneu: s.limite_pneu });
                } catch (e) {
                  setErro((e as Error).message);
                  carregar();
                }
              }}
            />
          </div>
          <p className="muted" style={{ fontSize: 12 }}>
            O overlay mede o desgaste e o consumo a cada volta e avisa em que volta o pneu chega nesse limite e se o
            combustível fecha a corrida.
          </p>

          <RadioPanel ligado={sim(s.radio_ativo)} onLigar={(v) => salvar({ radio_ativo: v ? "1" : "0" })} />

          <h2 className="section">Race Control</h2>
          <p className="muted">A torre ao vivo, a análise das corridas e o modo TV agora ficam na tela Race Control do menu. O painel antigo segue aqui para o que não migrou: gerar card da corrida e o gerador de texto.</p>
          <div className="row">
            <button className="btn" data-nav onClick={() => native.openUrl(`${API}/`)}>Abrir painel antigo</button>
          </div>

          <h2 className="section">Testes</h2>
          <button className={`btn ${sim(s.aceitar_circuito_teste) ? "primary" : ""}`} data-nav onClick={() => salvar({ aceitar_circuito_teste: sim(s.aceitar_circuito_teste) ? "0" : "1" })}>
            Simulador conta na carreira: {sim(s.aceitar_circuito_teste) ? "sim" : "não"}
          </button>
          <p className="muted" style={{ fontSize: 12 }}>Liga corridas do simulador do Race Control (Circuito de Teste) a etapa atual. Deixe desligado no uso normal.</p>
          {pasta && <p className="muted" style={{ fontSize: 12, wordBreak: "break-all" }}>Dados em: {pasta}</p>}
        </div>
      </div>
      <GridDoJogoPanel />
    </>
  );
}
