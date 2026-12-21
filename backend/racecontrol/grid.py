"""Equipes, pilotos e pistas que o jogo mostrou pela telemetria.

O F1 25 nao manda pelo UDP o nome da equipe em texto nem o calendario da
carreira, e o save e um binario fechado. O que chega em toda sessao:
trackId, e por carro o teamId, o nome do piloto, o numero e as cores da
pintura. Com mod, ids conhecidos podem ganhar outro piloto/pintura e ids novos
podem aparecer. Entao o Paddock aprende o grid observando as sessoes e deixa o
jogador dar nome ao que a tabela oficial nao conhece. O nome dado aqui vale em
todo o app (listener, carreira, noticias).
"""

from __future__ import annotations

import json
import sqlite3
import unicodedata

from . import appendix as ap

SCHEMA = """
CREATE TABLE IF NOT EXISTS game_teams (
    team_id     INTEGER PRIMARY KEY,
    nome        TEXT,              -- nome dado pelo jogador (NULL = tabela)
    cor         TEXT,              -- cor principal da pintura (#RRGGBB)
    tier        INTEGER,           -- NULL = automatico
    pilotos     TEXT,              -- json: pilotos da IA na ultima sessao vista
    session_uid TEXT,              -- ultima sessao em que apareceu
    visto_em    TEXT DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS game_tracks (
    track_id    INTEGER PRIMARY KEY,
    nome        TEXT,              -- nome dado pelo jogador (NULL = tabela)
    vezes       INTEGER DEFAULT 0,
    visto_em    TEXT DEFAULT CURRENT_TIMESTAMP
);
"""

# grid completo do jogo; sessao com menos carros (contra-relogio, teste) nao
# define o grid detectado
MIN_CARROS_GRID = 10


def init(conn: sqlite3.Connection):
    conn.executescript(SCHEMA)
    conn.commit()


def _one(conn, sql, params=()):
    r = conn.execute(sql, params).fetchone()
    return dict(r) if r else None


def _sem_acento(s: str) -> str:
    return "".join(ch for ch in unicodedata.normalize("NFKD", s)
                   if not unicodedata.combining(ch)).lower()


# ------------------------------------------------------------ nomes

def nome_padrao_equipe(team_id: int) -> str:
    return ap.TEAMS.get(team_id, f"Equipe {team_id}")


def nome_padrao_pista(track_id: int) -> str:
    return ap.TRACKS.get(track_id, f"Pista {track_id}")


def nome_equipe(conn, team_id: int) -> str:
    r = _one(conn, "SELECT nome FROM game_teams WHERE team_id = ?", (team_id,))
    return (r and r["nome"]) or nome_padrao_equipe(team_id)


def nome_pista(conn, track_id: int) -> str:
    r = _one(conn, "SELECT nome FROM game_tracks WHERE track_id = ?", (track_id,))
    return (r and r["nome"]) or nome_padrao_pista(track_id)


def nome_piloto(driver_id: int, nome_jogo: str, ai: bool) -> str:
    """Nome que o Paddock grava. IA com id conhecido usa a tabela oficial (nome
    completo e estavel entre sessoes). Mas se o jogo mandou outro nome pra
    aquele id, e um mod trocando o piloto: vale o nome do jogo."""
    nome = (nome_jogo or "").strip()
    tabela = ap.DRIVERS.get(driver_id)
    if not ai:
        return nome or tabela or f"Piloto {driver_id}"
    if not nome:
        return tabela or f"Piloto {driver_id}"
    if tabela and _sem_acento(tabela.split(" ")[-1]) in _sem_acento(nome):
        return tabela
    return nome.title() if nome.isupper() else nome


def cor_hex(cores: list[tuple[int, int, int]]) -> str | None:
    for r, g, b in cores or []:
        if (r, g, b) != (0, 0, 0):
            return f"#{r:02X}{g:02X}{b:02X}"
    return None


# ------------------------------------------------------------ observacao

