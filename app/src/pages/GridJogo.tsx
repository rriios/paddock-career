// Equipes e pistas que o jogo mostrou pela telemetria (mods incluídos) e o
// editor de calendário usado na nova carreira e na aba Calendário.
import { useEffect, useState } from "react";
import { get, put, type Etapa, type GameGrid, type GameTeam, type GameTrack } from "../lib/api";

const TIERS: [number, string][] = [
  [1, "Briga por vitórias"],
  [2, "Meio do grid"],
  [3, "Fundo do grid"],
];

export function tierLabel(t: number) {
  return TIERS.find(([n]) => n === t)?.[1] ?? "Meio do grid";
}

// ---------------------------------------------------------------- editor de calendário

export function CalendarEditor({
  etapas,
  pistas,
  onChange,
  inicio = 1,
}: {
  etapas: Etapa[];
  pistas: GameTrack[];
  onChange: (e: Etapa[]) => void;
  inicio?: number; // número da primeira etapa editável
}) {
  const [nova, setNova] = useState<number | "">("");
  const nomePista = (id: number) => pistas.find((p) => p.track_id === id)?.nome ?? `Pista ${id}`;
  const muda = (i: number, patch: Partial<Etapa>) => onChange(etapas.map((e, j) => (j === i ? { ...e, ...patch } : e)));
  const move = (i: number, d: number) => {
    const j = i + d;
    if (j < 0 || j >= etapas.length) return;
    const out = [...etapas];
    [out[i], out[j]] = [out[j], out[i]];
    onChange(out);
  };

  return (
    <div className="cal-editor">
      {etapas.length === 0 && <p className="muted">Nenhuma etapa.</p>}
      {etapas.map((e, i) => (
        <div className="cal-row" key={i}>
          <span className="round-n" style={{ fontSize: 18, minWidth: 30 }}>{String(inicio + i).padStart(2, "0")}</span>
          <input
            className="input"
            data-nav
            value={e.gp}
            maxLength={60}
            onChange={(ev) => muda(i, { gp: ev.target.value })}
            placeholder={`GP de ${nomePista(e.track_id)}`}
          />
          <select className="input" data-nav value={e.track_id} onChange={(ev) => muda(i, { track_id: Number(ev.target.value) })}>
            {pistas.map((p) => (
              <option key={p.track_id} value={p.track_id}>
                {p.nome}
                {!p.conhecida && !p.renomeada ? " (mod)" : ""}
              </option>
            ))}
          </select>
          <label className="cal-sprint">
            <input type="checkbox" data-nav checked={e.sprint} onChange={(ev) => muda(i, { sprint: ev.target.checked })} /> sprint
          </label>
          <button className="btn" data-nav title="Subir" onClick={() => move(i, -1)} disabled={i === 0}>↑</button>
          <button className="btn" data-nav title="Descer" onClick={() => move(i, 1)} disabled={i === etapas.length - 1}>↓</button>
          <button className="btn danger" data-nav title="Tirar do calendário" onClick={() => onChange(etapas.filter((_, j) => j !== i))}>✕</button>
        </div>
      ))}
      <div className="row" style={{ marginTop: 10 }}>
        <select className="input" data-nav value={nova} onChange={(ev) => setNova(ev.target.value === "" ? "" : Number(ev.target.value))} style={{ maxWidth: 260 }}>
          <option value="">Escolha uma pista...</option>
          {pistas.map((p) => (
            <option key={p.track_id} value={p.track_id}>{p.nome}</option>
          ))}
        </select>
        <button
          className="btn"
          data-nav
          disabled={nova === ""}
          onClick={() => {
            if (nova === "") return;
            onChange([...etapas, { gp: `GP de ${nomePista(nova)}`, track_id: nova, sprint: false }]);
            setNova("");
          }}
        >
          + Adicionar etapa
        </button>
      </div>
    </div>
  );
}

// ---------------------------------------------------------------- painel de ajustes

