"""API do Race Control - serve o banco pro site.

    uvicorn racecontrol.api:app --host 0.0.0.0 --port 8000

Abre em http://localhost:8000
"""

import json
from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from . import acentos, db, exportar, fimdesemana, narrator, press
from . import grid as game_grid

from .paths import WEB_DIR, AUDIO_DIR
RACE = 15  # session_type da corrida principal
CATEGORIAS_PONTUAVEIS = ("corrida", "sprint")  # o que entra no campeonato

app = FastAPI(title="Race Control", docs_url="/api/docs")
conn = db.connect()
game_grid.init(conn)


def _rows(sql, params=()):
    return [dict(r) for r in conn.execute(sql, params).fetchall()]


def _pontos(categoria: str, posicao: int) -> int:
    from . import appendix as ap
    if not posicao:
        return 0
    tabela = ap.PONTOS_SPRINT if categoria == "sprint" else ap.PONTOS_CORRIDA
    return tabela.get(posicao, 0)


def _reiniciadas() -> str:
    """Sessoes substituidas por um restart, em JSON pra usar com json_each."""
    return json.dumps(fimdesemana.reiniciadas(conn))


def _one(sql, params=()):
    r = conn.execute(sql, params).fetchone()
    return dict(r) if r else None


def _com_cor(*listas, campo: str = "equipe"):
    """Poe em cada carro a cor da equipe que o Paddock aprendeu do jogo."""
    cores = game_grid.cores(conn, (x[campo] for lista in listas for x in lista))
    for lista in listas:
        for x in lista:
            x["cor"] = cores.get(x[campo])


# ------------------------------------------------------------ ao vivo

@app.get("/api/live")
def live():
    """Retrato da corrida agora. Vazio quando nao tem nada rolando."""
    row = _one("SELECT payload, updated_at FROM live WHERE id = 1")
    if not row:
        return {"ativo": False}
    data = json.loads(row["payload"])
    data["ativo"] = True
    _com_cor(data.get("torre") or [], data.get("mapa") or [])
    data["atualizado_em"] = row["updated_at"]
    return data


# ------------------------------------------------------------ temporadas

class SeasonIn(BaseModel):
    name: str


@app.get("/api/seasons")
def list_seasons():
    return _rows(
        """SELECT s.*,
                  (SELECT COUNT(*) FROM sessions x
                    WHERE x.season_id = s.id
                      AND x.categoria IN ('corrida','sprint')
                      AND x.session_uid NOT IN (SELECT value FROM json_each(?))
                      AND EXISTS (SELECT 1 FROM results r
                                   WHERE r.session_uid = x.session_uid)) AS races
             FROM seasons s ORDER BY s.id DESC""", (_reiniciadas(),))


@app.post("/api/seasons")
def new_season(body: SeasonIn):
    sid = db.create_season(conn, body.name.strip() or "Nova temporada")
    return {"id": sid}


@app.post("/api/seasons/{season_id}/activate")
def set_active_season(season_id: int):
    if not _one("SELECT id FROM seasons WHERE id = ?", (season_id,)):
        raise HTTPException(404, "Temporada nao encontrada")
    db.activate_season(conn, season_id)
    return {"ok": True}


# -------------------------------------------------------------- sessoes

@app.get("/api/weekends")
def list_weekends(season_id: int | None = None):
    """Fins de semana (GPs), do mais recente pro mais antigo. Corrida
    reiniciada nao vira GP novo: ver fimdesemana.py."""
    # ordem de exibicao das sessoes dentro do fim de semana
    ordem_cat = {"treino": 0, "quali": 1, "sprint": 2, "corrida": 3, "outro": 4}
    weekends = []
    for w in fimdesemana.visiveis(conn, season_id):
        sessoes = sorted(w["sessoes"], key=lambda x: (ordem_cat.get(x["categoria"], 4),
                                                      x["started_at"]))
        weekends.append({
            "track_id": w["track_id"], "track_name": w["track_name"],
            "inicio": w["inicio"], "sessoes": sessoes,
            "tem_corrida": any(x["categoria"] == "corrida" for x in sessoes),
            "vencedor": w["corrida"]["winner"] if w["corrida"] else None,
            "num_sessoes": len(sessoes), "reinicios": w["reinicios"],
            "categorias": [x["categoria"] for x in sessoes],
        })
    weekends.sort(key=lambda w: w["inicio"], reverse=True)
    return weekends


