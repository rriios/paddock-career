"""Testes do modo carreira sem UDP: grava sessoes direto no banco como o
listener faria e confere a ligacao com a carreira."""

import itertools
import os
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from racecontrol import career, db  # noqa: E402

_uid = itertools.count(1000)

GRID = [  # (idx, nome, equipe)
    (0, "Jogador", "Williams"), (1, "Alexander Albon", "Williams"),
    (2, "Max Verstappen", "Red Bull Racing"), (3, "Lando Norris", "McLaren"),
    (4, "Charles Leclerc", "Ferrari"), (5, "George Russell", "Mercedes"),
]


@pytest.fixture()
def conn(tmp_path):
    c = db.connect(tmp_path / "t.db")
    career.init(c)
    return c


# estrutura de um fim de semana com sprint como o F1 25 manda no pacote Session:
# TL1, sprint shootout, sprint (15), Q1-Q3, corrida (16)
FDS_SPRINT = [1, 10, 11, 12, 15, 5, 6, 7, 16]
FDS_NORMAL = [1, 2, 3, 5, 6, 7, 15]


def gravar_sessao(conn, track_id, categoria, ordem, grid=None, player_idx=0,
                  best=None, status=None, penalidades=None, stype=None,
                  weekend="auto"):
    """ordem: lista de vehicle_idx na ordem de chegada. categoria "sprint" grava
    como o jogo manda (tipo 15 num fim de semana com sprint)."""
    uid = str(next(_uid))
    if stype is None:
        stype = {"corrida": 15, "sprint": 15, "quali": 9}[categoria]
    if weekend == "auto":
        weekend = FDS_SPRINT if categoria == "sprint" else FDS_NORMAL
    db.upsert_session(conn, uid, 1, track_id, f"pista {track_id}", stype, categoria,
                      20, 0, weekend)
    db.set_player_idx(conn, uid, player_idx)
    db.upsert_drivers(conn, uid, [(uid, i, n, 0, e, i, int(i != player_idx))
                                  for i, n, e in GRID])
    grid = grid or ordem
    best = best or {}
    status = status or {}
    penalidades = penalidades or {}
    rows = []
    for pos, idx in enumerate(ordem, start=1):
        _i, nome, equipe = GRID[idx]
        rows.append((uid, idx, pos, nome, equipe, grid.index(idx) + 1, 20, 0, 1,
                     best.get(idx, 90000 + pos * 100), 0.0, 0,
                     penalidades.get(idx, 0), status.get(idx, "terminou")))
    db.replace_results(conn, uid, rows)
    db.finish_session(conn, uid)
    # sessao precisa ser posterior a criacao da carreira
    conn.execute("UPDATE sessions SET started_at = datetime('now', '+1 minute') "
                 "WHERE session_uid = ?", (uid,))
    conn.commit()
    return uid


def nova(conn, ano=2025, team_id=3):
    return career.create(conn, "Jogador", 27, team_id, ano)


def test_cria_carreira_com_calendario_e_desafios(conn):
    cid = nova(conn)
    c = career.get(conn, cid)
    assert c["total_rounds"] == 24
    assert c["current_round"] == 1
    assert len(career.challenges(conn, cid, 1)) == 3
    assert career.active_id(conn) == cid


def test_calendario_2026_tem_22_etapas(conn):
    cid = nova(conn, 2026, 223)
    assert career.get(conn, cid)["total_rounds"] == 22


def test_corrida_na_pista_certa_fecha_etapa(conn):
    cid = nova(conn)
    gravar_sessao(conn, 0, "quali", [0, 2, 3, 4, 5, 1])
    gravar_sessao(conn, 0, "corrida", [2, 0, 3, 4, 5, 1], grid=[0, 2, 3, 4, 5, 1],
                  best={0: 80000})
    eventos = career.sync(conn)
    tipos = [e["tipo"] for e in eventos]
    assert tipos.count("sessao_ligada") == 2
    assert "etapa_concluida" in tipos
    c = career.get(conn, cid)
    assert c["current_round"] == 2
    st = c["stats"]
    assert st["podios"] == 1 and st["vitorias"] == 0
    assert st["poles"] == 1 and st["voltas_rapidas"] == 1
    assert st["pontos"] == 18
    r = conn.execute("SELECT * FROM career_results WHERE career_id = ? AND "
                     "kind = 'corrida'", (cid,)).fetchone()
    assert r["teammate_pos"] == 6


def test_pista_errada_e_ignorada(conn):
    cid = nova(conn)
    gravar_sessao(conn, 16, "corrida", [0, 1, 2, 3, 4, 5])   # Interlagos
    assert career.sync(conn) == []
    assert career.get(conn, cid)["current_round"] == 1
    # e nao e reprocessada
    assert career.sync(conn) == []