function EquipeRow({ t, onSalvo }: { t: GameTeam; onSalvo: () => void }) {
  const [nome, setNome] = useState(t.renomeada ? t.name : "");
  const [erro, setErro] = useState<string | null>(null);
  useEffect(() => setNome(t.renomeada ? t.name : ""), [t.name, t.renomeada]);
  const salvar = async (patch: { nome?: string; tier?: number | null }) => {
    try {
      await put(`/api/game/teams/${t.id}`, {
        nome: patch.nome ?? nome,
        tier: patch.tier !== undefined ? patch.tier : t.tier_manual ? t.tier : null,
      });
      setErro(null);
      onSalvo();
    } catch (e) {
      setErro((e as Error).message);
    }
  };
  return (
    <tr>
      <td><span className="cor-equipe" style={{ background: t.color }} /></td>
      <td className="muted">{t.id}</td>
      <td>
        <input
          className="input"
          data-nav
          value={nome}
          placeholder={t.nome_padrao}
          maxLength={40}
          onChange={(e) => setNome(e.target.value)}
          onBlur={() => nome !== (t.renomeada ? t.name : "") && salvar({ nome })}
        />
        {!t.conhecida && !t.renomeada && <span className="tag sprint">dê um nome</span>}
        {erro && <div className="error">{erro}</div>}
      </td>
      <td>
        <select
          className="input"
          data-nav
          value={t.tier_manual ? t.tier : 0}
          onChange={(e) => salvar({ tier: Number(e.target.value) || null })}
        >
          <option value={0}>Automático ({tierLabel(t.tier).toLowerCase()})</option>
          {TIERS.map(([n, l]) => (
            <option key={n} value={n}>{l}</option>
          ))}
        </select>
      </td>
      <td className="muted" style={{ fontSize: 12 }}>{t.drivers.join(", ") || "-"}</td>
    </tr>
  );
}

function PistaRow({ p, onSalvo }: { p: GameTrack; onSalvo: () => void }) {
  const [nome, setNome] = useState(p.renomeada ? p.nome : "");
  useEffect(() => setNome(p.renomeada ? p.nome : ""), [p.nome, p.renomeada]);
  return (
    <tr>
      <td className="muted">{p.track_id}</td>
      <td>
        <input
          className="input"
          data-nav
          value={nome}
          placeholder={p.nome_padrao}
          maxLength={40}
          onChange={(e) => setNome(e.target.value)}
          onBlur={async () => {
            if (nome === (p.renomeada ? p.nome : "")) return;
            await put(`/api/game/tracks/${p.track_id}`, { nome });
            onSalvo();
          }}
        />
        {!p.conhecida && !p.renomeada && <span className="tag sprint">dê um nome</span>}
      </td>
      <td className="muted">{p.vezes ? `${p.vezes}x` : "-"}</td>
    </tr>
  );
}

export function GridDoJogoPanel() {
  const [g, setG] = useState<GameGrid | null>(null);
  const [todasPistas, setTodasPistas] = useState(false);
  const carregar = () => get<GameGrid>("/api/game/grid").then(setG).catch(() => {});
  useEffect(() => {
    carregar();
  }, []);
  if (!g) return null;
  const pistas = todasPistas ? g.pistas : g.pistas.filter((p) => p.vezes > 0 || !p.conhecida || p.renomeada);

  return (
    <div className="panel" style={{ marginTop: 18 }}>
      <h2 className="section" style={{ marginTop: 0 }}>Equipes e pistas do jogo</h2>
      <p className="muted" style={{ lineHeight: 1.6 }}>
        O Paddock aprende o grid pelas sessões que você corre: equipe, pilotos e cor da pintura. O jogo não manda o nome
        da equipe nem da pista em texto, só o número. Equipe ou pista de mod que o Paddock não conhece aparece como
        "Equipe 231" ou "Pista 45": dê o nome aqui uma vez e ele vale no app inteiro, inclusive nas corridas já gravadas.
      </p>
      {g.equipes.length === 0 ? (
        <p className="muted">Nenhuma equipe vista ainda. Abra o jogo com a telemetria ligada e entre numa sessão com o grid completo.</p>
      ) : (
        <table className="tbl">
          <thead>
            <tr><th></th><th>ID</th><th>Nome</th><th>Nível</th><th>Pilotos da IA (última sessão)</th></tr>
          </thead>
          <tbody>
            {g.equipes.map((t) => <EquipeRow key={t.id} t={t} onSalvo={carregar} />)}
          </tbody>
        </table>
      )}
      <h2 className="section">Pistas</h2>
      <table className="tbl">
        <thead>
          <tr><th>ID</th><th>Nome</th><th>Vista</th></tr>
        </thead>
        <tbody>
          {pistas.map((p) => <PistaRow key={p.track_id} p={p} onSalvo={carregar} />)}
        </tbody>
      </table>
      <button className="btn" data-nav style={{ marginTop: 10 }} onClick={() => setTodasPistas(!todasPistas)}>
        {todasPistas ? "Mostrar só as vistas e as de mod" : "Mostrar todas as pistas"}
      </button>
    </div>
  );
}