@app.get("/api/weekends/export")
def export_weekend(uid: str):
    """O fim de semana inteiro da sessao `uid`, em texto pronto pra colar."""
    gp = next((w for w in fimdesemana.agrupar(conn)
               if any(s["session_uid"] == uid for s in w["todas"])), None)
    if not gp:
        raise HTTPException(404, "Fim de semana não encontrado")
    leitura = {s["session_uid"]: {
        "estrategia": session_strategy(s["session_uid"])["movimentos"],
        "setores": session_sectors(s["session_uid"])["pilotos"],
        "momentos": session_highlights(s["session_uid"])["momentos"],
    } for s in gp["sessoes"]}
    return exportar.fim_de_semana(conn, gp, leitura)


@app.get("/api/sessions")
def list_sessions(season_id: int | None = None, races_only: bool = False):
    where = ["s.session_uid NOT IN (SELECT value FROM json_each(?))"]
    params = [_reiniciadas()]
    if season_id is not None:
        where.append("s.season_id = ?")
        params.append(season_id)
    if races_only:
        where.append("s.categoria IN ('corrida','sprint')")
    clause = "WHERE " + " AND ".join(where)
    return _rows(
        f"""SELECT s.*,
                  (SELECT COUNT(*) FROM events e WHERE e.session_uid = s.session_uid)
                    AS event_count,
                  (SELECT driver_name FROM results r
                    WHERE r.session_uid = s.session_uid AND r.position = 1)
                    AS winner,
                  (SELECT COUNT(*) FROM lap_positions p
                    WHERE p.session_uid = s.session_uid) AS position_rows
             FROM sessions s {clause}
            ORDER BY s.started_at DESC""", params)


@app.get("/api/sessions/{uid}")
def get_session(uid: str):
    session = _one("SELECT * FROM sessions WHERE session_uid = ?", (uid,))
    if not session:
        raise HTTPException(404, "Sessao nao encontrada")
    session["events"] = acentos.eventos(_rows(
        "SELECT * FROM events WHERE session_uid = ? ORDER BY id", (uid,)))
    session["results"] = _rows(
        "SELECT * FROM results WHERE session_uid = ? ORDER BY position", (uid,))
    _com_cor(session["results"], campo="team_name")
    return session


@app.get("/api/sessions/{uid}/positions")
def session_positions(uid: str):
    """Dados do grafico espaguete: uma linha por piloto, posicao por volta."""
    rows = _rows(
        """SELECT p.lap, p.vehicle_idx, p.position, d.name, d.team_name
             FROM lap_positions p
             LEFT JOIN drivers d
               ON d.session_uid = p.session_uid AND d.vehicle_idx = p.vehicle_idx
            WHERE p.session_uid = ?
            ORDER BY p.vehicle_idx, p.lap""", (uid,))
    if not rows:
        return {"voltas": 0, "pilotos": []}

    pilotos: dict[int, dict] = {}
    for r in rows:
        p = pilotos.setdefault(r["vehicle_idx"], {
            "idx": r["vehicle_idx"],
            "nome": r["name"] or f"Carro #{r['vehicle_idx']}",
            "equipe": r["team_name"] or "-",
            "pontos": [],
        })
        p["pontos"].append({"volta": r["lap"], "pos": r["position"]})

    ordenado = sorted(pilotos.values(), key=lambda p: p["pontos"][-1]["pos"])
    _com_cor(ordenado)
    return {"voltas": max(r["lap"] for r in rows), "pilotos": ordenado}


