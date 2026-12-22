"""Banco SQLite do Race Control.

Uma sessao = uma corrida/treino/quali, identificada pelo session_uid que o
jogo manda em todo header. Sessoes pertencem a uma temporada; eventos,
voltas, stints e posicoes penduram na sessao.

A tabela `live` guarda uma linha so: o retrato da corrida agora. Ela existe
porque a captura e o site sao processos separados - o banco e o canal de
comunicacao entre eles.
"""

import json
import sqlite3
from pathlib import Path

from .paths import DB_PATH

SCHEMA = """
CREATE TABLE IF NOT EXISTS seasons (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    name       TEXT NOT NULL,
    is_active  INTEGER DEFAULT 0,
    created_at TEXT DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS sessions (
    session_uid   TEXT PRIMARY KEY,
    season_id     INTEGER REFERENCES seasons(id),
    track_id      INTEGER,
    track_name    TEXT,
    session_type  INTEGER,
    session_label TEXT,
    categoria     TEXT,
    total_laps    INTEGER,
    weather       INTEGER,
    started_at    TEXT DEFAULT CURRENT_TIMESTAMP,
    finished_at   TEXT
);

CREATE TABLE IF NOT EXISTS drivers (
    session_uid  TEXT,
    vehicle_idx  INTEGER,
    name         TEXT,
    team_id      INTEGER,
    team_name    TEXT,
    race_number  INTEGER,
    is_ai        INTEGER,
    PRIMARY KEY (session_uid, vehicle_idx)
);

CREATE TABLE IF NOT EXISTS events (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    session_uid   TEXT,
    session_time  REAL,
    lap           INTEGER,
    code          TEXT,
    headline      TEXT,
    body          TEXT,
    severity      TEXT,
    payload       TEXT,
    created_at    TEXT DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS results (
    session_uid    TEXT,
    vehicle_idx    INTEGER,
    position       INTEGER,
    driver_name    TEXT,
    team_name      TEXT,
    grid_position  INTEGER,
    num_laps       INTEGER,
    points         INTEGER,
    num_pit_stops  INTEGER,
    best_lap_ms    INTEGER,
    total_time     REAL,
    penalties_time INTEGER,
    num_penalties  INTEGER,
    result_status  TEXT,
    PRIMARY KEY (session_uid, vehicle_idx)
);

CREATE TABLE IF NOT EXISTS laps (
    session_uid  TEXT,
    vehicle_idx  INTEGER,
    lap          INTEGER,
    lap_time_ms  INTEGER,
    sector1_ms   INTEGER,
    sector2_ms   INTEGER,
    sector3_ms   INTEGER,
    valid        INTEGER,
    PRIMARY KEY (session_uid, vehicle_idx, lap)
);

CREATE TABLE IF NOT EXISTS stints (
    session_uid  TEXT,
    vehicle_idx  INTEGER,
    stint_num    INTEGER,
    end_lap      INTEGER,
    visual_tyre  INTEGER,
    PRIMARY KEY (session_uid, vehicle_idx, stint_num)
);

CREATE TABLE IF NOT EXISTS lap_positions (
    session_uid  TEXT,
    lap          INTEGER,
    vehicle_idx  INTEGER,
    position     INTEGER,
    PRIMARY KEY (session_uid, lap, vehicle_idx)
);

CREATE TABLE IF NOT EXISTS condicoes (   -- fim de cada volta do jogador
    session_uid     TEXT,
    lap             INTEGER,
    weather         INTEGER,
    pista_c         INTEGER,
    ar_c            INTEGER,
    safety_car      INTEGER,
    visual_tyre     INTEGER,
    tyre_age        INTEGER,
    desgaste        REAL,
    combustivel_kg  REAL,
    asa_dianteira   INTEGER,
    asa_traseira    INTEGER,
    assoalho        INTEGER,
    cambio          INTEGER,
    motor           INTEGER,
    PRIMARY KEY (session_uid, lap)
);

CREATE TABLE IF NOT EXISTS track_maps (
    track_id   INTEGER PRIMARY KEY,
    track_name TEXT,
    points     TEXT,
    created_at TEXT DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS press (
    session_uid TEXT,
    tipo        TEXT,          -- 'cronica' ou 'entrevista'
    assunto     TEXT,          -- vazio na cronica, nome do piloto na entrevista
    texto       TEXT,
    motor       TEXT,
    created_at  TEXT DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (session_uid, tipo, assunto)
);

CREATE TABLE IF NOT EXISTS live (
    id         INTEGER PRIMARY KEY CHECK (id = 1),
    payload    TEXT,
    updated_at TEXT DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX IF NOT EXISTS idx_events_session  ON events(session_uid, id);
CREATE INDEX IF NOT EXISTS idx_results_session ON results(session_uid, position);
CREATE INDEX IF NOT EXISTS idx_laps_session    ON laps(session_uid, vehicle_idx, lap);
CREATE INDEX IF NOT EXISTS idx_positions_sess  ON lap_positions(session_uid, lap);
"""


