"""Modo carreira do Paddock.

A carreira e paralela a do jogo: o F1 25 nao manda pela telemetria as corridas
que a IA simula nem o save da carreira dele. Entao a carreira daqui e montada
so com o que a captura viu (e o que o jogador lancar a mao).

Fluxo:
    1. O jogador cria uma carreira (temporada 2025 ou 2026, nome, numero, equipe).
    2. O listener continua gravando sessoes normalmente, sem saber de carreira.
    3. `sync()` roda em loop no backend: pega sessoes terminadas depois da
       criacao da carreira e liga a etapa atual quando a pista bate.
    4. Quando a corrida principal da etapa e ligada, a etapa fecha: avalia
       desafios, pontua o palpite, confere conquistas e abre a proxima etapa.

Regra do projeto mantida: nada aqui inventa resultado. Etapa sem telemetria
ou fica pulada ou recebe o resultado que o proprio jogador informou.
"""

from __future__ import annotations

import json
import random
import sqlite3
import time

from . import appendix as ap
from . import buttons
from . import career_data as cd
from . import cerimonia
from . import coletiva
from . import engineer
from . import fimdesemana
from . import grid as game_grid
from . import news
from . import resultados
from . import season
from . import social

SCHEMA = """
CREATE TABLE IF NOT EXISTS careers (
    id             INTEGER PRIMARY KEY AUTOINCREMENT,
    driver_name    TEXT NOT NULL,
    driver_number  INTEGER,
    team_id        INTEGER,
    team_name      TEXT,
    season_year    INTEGER NOT NULL,
    current_round  INTEGER DEFAULT 1,
    is_active      INTEGER DEFAULT 0,
    finished       INTEGER DEFAULT 0,
    champion       INTEGER DEFAULT 0,
    parent_id      INTEGER,
    created_at     TEXT DEFAULT CURRENT_TIMESTAMP,
    updated_at     TEXT DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS career_rounds (
    career_id  INTEGER,
    round      INTEGER,
    gp_name    TEXT,
    track_id   INTEGER,
    has_sprint INTEGER,
    status     TEXT DEFAULT 'pending',      -- pending | done | skipped
    PRIMARY KEY (career_id, round)
);

-- sessoes do banco ligadas a uma etapa. round NULL = vista e ignorada
CREATE TABLE IF NOT EXISTS career_sessions (
    career_id   INTEGER,
    session_uid TEXT,
    round       INTEGER,
    categoria   TEXT,
    linked_at   TEXT DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (career_id, session_uid)
);

CREATE TABLE IF NOT EXISTS career_results (
    career_id      INTEGER,
    round          INTEGER,
    kind           TEXT,                     -- corrida | sprint | quali | shootout
    position       INTEGER,
    grid           INTEGER,
    points         INTEGER,
    best_lap_ms    INTEGER,
    fastest_lap    INTEGER DEFAULT 0,
    num_penalties  INTEGER DEFAULT 0,
    dnf            INTEGER DEFAULT 0,
    teammate_pos   INTEGER,
    source         TEXT,                     -- telemetria | manual
    session_uid    TEXT,
    PRIMARY KEY (career_id, round, kind)
);

CREATE TABLE IF NOT EXISTS career_challenges (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    career_id   INTEGER,
    round       INTEGER,
    code        TEXT,
    title       TEXT,
    target      INTEGER,
    xp          INTEGER,
    status      TEXT DEFAULT 'pending'       -- pending | ok | fail
);

CREATE TABLE IF NOT EXISTS career_predictions (
    career_id    INTEGER,
    round        INTEGER,
    pole         TEXT,
    p1           TEXT,
    p2           TEXT,
    p3           TEXT,
    fastest_lap  TEXT,
    score        INTEGER,
    detail       TEXT,
    PRIMARY KEY (career_id, round)
);

CREATE TABLE IF NOT EXISTS career_achievements (
    career_id   INTEGER,
    code        TEXT,
    round       INTEGER,
    unlocked_at TEXT DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (career_id, code)
);

CREATE TABLE IF NOT EXISTS paddock_settings (
    key   TEXT PRIMARY KEY,
    value TEXT
);
"""

# coletiva e redes sociais
_TABELAS_MIDIA = ("career_press", "career_press_q", "career_feuds",
                  "career_social_posts", "career_social_followers", "career_ceremony")

PONTUAVEIS = ("corrida", "sprint")
LIGAVEIS = ("corrida", "sprint", "quali")
TEST_TRACK = 99
LOOKAHEAD = 3   # se a pista bater com uma das proximas N etapas, pula as do meio


def init(conn: sqlite3.Connection):
    conn.executescript(SCHEMA)
    cols = {r[1] for r in conn.execute("PRAGMA table_info(careers)")}
    if "grid_json" not in cols:
        # grid proprio da carreira (detectado do jogo, com mods). NULL = grid
        # fixo do ano, como as carreiras antigas
        conn.execute("ALTER TABLE careers ADD COLUMN grid_json TEXT")
    if "calendario_livre" not in cols:
        # 1 = cada fim de semana numa pista fora do calendario vira etapa nova
        conn.execute("ALTER TABLE careers ADD COLUMN calendario_livre INTEGER DEFAULT 0")
    conn.commit()
    game_grid.init(conn)
    resultados.init(conn)
    news.init(conn)
    season.init(conn)
    coletiva.init(conn)
    cerimonia.init(conn)
    social.init(conn)
    _reparar_sprints(conn)
    _religar_ignoradas(conn)


# ------------------------------------------------------------ configuracoes

DEFAULT_SETTINGS = {
    "aceitar_circuito_teste": "0",   # liga o simulador a etapa atual
    "overlay_ativo": "1",
    "udp_porta": "20777",
    # copia cada pacote pra outros programas: "20778, 192.168.0.5:20777"
    "udp_repassar": "",
    # "1" = divide a porta com outros programas (SO_REUSEADDR). So e confiavel
    # com o UDP Broadcast ligado no jogo; o padrao e porta exclusiva + repasse.
    "udp_compartilhar": "0",
    # botoes "UDP Action" do volante (1 a 12; 0 = desligado)
    "botao_overlay": "1",       # mostra/esconde o overlay
    "botao_pagina": "2",        # troca a pagina do overlay
    "radio_ativo": "0",         # engenheiro falando com os clipes do CrewChief
    "limite_pneu": "70",        # % de desgaste em que o pneu e dado como no fim
}

OVERLAY_PAGINAS = ("corrida", "estrategia", "campeonato")


def _int_setting(conn, chave: str, padrao: int) -> int:
    try:
        return int(get_settings(conn)[chave])
    except (TypeError, ValueError):
        return padrao


def funcao_do_botao(conn, acao: int) -> str | None:
    """Qual funcao do Paddock a UDP Action `acao` dispara (ou None)."""
    s = get_settings(conn)
    for funcao in ("overlay", "pagina"):
        if str(acao) == s.get(f"botao_{funcao}"):
            return funcao
    return None


def get_settings(conn) -> dict:
    out = dict(DEFAULT_SETTINGS)
    for r in conn.execute("SELECT key, value FROM paddock_settings"):
        out[r["key"]] = r["value"]
    return out


def set_settings(conn, values: dict):
    for k, v in values.items():
        if k not in DEFAULT_SETTINGS:
            raise ValueError(f"configuração desconhecida: {k}")
        if k.startswith("botao_") and str(v) not in {str(n) for n in range(13)}:
            raise ValueError("botão precisa ser de 0 (desligado) a 12")
        if k == "udp_porta" and not (str(v).isdigit() and 1024 <= int(v) <= 65535):
            raise ValueError("porta UDP precisa ser um número de 1024 a 65535")
        if k == "udp_compartilhar" and str(v) not in ("0", "1"):
            raise ValueError("compartilhar porta precisa ser 0 ou 1")
        if k == "radio_ativo" and str(v) not in ("0", "1"):
            raise ValueError("rádio precisa ser 0 ou 1")
        if k == "udp_repassar":
            from .listener import parse_destinos
            porta = values.get("udp_porta") or get_settings(conn)["udp_porta"]
            try:
                parse_destinos(str(v), int(porta))
            except ValueError as e:
                raise ValueError(f"repasse UDP: {e}") from e
        if k == "limite_pneu" and not (str(v).isdigit() and 30 <= int(v) <= 100):
            raise ValueError("limite do pneu precisa ser de 30 a 100%")
        conn.execute("INSERT INTO paddock_settings (key, value) VALUES (?, ?) "
                     "ON CONFLICT(key) DO UPDATE SET value = excluded.value",
                     (k, str(v)))
    conn.commit()


# ------------------------------------------------------------ helpers

def _rows(conn, sql, params=()):
    return [dict(r) for r in conn.execute(sql, params).fetchall()]


def _one(conn, sql, params=()):
    r = conn.execute(sql, params).fetchone()
    return dict(r) if r else None


def _sobrenome(nome: str | None) -> str:
    return (nome or "").strip().split(" ")[-1].lower()


def _mesmo_piloto(a: str | None, b: str | None) -> bool:
    return bool(a) and bool(b) and _sobrenome(a) == _sobrenome(b)


def _pontos(kind: str, pos: int | None) -> int:
    if not pos:
        return 0
    tabela = ap.PONTOS_SPRINT if kind == "sprint" else ap.PONTOS_CORRIDA
    return tabela.get(pos, 0)


def _touch(conn, career_id):
    conn.execute("UPDATE careers SET updated_at = CURRENT_TIMESTAMP WHERE id = ?",
                 (career_id,))


# ------------------------------------------------------------ CRUD

def _validar_grid(times: list[dict]) -> list[dict]:
    out, ids = [], set()
    for t in times or []:
        tid = int(t["id"])
        nome = str(t.get("name") or "").strip()
        if not nome or tid in ids:
            raise ValueError("grid com equipe sem nome ou repetida")
        ids.add(tid)
        tier = int(t.get("tier") or 2)
        out.append({"id": tid, "name": nome, "color": t.get("color") or "#8A8F98",
                    "tier": tier if tier in (1, 2, 3) else 2,
                    "drivers": [str(d) for d in (t.get("drivers") or [])][:4]})
    if len(out) < 2:
        raise ValueError("o grid precisa de pelo menos 2 equipes")
    return out


def _validar_calendario(etapas: list[dict]) -> list[tuple[str, int, bool]]:
    out = []
    for e in etapas or []:
        tid = int(e["track_id"])
        if not (0 <= tid <= 255):
            raise ValueError("pista inválida no calendário")
        gp = str(e.get("gp") or "").strip() or f"GP de {game_grid.nome_padrao_pista(tid)}"
        out.append((gp[:60], tid, bool(e.get("sprint"))))
    if len(out) > 30:
        raise ValueError("calendário com mais de 30 etapas")
    return out