@app.get("/api/sessions/{uid}/pace")
def session_pace(uid: str):
    """Ritmo volta a volta e stints de pneu, por piloto."""
    laps = _rows(
        """SELECT l.vehicle_idx, l.lap, l.lap_time_ms, l.valid, d.name, d.team_name
             FROM laps l
             LEFT JOIN drivers d
               ON d.session_uid = l.session_uid AND d.vehicle_idx = l.vehicle_idx
            WHERE l.session_uid = ?
            ORDER BY l.vehicle_idx, l.lap""", (uid,))
    stints = _rows(
        "SELECT * FROM stints WHERE session_uid = ? ORDER BY vehicle_idx, stint_num",
        (uid,))

    from . import appendix as ap
    pilotos: dict[int, dict] = {}
    for r in laps:
        p = pilotos.setdefault(r["vehicle_idx"], {
            "idx": r["vehicle_idx"],
            "nome": r["name"] or f"Carro #{r['vehicle_idx']}",
            "equipe": r["team_name"] or "-",
            "voltas": [], "stints": [],
        })
        p["voltas"].append({
            "volta": r["lap"], "ms": r["lap_time_ms"], "valida": bool(r["valid"]),
        })
    for s in stints:
        p = pilotos.get(s["vehicle_idx"])
        if p:
            p["stints"].append({
                "num": s["stint_num"], "fim": s["end_lap"],
                "pneu": ap.TYRE_VISUAL.get(s["visual_tyre"], "-"),
            })

    for p in pilotos.values():
        validas = [v["ms"] for v in p["voltas"] if v["valida"] and v["ms"]]
        p["melhor_ms"] = min(validas) if validas else None
        p["media_ms"] = round(sum(validas) / len(validas)) if validas else None

    ordenado = sorted(pilotos.values(),
                      key=lambda p: p["melhor_ms"] or 10**9)
    _com_cor(ordenado)
    return {"pilotos": ordenado}


@app.get("/api/sessions/{uid}/sectors")
def session_sectors(uid: str):
    """Setores, volta teorica ideal e consistencia de cada piloto."""
    import statistics

    rows = _rows(
        """SELECT l.vehicle_idx, l.lap_time_ms, l.sector1_ms, l.sector2_ms,
                  l.sector3_ms, l.valid, d.name, d.team_name
             FROM laps l
             LEFT JOIN drivers d
               ON d.session_uid = l.session_uid AND d.vehicle_idx = l.vehicle_idx
            WHERE l.session_uid = ?""", (uid,))
    if not rows:
        return {"pilotos": [], "melhores_setores": {}}

    por_piloto: dict[int, dict] = {}
    for r in rows:
        if not r["valid"] or not r["lap_time_ms"]:
            continue
        p = por_piloto.setdefault(r["vehicle_idx"], {
            "idx": r["vehicle_idx"],
            "nome": r["name"] or f"Carro #{r['vehicle_idx']}",
            "equipe": r["team_name"] or "-",
            "s1": [], "s2": [], "s3": [], "voltas": [],
        })
        for n in (1, 2, 3):
            v = r[f"sector{n}_ms"]
            if v:
                p[f"s{n}"].append(v)
        p["voltas"].append(r["lap_time_ms"])

    saida = []
    for p in por_piloto.values():
        if not p["voltas"]:
            continue
        melhores = {f"s{n}": (min(p[f"s{n}"]) if p[f"s{n}"] else None)
                    for n in (1, 2, 3)}
        ideal = (sum(melhores.values())
                 if all(melhores.values()) else None)
        real = min(p["voltas"])
        # consistencia: desvio padrao das voltas dentro de 107% da melhor,
        # pra pit stop e safety car nao poluirem a conta
        limpas = [v for v in p["voltas"] if v <= real * 1.07]
        desvio = round(statistics.stdev(limpas)) if len(limpas) > 2 else None
        saida.append({
            "idx": p["idx"], "nome": p["nome"], "equipe": p["equipe"],
            **melhores,
            "melhor_ms": real,
            "ideal_ms": ideal,
            "perdido_ms": (real - ideal) if ideal else None,
            "desvio_ms": desvio,
            "voltas_limpas": len(limpas),
        })

    saida.sort(key=lambda p: p["melhor_ms"])
    _com_cor(saida)
    globais = {
        f"s{n}": min((p[f"s{n}"] for p in saida if p[f"s{n}"]), default=None)
        for n in (1, 2, 3)
    }
    for p in saida:
        p["roxo"] = [n for n in (1, 2, 3)
                     if p[f"s{n}"] and p[f"s{n}"] == globais[f"s{n}"]]
    return {"pilotos": saida, "melhores_setores": globais}