def _migrar(conn):
    """Adiciona colunas que versoes antigas do banco nao tem."""
    cols = {r[1] for r in conn.execute("PRAGMA table_info(sessions)")}
    if "categoria" not in cols:
        conn.execute("ALTER TABLE sessions ADD COLUMN categoria TEXT")
        # preenche as sessoes antigas a partir do session_type
        from . import appendix as ap
        for r in conn.execute("SELECT session_uid, session_type FROM sessions"):
            conn.execute("UPDATE sessions SET categoria = ? WHERE session_uid = ?",
                         (ap.categoria(r[1]), r[0]))
        conn.commit()
    if "player_idx" not in cols:
        # indice do carro do jogador na sessao; o modo carreira usa pra saber
        # qual linha do resultado e a sua
        conn.execute("ALTER TABLE sessions ADD COLUMN player_idx INTEGER")
        conn.commit()
    if "ai_difficulty" not in cols:
        # dificuldade da IA da sessao (pacote Session); base da sugestao por pista
        conn.execute("ALTER TABLE sessions ADD COLUMN ai_difficulty INTEGER")
        conn.commit()
    if "weekend" not in cols:
        # estrutura do fim de semana (tipos de sessao separados por virgula). E
        # ela que diz se uma "Race" (15) e a sprint. NULL = sessao antiga
        conn.execute("ALTER TABLE sessions ADD COLUMN weekend TEXT")
        # o tipo 16 ("Race 2") era tratado como sprint, mas e a corrida
        # principal do fim de semana com sprint
        conn.execute("UPDATE sessions SET categoria = 'corrida' WHERE session_type = 16")
        conn.commit()


def connect(path: Path | str = DB_PATH) -> sqlite3.Connection:
    conn = sqlite3.connect(str(path), check_same_thread=False, timeout=10)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")  # captura e site escrevem juntos
    conn.executescript(SCHEMA)
    _migrar(conn)
    from . import fimdesemana, grid
    fimdesemana.corrigir_sprints_antigas(conn)
    grid.init(conn)
    _ensure_season(conn)
    return conn


# ------------------------------------------------------------- temporadas

def _ensure_season(conn):
    row = conn.execute("SELECT id FROM seasons WHERE is_active = 1").fetchone()
    if row:
        return row["id"]
    conn.execute("INSERT INTO seasons (name, is_active) VALUES (?, 1)",
                 ("Temporada 1",))
    conn.commit()
    return conn.execute("SELECT id FROM seasons WHERE is_active = 1").fetchone()["id"]


def active_season_id(conn) -> int:
    return _ensure_season(conn)


def create_season(conn, name: str, activate: bool = True) -> int:
    cur = conn.execute("INSERT INTO seasons (name) VALUES (?)", (name,))
    sid = cur.lastrowid
    if activate:
        conn.execute("UPDATE seasons SET is_active = 0")
        conn.execute("UPDATE seasons SET is_active = 1 WHERE id = ?", (sid,))
    conn.commit()
    return sid