def observar_pista(conn, track_id: int):
    conn.execute("""INSERT INTO game_tracks (track_id, vezes) VALUES (?, 1)
                    ON CONFLICT(track_id) DO UPDATE SET vezes = vezes + 1,
                        visto_em = CURRENT_TIMESTAMP""", (track_id,))
    conn.commit()


def observar_participantes(conn, session_uid: str, participantes: list) -> None:
    """participantes: packets.Participant da sessao. So sessoes com grid
    cheio atualizam pilotos (contra-relogio tem 1 carro)."""
    if len(participantes) < MIN_CARROS_GRID:
        return
    por_equipe: dict[int, dict] = {}
    for p in participantes:
        e = por_equipe.setdefault(p.team_id, {"pilotos": [], "cores": None})
        if p.ai_controlled:
            e["pilotos"].append(nome_piloto(p.driver_id, p.name, True))
        if e["cores"] is None and getattr(p, "cores", None):
            e["cores"] = p.cores
    for team_id, e in por_equipe.items():
        conn.execute("""INSERT INTO game_teams (team_id, cor, pilotos, session_uid)
                        VALUES (?, ?, ?, ?)
                        ON CONFLICT(team_id) DO UPDATE SET
                            cor = COALESCE(excluded.cor, cor),
                            pilotos = excluded.pilotos,
                            session_uid = excluded.session_uid,
                            visto_em = CURRENT_TIMESTAMP""",
                     (team_id, cor_hex(e["cores"]), json.dumps(e["pilotos"]),
                      str(session_uid)))
    conn.commit()


# ------------------------------------------------------------ leitura

def _cor_padrao(team_id: int, nome: str) -> str:
    from . import career_data as cd
    for s in cd.SEASONS.values():
        for t in s["teams"]:
            if t["id"] == team_id or t["name"] == nome:
                return t["color"]
    return "#8A8F98"


def cores(conn, nomes) -> dict[str, str]:
    """{nome da equipe: cor} pras telas de corrida. Vale a pintura que o jogo
    mostrou por ultimo (mod incluso); sem ela, a cor da tabela."""
    vistas = {}
    for r in conn.execute("SELECT * FROM game_teams ORDER BY visto_em, rowid"):
        e = _equipe(dict(r))
        vistas[e["name"]] = e["color"]
    return {n: vistas.get(n) or _cor_padrao(-1, n) for n in set(nomes) if n}


def _tier_padrao(team_id: int, nome: str) -> int:
    from . import career_data as cd
    for s in sorted(cd.SEASONS.values(), key=lambda s: -s["year"]):
        for t in s["teams"]:
            if t["id"] == team_id or t["name"] == nome:
                return t["tier"]
    return 2


def _equipe(r: dict) -> dict:
    nome = r["nome"] or nome_padrao_equipe(r["team_id"])
    return {
        "id": r["team_id"],
        "name": nome,
        "nome_padrao": nome_padrao_equipe(r["team_id"]),
        "renomeada": bool(r["nome"]),
        "conhecida": r["team_id"] in ap.TEAMS,
        "color": r["cor"] or _cor_padrao(r["team_id"], nome),
        "tier": r["tier"] or _tier_padrao(r["team_id"], nome),
        "tier_manual": r["tier"] is not None,
        "drivers": json.loads(r["pilotos"] or "[]"),
        "visto_em": r["visto_em"],
        "session_uid": r["session_uid"],
    }


def equipes(conn) -> list[dict]:
    return [_equipe(dict(r)) for r in conn.execute(
        "SELECT * FROM game_teams ORDER BY visto_em DESC, team_id")]


def pistas(conn) -> list[dict]:
    """Pistas da tabela oficial + as que o jogo mostrou (com nome dado)."""
    vistas = {r["track_id"]: dict(r) for r in conn.execute("SELECT * FROM game_tracks")}
    ids = (set(ap.TRACKS) - {99}) | set(vistas)
    out = []
    for tid in sorted(ids):
        v = vistas.get(tid, {})
        out.append({
            "track_id": tid,
            "nome": v.get("nome") or nome_padrao_pista(tid),
            "nome_padrao": nome_padrao_pista(tid),
            "renomeada": bool(v.get("nome")),
            "conhecida": tid in ap.TRACKS,
            "vezes": v.get("vezes", 0),
            "visto_em": v.get("visto_em"),
        })
    return out