@app.get("/api/records")
def records():
    """Hall de recordes: melhor volta por pista e destaques da base toda."""
    por_pista = _rows(
        """SELECT s.track_name, s.track_id,
                  MIN(l.lap_time_ms) AS melhor_ms,
                  (SELECT d.name FROM laps l2
                     JOIN drivers d ON d.session_uid = l2.session_uid
                                   AND d.vehicle_idx = l2.vehicle_idx
                    WHERE l2.session_uid IN (SELECT session_uid FROM sessions
                                              WHERE track_id = s.track_id)
                      AND l2.valid = 1 AND l2.lap_time_ms > 0
                    ORDER BY l2.lap_time_ms LIMIT 1) AS piloto
             FROM laps l
             JOIN sessions s ON s.session_uid = l.session_uid
            WHERE l.valid = 1 AND l.lap_time_ms > 0
            GROUP BY s.track_id
            ORDER BY s.track_name""")

    mais_punicoes = _one(
        """SELECT driver_name, SUM(num_penalties) AS total
             FROM results GROUP BY driver_name
            HAVING total > 0 ORDER BY total DESC LIMIT 1""")
    mais_vitorias = _one(
        """SELECT r.driver_name, COUNT(*) AS total
             FROM results r JOIN sessions s ON s.session_uid = r.session_uid
            WHERE r.position = 1 AND s.categoria IN ('corrida','sprint')
              AND s.session_uid NOT IN (SELECT value FROM json_each(?))
            GROUP BY r.driver_name ORDER BY total DESC LIMIT 1""", (_reiniciadas(),))
    maior_recuperacao = _one(
        """SELECT driver_name, track_name,
                  (grid_position - position) AS ganho
             FROM results r JOIN sessions s ON s.session_uid = r.session_uid
            WHERE grid_position > 0 AND position > 0
            ORDER BY ganho DESC LIMIT 1""")
    corrida_mais_agitada = _one(
        """SELECT s.track_name, COUNT(*) AS total
             FROM events e JOIN sessions s ON s.session_uid = e.session_uid
            WHERE e.severity IN ('grave','aviso')
            GROUP BY e.session_uid ORDER BY total DESC LIMIT 1""")

    return {
        "voltas_por_pista": por_pista,
        "destaques": {
            "mais_vitorias": mais_vitorias,
            "mais_punicoes": mais_punicoes,
            "maior_recuperacao": maior_recuperacao,
            "corrida_mais_agitada": corrida_mais_agitada,
        },
    }


@app.get("/api/tracks/{track_id}/map")
def track_map(track_id: int):
    pontos = db.get_track_map(conn, track_id)
    if not pontos:
        raise HTTPException(404, "Mapa desta pista ainda nao foi aprendido")
    return {"track_id": track_id, "pontos": pontos}


def _pit_laps(uid: str) -> dict[int, list[int]]:
    """Volta de cada parada, deduzida do fim de cada stint.

    O ultimo stint termina com a corrida, entao ele nao conta como parada.
    """
    rows = _rows(
        """SELECT vehicle_idx, stint_num, end_lap FROM stints
            WHERE session_uid = ? ORDER BY vehicle_idx, stint_num""", (uid,))
    por_carro: dict[int, list[int]] = {}
    for r in rows:
        por_carro.setdefault(r["vehicle_idx"], []).append(r["end_lap"])
    return {idx: [v for v in voltas[:-1] if 0 < v < 255]
            for idx, voltas in por_carro.items()}