def activate_season(conn, season_id: int):
    conn.execute("UPDATE seasons SET is_active = 0")
    conn.execute("UPDATE seasons SET is_active = 1 WHERE id = ?", (season_id,))
    conn.commit()


# --------------------------------------------------------------- sessoes

def _fim_de_semana(texto: str | None) -> list[int]:
    return [int(x) for x in (texto or "").split(",") if x.strip().isdigit()]


def upsert_session(conn, uid, season_id, track_id, track_name, session_type,
                   session_label, total_laps, weather, weekend=None):
    """weekend: tipos de sessao do fim de semana (pacote Session). None = o
    pacote nao trouxe; fica o que ja estava gravado."""
    from . import appendix as ap
    if not weekend:
        antes = conn.execute("SELECT weekend FROM sessions WHERE session_uid = ?",
                             (uid,)).fetchone()
        weekend = _fim_de_semana(antes[0]) if antes else []
    cat = ap.categoria(session_type, weekend)
    if cat == "sprint":
        session_label = "Sprint"
    weekend_txt = ",".join(str(t) for t in weekend) or None
    conn.execute(
        """INSERT INTO sessions
               (session_uid, season_id, track_id, track_name, session_type,
                session_label, categoria, total_laps, weather, weekend)
           VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
           ON CONFLICT(session_uid) DO UPDATE SET
               track_id=excluded.track_id,
               track_name=excluded.track_name,
               session_type=excluded.session_type,
               session_label=excluded.session_label,
               categoria=excluded.categoria,
               total_laps=excluded.total_laps,
               weather=excluded.weather,
               weekend=excluded.weekend""",
        (uid, season_id, track_id, track_name, session_type, session_label,
         cat, total_laps, weather, weekend_txt),
    )
    conn.commit()


def set_player_idx(conn, uid, player_idx: int):
    conn.execute("UPDATE sessions SET player_idx = ? WHERE session_uid = ?",
                 (player_idx, uid))
    conn.commit()


def set_ai_difficulty(conn, uid, valor: int):
    conn.execute("UPDATE sessions SET ai_difficulty = ? WHERE session_uid = ?",
                 (valor, uid))
    conn.commit()


def finish_session(conn, uid):
    conn.execute(
        "UPDATE sessions SET finished_at = CURRENT_TIMESTAMP WHERE session_uid = ?",
        (uid,),
    )
    conn.commit()


def upsert_drivers(conn, uid, drivers):
    conn.executemany(
        """INSERT INTO drivers
               (session_uid, vehicle_idx, name, team_id, team_name,
                race_number, is_ai)
           VALUES (?, ?, ?, ?, ?, ?, ?)
           ON CONFLICT(session_uid, vehicle_idx) DO UPDATE SET
               name=excluded.name, team_id=excluded.team_id,
               team_name=excluded.team_name,
               race_number=excluded.race_number, is_ai=excluded.is_ai""",
        drivers,
    )
    conn.commit()


def insert_event(conn, uid, session_time, lap, code, headline, body,
                 severity, payload):
    conn.execute(
        """INSERT INTO events
               (session_uid, session_time, lap, code, headline, body,
                severity, payload)
           VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
        (uid, session_time, lap, code, headline, body, severity,
         json.dumps(payload, ensure_ascii=False)),
    )
    conn.commit()


def replace_results(conn, uid, rows):
    conn.execute("DELETE FROM results WHERE session_uid = ?", (uid,))
    conn.executemany(
        """INSERT INTO results
               (session_uid, vehicle_idx, position, driver_name, team_name,
                grid_position, num_laps, points, num_pit_stops, best_lap_ms,
                total_time, penalties_time, num_penalties, result_status)
           VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
        rows,
    )
    conn.commit()


# ------------------------------------------------- voltas, stints, posicoes