def create(conn, driver_name: str, driver_number: int, team_id: int,
           season_year: int, parent_id: int | None = None,
           grid: list[dict] | None = None, calendario: list[dict] | None = None,
           livre: bool = False) -> int:
    """grid/calendario None = os fixos do ano. grid vem do que o jogo mostrou
    (com mods); calendario e a lista editada pelo jogador. livre = etapas
    nascem conforme ele corre pistas fora do calendario."""
    if grid is None or calendario is None:
        temporada = cd.season(season_year)
    times = _validar_grid(grid) if grid is not None else temporada["teams"]
    if calendario is not None:
        etapas = _validar_calendario(calendario)
    else:
        etapas = list(temporada["calendar"])
    if not etapas and not livre:
        raise ValueError("o calendário precisa de pelo menos uma etapa")
    if not (2000 <= int(season_year) <= 2100):
        raise ValueError("ano da temporada inválido")
    equipe = next((t for t in times if t["id"] == team_id), None)
    if not equipe:
        raise ValueError("equipe inválida para a temporada")
    nome = driver_name.strip()
    if not nome:
        raise ValueError("nome do piloto obrigatório")
    if not (1 <= int(driver_number) <= 99):
        raise ValueError("número deve ser de 1 a 99")
    cur = conn.execute(
        """INSERT INTO careers (driver_name, driver_number, team_id, team_name,
                                season_year, parent_id, grid_json, calendario_livre)
           VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
        (nome, int(driver_number), team_id, equipe["name"], season_year, parent_id,
         json.dumps(times, ensure_ascii=False) if grid is not None else None,
         int(bool(livre))))
    cid = cur.lastrowid
    conn.executemany(
        """INSERT INTO career_rounds (career_id, round, gp_name, track_id, has_sprint)
           VALUES (?, ?, ?, ?, ?)""",
        [(cid, i + 1, gp, tid, int(sp))
         for i, (gp, tid, sp) in enumerate(etapas)])
    conn.commit()
    activate(conn, cid)
    _gerar_desafios(conn, cid, 1)
    news.ao_criar(conn, cid, _meta_posicao(conn, cid))
    season.ao_criar(conn, cid)
    return cid


def activate(conn, career_id: int):
    if not _one(conn, "SELECT id FROM careers WHERE id = ?", (career_id,)):
        raise KeyError("carreira não existe")
    conn.execute("UPDATE careers SET is_active = 0")
    conn.execute("UPDATE careers SET is_active = 1 WHERE id = ?", (career_id,))
    conn.commit()


def delete(conn, career_id: int):
    for t in ("career_rounds", "career_sessions", "career_results",
              "career_challenges", "career_predictions", "career_achievements",
              "career_news", *season.TABELAS, *_TABELAS_MIDIA):
        conn.execute(f"DELETE FROM {t} WHERE career_id = ?", (career_id,))
    conn.execute("DELETE FROM careers WHERE id = ?", (career_id,))
    conn.commit()


def active_id(conn) -> int | None:
    r = _one(conn, "SELECT id FROM careers WHERE is_active = 1")
    return r["id"] if r else None


def get(conn, career_id: int) -> dict | None:
    c = _one(conn, "SELECT * FROM careers WHERE id = ?", (career_id,))
    if not c:
        return None
    c["stats"] = stats(conn, career_id)
    c["team"] = cd.team_of(c, c["team_id"])
    c["teams"] = cd.teams_of(c)
    c["grid_do_jogo"] = bool(c["grid_json"])
    c.pop("grid_json", None)
    c["total_rounds"] = _one(conn, "SELECT COUNT(*) n FROM career_rounds "
                                   "WHERE career_id = ?", (career_id,))["n"]
    c["next_round"] = _one(conn, "SELECT * FROM career_rounds WHERE career_id = ? "
                                 "AND round = ?", (career_id, c["current_round"]))
    if c["next_round"]:
        # o que ja entrou da etapa em andamento (shootout, sprint, quali)
        c["next_round"]["results"] = {
            r["kind"]: r for r in _rows(conn, "SELECT * FROM career_results WHERE "
                                              "career_id = ? AND round = ?",
                                        (career_id, c["current_round"]))}
    return c


def list_all(conn) -> list[dict]:
    out = []
    for c in _rows(conn, "SELECT id FROM careers ORDER BY updated_at DESC, id DESC"):
        out.append(get(conn, c["id"]))
    return out


# ------------------------------------------------------------ estatisticas

def stats(conn, career_id: int) -> dict:
    res = _rows(conn, "SELECT * FROM career_results WHERE career_id = ?", (career_id,))
    corridas = [r for r in res if r["kind"] == "corrida"]
    pontuaveis = [r for r in res if r["kind"] in PONTUAVEIS]
    poles = sum(1 for r in res if r["kind"] == "quali" and r["position"] == 1)
    # sem quali ligada, a pole vem do grid da corrida
    rounds_com_quali = {r["round"] for r in res if r["kind"] == "quali"}
    poles += sum(1 for r in corridas
                 if r["round"] not in rounds_com_quali and r["grid"] == 1)
    xp = _one(conn, "SELECT COALESCE(SUM(xp), 0) xp FROM career_challenges "
                    "WHERE career_id = ? AND status = 'ok'", (career_id,))["xp"]
    titulos = _titulos(conn, career_id)
    return {
        "corridas": len(corridas),
        "vitorias": sum(1 for r in corridas if r["position"] == 1 and not r["dnf"]),
        "podios": sum(1 for r in corridas if r["position"] and r["position"] <= 3
                      and not r["dnf"]),
        "poles": poles,
        "voltas_rapidas": sum(1 for r in corridas if r["fastest_lap"]),
        "pontos": sum(r["points"] or 0 for r in pontuaveis),
        "abandonos": sum(1 for r in corridas if r["dnf"]),
        "vitorias_sprint": sum(1 for r in res if r["kind"] == "sprint"
                               and r["position"] == 1 and not r["dnf"]),
        "xp": xp,
        "nivel": 1 + xp // 500,
        "titulos": titulos,
    }


def _titulos(conn, career_id: int) -> int:
    """Títulos da linhagem: esta carreira e as temporadas anteriores dela."""
    total, atual = 0, career_id
    vistos = set()
    while atual and atual not in vistos:
        vistos.add(atual)
        c = _one(conn, "SELECT champion, parent_id FROM careers WHERE id = ?", (atual,))
        if not c:
            break
        total += c["champion"] or 0
        atual = c["parent_id"]
    return total


# ------------------------------------------------------------ calendario

def calendar(conn, career_id: int) -> list[dict]:
    rounds = _rows(conn, "SELECT * FROM career_rounds WHERE career_id = ? "
                         "ORDER BY round", (career_id,))
    res = _rows(conn, "SELECT * FROM career_results WHERE career_id = ?", (career_id,))
    por_round: dict[int, dict] = {}
    for r in res:
        por_round.setdefault(r["round"], {})[r["kind"]] = r
    for r in rounds:
        r["results"] = por_round.get(r["round"], {})
    return rounds


# ------------------------------------------------------------ campeonato

def standings(conn, career_id: int, ate_round: int | None = None) -> dict:
    """Campeonato da carreira: sprints e corridas ligadas ou lancadas a mao
    com o grid inteiro (+ resultados manuais so do jogador). O piloto do
    jogador aparece com o nome da carreira.
    ate_round: tabela como estava depois daquela etapa."""
    c = _one(conn, "SELECT * FROM careers WHERE id = ?", (career_id,))
    if not c:
        raise KeyError("carreira não existe")
    pilotos: dict[str, dict] = {}
    equipes: dict[str, dict] = {}

    def add(nome, equipe, kind, pos, dnf, is_player):
        p = pilotos.setdefault(nome, {"piloto": nome, "equipe": equipe, "pontos": 0,
                                      "vitorias": 0, "podios": 0, "jogador": is_player})
        pts = _pontos(kind, pos) if not dnf else 0
        p["pontos"] += pts
        if kind == "corrida" and not dnf and pos == 1:
            p["vitorias"] += 1
        if kind == "corrida" and not dnf and pos and pos <= 3:
            p["podios"] += 1
        e = equipes.setdefault(equipe, {"equipe": equipe, "pontos": 0, "vitorias": 0})
        e["pontos"] += pts
        if kind == "corrida" and not dnf and pos == 1:
            e["vitorias"] += 1

    com_grid = set()
    for kind in PONTUAVEIS:
        for etapa in resultados.da_carreira(conn, career_id, kind, ate_round):
            com_grid.add((etapa["round"], kind))
            for r in etapa["linhas"]:
                add(r["piloto"], r["equipe"], kind, r["pos"], r["dnf"], r["jogador"])

    for r in _rows(conn, "SELECT * FROM career_results WHERE career_id = ? "
                         "AND source = 'manual' AND kind IN ('corrida', 'sprint') "
                         "AND round <= ?",
                   (career_id, ate_round if ate_round is not None else 10_000)):
        if (r["round"], r["kind"]) in com_grid:
            continue
        add(c["driver_name"], c["team_name"], r["kind"], r["position"], r["dnf"], True)

    pil = sorted(pilotos.values(), key=lambda p: (-p["pontos"], -p["vitorias"]))
    for i, p in enumerate(pil, start=1):
        p["pos"] = i
    eq = sorted(equipes.values(), key=lambda e: (-e["pontos"], -e["vitorias"]))
    for i, e in enumerate(eq, start=1):
        e["pos"] = i
    return {"pilotos": pil, "construtores": eq}


# ------------------------------------------------------------ desafios

POOL = {
    "terminar_top":    ("Termine em P{t} ou melhor", 150),
    "ganhar_posicoes": ("Ganhe {t} posições em relação ao grid", 120),
    "bater_companheiro": ("Termine a frente do companheiro de equipe", 100),
    "sem_punicao":     ("Corrida limpa: nenhuma punição", 80),
    "volta_rapida":    ("Faça a volta mais rápida da corrida", 150),
    "largar_top":      ("Largue em P{t} ou melhor", 100),
    "pontuar":         ("Termine na zona de pontos", 80),
    "completar":       ("Leve o carro até a bandeirada", 50),
}


def _meta_posicao(conn, career_id: int) -> int:
    c = _one(conn, "SELECT * FROM careers WHERE id = ?", (career_id,))
    recentes = _rows(conn, """SELECT position FROM career_results
                              WHERE career_id = ? AND kind = 'corrida' AND dnf = 0
                              ORDER BY round DESC LIMIT 3""", (career_id,))
    if len(recentes) >= 3:
        media = sum(r["position"] for r in recentes) / 3
        return max(1, round(media) - 1)
    t = cd.team_of(c, c["team_id"]) or {"tier": 2}
    return cd.TIER_TARGET[t["tier"]]


def _gerar_desafios(conn, career_id: int, rnd: int):
    if _one(conn, "SELECT id FROM career_challenges WHERE career_id = ? AND round = ?",
            (career_id, rnd)):
        return
    meta = _meta_posicao(conn, career_id)
    rng = random.Random(career_id * 1000 + rnd)
    codes = ["terminar_top"]
    resto = [k for k in POOL if k != "terminar_top"]
    if meta > 10:
        resto.remove("volta_rapida")   # irreal pro fundo do grid
    if meta <= 3:
        resto.remove("pontuar")
        resto.remove("completar")
    codes += rng.sample(resto, 2)
    for code in codes:
        titulo, xp = POOL[code]
        target = {"terminar_top": meta,
                  "ganhar_posicoes": rng.choice([2, 3, 5]),
                  "largar_top": max(1, meta - 1 if meta > 1 else 1)}.get(code, 0)
        conn.execute("""INSERT INTO career_challenges
                            (career_id, round, code, title, target, xp)
                        VALUES (?, ?, ?, ?, ?, ?)""",
                     (career_id, rnd, code, titulo.format(t=target), target, xp))
    conn.commit()


def _avaliar(code: str, target: int, r: dict) -> bool | None:
    """True/False quando da pra decidir; None quando falta dado."""
    pos, grid, dnf = r.get("position"), r.get("grid"), r.get("dnf")
    if code == "completar":
        return not dnf
    if code == "sem_punicao":
        return (r.get("num_penalties") or 0) == 0
    if code == "volta_rapida":
        return bool(r.get("fastest_lap"))
    if dnf:
        return False
    if code == "terminar_top":
        return bool(pos) and pos <= target
    if code == "pontuar":
        return bool(pos) and pos <= 10
    if code == "ganhar_posicoes":
        return bool(pos and grid) and grid - pos >= target
    if code == "largar_top":
        return bool(grid) and grid <= target
    if code == "bater_companheiro":
        if r.get("teammate_pos") is None:
            return None
        return bool(pos) and pos < r["teammate_pos"]
    return None


def challenges(conn, career_id: int, rnd: int) -> list[dict]:
    return _rows(conn, "SELECT * FROM career_challenges WHERE career_id = ? "
                       "AND round = ? ORDER BY id", (career_id, rnd))


def _fechar_desafios(conn, career_id: int, rnd: int, corrida: dict):
    for ch in challenges(conn, career_id, rnd):
        ok = _avaliar(ch["code"], ch["target"], corrida)
        status = "ok" if ok else "fail"
        conn.execute("UPDATE career_challenges SET status = ? WHERE id = ?",
                     (status, ch["id"]))
    conn.commit()


def live_challenges(conn, career_id: int, rnd: int, live: dict) -> list[dict]:
    """Estado parcial dos desafios durante a corrida (pro overlay)."""
    out = []
    jogador = None
    if live and live.get("torre"):
        jogador = next((c for c in live["torre"]
                        if c["idx"] == live.get("player_idx")), None)
    for ch in challenges(conn, career_id, rnd):
        item = {"title": ch["title"], "status": ch["status"], "xp": ch["xp"],
                "ao_vivo": None}
        if ch["status"] == "pending" and jogador and live.get("categoria") in PONTUAVEIS:
            parcial = {"position": jogador["pos"], "grid": jogador.get("grid_pos"),
                       "dnf": jogador.get("status") in ("nao terminou", "desclassificado",
                                                       "abandonou"),
                       "num_penalties": 1 if jogador.get("punicao_s") else 0,
                       "fastest_lap": _tem_volta_rapida(live, jogador)}
            if ch["code"] == "bater_companheiro":
                comp = next((c for c in live["torre"] if c["equipe"] == jogador["equipe"]
                             and c["idx"] != jogador["idx"]), None)
                parcial["teammate_pos"] = comp["pos"] if comp else None
            item["ao_vivo"] = _avaliar(ch["code"], ch["target"], parcial)
        out.append(item)
    return out


def _tem_volta_rapida(live, jogador) -> bool:
    voltas = [c["melhor_volta_ms"] for c in live["torre"] if c.get("melhor_volta_ms")]
    return bool(voltas) and jogador.get("melhor_volta_ms") == min(voltas)


# ------------------------------------------------------------ palpites

def save_prediction(conn, career_id: int, rnd: int, data: dict):
    c = _one(conn, "SELECT current_round FROM careers WHERE id = ?", (career_id,))
    if not c:
        raise KeyError("carreira não existe")
    if rnd != c["current_round"]:
        raise ValueError("só da pra palpitar na etapa atual")
    if _one(conn, "SELECT 1 x FROM career_results WHERE career_id = ? AND round = ? "
                  "AND kind = 'corrida'", (career_id, rnd)):
        raise ValueError("a corrida dessa etapa ja aconteceu")
    if _one(conn, "SELECT 1 x FROM career_results WHERE career_id = ? AND round = ? "
                  "AND kind = 'quali'", (career_id, rnd)) and data.get("pole"):
        # pole depois da quali nao vale
        atual = _one(conn, "SELECT pole FROM career_predictions WHERE career_id = ? "
                           "AND round = ?", (career_id, rnd))
        data["pole"] = atual["pole"] if atual else None
    conn.execute("""INSERT INTO career_predictions
                        (career_id, round, pole, p1, p2, p3, fastest_lap)
                    VALUES (?, ?, ?, ?, ?, ?, ?)
                    ON CONFLICT(career_id, round) DO UPDATE SET
                        pole = excluded.pole, p1 = excluded.p1, p2 = excluded.p2,
                        p3 = excluded.p3, fastest_lap = excluded.fastest_lap""",
                 (career_id, rnd, data.get("pole"), data.get("p1"), data.get("p2"),
                  data.get("p3"), data.get("fastest_lap")))
    conn.commit()


def prediction(conn, career_id: int, rnd: int) -> dict | None:
    p = _one(conn, "SELECT * FROM career_predictions WHERE career_id = ? AND round = ?",
             (career_id, rnd))
    if p and p.get("detail"):
        p["detail"] = json.loads(p["detail"])
    return p


def _pontuar_palpite(conn, career_id: int, rnd: int, race_uid: str | None,
                     quali_uid: str | None, nome_jogador: str, player_idx):
    p = _one(conn, "SELECT * FROM career_predictions WHERE career_id = ? AND round = ?",
             (career_id, rnd))
    if not p or not race_uid:
        return
    res = _rows(conn, "SELECT * FROM results WHERE session_uid = ? ORDER BY position",
                (race_uid,))

    def nome(r):
        return nome_jogador if r["vehicle_idx"] == player_idx else r["driver_name"]

    podio = [nome(r) for r in res[:3]]
    if quali_uid:
        q = _one(conn, "SELECT * FROM results WHERE session_uid = ? AND position = 1",
                 (quali_uid,))
        pole = nome(q) if q else None
        if q and player_idx is not None:
            qs = _one(conn, "SELECT player_idx FROM sessions WHERE session_uid = ?",
                      (quali_uid,))
            pole = nome_jogador if qs and q["vehicle_idx"] == qs["player_idx"] \
                else q["driver_name"]
    else:
        g = next((r for r in res if r["grid_position"] == 1), None)
        pole = nome(g) if g else None
    voltas = [r for r in res if r["best_lap_ms"]]
    vr = nome(min(voltas, key=lambda r: r["best_lap_ms"])) if voltas else None

    score, detail = 0, {}
    if p["pole"]:
        detail["pole"] = {"real": pole, "acertou": _mesmo_piloto(p["pole"], pole)}
        score += 3 if detail["pole"]["acertou"] else 0
    for i, k in enumerate(("p1", "p2", "p3")):
        if not p[k]:
            continue
        real = podio[i] if i < len(podio) else None
        if _mesmo_piloto(p[k], real):
            pts = 5
        elif any(_mesmo_piloto(p[k], x) for x in podio):
            pts = 2
        else:
            pts = 0
        detail[k] = {"real": real, "pontos": pts}
        score += pts
    if p["fastest_lap"]:
        detail["fastest_lap"] = {"real": vr, "acertou": _mesmo_piloto(p["fastest_lap"], vr)}
        score += 3 if detail["fastest_lap"]["acertou"] else 0
    conn.execute("UPDATE career_predictions SET score = ?, detail = ? "
                 "WHERE career_id = ? AND round = ?",
                 (score, json.dumps(detail), career_id, rnd))
    conn.commit()


def grid_names(conn, career_id: int) -> list[str]:
    """Nomes pra escolher no palpite: grid oficial da temporada + o jogador.
    O piloto que o jogador substitui sai da lista."""
    c = _one(conn, "SELECT * FROM careers WHERE id = ?", (career_id,))
    nomes = [c["driver_name"]]
    for t in cd.teams_of(c):
        pilotos = list(t["drivers"])
        if t["id"] == c["team_id"]:
            pilotos = pilotos[:1]   # o jogador ocupa a segunda vaga
        nomes += pilotos
    return nomes


# ------------------------------------------------------------ conquistas

ACHIEVEMENTS = [
    ("estreia", "Estreia", "Complete sua primeira corrida"),
    ("primeiros_pontos", "No placar", "Marque seus primeiros pontos"),
    ("primeiro_podio", "Champanhe", "Suba ao pódio pela primeira vez"),
    ("primeira_vitoria", "Primeira vitória", "Vença uma corrida"),
    ("primeira_pole", "Sábado perfeito", "Conquiste uma pole position"),
    ("volta_rapida", "Cronômetro roxo", "Faça a volta mais rápida de uma corrida"),
    ("hat_trick", "Hat-trick", "Pole, vitória e volta mais rápida no mesmo GP"),
    ("vitoria_sprint", "Sprinter", "Vença uma sprint"),
    ("recuperacao", "Recuperação histórica", "Ganhe 10 posições em uma corrida"),
    ("cinco_vitorias", "Dominante", "Vença 5 corridas na mesma carreira"),
    ("dez_podios", "Frequentador do pódio", "Chegue a 10 pódios"),
    ("cem_pontos", "Centenario", "Some 100 pontos na temporada"),
    ("pontos_seguidos", "Regularidade", "Pontue em 5 corridas seguidas"),
    ("limpo", "Ficha limpa", "5 corridas seguidas sem punição"),
    ("companheiro", "Dono da garagem", "Termine a frente do companheiro 5 vezes"),
    ("desafios_10", "Caçador de metas", "Complete 10 desafios"),
    ("desafios_etapa", "Fim de semana perfeito", "Complete todos os desafios de uma etapa"),
    ("profeta", "Profeta", "Acerte o pódio exato no palpite"),
    ("temporada_completa", "Maratonista", "Chegue ao fim da temporada"),
    ("campeao", "Campeão do mundo", "Termine a temporada na liderança"),
    ("sem_abandono", "A prova de balas", "Temporada inteira sem abandonar"),
    ("rival_fregues", "Freguês", "Chegue à frente do seu rival em 5 corridas"),
    ("rival_superado", "Rival superado", "Termine a temporada à frente do seu rival"),
    ("missao_cumprida", "Missão cumprida", "Cumpra a meta principal da equipe"),
    ("nova_casa", "Nova casa", "Troque de equipe no jogo e estreie no carro novo"),
]


def achievements(conn, career_id: int) -> list[dict]:
    feitas = {r["code"]: r for r in _rows(
        conn, "SELECT * FROM career_achievements WHERE career_id = ?", (career_id,))}
    return [{"code": code, "title": t, "description": d,
             "unlocked": code in feitas,
             "unlocked_at": feitas.get(code, {}).get("unlocked_at"),
             "round": feitas.get(code, {}).get("round")}
            for code, t, d in ACHIEVEMENTS]


def _seguidas(valores: list[bool]) -> int:
    melhor = atual = 0
    for v in valores:
        atual = atual + 1 if v else 0
        melhor = max(melhor, atual)
    return melhor


def _conferir_conquistas(conn, career_id: int, rnd: int) -> list[str]:
    res = _rows(conn, "SELECT * FROM career_results WHERE career_id = ? ORDER BY round",
                (career_id,))
    corridas = [r for r in res if r["kind"] == "corrida"]
    st = stats(conn, career_id)
    c = _one(conn, "SELECT * FROM careers WHERE id = ?", (career_id,))
    ok_desafios = _one(conn, "SELECT COUNT(*) n FROM career_challenges WHERE "
                             "career_id = ? AND status = 'ok'", (career_id,))["n"]
    etapa = challenges(conn, career_id, rnd)
    palpite = prediction(conn, career_id, rnd)
    quali = {r["round"]: r for r in res if r["kind"] == "quali"}

    def pole(r):
        q = quali.get(r["round"])
        return (q["position"] == 1) if q else r["grid"] == 1

    cond = {
        "estreia": len(corridas) >= 1,
        "primeiros_pontos": st["pontos"] > 0,
        "primeiro_podio": st["podios"] >= 1,
        "primeira_vitoria": st["vitorias"] >= 1,
        "primeira_pole": st["poles"] >= 1,
        "volta_rapida": st["voltas_rapidas"] >= 1,
        "hat_trick": any(pole(r) and r["position"] == 1 and r["fastest_lap"]
                         and not r["dnf"] for r in corridas),
        "vitoria_sprint": st["vitorias_sprint"] >= 1,
        "recuperacao": any(r["grid"] and r["position"] and not r["dnf"]
                           and r["grid"] - r["position"] >= 10 for r in corridas),
        "cinco_vitorias": st["vitorias"] >= 5,
        "dez_podios": st["podios"] >= 10,
        "cem_pontos": st["pontos"] >= 100,
        "pontos_seguidos": _seguidas([(r["points"] or 0) > 0 for r in corridas]) >= 5,
        "limpo": _seguidas([(r["num_penalties"] or 0) == 0 for r in corridas]) >= 5,
        "companheiro": sum(1 for r in corridas if r["teammate_pos"] is not None
                           and r["position"] and r["position"] < r["teammate_pos"]) >= 5,
        "desafios_10": ok_desafios >= 10,
        "desafios_etapa": bool(etapa) and all(ch["status"] == "ok" for ch in etapa),
        "profeta": bool(palpite and palpite.get("detail")
                        and all(palpite["detail"].get(k, {}).get("pontos") == 5
                                for k in ("p1", "p2", "p3"))),
        "temporada_completa": bool(c["finished"]),
        "campeao": bool(c["champion"]),
        "sem_abandono": bool(c["finished"]) and len(corridas) > 0 and st["abandonos"] == 0,
        **_conquistas_temporada(conn, career_id, c),
    }
    novas = []
    for code, ok in cond.items():
        if ok:
            cur = conn.execute("INSERT OR IGNORE INTO career_achievements "
                               "(career_id, code, round) VALUES (?, ?, ?)",
                               (career_id, code, rnd))
            if cur.rowcount:
                novas.append(code)
    conn.commit()
    return novas


def _conquistas_temporada(conn, cid: int, c: dict) -> dict:
    """Conquistas do Pacote 2 (rival, metas, troca de equipe)."""
    tabela = standings(conn, cid)
    rv = season.rival(conn, cid, tabela)
    metas = season.metas(conn, cid, tabela) if c["finished"] else []
    principal = next((m for m in metas if m["tipo"] == "principal"), None)
    trocou = any(not t["desfeita"] for i in _linhagem(conn, cid)
                 for t in season.trocas(conn, i))
    return {
        "rival_fregues": bool(rv) and rv["placar"]["corrida"]["voce"] >= 5,
        "rival_superado": bool(c["finished"] and rv and rv["pos"] and rv["sua_pos"]
                               and rv["sua_pos"] < rv["pos"]),
        "missao_cumprida": bool(principal and principal["status"] == "cumprida"),
        "nova_casa": trocou and bool(_one(
            conn, "SELECT 1 x FROM career_results WHERE career_id = ? AND "
                  "kind = 'corrida'", (cid,))),
    }


# ------------------------------------------------------------ troca de equipe

def _detectar_troca(conn, cid: int) -> list[dict]:
    """A equipe do jogador vem do pacote Participants. Se a sessao mais recente
    de um fim de semana da carreira mostra o jogador num carro diferente do
    registrado, a troca aconteceu no jogo: registra e publica. O Paddock nunca
    faz a troca por conta propria."""
    c = _one(conn, "SELECT * FROM careers WHERE id = ?", (cid,))
    if not c or c["finished"]:
        return []
    ultima = _one(conn, "SELECT MAX(visto_em) v FROM career_team_changes "
                        "WHERE career_id = ?", (cid,))
    desde = max(c["created_at"], (ultima and ultima["v"]) or "")
    s = _one(conn, """
        SELECT s.session_uid, s.track_id, s.started_at, d.team_name, d.team_id
        FROM sessions s
        JOIN drivers d ON d.session_uid = s.session_uid
                      AND d.vehicle_idx = s.player_idx
        WHERE s.started_at > ? AND s.player_idx IS NOT NULL AND d.is_ai = 0
          AND s.categoria IN ('treino', 'quali', 'sprint', 'corrida')
        ORDER BY s.started_at DESC LIMIT 1""", (desde,))
    if not s or not s["team_name"] or s["team_name"] == c["team_name"]:
        return []
    nova = next((t for t in cd.teams_of(c) if t["name"] == s["team_name"]), None)
    if not nova and c["grid_json"] and s["team_id"] is not None:
        # grid do jogo: equipe que o mod trouxe e ainda nao estava na carreira
        nova = _incluir_no_grid(conn, c, s["team_id"], s["team_name"])
    if not nova:
        return []     # equipe fora do grid da temporada (custom, classica...)
    aceitar_teste = get_settings(conn)["aceitar_circuito_teste"] == "1"
    pendentes = _rows(conn, """SELECT * FROM career_rounds WHERE career_id = ?
                               AND round >= ? AND status = 'pending'
                               ORDER BY round LIMIT ?""",
                      (cid, c["current_round"], LOOKAHEAD))
    alvo = next((r for r in pendentes
                 if _pista_bate(r, s["track_id"], aceitar_teste)), None)
    if not alvo:
        return []     # outra pista: corrida rapida, contra-relogio etc.
    de = c["team_name"]
    conn.execute("UPDATE careers SET team_id = ?, team_name = ? WHERE id = ?",
                 (nova["id"], nova["name"], cid))
    conn.execute("""INSERT INTO career_team_changes
                        (career_id, round, de, para, session_uid, visto_em)
                    VALUES (?, ?, ?, ?, ?, ?)""",
                 (cid, alvo["round"], de, nova["name"], s["session_uid"],
                  s["started_at"]))
    conn.commit()
    eventos = [{"tipo": "troca_equipe", "de": de, "para": nova["name"],
                "round": alvo["round"]}]
    for n in season.registrar_troca(conn, cid, alvo["round"], alvo["gp_name"],
                                    de, nova["name"]):
        if n["urgente"]:
            eventos.append({"tipo": "noticia_urgente", "manchete": n["manchete"]})
    return eventos


# ------------------------------------------------------------ ligacao com a captura

def _resultado_jogador(conn, uid: str) -> tuple[dict | None, dict | None]:
    """(linha do jogador, linha do companheiro) no resultado de uma sessão."""
    s = _one(conn, "SELECT player_idx FROM sessions WHERE session_uid = ?", (uid,))
    res = _rows(conn, "SELECT * FROM results WHERE session_uid = ?", (uid,))
    if not res:
        return None, None
    jogador = None
    if s and s["player_idx"] is not None:
        jogador = next((r for r in res if r["vehicle_idx"] == s["player_idx"]), None)
    if jogador is None:
        humanos = _rows(conn, "SELECT vehicle_idx FROM drivers WHERE session_uid = ? "
                              "AND is_ai = 0", (uid,))
        if len(humanos) == 1:
            jogador = next((r for r in res
                            if r["vehicle_idx"] == humanos[0]["vehicle_idx"]), None)
    if jogador is None:
        return None, None
    comp = next((r for r in res if r["team_name"] == jogador["team_name"]
                 and r["vehicle_idx"] != jogador["vehicle_idx"]), None)
    return jogador, comp


def _kind_da_sessao(conn, uid: str, categoria: str) -> str:
    """Tipo de resultado da carreira. O sprint shootout e uma quali, mas nao
    e a quali da corrida: fica separado pra nao virar pole nem grid."""
    if categoria == "quali":
        s = _one(conn, "SELECT session_type FROM sessions WHERE session_uid = ?", (uid,))
        if s and s["session_type"] in ap.SPRINT_SHOOTOUT:
            return "shootout"
    return categoria


def _gravar_resultado(conn, career_id, rnd, kind, uid):
    jogador, comp = _resultado_jogador(conn, uid)
    if not jogador:
        return None
    kind = _kind_da_sessao(conn, uid, kind)
    if kind == "shootout":
        kind_pts = "quali"
    else:
        kind_pts = kind
    res = _rows(conn, "SELECT best_lap_ms FROM results WHERE session_uid = ? "
                      "AND best_lap_ms > 0", (uid,))
    melhor = min((r["best_lap_ms"] for r in res), default=None)
    dnf = int(jogador["result_status"] not in ("terminou", "ativo"))
    linha = {
        "position": jogador["position"], "grid": jogador["grid_position"],
        "points": 0 if (dnf or kind_pts == "quali") else _pontos(kind, jogador["position"]),
        "best_lap_ms": jogador["best_lap_ms"],
        "fastest_lap": int(kind_pts != "quali" and bool(melhor)
                           and jogador["best_lap_ms"] == melhor),
        "num_penalties": jogador["num_penalties"] or 0,
        "dnf": dnf if kind_pts != "quali" else 0,
        "teammate_pos": comp["position"] if comp else None,
    }
    conn.execute("""INSERT OR REPLACE INTO career_results
                        (career_id, round, kind, position, grid, points, best_lap_ms,
                         fastest_lap, num_penalties, dnf, teammate_pos, source,
                         session_uid)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'telemetria', ?)""",
                 (career_id, rnd, kind, linha["position"], linha["grid"], linha["points"],
                  linha["best_lap_ms"], linha["fastest_lap"], linha["num_penalties"],
                  linha["dnf"], linha["teammate_pos"], uid))
    conn.commit()
    return linha


MADRING = 42


def _pista_bate(round_row: dict, track_id: int, aceitar_teste: bool) -> bool:
    if aceitar_teste and track_id == TEST_TRACK:
        return True
    if round_row["track_id"] is None:
        # etapa criada quando o Madring ainda nao tinha id: aceita o 42 (id
        # oficial que veio no PDF do 2026 Season Pack) e pista fora do appendix
        return track_id == MADRING or track_id not in ap.TRACKS
    return round_row["track_id"] == track_id


def _etapa_nova(conn, cid: int, track_id: int, sprint: bool) -> dict:
    """Calendario livre: o fim de semana numa pista fora do calendario vira a
    proxima etapa."""
    n = _one(conn, "SELECT COALESCE(MAX(round), 0) + 1 n FROM career_rounds "
                   "WHERE career_id = ?", (cid,))["n"]
    gp = f"GP de {game_grid.nome_pista(conn, track_id)}"
    conn.execute("INSERT INTO career_rounds (career_id, round, gp_name, track_id, "
                 "has_sprint) VALUES (?, ?, ?, ?, ?)", (cid, n, gp, track_id, int(sprint)))
    conn.commit()
    return _one(conn, "SELECT * FROM career_rounds WHERE career_id = ? AND round = ?",
                (cid, n))


def _incluir_no_grid(conn, c: dict, team_id: int, nome: str | None) -> dict:
    """Poe no grid da carreira uma equipe que o jogo mostrou (mod, 11a equipe)."""
    times = cd.teams_of(c)
    atual = next((t for t in times if t["id"] == team_id), None)
    if atual:
        return atual
    conhecida = next((e for e in game_grid.equipes(conn) if e["id"] == team_id), None)
    nova = {"id": team_id,
            "name": nome or game_grid.nome_equipe(conn, team_id),
            "color": conhecida["color"] if conhecida else "#8A8F98",
            "tier": conhecida["tier"] if conhecida else 2,
            "drivers": conhecida["drivers"] if conhecida else []}
    times.append(nova)
    conn.execute("UPDATE careers SET grid_json = ? WHERE id = ?",
                 (json.dumps(times, ensure_ascii=False), c["id"]))
    conn.commit()
    c["grid_json"] = json.dumps(times, ensure_ascii=False)
    return nova


def _sincronizar_grid(conn, cid: int, uid: str):
    """Carreira com grid do jogo: a sessao ligada atualiza o grid (equipe nova
    entra, pilotos da IA seguem o que o jogo mostrou)."""
    c = _one(conn, "SELECT * FROM careers WHERE id = ?", (cid,))
    if not c["grid_json"]:
        return
    pilotos = _rows(conn, "SELECT team_id, team_name, name, is_ai FROM drivers "
                          "WHERE session_uid = ? ORDER BY vehicle_idx", (uid,))
    if len(pilotos) < game_grid.MIN_CARROS_GRID:
        return
    por_equipe: dict[int, dict] = {}
    for p in pilotos:
        e = por_equipe.setdefault(p["team_id"], {"nome": p["team_name"], "ia": []})
        if p["is_ai"]:
            e["ia"].append(p["name"])
    times = cd.teams_of(c)
    ids = {t["id"] for t in times}
    mudou = False
    for tid, e in por_equipe.items():
        if tid not in ids:
            _incluir_no_grid(conn, c, tid, e["nome"])
            times = cd.teams_of(c)
            ids.add(tid)
        t = next(t for t in times if t["id"] == tid)
        if e["ia"] and t["drivers"] != e["ia"]:
            t["drivers"] = e["ia"]
            mudou = True
    if mudou:
        conn.execute("UPDATE careers SET grid_json = ? WHERE id = ?",
                     (json.dumps(times, ensure_ascii=False), cid))
        conn.commit()


def etapas_editaveis(conn, cid: int) -> int:
    """Primeira etapa que o jogador ainda pode mudar: as que ja tem sessao,
    resultado ou status final ficam como estao."""
    r = _one(conn, """SELECT MAX(round) m FROM (
                          SELECT round FROM career_rounds WHERE career_id = ?
                                 AND status != 'pending'
                          UNION SELECT round FROM career_sessions WHERE career_id = ?
                                 AND round IS NOT NULL
                          UNION SELECT round FROM career_results WHERE career_id = ?)""",
             (cid, cid, cid))
    return (r["m"] or 0) + 1


def editar_calendario(conn, cid: int, etapas: list[dict]) -> list[dict]:
    """Troca as etapas que ainda nao aconteceram pela lista dada (tirar, pôr,
    reordenar, marcar sprint). As que ja tem corrida nao mudam."""
    c = _one(conn, "SELECT * FROM careers WHERE id = ?", (cid,))
    if not c or c["finished"]:
        raise ValueError("carreira não existe ou já terminou")
    novas = _validar_calendario(etapas)
    primeira = etapas_editaveis(conn, cid)
    if not novas and primeira == 1 and not c["calendario_livre"]:
        raise ValueError("o calendário precisa de pelo menos uma etapa")
    conn.execute("DELETE FROM career_rounds WHERE career_id = ? AND round >= ?",
                 (cid, primeira))
    conn.executemany(
        "INSERT INTO career_rounds (career_id, round, gp_name, track_id, has_sprint) "
        "VALUES (?, ?, ?, ?, ?)",
        [(cid, primeira + i, gp, tid, int(sp)) for i, (gp, tid, sp) in enumerate(novas)])
    # desafios e palpites de etapas que deixaram de existir
    total = primeira + len(novas)
    conn.execute("DELETE FROM career_challenges WHERE career_id = ? AND round >= ?",
                 (cid, total))
    conn.execute("DELETE FROM career_predictions WHERE career_id = ? AND round >= ?",
                 (cid, total))
    conn.commit()
    pendente = _one(conn, "SELECT round FROM career_rounds WHERE career_id = ? AND "
                          "status = 'pending' ORDER BY round LIMIT 1", (cid,))
    if not pendente and not c["calendario_livre"]:
        _encerrar(conn, cid)
        cerimonia.gerar(conn, cid)
    elif not _one(conn, "SELECT 1 FROM career_rounds WHERE career_id = ? AND round = ?",
                  (cid, c["current_round"])) or c["current_round"] > primeira:
        atual = pendente["round"] if pendente else primeira
        conn.execute("UPDATE careers SET current_round = ? WHERE id = ?", (atual, cid))
        conn.commit()
        if pendente:
            _gerar_desafios(conn, cid, atual)
    return calendar(conn, cid)


def sync(conn, career_id: int | None = None, somente: set | None = None) -> list[dict]:
    """Liga sessoes novas a carreira ativa. Devolve o que aconteceu (pra log
    e pros toasts do app). `somente`: limita a esses session_uid (reparo).

    So entra sessao concluida: com classificacao final, que o jogo manda na
    bandeirada ou no abandono. Tentativa reiniciada nunca chega aqui."""
    cid = career_id or active_id(conn)
    if not cid:
        return []
    c = _one(conn, "SELECT * FROM careers WHERE id = ?", (cid,))
    if c["finished"]:
        return []
    eventos = _detectar_troca(conn, cid) if somente is None else []
    aceitar_teste = get_settings(conn)["aceitar_circuito_teste"] == "1"
    novas = _rows(conn, """
        SELECT s.* FROM sessions s
        WHERE s.finished_at IS NOT NULL
          AND s.started_at >= ?
          AND s.categoria IN ('corrida', 'sprint', 'quali')
          AND EXISTS (SELECT 1 FROM results r WHERE r.session_uid = s.session_uid)
          AND NOT EXISTS (SELECT 1 FROM career_sessions cs
                          WHERE cs.career_id = ? AND cs.session_uid = s.session_uid)
        ORDER BY s.started_at, s.finished_at""", (c["created_at"], cid))
    for s in novas:
        if somente is not None and s["session_uid"] not in somente:
            continue
        if not fimdesemana.concluida(conn, s["session_uid"]):
            continue     # classificacao parcial: espera a corrida terminar
        c = _one(conn, "SELECT * FROM careers WHERE id = ?", (cid,))
        if c["finished"]:
            break
        if s["categoria"] == "corrida":
            reaberta = _reabrir_abandono(conn, cid, s)
            if reaberta:
                eventos.append({"tipo": "corrida_reiniciada", "round": reaberta})
                c = _one(conn, "SELECT * FROM careers WHERE id = ?", (cid,))
        pendentes = _rows(conn, """SELECT * FROM career_rounds WHERE career_id = ?
                                   AND round >= ? AND status = 'pending'
                                   ORDER BY round LIMIT ?""",
                          (cid, c["current_round"], LOOKAHEAD))
        alvo = next((r for r in pendentes
                     if _pista_bate(r, s["track_id"], aceitar_teste)), None)
        livre = bool(c["calendario_livre"])
        if livre and not alvo and (s["track_id"] != TEST_TRACK or aceitar_teste):
            alvo = _etapa_nova(conn, cid, s["track_id"], s["categoria"] == "sprint")
            eventos.append({"tipo": "etapa_criada", "round": alvo["round"],
                            "gp": alvo["gp_name"]})
            pendentes = []   # etapa nova nao pula as planejadas
        if not alvo:
            conn.execute("INSERT INTO career_sessions (career_id, session_uid, round, "
                         "categoria) VALUES (?, ?, NULL, ?)",
                         (cid, s["session_uid"], s["categoria"]))
            conn.commit()
            continue
        s["categoria"] = _categoria_na_etapa(conn, cid, s, alvo)
        if s["categoria"] == "sprint" and not alvo["has_sprint"]:
            # o proprio jogo disse que o fim de semana tem sprint
            conn.execute("UPDATE career_rounds SET has_sprint = 1 WHERE career_id = ? "
                         "AND round = ?", (cid, alvo["round"]))
            alvo["has_sprint"] = 1
        # etapas puladas no meio do caminho
        for r in pendentes:
            if r["round"] < alvo["round"]:
                conn.execute("UPDATE career_rounds SET status = 'skipped' WHERE "
                             "career_id = ? AND round = ?", (cid, r["round"]))
                eventos.append({"tipo": "etapa_pulada", "round": r["round"]})
        if alvo["round"] != c["current_round"]:
            conn.execute("UPDATE careers SET current_round = ? WHERE id = ?",
                         (alvo["round"], cid))
            _gerar_desafios(conn, cid, alvo["round"])
        conn.execute("INSERT INTO career_sessions (career_id, session_uid, round, "
                     "categoria) VALUES (?, ?, ?, ?)",
                     (cid, s["session_uid"], alvo["round"], s["categoria"]))
        conn.commit()
        _sincronizar_grid(conn, cid, s["session_uid"])
        linha = _gravar_resultado(conn, cid, alvo["round"], s["categoria"],
                                  s["session_uid"])
        eventos.append({"tipo": "sessao_ligada", "round": alvo["round"],
                        "categoria": s["categoria"], "resultado": linha})
        if s["categoria"] == "corrida":
            eventos += _fechar_etapa(conn, cid, alvo["round"], linha, s["session_uid"])
    _touch(conn, cid)
    conn.commit()
    return eventos


def _categoria_na_etapa(conn, cid: int, s: dict, etapa: dict) -> str:
    """Categoria da sessao dentro da etapa. Com a estrutura do fim de semana
    gravada, vale a do listener. Sessao sem estrutura (capturada antes da
    correcao): num fim de semana com sprint o jogo manda a sprint como 15
    ("Race") e a corrida principal como 16 ("Race 2"); so trata o 15 como
    sprint quando a etapa tem sprint e um sprint shootout ja foi ligado a ela."""
    if s.get("weekend"):
        return s["categoria"]
    if (s["categoria"] == "corrida" and s["session_type"] == 15
            and etapa.get("has_sprint") and _one(
                conn, """SELECT 1 x FROM career_sessions cs
                         JOIN sessions x ON x.session_uid = cs.session_uid
                         WHERE cs.career_id = ? AND cs.round = ?
                           AND x.session_type BETWEEN 10 AND 14""",
                (cid, etapa["round"]))):
        return "sprint"
    return s["categoria"]


def _fechar_etapa(conn, cid: int, rnd: int, corrida: dict | None,
                  race_uid: str | None) -> list[dict]:
    c = _one(conn, "SELECT * FROM careers WHERE id = ?", (cid,))
    eventos = []
    if corrida:
        _fechar_desafios(conn, cid, rnd, corrida)
    else:
        conn.execute("UPDATE career_challenges SET status = 'fail' WHERE "
                     "career_id = ? AND round = ? AND status = 'pending'", (cid, rnd))
    quali = _one(conn, "SELECT cs.session_uid FROM career_sessions cs JOIN sessions s "
                       "ON s.session_uid = cs.session_uid WHERE cs.career_id = ? "
                       "AND cs.round = ? AND cs.categoria = 'quali' "
                       "AND s.session_type BETWEEN 5 AND 9 ORDER BY cs.linked_at DESC",
                 (cid, rnd))
    player_idx = None
    if race_uid:
        ps = _one(conn, "SELECT player_idx FROM sessions WHERE session_uid = ?", (race_uid,))
        player_idx = ps["player_idx"] if ps else None
    _pontuar_palpite(conn, cid, rnd, race_uid, quali["session_uid"] if quali else None,
                     c["driver_name"], player_idx)
    conn.execute("UPDATE career_rounds SET status = 'done' WHERE career_id = ? "
                 "AND round = ?", (cid, rnd))
    eventos.append({"tipo": "etapa_concluida", "round": rnd})
    tabela = standings(conn, cid)
    urgentes = season.ao_fechar_etapa(conn, cid, rnd, tabela)
    urgentes += _avancar(conn, cid)
    for code in _conferir_conquistas(conn, cid, rnd):
        eventos.append({"tipo": "conquista", "code": code})
    tabela = standings(conn, cid)
    urgentes += news.ao_fechar_etapa(conn, cid, rnd, tabela)
    for n in urgentes:
        if n and n["urgente"]:
            eventos.append({"tipo": "noticia_urgente", "manchete": n["manchete"]})
    # coletiva e redes sociais so com corrida de verdade (telemetria ou manual)
    if corrida:
        social.ao_fechar_etapa(conn, cid, rnd, tabela)
        if coletiva.ao_fechar_etapa(conn, cid, rnd, tabela):
            eventos.append({"tipo": "coletiva", "round": rnd})
    if cerimonia.gerar(conn, cid):
        eventos.append({"tipo": "cerimonia"})
    return eventos


def _avancar(conn, cid: int) -> list[dict]:
    """Abre a proxima etapa ou fecha a temporada. Devolve as noticias geradas
    no fechamento (metas, reputacao, propostas)."""
    prox = _one(conn, "SELECT round FROM career_rounds WHERE career_id = ? AND "
                      "status = 'pending' ORDER BY round LIMIT 1", (cid,))
    if prox:
        conn.execute("UPDATE careers SET current_round = ? WHERE id = ?",
                     (prox["round"], cid))
        conn.commit()
        _gerar_desafios(conn, cid, prox["round"])
        return []
    c = _one(conn, "SELECT calendario_livre FROM careers WHERE id = ?", (cid,))
    if c["calendario_livre"]:
        # calendario livre so acaba quando o jogador encerra a temporada; a
        # proxima etapa nasce no proximo fim de semana corrido
        n = _one(conn, "SELECT COALESCE(MAX(round), 0) + 1 n FROM career_rounds "
                       "WHERE career_id = ?", (cid,))["n"]
        conn.execute("UPDATE careers SET current_round = ? WHERE id = ?", (n, cid))
        conn.commit()
        return []
    return _encerrar(conn, cid)


def _encerrar(conn, cid: int) -> list[dict]:
    tabela = standings(conn, cid)
    pil = tabela["pilotos"]
    campeao = int(bool(pil) and pil[0]["jogador"])
    conn.execute("UPDATE careers SET finished = 1, champion = ? WHERE id = ?",
                 (campeao, cid))
    conn.commit()
    return season.fim_temporada(conn, cid, tabela)


def encerrar_temporada(conn, cid: int) -> list[dict]:
    """Fecha a temporada antes do fim do calendario (ou a de calendario livre).
    Etapas que faltavam ficam como puladas."""
    c = _one(conn, "SELECT * FROM careers WHERE id = ?", (cid,))
    if not c or c["finished"]:
        raise ValueError("carreira não existe ou já terminou")
    if not _one(conn, "SELECT 1 FROM career_rounds WHERE career_id = ? AND "
                      "status = 'done'", (cid,)):
        raise ValueError("corra pelo menos uma etapa antes de encerrar")
    conn.execute("UPDATE career_rounds SET status = 'skipped' WHERE career_id = ? "
                 "AND status = 'pending'", (cid,))
    conn.execute("UPDATE career_challenges SET status = 'fail' WHERE career_id = ? "
                 "AND status = 'pending'", (cid,))
    conn.commit()
    noticias = _encerrar(conn, cid)
    cerimonia.gerar(conn, cid)
    return noticias


def skip_round(conn, cid: int, rnd: int):
    c = _one(conn, "SELECT * FROM careers WHERE id = ?", (cid,))
    if not c or rnd != c["current_round"]:
        raise ValueError("só da pra pular a etapa atual")
    conn.execute("UPDATE career_rounds SET status = 'skipped' WHERE career_id = ? "
                 "AND round = ?", (cid, rnd))
    conn.execute("UPDATE career_challenges SET status = 'fail' WHERE career_id = ? "
                 "AND round = ? AND status = 'pending'", (cid, rnd))
    conn.commit()
    _avancar(conn, cid)
    _conferir_conquistas(conn, cid, rnd)
    news.ao_fechar_etapa(conn, cid, rnd, standings(conn, cid))
    cerimonia.gerar(conn, cid)


def manual_result(conn, cid: int, rnd: int, data: dict) -> list[dict]:
    """Resultado so do jogador numa etapa sem telemetria (corrida ou sprint).
    Pra lancar o grid inteiro use salvar_classificacao."""
    c = _one(conn, "SELECT * FROM careers WHERE id = ?", (cid,))
    if not c or rnd != c["current_round"]:
        raise ValueError("só da pra lançar resultado na etapa atual")
    kind = data.get("kind") or "corrida"
    if kind not in PONTUAVEIS:
        raise ValueError("tipo de resultado inválido")
    pos = int(data["position"])
    grid = int(data.get("grid") or 0) or None
    if not (1 <= pos <= 24):
        raise ValueError("posição deve ser de 1 a 24")
    dnf = int(bool(data.get("dnf")))
    linha = {"position": pos, "grid": grid,
             "points": 0 if dnf else _pontos(kind, pos),
             "best_lap_ms": None, "fastest_lap": int(bool(data.get("fastest_lap"))),
             "num_penalties": int(data.get("num_penalties") or 0), "dnf": dnf,
             "teammate_pos": int(data["teammate_pos"]) if data.get("teammate_pos") else None}
    _gravar_linha_manual(conn, cid, rnd, kind, linha)
    if kind == "sprint":
        _marcar_sprint(conn, cid, rnd)
        return [{"tipo": "sprint_lancada", "round": rnd}]
    return _fechar_etapa(conn, cid, rnd, linha, None)


def _gravar_linha_manual(conn, cid, rnd, kind, linha):
    conn.execute("""INSERT OR REPLACE INTO career_results
                        (career_id, round, kind, position, grid, points, best_lap_ms,
                         fastest_lap, num_penalties, dnf, teammate_pos, source)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'manual')""",
                 (cid, rnd, kind, linha["position"], linha["grid"], linha["points"],
                  linha["best_lap_ms"], linha["fastest_lap"], linha["num_penalties"],
                  linha["dnf"], linha["teammate_pos"]))
    conn.commit()


def _marcar_sprint(conn, cid, rnd):
    conn.execute("UPDATE career_rounds SET has_sprint = 1 WHERE career_id = ? AND "
                 "round = ?", (cid, rnd))
    conn.commit()


# ------------------------------------------------------------ classificacao completa

def _etapa_editavel(conn, cid: int, rnd: int) -> tuple[dict, dict]:
    c = _one(conn, "SELECT * FROM careers WHERE id = ?", (cid,))
    if not c:
        raise KeyError("carreira não existe")
    etapa = _one(conn, "SELECT * FROM career_rounds WHERE career_id = ? AND round = ?",
                 (cid, rnd))
    if not etapa:
        raise KeyError("etapa não existe")
    atual = etapa["status"] == "pending" and rnd == c["current_round"] and not c["finished"]
    if etapa["status"] != "done" and not atual:
        raise ValueError("só dá pra lançar ou editar a etapa atual ou uma já corrida")
    return c, etapa


def classificacao(conn, cid: int, rnd: int, kind: str) -> dict:
    """Classificacao pra tela de lancar/editar: a ja lancada, a capturada, ou
    o grid da carreira em branco (jogador + pilotos de cada equipe)."""
    if kind not in PONTUAVEIS:
        raise ValueError("tipo de resultado inválido")
    c, etapa = _etapa_editavel(conn, cid, rnd)
    eu = _one(conn, "SELECT * FROM career_results WHERE career_id = ? AND round = ? "
                    "AND kind = ?", (cid, rnd, kind))
    atual = resultados.da_etapa(conn, cid, rnd, kind, c)
    outra = None if atual else resultados.da_etapa(
        conn, cid, rnd, "sprint" if kind == "corrida" else "corrida", c)
    if atual or outra:
        # sem resultado ainda: parte dos pilotos da outra prova do fim de
        # semana (mesmo grid do jogo), sem largada
        base = atual or outra
        origem = atual["origem"] if atual else "grid"
        linhas = [{"piloto": r["piloto"], "equipe": r["equipe"],
                   "largada": r["grid"] if atual else None,
                   "dnf": bool(r["dnf"]) if atual else False,
                   "jogador": bool(r["jogador"])}
                  for r in sorted(base["linhas"], key=lambda r: r["pos"] or 99)]
    else:
        origem = "grid"
        linhas = [{"piloto": c["driver_name"], "equipe": c["team_name"],
                   "largada": None, "dnf": False, "jogador": True}]
        for t in cd.teams_of(c):
            for d in t.get("drivers") or []:
                if _mesmo_piloto(d, c["driver_name"]) and t["name"] == c["team_name"]:
                    continue
                linhas.append({"piloto": d, "equipe": t["name"], "largada": None,
                               "dnf": False, "jogador": False})
        if eu:
            # so o resultado do jogador lancado antes: ele vai pra posicao dele
            j = linhas.pop(0)
            j["largada"], j["dnf"] = eu["grid"], bool(eu["dnf"])
            linhas.insert(min(max((eu["position"] or 1) - 1, 0), len(linhas)), j)
    return {"round": rnd, "kind": kind, "gp": etapa["gp_name"], "origem": origem,
            "status": etapa["status"], "has_sprint": bool(etapa["has_sprint"]),
            "volta_rapida": bool(eu and eu["fastest_lap"]),
            "punicoes": (eu and eu["num_penalties"]) or 0,
            "equipes": [t["name"] for t in cd.teams_of(c)],
            "linhas": linhas}


def _validar_linhas(linhas: list[dict]) -> list[dict]:
    out, nomes, largadas = [], set(), set()
    for i, l in enumerate(linhas or [], start=1):
        nome = str(l.get("piloto") or "").strip()[:40]
        equipe = str(l.get("equipe") or "").strip()[:40]
        if not nome:
            raise ValueError(f"P{i} está sem nome de piloto")
        if nome.lower() in nomes:
            raise ValueError(f"{nome} aparece duas vezes")
        nomes.add(nome.lower())
        largada = l.get("largada")
        largada = int(largada) if largada not in (None, "", 0, "0") else None
        if largada is not None:
            if not (1 <= largada <= len(linhas)):
                raise ValueError(f"largada de {nome} fora de 1 a {len(linhas)}")
            if largada in largadas:
                raise ValueError(f"dois pilotos largando em P{largada}")
            largadas.add(largada)
        out.append({"pos": i, "piloto": nome, "equipe": equipe or "-",
                    "grid": largada, "dnf": int(bool(l.get("dnf"))),
                    "jogador": int(bool(l.get("jogador")))})
    if len(out) < 2:
        raise ValueError("a classificação precisa de pelo menos 2 pilotos")
    if len(out) > 30:
        raise ValueError("classificação com mais de 30 pilotos")
    if sum(l["jogador"] for l in out) != 1:
        raise ValueError("marque exatamente uma linha como sua")
    return out


def salvar_classificacao(conn, cid: int, rnd: int, kind: str, data: dict) -> list[dict]:
    """Grava a classificacao completa (chegada = ordem da lista, largada e
    abandono de cada um). Na etapa atual, a corrida fecha a etapa; a sprint
    so fica registrada. Numa etapa ja corrida e so uma correcao: campeonato,
    noticias e premios passam a usar esta classificacao."""
    if kind not in PONTUAVEIS:
        raise ValueError("tipo de resultado inválido")
    c, etapa = _etapa_editavel(conn, cid, rnd)
    linhas = _validar_linhas(data.get("linhas"))
    conn.execute("DELETE FROM career_classificacao WHERE career_id = ? AND round = ? "
                 "AND kind = ?", (cid, rnd, kind))
    conn.executemany(
        """INSERT INTO career_classificacao (career_id, round, kind, pos, piloto, equipe,
                                             grid, dnf, jogador)
           VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)""",
        [(cid, rnd, kind, l["pos"], l["piloto"], l["equipe"], l["grid"], l["dnf"],
          l["jogador"]) for l in linhas])
    eu = next(l for l in linhas if l["jogador"])
    comp = next((l for l in linhas if not l["jogador"] and l["equipe"] == eu["equipe"]),
                None)
    antes = _one(conn, "SELECT * FROM career_results WHERE career_id = ? AND round = ? "
                       "AND kind = ?", (cid, rnd, kind))
    linha = {"position": eu["pos"], "grid": eu["grid"],
             "points": 0 if eu["dnf"] else _pontos(kind, eu["pos"]),
             "best_lap_ms": antes["best_lap_ms"] if antes else None,
             "fastest_lap": int(bool(data.get("volta_rapida"))),
             "num_penalties": int(data.get("punicoes") or 0), "dnf": eu["dnf"],
             "teammate_pos": comp["pos"] if comp else None}
    _gravar_linha_manual(conn, cid, rnd, kind, linha)
    if kind == "sprint" and not etapa["has_sprint"]:
        _marcar_sprint(conn, cid, rnd)
    _touch(conn, cid)
    conn.commit()
    if etapa["status"] == "done":
        if kind == "corrida":
            _fechar_desafios(conn, cid, rnd, linha)
        return [{"tipo": "resultado_corrigido", "round": rnd, "kind": kind}]
    if kind == "sprint":
        return [{"tipo": "sprint_lancada", "round": rnd}]
    return _fechar_etapa(conn, cid, rnd, linha, None)


# ------------------------------------------------------------ reparo da sprint

def _reparar_sprints(conn):
    """Ate a v0.1 a sprint (que o jogo manda como "Race", tipo 15) entrava como
    corrida principal: fechava a etapa com a pontuacao da corrida. Aqui ela
    vira sprint e, se nada aconteceu depois, a etapa reabre pra receber a
    corrida de verdade. So mexe em sessao sem estrutura do fim de semana
    gravada (as novas ja chegam com a categoria certa)."""
    # sprint shootout gravado como quali da corrida
    conn.execute("""UPDATE OR IGNORE career_results SET kind = 'shootout'
                    WHERE kind = 'quali' AND session_uid IN (
                        SELECT session_uid FROM sessions
                        WHERE session_type BETWEEN 10 AND 14)""")
    conn.commit()       # sem isto a transacao fica aberta e trava a captura
    erradas = _rows(conn, """
        SELECT cs.career_id, cs.round, cs.session_uid, s.categoria, s.session_type,
               s.weekend, r.has_sprint
        FROM career_sessions cs
        JOIN sessions s ON s.session_uid = cs.session_uid
        JOIN career_rounds r ON r.career_id = cs.career_id AND r.round = cs.round
        WHERE cs.categoria = 'corrida' AND s.session_type = 15
          AND s.weekend IS NULL AND r.has_sprint = 1""")
    for e in erradas:
        if _categoria_na_etapa(conn, e["career_id"], e,
                               {"round": e["round"], "has_sprint": 1}) != "sprint":
            continue
        cid, rnd, uid = e["career_id"], e["round"], e["session_uid"]
        conn.execute("UPDATE career_sessions SET categoria = 'sprint' WHERE "
                     "career_id = ? AND session_uid = ?", (cid, uid))
        conn.execute("UPDATE sessions SET categoria = 'sprint', session_label = 'Sprint' "
                     "WHERE session_uid = ?", (uid,))
        corrida = _one(conn, "SELECT * FROM career_results WHERE career_id = ? AND "
                             "round = ? AND kind = 'corrida'", (cid, rnd))
        if corrida and corrida["session_uid"] == uid:
            conn.execute("DELETE FROM career_results WHERE career_id = ? AND round = ? "
                         "AND kind = 'corrida'", (cid, rnd))
            _gravar_resultado(conn, cid, rnd, "sprint", uid)
            _reabrir_etapa(conn, cid, rnd)
        conn.commit()


def _religar_ignoradas(conn):
    """Sessao que chegou enquanto a etapa estava fechada por engano (sprint
    tratada como corrida) ficou marcada como ignorada. Se a etapa reabriu e
    segue pendente, a corrida que terminou volta a contar pra ela."""
    for c in _rows(conn, "SELECT * FROM careers WHERE finished = 0"):
        cid, rnd = c["id"], c["current_round"]
        ignoradas = _rows(conn, """
            SELECT cs.session_uid FROM career_sessions cs
            JOIN sessions s ON s.session_uid = cs.session_uid
            JOIN career_rounds r ON r.career_id = cs.career_id AND r.round = ?
            WHERE cs.career_id = ? AND cs.round IS NULL AND r.status = 'pending'
              AND s.track_id = r.track_id
              AND s.started_at > (SELECT MIN(s2.started_at) FROM career_sessions c2
                                  JOIN sessions s2 ON s2.session_uid = c2.session_uid
                                  WHERE c2.career_id = ? AND c2.round = ?)""",
                          (rnd, cid, cid, rnd))
        if not ignoradas:
            continue
        uids = {i["session_uid"] for i in ignoradas}
        conn.executemany("DELETE FROM career_sessions WHERE career_id = ? AND "
                         "session_uid = ? AND round IS NULL",
                         [(cid, u) for u in uids])
        conn.commit()
        sync(conn, cid, somente=uids)


def _reabrir_abandono(conn, cid: int, s: dict) -> int | None:
    """O jogador abandonou (a etapa fechou com o abandono) e reiniciou a mesma
    corrida logo depois: a etapa reabre pra receber o resultado que vale.
    Corrida completada ate o fim nao reabre. Devolve a etapa reaberta."""
    r = _one(conn, """SELECT round, session_uid FROM career_results
                      WHERE career_id = ? AND kind = 'corrida' AND dnf = 1
                        AND source = 'telemetria'
                      ORDER BY round DESC LIMIT 1""", (cid,))
    if not r or not fimdesemana.substitui(conn, s["session_uid"], r["session_uid"]):
        return None
    rnd = r["round"]
    if not _reabrir_etapa(conn, cid, rnd):
        return None
    conn.execute("DELETE FROM career_results WHERE career_id = ? AND round = ? "
                 "AND kind = 'corrida'", (cid, rnd))
    # posts e coletiva falavam do abandono; coletiva ja respondida fica
    conn.execute("DELETE FROM career_social_posts WHERE career_id = ? AND round = ? "
                 "AND origem = 'resultado'", (cid, rnd))
    conn.execute("DELETE FROM career_social_followers WHERE career_id = ? AND "
                 "round = ? AND motivo LIKE 'resultado no %'", (cid, rnd))
    if _one(conn, "SELECT 1 x FROM career_press WHERE career_id = ? AND round = ? "
                  "AND status = 'pendente'", (cid, rnd)):
        for t in ("career_press_q", "career_press"):
            conn.execute(f"DELETE FROM {t} WHERE career_id = ? AND round = ?", (cid, rnd))
    conn.commit()
    return rnd


def _reabrir_etapa(conn, cid: int, rnd: int) -> bool:
    """Volta a etapa pra pendente quando ela fechou com a corrida errada (a
    sprint, ou um abandono que foi reiniciado). So reabre se e a ultima etapa
    fechada e nada foi corrido depois."""
    c = _one(conn, "SELECT * FROM careers WHERE id = ?", (cid,))
    etapa = _one(conn, "SELECT * FROM career_rounds WHERE career_id = ? AND round = ?",
                 (cid, rnd))
    if not c or c["finished"] or not etapa or etapa["status"] != "done":
        return False
    depois = _one(conn, """SELECT 1 x FROM career_rounds WHERE career_id = ? AND round > ?
                           AND status != 'pending'
                           UNION SELECT 1 FROM career_sessions WHERE career_id = ?
                           AND round > ?
                           UNION SELECT 1 FROM career_results WHERE career_id = ?
                           AND round > ?""", (cid, rnd, cid, rnd, cid, rnd))
    if depois or (c["current_round"] or 0) <= rnd:
        return False
    conn.execute("UPDATE career_rounds SET status = 'pending' WHERE career_id = ? AND "
                 "round = ?", (cid, rnd))
    conn.execute("UPDATE careers SET current_round = ? WHERE id = ?", (rnd, cid))
    # desafios: os da etapa voltam a valer pra corrida; os da seguinte nascem
    # de novo quando ela abrir
    conn.execute("UPDATE career_challenges SET status = 'pending' WHERE career_id = ? "
                 "AND round = ?", (cid, rnd))
    conn.execute("DELETE FROM career_challenges WHERE career_id = ? AND round > ?",
                 (cid, rnd))
    conn.execute("DELETE FROM career_predictions WHERE career_id = ? AND round > ?",
                 (cid, rnd))
    # manchetes que trataram a sprint como corrida (vencedor, lider...) saem;
    # coletiva, rumores e o que o jogador registrou ficam
    conn.execute("DELETE FROM career_news WHERE career_id = ? AND round = ? AND "
                 "categoria = 'fato' AND chave NOT LIKE 'coletiva:%' AND "
                 "chave != 'previa'", (cid, rnd))
    conn.execute("DELETE FROM career_achievements WHERE career_id = ? AND round = ?",
                 (cid, rnd))
    conn.execute("UPDATE career_predictions SET score = NULL, detail = NULL WHERE "
                 "career_id = ? AND round = ?", (cid, rnd))
    conn.commit()
    return True


def next_season(conn, cid: int) -> int:
    c = _one(conn, "SELECT * FROM careers WHERE id = ?", (cid,))
    if not c or not c["finished"]:
        raise ValueError("termine a temporada antes de seguir pra próxima")
    ano = c["season_year"] + 1
    if not c["grid_json"] and ano in cd.SEASONS:
        # equipe com o mesmo nome no ano seguinte (ids mudam entre 2025 e 2026)
        equipe = next((t for t in cd.season(ano)["teams"]
                       if t["name"] == c["team_name"]), cd.season(ano)["teams"][0])
        return create(conn, c["driver_name"], c["driver_number"], equipe["id"], ano,
                      parent_id=cid)
    # grid do jogo (ou ano sem dados fixos): segue com o grid e o calendario
    # da temporada que acabou; o jogo atualiza pilotos ao longo do ano
    times = cd.teams_of(c)
    etapas = [{"gp": r["gp_name"], "track_id": r["track_id"], "sprint": r["has_sprint"]}
              for r in _rows(conn, "SELECT * FROM career_rounds WHERE career_id = ? "
                                   "AND track_id IS NOT NULL ORDER BY round", (cid,))]
    equipe = next((t for t in times if t["name"] == c["team_name"]), times[0])
    return create(conn, c["driver_name"], c["driver_number"], equipe["id"], ano,
                  parent_id=cid, grid=times, calendario=etapas,
                  livre=bool(c["calendario_livre"]))


# ------------------------------------------------------------ recordes

def records(conn, cid: int) -> dict:
    res = _rows(conn, """SELECT cr.*, r.gp_name, r.track_id FROM career_results cr
                         JOIN career_rounds r ON r.career_id = cr.career_id
                                             AND r.round = cr.round
                         WHERE cr.career_id = ?""", (cid,))
    corridas = [r for r in res if r["kind"] == "corrida" and not r["dnf"]]
    melhor_chegada = min(corridas, key=lambda r: (r["position"], r["round"]), default=None)
    ganhos = [r for r in corridas if r["grid"] and r["grid"] > r["position"]]
    maior_ganho = max(ganhos, key=lambda r: r["grid"] - r["position"], default=None)
    melhor_grid = min((r for r in res if r["kind"] in ("quali", "corrida") and r["grid"]),
                      key=lambda r: r["grid"] if r["kind"] == "corrida" else r["position"],
                      default=None)
    # melhor volta do jogador por pista, das sessoes ligadas
    voltas = _rows(conn, """
        SELECT cr.gp_name, MIN(l.lap_time_ms) AS ms
        FROM career_sessions cs
        JOIN sessions s ON s.session_uid = cs.session_uid
        JOIN laps l ON l.session_uid = cs.session_uid AND l.vehicle_idx = s.player_idx
        JOIN career_rounds cr ON cr.career_id = cs.career_id AND cr.round = cs.round
        WHERE cs.career_id = ? AND cs.round IS NOT NULL AND l.lap_time_ms > 0
          AND l.valid = 1
        GROUP BY cr.round ORDER BY cr.round""", (cid,))
    return {
        "melhor_chegada": melhor_chegada and {"gp": melhor_chegada["gp_name"],
                                              "posicao": melhor_chegada["position"]},
        "maior_recuperacao": maior_ganho and {
            "gp": maior_ganho["gp_name"], "de": maior_ganho["grid"],
            "para": maior_ganho["position"],
            "ganho": maior_ganho["grid"] - maior_ganho["position"]},
        "melhor_largada": melhor_grid and {
            "gp": melhor_grid["gp_name"],
            "posicao": melhor_grid["position"] if melhor_grid["kind"] == "quali"
            else melhor_grid["grid"]},
        "voltas_por_pista": voltas,
        "pontos_palpites": _one(conn, "SELECT COALESCE(SUM(score), 0) s FROM "
                                      "career_predictions WHERE career_id = ?",
                                (cid,))["s"],
    }


# ------------------------------------------------------------ export / import

EXPORT_VERSION = 1
_TABELAS = ("career_rounds", "career_sessions", "career_results",
            "career_challenges", "career_predictions", "career_achievements",
            "career_news", *season.TABELAS, *_TABELAS_MIDIA)


def export(conn, cid: int) -> dict:
    c = _one(conn, "SELECT * FROM careers WHERE id = ?", (cid,))
    if not c:
        raise KeyError("carreira não existe")
    out = {"formato": "paddock-career", "versao": EXPORT_VERSION,
           "exportado_em": time.strftime("%Y-%m-%dT%H:%M:%S"), "career": c}
    for t in _TABELAS:
        out[t] = _rows(conn, f"SELECT * FROM {t} WHERE career_id = ?", (cid,))
    # dados de telemetria das sessoes ligadas, pro save ser autossuficiente
    uids = [s["session_uid"] for s in out["career_sessions"] if s["round"] is not None]
    for t in ("sessions", "drivers", "results", "laps"):
        out[t] = []
        for uid in uids:
            out[t] += _rows(conn, f"SELECT * FROM {t} WHERE session_uid = ?", (uid,))
    return out


def import_(conn, data: dict) -> int:
    if data.get("formato") != "paddock-career":
        raise ValueError("arquivo não é um save do Paddock")
    if int(data.get("versao", 0)) > EXPORT_VERSION:
        raise ValueError("save de uma versao mais nova do app")
    c = dict(data["career"])
    c.pop("id", None)
    c["is_active"] = 0
    c["parent_id"] = None
    # a partir de agora so liga sessoes novas desta maquina
    c["created_at"] = time.strftime("%Y-%m-%d %H:%M:%S", time.gmtime())
    cols = ", ".join(c)
    cur = conn.execute(f"INSERT INTO careers ({cols}) VALUES "
                       f"({', '.join('?' * len(c))})", tuple(c.values()))
    novo = cur.lastrowid
    for t in ("sessions", "drivers", "results", "laps"):
        for row in data.get(t, []):
            existentes = {r[1] for r in conn.execute(f"PRAGMA table_info({t})")}
            row = {k: v for k, v in row.items() if k in existentes}
            conn.execute(f"INSERT OR IGNORE INTO {t} ({', '.join(row)}) VALUES "
                         f"({', '.join('?' * len(row))})", tuple(row.values()))
    for t in _TABELAS:
        for row in data.get(t, []):
            row = dict(row)
            row["career_id"] = novo
            row.pop("id", None)
            conn.execute(f"INSERT OR REPLACE INTO {t} ({', '.join(row)}) VALUES "
                         f"({', '.join('?' * len(row))})", tuple(row.values()))
    conn.commit()
    activate(conn, novo)
    return novo


# ------------------------------------------------------------ overlay

def overlay(conn, live: dict) -> dict:
    cid = active_id(conn)
    if not cid:
        return {"carreira": None}
    c = _one(conn, "SELECT * FROM careers WHERE id = ?", (cid,))
    rnd = _one(conn, "SELECT * FROM career_rounds WHERE career_id = ? AND round = ?",
               (cid, c["current_round"]))
    jogador = None
    if live.get("ativo") and live.get("torre"):
        jogador = next((x for x in live["torre"] if x["idx"] == live.get("player_idx")),
                       None)
    recentes = _rows(conn, """SELECT code FROM career_achievements WHERE career_id = ?
                              AND unlocked_at >= datetime('now', '-20 seconds')""", (cid,))
    nomes = {code: t for code, t, _d in ACHIEVEMENTS}
    return {
        "carreira": {"id": cid, "piloto": c["driver_name"], "equipe": c["team_name"],
                     "numero": c["driver_number"], "ano": c["season_year"]},
        "etapa": rnd,
        "ao_vivo": bool(live.get("ativo")),
        "sessao": live.get("sessao"),
        "categoria": live.get("categoria"),
        "volta": live.get("volta"),
        "total_voltas": live.get("total_voltas"),
        "safety_car": live.get("safety_car"),
        "jogador": jogador and {k: jogador.get(k) for k in
                                ("pos", "grid_pos", "gap_lider_ms", "gap_frente_ms",
                                 "pneu", "pneu_voltas", "punicao_s", "melhor_volta_ms")},
        "desafios": live_challenges(conn, cid, c["current_round"], live)
        if rnd else [],
        "palpite": prediction(conn, cid, c["current_round"]),
        "conquistas_novas": [nomes.get(r["code"], r["code"]) for r in recentes],
        "engenheiro": _engenheiro_overlay(conn, live),
        "pagina": _pagina_overlay(conn),
        "noticias_urgentes": news.urgentes_recentes(conn, cid),
        "rival": _rival_overlay(conn, cid, live, jogador),
        "coletiva_pendente": _coletiva_resumo(conn, cid),
        "cerimonia_pendente": bool(c["finished"]) and not
        (cerimonia.status(conn, cid) or {}).get("vista", False),
    }


def _coletiva_resumo(conn, cid: int) -> dict | None:
    p = coletiva.pendente(conn, cid)
    return p and {"id": p["id"], "round": p["round"], "gp": p["gp_name"]}


def _rival_overlay(conn, cid: int, live: dict, jogador: dict | None) -> dict | None:
    r = season.rival_atual(conn, cid)
    if not r:
        return None
    out = {"piloto": r["piloto"], "pos": None, "diferenca_ms": None}
    if jogador and live.get("torre"):
        ele = next((x for x in live["torre"] if x.get("piloto") == r["piloto"]
                    and x["idx"] != jogador["idx"]), None)
        if ele:
            out["pos"] = ele["pos"]
            if live.get("categoria") in PONTUAVEIS and ele.get("gap_lider_ms") \
                    is not None and jogador.get("gap_lider_ms") is not None:
                # positivo = rival atras de voce
                out["diferenca_ms"] = ele["gap_lider_ms"] - jogador["gap_lider_ms"]
    return out


def _pagina_overlay(conn) -> str:
    acao = _int_setting(conn, "botao_pagina", 0)
    n = buttons.contagem(acao) if acao else 0
    return OVERLAY_PAGINAS[n % len(OVERLAY_PAGINAS)]


def _engenheiro_overlay(conn, live: dict) -> dict | None:
    eng = live.get("engenheiro") if live.get("ativo") else None
    if not eng:
        return None
    # o limite do pneu e configuravel: refaz a previsao com o valor do usuario
    limite = _int_setting(conn, "limite_pneu", engineer.LIMITE_PNEU_PADRAO)
    return {**eng, "pneu": engineer.prever_pneu(eng.get("pneu") or {}, limite)}


# ------------------------------------------------------------ briefing

def _linhagem(conn, cid: int) -> list[int]:
    """Esta carreira e as temporadas anteriores dela."""
    out, atual = [], cid
    while atual and atual not in out:
        out.append(atual)
        c = _one(conn, "SELECT parent_id FROM careers WHERE id = ?", (atual,))
        atual = c and c["parent_id"]
    return out


def briefing(conn, cid: int, live: dict) -> dict:
    """Tudo que importa antes de ir pra pista na etapa atual."""
    c = _one(conn, "SELECT * FROM careers WHERE id = ?", (cid,))
    if not c:
        raise KeyError("carreira não existe")
    rnd = _one(conn, "SELECT * FROM career_rounds WHERE career_id = ? AND round = ?",
               (cid, c["current_round"]))
    if not rnd or c["finished"]:
        return {"etapa": None}
    track_id = rnd["track_id"]

    # clima: so existe quando o jogo esta numa sessao dessa pista
    aceitar_teste = get_settings(conn)["aceitar_circuito_teste"] == "1"
    ao_vivo = bool(live.get("ativo")) and live.get("track_id") is not None \
        and _pista_bate(rnd, live["track_id"], aceitar_teste)
    clima = None
    if ao_vivo:
        clima = {"sessao": live.get("sessao"), "previsao": live.get("previsao") or [],
                 "dificuldade_ia": live.get("dificuldade_ia") or None}

    # historico do jogador nessa pista, nas temporadas desta carreira
    historico = []
    if track_id is not None:
        ids = _linhagem(conn, cid)
        marcas = ",".join("?" * len(ids))
        linhas = _rows(conn, f"""
            SELECT ca.season_year AS ano, cr.kind, cr.position, cr.grid, cr.dnf,
                   cr.best_lap_ms, cr.round
            FROM career_results cr
            JOIN career_rounds r ON r.career_id = cr.career_id AND r.round = cr.round
            JOIN careers ca ON ca.id = cr.career_id
            WHERE cr.career_id IN ({marcas}) AND r.track_id = ?
            ORDER BY ca.season_year""", (*ids, track_id))
        por_ano: dict[int, dict] = {}
        for l in linhas:
            por_ano.setdefault(l["ano"], {"ano": l["ano"]})[l["kind"]] = {
                "posicao": l["position"], "grid": l["grid"], "dnf": bool(l["dnf"]),
                "melhor_volta_ms": l["best_lap_ms"]}
        historico = list(por_ano.values())

    # melhor volta valida sua nessa pista em qualquer sessao gravada
    melhor_volta = None
    estrategia_anterior = None
    if track_id is not None:
        v = _one(conn, """
            SELECT MIN(l.lap_time_ms) AS ms FROM laps l
            JOIN sessions s ON s.session_uid = l.session_uid
            WHERE s.track_id = ? AND l.vehicle_idx = s.player_idx
              AND l.valid = 1 AND l.lap_time_ms > 0""", (track_id,))
        melhor_volta = v and v["ms"]

        # pneus que voce usou na ultima corrida completa nessa pista
        ultima = _one(conn, """
            SELECT s.session_uid, s.player_idx, s.total_laps, s.started_at
            FROM sessions s
            WHERE s.track_id = ? AND s.categoria = 'corrida'
              AND s.finished_at IS NOT NULL AND s.player_idx IS NOT NULL
              AND EXISTS (SELECT 1 FROM results r WHERE r.session_uid = s.session_uid)
              AND EXISTS (SELECT 1 FROM stints st WHERE st.session_uid = s.session_uid
                          AND st.vehicle_idx = s.player_idx)
            ORDER BY s.started_at DESC LIMIT 1""", (track_id,))
        if ultima:
            stints = _rows(conn, """SELECT stint_num, end_lap, visual_tyre FROM stints
                                    WHERE session_uid = ? AND vehicle_idx = ?
                                    ORDER BY stint_num""",
                           (ultima["session_uid"], ultima["player_idx"]))
            estrategia_anterior = {
                "voltas": ultima["total_laps"],
                "stints": [{"pneu": ap.TYRE_VISUAL.get(st["visual_tyre"], "-"),
                            "ate_volta": None if st["end_lap"] in (None, 255)
                            else st["end_lap"]} for st in stints]}

    # campeonato: quem esta logo a frente e logo atras
    tabela = standings(conn, cid)["pilotos"]
    eu = next((p for p in tabela if p.get("jogador")), None)
    campeonato = None
    if eu:
        i = tabela.index(eu)
        viz = lambda p: p and {"piloto": p["piloto"], "equipe": p["equipe"],
                               "pontos": p["pontos"],
                               "diferenca": p["pontos"] - eu["pontos"]}
        campeonato = {"pos": eu["pos"], "pontos": eu["pontos"],
                      "frente": viz(tabela[i - 1] if i > 0 else None),
                      "atras": viz(tabela[i + 1] if i + 1 < len(tabela) else None)}

    return {
        "etapa": rnd,
        "ao_vivo": ao_vivo,
        "clima": clima,
        "historico": historico,
        "melhor_volta_ms": melhor_volta,
        "estrategia_anterior": estrategia_anterior,
        "campeonato": campeonato,
        "meta_posicao": _meta_posicao(conn, cid),
        "desafios": challenges(conn, cid, c["current_round"]),
        "palpite": prediction(conn, cid, c["current_round"]),
        "noticias": news.ultimas(conn, cid),
        "rival": season.rival(conn, cid, standings(conn, cid)),
        "dificuldade": season.dificuldade(conn, cid),
    }