def _positions_map(uid: str) -> dict[int, dict[int, int]]:
    """{carro: {volta: posicao}}"""
    out: dict[int, dict[int, int]] = {}
    for r in _rows("SELECT lap, vehicle_idx, position FROM lap_positions "
                   "WHERE session_uid = ?", (uid,)):
        out.setdefault(r["vehicle_idx"], {})[r["lap"]] = r["position"]
    return out


@app.get("/api/sessions/{uid}/strategy")
def session_strategy(uid: str, janela: int = 6):
    """Encontra undercuts e overcuts cruzando paradas com troca de posicao.

    A logica: se A para antes de B, e A estava atras de B na volta anterior a
    parada dele, e A esta na frente depois que B tambem parou, a parada
    antecipada funcionou - isso e um undercut. O contrario, B esticando o
    stint e ganhando a posicao, e um overcut.

    Nao e infalivel: safety car, abandono e punicao tambem mudam posicao. Por
    isso o resultado e rotulado como leitura, nao como fato.
    """
    pits = _pit_laps(uid)
    pos = _positions_map(uid)
    nomes = {r["vehicle_idx"]: r["name"] for r in
             _rows("SELECT vehicle_idx, name FROM drivers WHERE session_uid = ?", (uid,))}
    if not pits or not pos:
        return {"movimentos": []}

    movimentos = []
    for a, voltas_a in pits.items():
        for volta_a in voltas_a:
            for b, voltas_b in pits.items():
                if a == b:
                    continue
                for volta_b in voltas_b:
                    if not (volta_a < volta_b <= volta_a + janela):
                        continue
                    antes_a = pos.get(a, {}).get(volta_a - 1)
                    antes_b = pos.get(b, {}).get(volta_a - 1)
                    depois = volta_b + 1
                    dep_a = pos.get(a, {}).get(depois)
                    dep_b = pos.get(b, {}).get(depois)
                    if None in (antes_a, antes_b, dep_a, dep_b):
                        continue
                    if antes_a > antes_b and dep_a < dep_b:
                        movimentos.append({
                            "tipo": "undercut",
                            "quem": nomes.get(a, f"Carro #{a}"),
                            "sobre": nomes.get(b, f"Carro #{b}"),
                            "volta_parada": volta_a,
                            "volta_parada_rival": volta_b,
                            "posicao_antes": antes_a,
                            "posicao_depois": dep_a,
                        })
                    elif antes_a < antes_b and dep_a > dep_b:
                        movimentos.append({
                            "tipo": "overcut",
                            "quem": nomes.get(b, f"Carro #{b}"),
                            "sobre": nomes.get(a, f"Carro #{a}"),
                            "volta_parada": volta_b,
                            "volta_parada_rival": volta_a,
                            "posicao_antes": antes_b,
                            "posicao_depois": dep_b,
                        })

    vistos, unicos = set(), []
    for m in movimentos:
        chave = (m["tipo"], m["quem"], m["sobre"])
        if chave not in vistos:
            vistos.add(chave)
            unicos.append(m)
    unicos.sort(key=lambda m: m["volta_parada"])
    return {"movimentos": unicos}


# peso de cada tipo de comunicado na hora de escolher os melhores momentos
PESO_EVENTO = {
    "RDFL": 100, "RTMT": 85, "DMGE": 70, "SCAR": 65, "PENA": 60,
    "COLL": 55, "RCWN": 50, "FTLP": 40, "SPTP": 25, "OVTK": 20,
    "DRSD": 15, "DTSV": 15, "SGSV": 15,
}
PESO_SEVERIDADE = {"grave": 30, "aviso": 15, "bom": 10, "info": 0}


