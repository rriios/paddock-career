import { useEffect, useState } from "react";
import type { AppCtx } from "../App";
import { get, post, type Career, type Etapa, type GameGrid, type SeasonInfo, type Team } from "../lib/api";
import { useAutoFocus } from "../lib/nav";
import { CalendarEditor, tierLabel } from "./GridJogo";

type Origem = "jogo" | "fixo";
type ModoCal = "editado" | "livre";

export default function NewCareer({ ctx }: { ctx: AppCtx }) {
  const [seasons, setSeasons] = useState<SeasonInfo[]>([]);
  const [jogo, setJogo] = useState<GameGrid | null>(null);
  const [year, setYear] = useState(2026);
  const [origem, setOrigem] = useState<Origem>("fixo");
  const [modoCal, setModoCal] = useState<ModoCal>("editado");
  const [etapas, setEtapas] = useState<Etapa[]>([]);
  const [teamId, setTeamId] = useState<number | null>(null);
  const [nome, setNome] = useState("");
  const [número, setNumero] = useState(27);
  const [erro, setErro] = useState<string | null>(null);
  const [salvando, setSalvando] = useState(false);
  useAutoFocus(seasons.length);

  useEffect(() => {
    get<SeasonInfo[]>("/api/career/seasons").then(setSeasons);
    get<GameGrid>("/api/game/grid")
      .then((g) => {
        setJogo(g);
        if (g.grid_detectado.length >= 2) setOrigem("jogo");
      })
      .catch(() => {});
  }, []);

  const season = seasons.find((s) => s.year === year);

  // calendário do ano como ponto de partida; o jogador edita à vontade
  useEffect(() => {
    if (!season) return;
    setEtapas(
      season.rounds
        .filter((r) => r.track_id !== null)
        .map((r) => ({ gp: r.gp, track_id: r.track_id as number, sprint: r.sprint })),
    );
  }, [season?.year]);

  const detectado = jogo?.grid_detectado ?? [];
  const times: Team[] = origem === "jogo" && detectado.length >= 2 ? detectado : season?.teams ?? [];
  const team = times.find((t) => t.id === teamId);
  const pistas = jogo?.pistas ?? [];

  const criar = async () => {
    setErro(null);
    if (!nome.trim()) return setErro("Coloque o nome do piloto.");
    if (!team) return setErro("Escolha uma equipe.");
    if (modoCal === "editado" && etapas.length === 0) return setErro("O calendário está vazio. Adicione etapas ou use o calendário livre.");
    setSalvando(true);
    try {
      await post<Career>("/api/careers", {
        driver_name: nome.trim(),
        driver_number: número,
        team_id: team.id,
        season_year: year,
        grid_do_jogo: origem === "jogo",
        calendario: modoCal === "livre" ? [] : etapas,
        livre: modoCal === "livre",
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
                  if (origem === "fixo") setTeamId(null);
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

          <h2 className="section">Grid</h2>
          <div className="row" style={{ marginBottom: 8 }}>
            <button
              data-nav
              className={`choice ${origem === "jogo" ? "selected" : ""}`}
              style={{ flex: 1 }}
              disabled={detectado.length < 2}
              onClick={() => {
                setOrigem("jogo");
                setTeamId(null);
              }}
            >
              <b>Do jogo</b>
              <small>{detectado.length >= 2 ? `${detectado.length} equipes detectadas` : "nenhuma sessão vista ainda"}</small>
            </button>
            <button
              data-nav
              className={`choice ${origem === "fixo" ? "selected" : ""}`}
              style={{ flex: 1 }}
              onClick={() => {
                setOrigem("fixo");
                setTeamId(null);
              }}
            >
              <b>Oficial {year}</b>
              <small>{season?.teams.length ?? 0} equipes, sem mods</small>
            </button>
          </div>
          <p className="muted" style={{ fontSize: 12, lineHeight: 1.5 }}>
            "Do jogo" usa o grid da última sessão completa que o Paddock viu, com as equipes e pilotos do seu mod. Equipe
            nova que aparecer no meio da temporada entra sozinha. Os nomes de equipes de mod se ajustam em Ajustes.
          </p>

          <p className="muted" style={{ fontSize: 12, lineHeight: 1.5 }}>
            Crie a mesma carreira no F1 25. O Paddock acompanha pela telemetria e monta a sua carreira paralela: desafios,
            palpites, recordes e conquistas.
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
            {times.map((t) => (
              <button
                key={t.id}
                data-nav
                className={`choice ${t.id === teamId ? "selected" : ""}`}
                onClick={() => setTeamId(t.id)}
              >
                <span className="bar" style={{ background: t.color }} />
                <b>{t.name}</b>
                <small>Companheiro: {t.drivers[0] ?? "-"}</small>
                <div style={{ marginTop: 6, fontSize: 11, color: "var(--muted)" }}>{tierLabel(t.tier)}</div>
              </button>
            ))}
          </div>

          <h2 className="section">Calendário</h2>
          <div className="row" style={{ marginBottom: 10 }}>
            <button data-nav className={`choice ${modoCal === "editado" ? "selected" : ""}`} style={{ flex: 1 }} onClick={() => setModoCal("editado")}>
              <b>Montar o calendário</b>
              <small>parte do {year}: tire, ponha, reordene</small>
            </button>
            <button data-nav className={`choice ${modoCal === "livre" ? "selected" : ""}`} style={{ flex: 1 }} onClick={() => setModoCal("livre")}>
              <b>Calendário livre</b>
              <small>cada fim de semana corrido vira etapa</small>
            </button>
          </div>
          {modoCal === "livre" ? (
            <p className="muted" style={{ fontSize: 13, lineHeight: 1.6 }}>
              O Paddock cria a etapa quando você corre um fim de semana numa pista nova, na ordem em que você correr.
              Serve pra calendário de mod ou temporada de 10/16 corridas. Você encerra a temporada quando quiser na aba
              Calendário.
            </p>
          ) : (
            <>
              <p className="muted" style={{ fontSize: 12 }}>
                {etapas.length} etapas · {etapas.filter((e) => e.sprint).length} sprints. Deixe igual ao calendário da
                sua carreira no jogo.
              </p>
              <CalendarEditor etapas={etapas} pistas={pistas} onChange={setEtapas} />
            </>
          )}
        </div>
      </div>
    </>
  );
}