def upsert_laps(conn, uid, rows):
    conn.executemany(
        """INSERT INTO laps
               (session_uid, vehicle_idx, lap, lap_time_ms,
                sector1_ms, sector2_ms, sector3_ms, valid)
           VALUES (?, ?, ?, ?, ?, ?, ?, ?)
           ON CONFLICT(session_uid, vehicle_idx, lap) DO UPDATE SET
               lap_time_ms=excluded.lap_time_ms,
               sector1_ms=excluded.sector1_ms,
               sector2_ms=excluded.sector2_ms,
               sector3_ms=excluded.sector3_ms,
               valid=excluded.valid""",
        rows,
    )
    conn.commit()


def replace_stints(conn, uid, vehicle_idx, rows):
    conn.execute("DELETE FROM stints WHERE session_uid = ? AND vehicle_idx = ?",
                 (uid, vehicle_idx))
    conn.executemany(
        """INSERT INTO stints
               (session_uid, vehicle_idx, stint_num, end_lap, visual_tyre)
           VALUES (?, ?, ?, ?, ?)""",
        rows,
    )
    conn.commit()


def upsert_lap_positions(conn, uid, rows):
    conn.executemany(
        """INSERT INTO lap_positions (session_uid, lap, vehicle_idx, position)
           VALUES (?, ?, ?, ?)
           ON CONFLICT(session_uid, lap, vehicle_idx) DO UPDATE SET
               position=excluded.position""",
        rows,
    )
    conn.commit()


def upsert_condicoes(conn, linha):
    conn.execute(f"INSERT OR REPLACE INTO condicoes VALUES ({', '.join('?' * 15)})", linha)
    conn.commit()


# ------------------------------------------------------------ estado vivo

def write_live(conn, payload: dict):
    conn.execute(
        """INSERT INTO live (id, payload, updated_at)
           VALUES (1, ?, CURRENT_TIMESTAMP)
           ON CONFLICT(id) DO UPDATE SET
               payload=excluded.payload, updated_at=CURRENT_TIMESTAMP""",
        (json.dumps(payload, ensure_ascii=False),),
    )
    conn.commit()


def clear_live(conn):
    conn.execute("DELETE FROM live WHERE id = 1")
    conn.commit()


# ------------------------------------------------------- mapa da pista

def has_track_map(conn, track_id: int) -> bool:
    return conn.execute("SELECT 1 FROM track_maps WHERE track_id = ?",
                        (track_id,)).fetchone() is not None


def save_track_map(conn, track_id: int, track_name: str, points: list):
    conn.execute(
        """INSERT INTO track_maps (track_id, track_name, points)
           VALUES (?, ?, ?)
           ON CONFLICT(track_id) DO UPDATE SET
               track_name=excluded.track_name, points=excluded.points""",
        (track_id, track_name, json.dumps(points)),
    )
    conn.commit()


def get_track_map(conn, track_id: int):
    row = conn.execute("SELECT * FROM track_maps WHERE track_id = ?",
                       (track_id,)).fetchone()
    return json.loads(row["points"]) if row else None


# ---------------------------------------------------------- coletiva

def salvar_press(conn, uid, tipo, assunto, texto, motor):
    conn.execute(
        """INSERT INTO press (session_uid, tipo, assunto, texto, motor)
           VALUES (?, ?, ?, ?, ?)
           ON CONFLICT(session_uid, tipo, assunto) DO UPDATE SET
               texto=excluded.texto, motor=excluded.motor,
               created_at=CURRENT_TIMESTAMP""",
        (uid, tipo, assunto or "", texto, motor),
    )
    conn.commit()


def ler_press(conn, uid):
    return [dict(r) for r in conn.execute(
        "SELECT * FROM press WHERE session_uid = ? ORDER BY tipo, assunto",
        (uid,)).fetchall()]


def limpar_press(conn, uid):
    conn.execute("DELETE FROM press WHERE session_uid = ?", (uid,))
    conn.commit()