@app.get("/api/sessions/{uid}/highlights")
def session_highlights(uid: str, limite: int = 6):
    """Os momentos que definiram a corrida, em ordem cronologica."""
    eventos = acentos.eventos(_rows(
        "SELECT * FROM events WHERE session_uid = ? ORDER BY id", (uid,)))
    ranqueados = []
    for e in eventos:
        if e["code"] in ("SSTA", "SEND", "LGOT", "CHQF"):
            continue
        nota = PESO_EVENTO.get(e["code"], 10) + PESO_SEVERIDADE.get(e["severity"], 0)
        ranqueados.append((nota, e))
    ranqueados.sort(key=lambda x: -x[0])
    escolhidos = [e for _n, e in ranqueados[:limite]]

    estrategia = session_strategy(uid)["movimentos"]
    for m in estrategia[:2]:
        escolhidos.append({
            "id": 0, "lap": m["volta_parada"], "code": "STRT",
            "headline": f"{m['quem']} faz {m['tipo']} em {m['sobre']}",
            "body": (f"Parou na volta {m['volta_parada']} contra "
                     f"{m['volta_parada_rival']} do rival e subiu de "
                     f"P{m['posicao_antes']} para P{m['posicao_depois']}."),
            "severity": "bom",
        })

    escolhidos.sort(key=lambda e: (e["lap"] or 0, e["id"]))
    return {"momentos": escolhidos}


@app.get("/api/drivers")
def list_drivers(season_id: int | None = None):
    if season_id is None:
        season_id = db.active_season_id(conn)
    return _rows(
        """SELECT r.driver_name, r.team_name, COUNT(*) AS corridas
             FROM results r JOIN sessions s ON s.session_uid = r.session_uid
            WHERE s.categoria IN ('corrida','sprint') AND s.season_id = ?
            GROUP BY r.driver_name ORDER BY r.driver_name""",
        (season_id,))


@app.get("/api/sessions/{uid}/story-prompt")
def story_prompt(uid: str):
    """Prompt pronto pra jogar num LLM e gerar a materia da corrida."""
    session = get_session(uid)
    return {"prompt": narrator.build_prompt(session, session["events"])}


# ---------------------------------------------------------- campeonato

@app.get("/api/standings")
def standings(season_id: int | None = None):
    """Campeonato de pilotos e construtores. Soma corrida e sprint.

    Os pontos da sprint sao recalculados pela tabela correta (top 8), em vez de
    confiar no valor que o jogo grava, que as vezes vem na escala de corrida.
    """
    if season_id is None:
        season_id = db.active_season_id(conn)

    linhas = _rows(
        """SELECT r.driver_name, r.team_name, r.position, r.grid_position,
                  r.num_penalties, r.result_status, s.categoria
             FROM results r
             JOIN sessions s ON s.session_uid = r.session_uid
            WHERE s.categoria IN ('corrida','sprint') AND s.season_id = ?
              AND s.session_uid NOT IN (SELECT value FROM json_each(?))""",
        (season_id, _reiniciadas()))

    pilotos: dict[str, dict] = {}
    equipes: dict[str, dict] = {}
    for l in linhas:
        pts = _pontos(l["categoria"], l["position"])
        p = pilotos.setdefault(l["driver_name"], {
            "driver_name": l["driver_name"], "team_name": l["team_name"],
            "points": 0, "wins": 0, "podiums": 0, "poles": 0,
            "penalties": 0, "dnf": 0, "races": 0, "sprints": 0,
        })
        p["team_name"] = l["team_name"]
        p["points"] += pts
        p["penalties"] += l["num_penalties"] or 0
        if l["categoria"] == "sprint":
            p["sprints"] += 1
        else:
            p["races"] += 1
        if l["position"] == 1:
            p["wins"] += 1
        if l["position"] and l["position"] <= 3:
            p["podiums"] += 1
        if l["grid_position"] == 1 and l["categoria"] == "corrida":
            p["poles"] += 1
        if l["result_status"] in ("nao terminou", "abandonou", "desclassificado"):
            p["dnf"] += 1

        e = equipes.setdefault(l["team_name"], {
            "team_name": l["team_name"], "points": 0, "wins": 0, "podiums": 0})
        e["points"] += pts
        if l["position"] == 1:
            e["wins"] += 1
        if l["position"] and l["position"] <= 3:
            e["podiums"] += 1

    lista_p = sorted(pilotos.values(),
                     key=lambda p: (-p["points"], -p["wins"], -p["podiums"]))
    lista_e = sorted(equipes.values(),
                     key=lambda e: (-e["points"], -e["wins"]))

    season = _one("SELECT * FROM seasons WHERE id = ?", (season_id,))
    return {"temporada": season, "pilotos": lista_p, "equipes": lista_e}


