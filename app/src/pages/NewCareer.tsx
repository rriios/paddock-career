import { useEffect, useState } from "react";
import type { AppCtx } from "../App";
import { get, post, type Career, type SeasonInfo } from "../lib/api";
import { useAutoFocus } from "../lib/nav";

export default function NewCareer({ ctx }: { ctx: AppCtx }) {
  const [seasons, setSeasons] = useState<SeasonInfo[]>([]);
  const [year, setYear] = useState(2026);
  const [teamId, setTeamId] = useState<number | null>(null);
  const [nome, setNome] = useState("");
  const [número, setNumero] = useState(27);
  const [erro, setErro] = useState<string | null>(null);
  const [salvando, setSalvando] = useState(false);
  useAutoFocus(seasons.length);

  useEffect(() => {
    get<SeasonInfo[]>("/api/career/seasons").then(setSeasons);
  }, []);

  const season = seasons.find((s) => s.year === year);
  const team = season?.teams.find((t) => t.id === teamId);

  const criar = async () => {
    setErro(null);
    if (!nome.trim()) return setErro("Coloque o nome do piloto.");
    if (!team) return setErro("Escolha uma equipe.");
    setSalvando(true);
    try {
      await post<Career>("/api/careers", {
        driver_name: nome.trim(),
        driver_number: número,
        team_id: team.id,
        season_year: year,
      });
      await ctx.refresh();
      ctx.toast(`Carreira criada: ${nome.trim()} na ${team.name}`);
      ctx.go({ name: "career" });
    } catch (e) {
      setErro((e as Error).message);
    } finally {
      setSalvando(false);
    }
  };

  return (
    <>
      <div className="eyebrow">Nova carreira</div>
      <h1 className="display page-title">Monte seu piloto</h1>

      <div className="grid-2" style={{ gridTemplateColumns: "1fr 1.4fr" }}>
        <div className="panel">
          <h2 className="section" style={{ marginTop: 0 }}>Temporada</h2>
          <div className="row" style={{ marginBottom: 18 }}>
            {seasons.map((s) => (
              <button
                key={s.year}
                data-nav
                data-autofocus={s.year === year ? true : undefined}
                className={`choice ${s.year === year ? "selected" : ""}`}
                style={{ flex: 1 }}
                onClick={() => {
                  setYear(s.year);
                  setTeamId(null);
                }}
              >
                <b>{s.year}</b>
                <small>
                  {s.rounds.length} etapas · {s.rounds.filter((r) => r.sprint).length} sprints · {s.teams.length} equipes
                </small>
              </button>
            ))}
          </div>

          <div className="field">
            <label>Nome do piloto</label>
            <input className="input" data-nav value={nome} maxLength={40} onChange={(e) => setNome(e.target.value)} placeholder="Ex.: Rodrigo Rios" />
          </div>
          <div className="field">
            <label>Número do carro</label>
            <input
              className="input"
              data-nav
              type="number"
              min={1}
              max={99}
              value={número}
              onChange={(e) => setNumero(Number(e.target.value))}
            />
          </div>
          <p className="muted" style={{ fontSize: 12, lineHeight: 1.5 }}>
            Crie a mesma carreira no F1 25 (mesma equipe e temporada). O Paddock acompanha pela telemetria e monta
            a sua carreira paralela: desafios, palpites, recordes e conquistas.
          </p>
          {erro && <div className="error">{erro}</div>}
          <div className="row">
            <button className="btn primary" data-nav onClick={criar} disabled={salvando}>
              {salvando ? "Criando..." : "Começar carreira"}
            </button>
            <button className="btn" data-nav onClick={ctx.back}>Voltar</button>
          </div>
        </div>

        <div className="panel">
          <h2 className="section" style={{ marginTop: 0 }}>Equipe</h2>
          <div className="choice-grid">
            {season?.teams.map((t) => (
              <button
                key={t.id}
                data-nav
                className={`choice ${t.id === teamId ? "selected" : ""}`}
                onClick={() => setTeamId(t.id)}
              >
                <span className="bar" style={{ background: t.color }} />
                <b>{t.name}</b>
                <small>Companheiro: {t.drivers[0]}</small>
                <div style={{ marginTop: 6, fontSize: 11, color: "var(--muted)" }}>
                  {t.tier === 1 ? "Briga por vitórias" : t.tier === 2 ? "Meio do grid" : "Fundo do grid"}
                </div>
              </button>
            ))}
          </div>
          {season && (
            <>
              <h2 className="section">Calendário</h2>
              <div className="muted" style={{ columns: 2, fontSize: 13, lineHeight: 1.8 }}>
                {season.rounds.map((r) => (
                  <div key={r.round}>
                    {String(r.round).padStart(2, "0")} · {r.gp}
                    {r.sprint && <span className="tag sprint">sprint</span>}
                  </div>
                ))}
              </div>
            </>
          )}
        </div>
      </div>
    </>
  );
}