def test_pular_etapas_quando_joga_a_seguinte(conn):
    cid = nova(conn)
    gravar_sessao(conn, 13, "corrida", [0, 1, 2, 3, 4, 5])   # Japao = etapa 3
    eventos = career.sync(conn)
    assert sum(1 for e in eventos if e["tipo"] == "etapa_pulada") == 2
    assert career.get(conn, cid)["current_round"] == 4


def test_sprint_pontua_tabela_propria(conn):
    cid = nova(conn)
    career.skip_round(conn, cid, 1)
    gravar_sessao(conn, 2, "sprint", [0, 1, 2, 3, 4, 5])     # China tem sprint
    career.sync(conn)
    c = career.get(conn, cid)
    assert c["current_round"] == 2      # sprint nao fecha a etapa
    assert c["stats"]["pontos"] == 8
    assert c["stats"]["vitorias_sprint"] == 1


def test_abandono_nao_pontua(conn):
    cid = nova(conn)
    gravar_sessao(conn, 0, "corrida", [0, 1, 2, 3, 4, 5], status={0: "abandonou"})
    career.sync(conn)
    st = career.get(conn, cid)["stats"]
    assert st["pontos"] == 0 and st["abandonos"] == 1


def test_palpite_pontuado(conn):
    cid = nova(conn)
    career.save_prediction(conn, cid, 1, {"p1": "Max Verstappen", "p2": "Lando Norris",
                                          "p3": "Jogador", "fastest_lap": "Lando Norris",
                                          "pole": "Max Verstappen"})
    gravar_sessao(conn, 0, "corrida", [2, 3, 4, 0, 1, 5], grid=[2, 0, 1, 3, 4, 5],
                  best={3: 70000})
    career.sync(conn)
    p = career.prediction(conn, cid, 1)
    # pole 3 + p1 5 + p2 5 + p3 errado 0 + volta rapida 3
    assert p["score"] == 16
    with pytest.raises(ValueError):
        career.save_prediction(conn, cid, 1, {"p1": "x"})


def test_standings_usa_nome_da_carreira(conn):
    cid = nova(conn)
    gravar_sessao(conn, 0, "corrida", [0, 1, 2, 3, 4, 5])
    career.sync(conn)
    tab = career.standings(conn, cid)
    assert tab["pilotos"][0]["piloto"] == "Jogador"
    assert tab["pilotos"][0]["jogador"] is True
    assert tab["construtores"][0]["equipe"] == "Williams"
    assert tab["construtores"][0]["pontos"] == 43


def test_resultado_manual_e_temporada_completa(conn):
    cid = nova(conn, 2026, 223)
    for rnd in range(1, 23):
        career.manual_result(conn, cid, rnd, {"position": 1, "grid": 1,
                                              "fastest_lap": True})
    c = career.get(conn, cid)
    assert c["finished"] == 1 and c["champion"] == 1
    assert c["stats"]["titulos"] == 1
    conquistas = {a["code"] for a in career.achievements(conn, cid) if a["unlocked"]}
    assert {"campeao", "temporada_completa", "hat_trick", "cinco_vitorias",
            "sem_abandono"} <= conquistas


def test_proxima_temporada_herda_titulos(conn):
    cid = nova(conn)
    for rnd in range(1, 25):
        career.manual_result(conn, cid, rnd, {"position": 1})
    novo = career.next_season(conn, cid)
    c = career.get(conn, novo)
    assert c["season_year"] == 2026 and c["team_name"] == "Williams"
    assert c["stats"]["titulos"] == 1


def test_export_import_ida_e_volta(conn, tmp_path):
    cid = nova(conn)
    gravar_sessao(conn, 0, "corrida", [0, 1, 2, 3, 4, 5])
    career.sync(conn)
    dump = career.export(conn, cid)
    outro = db.connect(tmp_path / "outro.db")
    career.init(outro)
    novo = career.import_(outro, dump)
    c = career.get(outro, novo)
    assert c["stats"]["vitorias"] == 1
    assert career.standings(outro, novo)["pilotos"][0]["piloto"] == "Jogador"


def test_overlay_avalia_desafio_ao_vivo(conn):
    cid = nova(conn)
    live = {"ativo": True, "categoria": "corrida", "player_idx": 0, "torre": [
        {"idx": 0, "pos": 1, "grid_pos": 9, "equipe": "Williams", "melhor_volta_ms": 1,
         "status": "ativo", "punicao_s": 0},
        {"idx": 1, "pos": 2, "grid_pos": 1, "equipe": "Williams", "melhor_volta_ms": 2,
         "status": "ativo", "punicao_s": 0}]}
    o = career.overlay(conn, live)
    assert o["jogador"]["pos"] == 1
    assert all(d["ao_vivo"] is True for d in o["desafios"])