def grid_detectado(conn) -> list[dict]:
    """Equipes da ultima sessao com grid cheio que o Paddock viu."""
    r = _one(conn, "SELECT session_uid FROM game_teams ORDER BY visto_em DESC, "
                   "rowid DESC LIMIT 1")
    if not r:
        return []
    times = [_equipe(dict(x)) for x in conn.execute(
        "SELECT * FROM game_teams WHERE session_uid = ? ORDER BY team_id",
        (r["session_uid"],))]
    # sem as chaves de tela: o grid vai pra dentro da carreira
    return [{k: t[k] for k in ("id", "name", "color", "tier", "drivers")}
            for t in sorted(times, key=lambda t: (t["tier"], t["name"]))]


# ------------------------------------------------------------ edicao

def renomear_equipe(conn, team_id: int, nome: str | None, tier: int | None = None):
    """Da nome (e opcionalmente tier) a uma equipe. nome vazio volta pro da
    tabela. Corrige o que ja foi gravado com o nome antigo."""
    antigo = nome_equipe(conn, team_id)
    nome = (nome or "").strip() or None
    if tier is not None and tier not in (1, 2, 3):
        raise ValueError("tier precisa ser 1, 2 ou 3")
    conn.execute("INSERT INTO game_teams (team_id) VALUES (?) "
                 "ON CONFLICT(team_id) DO NOTHING", (team_id,))
    conn.execute("UPDATE game_teams SET nome = ?, tier = ? WHERE team_id = ?",
                 (nome, tier, team_id))
    novo = nome or nome_padrao_equipe(team_id)
    if novo != antigo:
        _propagar_equipe(conn, team_id, antigo, novo)
    conn.commit()
    return _equipe(_one(conn, "SELECT * FROM game_teams WHERE team_id = ?", (team_id,)))


def _propagar_equipe(conn, team_id: int, antigo: str, novo: str):
    conn.execute("UPDATE drivers SET team_name = ? WHERE team_id = ? AND team_name = ?",
                 (novo, team_id, antigo))
    # results guarda so o nome: troca nas sessoes em que aquele id correu
    conn.execute("""UPDATE results SET team_name = ?
                    WHERE team_name = ? AND EXISTS (
                        SELECT 1 FROM drivers d WHERE d.session_uid = results.session_uid
                          AND d.vehicle_idx = results.vehicle_idx AND d.team_id = ?)""",
                 (novo, antigo, team_id))
    tem_carreira = _one(conn, "SELECT name FROM sqlite_master WHERE type = 'table' "
                              "AND name = 'careers'")
    if not tem_carreira:
        return
    conn.execute("UPDATE careers SET team_name = ? WHERE team_id = ? AND team_name = ?",
                 (novo, team_id, antigo))
    for c in conn.execute("SELECT id, grid_json FROM careers WHERE grid_json IS NOT NULL"
                          ).fetchall():
        times = json.loads(c["grid_json"])
        mudou = False
        for t in times:
            if t["id"] == team_id and t["name"] == antigo:
                t["name"] = novo
                mudou = True
        if mudou:
            conn.execute("UPDATE careers SET grid_json = ? WHERE id = ?",
                         (json.dumps(times, ensure_ascii=False), c["id"]))


def renomear_pista(conn, track_id: int, nome: str | None):
    antigo = nome_pista(conn, track_id)
    nome = (nome or "").strip() or None
    conn.execute("INSERT INTO game_tracks (track_id) VALUES (?) "
                 "ON CONFLICT(track_id) DO NOTHING", (track_id,))
    conn.execute("UPDATE game_tracks SET nome = ? WHERE track_id = ?", (nome, track_id))
    novo = nome or nome_padrao_pista(track_id)
    if novo != antigo:
        conn.execute("UPDATE sessions SET track_name = ? WHERE track_id = ? "
                     "AND track_name = ?", (novo, track_id, antigo))
    conn.commit()
    return next(p for p in pistas(conn) if p["track_id"] == track_id)
