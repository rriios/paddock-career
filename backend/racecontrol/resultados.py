"""Classificacao completa (o grid inteiro) de cada sprint e corrida da carreira.

Duas origens:
- telemetria: a sessao do jogo ligada a etapa (tabela results);
- manual: a classificacao que o jogador lancou ou corrigiu no Paddock
  (tabela career_classificacao). A manual sempre vence a da telemetria.

Campeonato, noticias e premios leem daqui, pra que um resultado lancado a mao
conte do mesmo jeito que um capturado.
"""

SCHEMA = """
CREATE TABLE IF NOT EXISTS career_classificacao (
    career_id  INTEGER,
    round      INTEGER,
    kind       TEXT,             -- corrida | sprint
    pos        INTEGER,          -- chegada (ordem da lista)
    piloto     TEXT,
    equipe     TEXT,
    grid       INTEGER,          -- largada
    dnf        INTEGER DEFAULT 0,
    jogador    INTEGER DEFAULT 0,
    PRIMARY KEY (career_id, round, kind, pos)
);
"""

KINDS = ("corrida", "sprint")


def init(conn):
    conn.executescript(SCHEMA)
    conn.commit()


def _rows(conn, sql, params=()):
    return [dict(r) for r in conn.execute(sql, params).fetchall()]


def manual(conn, cid: int, rnd: int, kind: str) -> list[dict]:
    return _rows(conn, "SELECT * FROM career_classificacao WHERE career_id = ? AND "
                       "round = ? AND kind = ? ORDER BY pos", (cid, rnd, kind))


def _sessao_da_etapa(conn, cid: int, rnd: int, kind: str) -> dict | None:
    """A sessao que vale pra etapa: a que gravou o resultado do jogador (a
    ultima ligada, se a corrida foi reiniciada)."""
    r = conn.execute("""SELECT cr.session_uid, s.player_idx FROM career_results cr
                        JOIN sessions s ON s.session_uid = cr.session_uid
                        WHERE cr.career_id = ? AND cr.round = ? AND cr.kind = ?
                          AND cr.source = 'telemetria'""", (cid, rnd, kind)).fetchone()
    if r:
        return dict(r)
    # quali: so a classificacao principal (o sprint shootout tambem e "quali")
    filtro = " AND s.session_type BETWEEN 5 AND 9" if kind == "quali" else ""
    r = conn.execute(f"""SELECT cs.session_uid, s.player_idx FROM career_sessions cs
                         JOIN sessions s ON s.session_uid = cs.session_uid
                         WHERE cs.career_id = ? AND cs.round = ? AND cs.categoria = ?
                         {filtro} ORDER BY cs.linked_at DESC LIMIT 1""",
                     (cid, rnd, kind)).fetchone()
    return dict(r) if r else None


def telemetria(conn, cid: int, rnd: int, kind: str, c: dict) -> tuple[str | None, list[dict]]:
    """(session_uid, linhas) da sessao capturada. O jogador sai com o nome da
    carreira; equipe_jogo e a equipe que a telemetria mostrou."""
    s = _sessao_da_etapa(conn, cid, rnd, kind)
    if not s:
        return None, []
    linhas = []
    for x in _rows(conn, "SELECT * FROM results WHERE session_uid = ? ORDER BY position",
                   (s["session_uid"],)):
        jog = x["vehicle_idx"] == s["player_idx"]
        linhas.append({
            "piloto": c["driver_name"] if jog else x["driver_name"],
            "equipe": c["team_name"] if jog else x["team_name"],
            "equipe_jogo": x["team_name"],
            "pos": x["position"], "grid": x["grid_position"] or None,
            "dnf": x["result_status"] not in ("terminou", "ativo"),
            "best": x["best_lap_ms"], "pen": x["num_penalties"] or 0,
            "jogador": jog,
        })
    return s["session_uid"], linhas


def da_etapa(conn, cid: int, rnd: int, kind: str, c: dict) -> dict | None:
    """Classificacao que vale pra etapa, ou None se nao tem nenhuma."""
    m = manual(conn, cid, rnd, kind)
    if m:
        return {"round": rnd, "kind": kind, "uid": None, "origem": "manual",
                "linhas": [{"piloto": r["piloto"], "equipe": r["equipe"],
                            "equipe_jogo": r["equipe"], "pos": r["pos"],
                            "grid": r["grid"], "dnf": bool(r["dnf"]), "best": None,
                            "pen": 0, "jogador": bool(r["jogador"])} for r in m]}
    uid, linhas = telemetria(conn, cid, rnd, kind, c)
    if not linhas:
        return None
    return {"round": rnd, "kind": kind, "uid": uid, "origem": "telemetria",
            "linhas": linhas}


def da_carreira(conn, cid: int, kind: str, ate_round: int | None = None) -> list[dict]:
    """Todas as classificacoes da carreira de um tipo, por etapa."""
    c = dict(conn.execute("SELECT * FROM careers WHERE id = ?", (cid,)).fetchone())
    limite = ate_round if ate_round is not None else 10_000
    rounds = {r["round"] for r in _rows(
        conn, """SELECT round FROM career_classificacao WHERE career_id = ? AND kind = ?
                 UNION SELECT round FROM career_sessions WHERE career_id = ?
                       AND categoria = ? AND round IS NOT NULL""",
        (cid, kind, cid, kind))}
    out = []
    for rnd in sorted(r for r in rounds if r <= limite):
        e = da_etapa(conn, cid, rnd, kind, c)
        if e:
            out.append(e)
    return out