@app.get("/api/drivers/{name}")
def driver_profile(name: str, season_id: int | None = None):
    """Perfil de um piloto: resumo da temporada e resultado etapa a etapa."""
    if season_id is None:
        season_id = db.active_season_id(conn)

    corridas = _rows(
        """SELECT s.session_uid, s.track_name, s.started_at, s.categoria,
                  r.position, r.grid_position, r.points, r.num_penalties,
                  r.best_lap_ms, r.num_pit_stops, r.result_status, r.team_name
             FROM results r
             JOIN sessions s ON s.session_uid = r.session_uid
            WHERE r.driver_name = ? AND s.categoria IN ('corrida','sprint')
              AND s.season_id = ?
              AND s.session_uid NOT IN (SELECT value FROM json_each(?))
            ORDER BY s.started_at""",
        (name, season_id, _reiniciadas()))
    # recalcula os pontos de cada etapa pela tabela correta da categoria
    for c in corridas:
        c["points"] = _pontos(c["categoria"], c["position"])

    if not corridas:
        return {"piloto": name, "resumo": None, "corridas": [], "evolucao": []}

    terminadas = [c for c in corridas if c["position"] and c["position"] > 0]
    grids = [c["grid_position"] for c in corridas if c["grid_position"]]
    ganhos = [c["grid_position"] - c["position"] for c in terminadas
              if c["grid_position"]]

    acumulado, evolucao = 0, []
    for c in corridas:
        acumulado += c["points"] or 0
        evolucao.append({"pista": c["track_name"], "pontos": acumulado,
                         "posicao": c["position"]})

    resumo = {
        "equipe": corridas[-1]["team_name"],
        "corridas": len(corridas),
        "pontos": sum(c["points"] or 0 for c in corridas),
        "vitorias": sum(1 for c in terminadas if c["position"] == 1),
        "podios": sum(1 for c in terminadas if c["position"] <= 3),
        "poles": sum(1 for c in corridas if c["grid_position"] == 1),
        "melhor_resultado": min((c["position"] for c in terminadas), default=None),
        "grid_medio": round(sum(grids) / len(grids), 1) if grids else None,
        "chegada_media": (round(sum(c["position"] for c in terminadas) / len(terminadas), 1)
                          if terminadas else None),
        "ganho_medio": round(sum(ganhos) / len(ganhos), 1) if ganhos else None,
        "punicoes": sum(c["num_penalties"] or 0 for c in corridas),
        "abandonos": len(corridas) - len(terminadas),
    }
    return {"piloto": name, "resumo": resumo, "corridas": corridas,
            "evolucao": evolucao}


@app.get("/api/feed")
def feed(limit: int = 50, session_uid: str | None = None):
    """Ultimos acontecimentos, de todas as sessoes ou de uma so."""
    return acentos.eventos(_rows(
        """SELECT e.*, s.track_name, s.session_label
             FROM events e
             JOIN sessions s ON s.session_uid = e.session_uid
            WHERE ? IS NULL OR e.session_uid = ?
            ORDER BY e.id DESC
            LIMIT ?""", (session_uid, session_uid, limit)))


# ------------------------------------------------------------ coletiva

class IAConfig(BaseModel):
    modo: str = "template"
    ollama_url: str = "http://localhost:11434"
    ollama_modelo: str = "llama3.1:8b"
    api_url: str = ""
    api_chave: str = ""
    api_modelo: str = ""


@app.get("/api/ia")
def ler_ia():
    cfg = press.carregar_config()
    return {**cfg, "api_chave": "***" if cfg.get("api_chave") else ""}


@app.post("/api/ia")
def gravar_ia(body: IAConfig):
    novo = body.model_dump()
    if novo["api_chave"] in ("", "***"):
        novo["api_chave"] = press.carregar_config().get("api_chave", "")
    press.salvar_config(novo)
    ok, msg = press.testar_motor(novo)
    return {"ok": ok, "mensagem": msg}


