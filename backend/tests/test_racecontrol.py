"""O que a tela Race Control e a TV leem: cores aprendidas do jogo e a direcao
de prova separada por sessao."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from racecontrol import acentos, api, db, grid  # noqa: E402
from test_career import conn  # noqa: E402,F401


def _equipe(conn, team_id, cor, nome=None):
    conn.execute("INSERT INTO game_teams (team_id, cor, nome) VALUES (?, ?, ?)",
                 (team_id, cor, nome))
    conn.commit()


def test_cores_usam_pintura_do_jogo_e_caem_na_tabela(conn):
    _equipe(conn, 1, "#112233")                       # Ferrari com mod
    _equipe(conn, 231, "#ABCDEF", "Andretti")         # equipe de mod renomeada
    cores = grid.cores(conn, ["Ferrari", "Andretti", "McLaren", "Inexistente", None])
    assert cores["Ferrari"] == "#112233"
    assert cores["Andretti"] == "#ABCDEF"
    assert cores["McLaren"] == grid._cor_padrao(-1, "McLaren") != "#8A8F98"
    assert cores["Inexistente"] == "#8A8F98"
    assert None not in cores


def test_live_leva_a_cor_na_torre_e_no_mapa(conn, monkeypatch):
    monkeypatch.setattr(api, "conn", conn)
    _equipe(conn, 231, "#ABCDEF", "Andretti")
    db.write_live(conn, {"torre": [{"idx": 0, "equipe": "Andretti"}],
                         "mapa": [{"idx": 0, "equipe": "Andretti"}]})
    d = api.live()
    assert d["torre"][0]["cor"] == d["mapa"][0]["cor"] == "#ABCDEF"


def test_feed_de_uma_sessao_nao_mistura_com_as_outras(conn, monkeypatch):
    monkeypatch.setattr(api, "conn", conn)
    for uid in ("a", "b"):
        conn.execute("INSERT INTO sessions (session_uid, track_name) VALUES (?, 'X')", (uid,))
        db.insert_event(conn, uid, 0.0, 1, "OVTK", f"evento {uid}", "", "info", {})
    assert [e["headline"] for e in api.feed(10, "a")] == ["evento a"]
    assert len(api.feed(10, None)) == 2


def test_comunicado_antigo_sai_com_acento():
    assert acentos.acentuar("Vitoria confirmada pela direcao de prova.") == \
        "Vitória confirmada pela direção de prova."
    assert acentos.acentuar("Volta 2: a asa esta comprometida nesta volta") == \
        "Volta 2: a asa está comprometida nesta volta"
    assert acentos.acentuar(None) is None