@app.get("/api/sessions/{uid}/press")
def ler_coletiva(uid: str):
    itens = db.ler_press(conn, uid)
    return {
        "gerado": bool(itens),
        "motor": itens[0]["motor"] if itens else None,
        "cronica": next((i["texto"] for i in itens if i["tipo"] == "cronica"), None),
        "entrevistas": [{"piloto": i["assunto"], "texto": i["texto"]}
                        for i in itens if i["tipo"] == "entrevista"],
        "cobertura": [{"id": i["assunto"].split("|")[0],
                       "funcao": i["assunto"].split("|")[1] if "|" in i["assunto"] else "",
                       "nome": i["assunto"].split("|")[2] if i["assunto"].count("|") >= 2 else i["assunto"],
                       "texto": i["texto"]}
                      for i in itens if i["tipo"] == "cobertura"],
    }


@app.post("/api/sessions/{uid}/press")
def gerar_coletiva(uid: str, pilotos: int = 5, refazer: bool = False):
    """Gera cronica da corrida e falas dos principais pilotos.

    O texto e ficcao construida em cima dos fatos capturados. Fica salvo no
    banco pra nao regerar a cada visita.
    """
    sessao = _one("SELECT * FROM sessions WHERE session_uid = ?", (uid,))
    if not sessao:
        raise HTTPException(404, "Sessao nao encontrada")

    resultados = _rows(
        "SELECT * FROM results WHERE session_uid = ? ORDER BY position", (uid,))
    if not resultados:
        raise HTTPException(400, "Esta sessao ainda nao tem resultado final")

    if refazer:
        db.limpar_press(conn, uid)

    eventos = _rows("SELECT * FROM events WHERE session_uid = ? ORDER BY id", (uid,))
    estrategia = session_strategy(uid)["movimentos"]
    cfg = press.carregar_config()
    semente = abs(hash(uid)) % 10_000

    fc = press.ficha_da_corrida(sessao, resultados, eventos, estrategia)
    texto, motor = press.gerar_cronica(cfg, fc, semente)
    db.salvar_press(conn, uid, "cronica", "", texto, motor)

    # cobertura dos quatro reporteres, cada um com seu angulo
    from . import reporters
    cobertura, _mot = reporters.gerar_cobertura(cfg, fc, semente)
    for c in cobertura:
        # o assunto guarda id|funcao|nome pra reconstruir na leitura
        chave = f"{c['id']}|{c['funcao']}|{c['nome']}"
        db.salvar_press(conn, uid, "cobertura", chave, c["texto"], _mot)

    # quem fala: o podio, mais quem abandonou ou se destacou na recuperacao
    candidatos = [r["driver_name"] for r in resultados[:3]]
    for r in resultados:
        if len(candidatos) >= pilotos:
            break
        interessante = (
            r["result_status"] in ("nao terminou", "abandonou", "desclassificado")
            or (r["grid_position"] and r["position"]
                and r["grid_position"] - r["position"] >= 3)
            or r["num_penalties"]
        )
        if interessante and r["driver_name"] not in candidatos:
            candidatos.append(r["driver_name"])

    for nome in candidatos[:pilotos]:
        fp = press.ficha_do_piloto(nome, resultados, eventos, estrategia)
        if not fp:
            continue
        txt, mot = press.gerar_entrevista(cfg, fp, semente)
        db.salvar_press(conn, uid, "entrevista", nome, txt, mot)

    return ler_coletiva(uid)


@app.get("/")
def index():
    return FileResponse(WEB_DIR / "index.html")


if AUDIO_DIR != WEB_DIR / "audio":
    AUDIO_DIR.mkdir(parents=True, exist_ok=True)
    # audios importados ficam na pasta do usuario; montados antes do /static
    app.mount("/static/audio", StaticFiles(directory=AUDIO_DIR), name="audio")
app.mount("/static", StaticFiles(directory=WEB_DIR), name="static")
