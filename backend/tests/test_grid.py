"""Grid e pistas aprendidos do jogo (mods), grid/calendario por carreira."""

import struct
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from racecontrol import career, db, grid, packets  # noqa: E402
from racecontrol.packets import Participant  # noqa: E402

from test_career import gravar_sessao  # noqa: E402


@pytest.fixture()
def conn(tmp_path):
    c = db.connect(tmp_path / "t.db")
    career.init(c)
    return c


def _p(idx, team_id, nome="", driver_id=255, ai=True, cor=(10, 20, 30)):
    return Participant(vehicle_idx=idx, ai_controlled=ai, driver_id=driver_id,
                       team_id=team_id, race_number=idx + 1, nationality=0,
                       name=nome, cores=[cor])


def _grid_mod():
    """11 equipes: 10 oficiais de 2025 + uma de mod (id 231), 2 carros cada."""
    parts = []
    for i, tid in enumerate(list(range(10)) + [231]):
        parts.append(_p(2 * i, tid, f"Piloto {tid}A", cor=(200, 0, tid)))
        parts.append(_p(2 * i + 1, tid, f"Piloto {tid}B"))
    return parts


# ------------------------------------------------------------ nomes

def test_nome_piloto_tabela_mod_e_humano():
    # id conhecido e o jogo manda o mesmo sobrenome: nome completo da tabela
    assert grid.nome_piloto(9, "VERSTAPPEN", True) == "Max Verstappen"
    assert grid.nome_piloto(10, "Hülkenberg", True) == "Nico Hulkenberg"
    # mod trocou o piloto daquele id: vale o nome do jogo
    assert grid.nome_piloto(9, "MICK SCHUMACHER", True) == "Mick Schumacher"
    # id desconhecido sem nome
    assert grid.nome_piloto(250, "", True) == "Piloto 250"
    assert grid.nome_piloto(250, "Rodrigo", False) == "Rodrigo"


def test_participants_le_cores_da_pintura(monkeypatch):
    fmt = packets.LAYOUTS[2025].participant_fmt
    corpo = struct.pack("<B", 1) + struct.pack(
        fmt, 1, 9, 0, 2, 0, 1, 9, b"VERSTAPPEN", 1, 1, 0, 1, 2,
        bytes([30, 60, 200, 255, 0, 0]) + b"\x00" * 6)
    cab = struct.pack(packets._HEADER_FMT, 2025, 25, 1, 0, 1,
                      packets.PKT_PARTICIPANTS, 1, 0.0, 0, 0, 0, 255)
    p = packets.parse_participants(cab + corpo)[0]
    assert p.cores == [(30, 60, 200), (255, 0, 0)]
    assert grid.cor_hex(p.cores) == "#1E3CC8"


# ------------------------------------------------------------ aprendizado

def test_grid_detectado_e_equipe_de_mod(conn):
    grid.observar_participantes(conn, "s1", _grid_mod())
    det = grid.grid_detectado(conn)
    assert len(det) == 11
    mod = next(t for t in det if t["id"] == 231)
    assert mod["name"] == "Equipe 231"
    assert mod["drivers"] == ["Piloto 231A", "Piloto 231B"]
    assert mod["color"] == "#C800E7"
    # contra-relogio (1 carro) nao muda o grid
    grid.observar_participantes(conn, "s2", [_p(0, 5)])
    assert len(grid.grid_detectado(conn)) == 11


def test_renomear_equipe_corrige_o_que_ja_foi_gravado(conn):
    grid.observar_participantes(conn, "s1", _grid_mod())
    uid = "77"
    db.upsert_session(conn, uid, 1, 0, "Melbourne", 15, "Corrida", 10, 0)
    db.upsert_drivers(conn, uid, [(uid, 0, "Piloto 231A", 231, "Equipe 231", 1, 1)])
    db.replace_results(conn, uid, [(uid, 0, 1, "Piloto 231A", "Equipe 231", 1, 10,
                                    25, 1, 90000, 0.0, 0, 0, "terminou")])
    t = grid.renomear_equipe(conn, 231, "Andretti", tier=3)
    assert t["name"] == "Andretti" and t["tier"] == 3
    assert grid.nome_equipe(conn, 231) == "Andretti"
    assert conn.execute("SELECT team_name FROM results").fetchone()[0] == "Andretti"
    assert conn.execute("SELECT team_name FROM drivers").fetchone()[0] == "Andretti"
    # nome vazio volta pro padrao
    grid.renomear_equipe(conn, 231, "")
    assert grid.nome_equipe(conn, 231) == "Equipe 231"


def test_pista_de_mod_ganha_nome(conn):
    grid.observar_pista(conn, 45)
    assert grid.nome_pista(conn, 45) == "Pista 45"
    grid.renomear_pista(conn, 45, "Nürburgring")
    assert grid.nome_pista(conn, 45) == "Nürburgring"
    ids = {p["track_id"] for p in grid.pistas(conn)}
    assert 45 in ids and 0 in ids


# ------------------------------------------------------------ carreira

def _carreira_mod(conn, **kw):
    grid.observar_participantes(conn, "s1", _grid_mod())
    grid.renomear_equipe(conn, 231, "Andretti")
    cal = kw.pop("calendario", [{"track_id": 0}, {"track_id": 45, "gp": "GP da Alemanha"},
                                {"track_id": 7, "sprint": True}])
    return career.create(conn, "Jogador", 27, 231, 2025,
                         grid=grid.grid_detectado(conn), calendario=cal, **kw)


def test_carreira_com_grid_do_jogo_e_calendario_editado(conn):
    cid = _carreira_mod(conn)
    c = career.get(conn, cid)
    assert c["team_name"] == "Andretti" and c["grid_do_jogo"]
    assert len(c["teams"]) == 11
    assert c["total_rounds"] == 3
    cal = career.calendar(conn, cid)
    assert [r["gp_name"] for r in cal] == ["GP de Melbourne", "GP da Alemanha",
                                           "GP de Silverstone"]
    assert cal[2]["has_sprint"] == 1
    # palpite usa o grid do jogo
    assert "Piloto 231A" in career.grid_names(conn, cid)


def test_editar_calendario_so_mexe_no_que_nao_aconteceu(conn):
    cid = _carreira_mod(conn)
    gravar_sessao(conn, 0, "corrida", [0, 2, 3, 4, 5, 1])
    career.sync(conn, cid)
    assert career.etapas_editaveis(conn, cid) == 2
    career.editar_calendario(conn, cid, [{"track_id": 11}, {"track_id": 45}])
    cal = career.calendar(conn, cid)
    assert [r["track_id"] for r in cal] == [0, 11, 45]
    assert cal[0]["status"] == "done"
    assert career.get(conn, cid)["current_round"] == 2


def test_calendario_livre_cria_etapa_por_fim_de_semana(conn):
    cid = _carreira_mod(conn, calendario=[], livre=True)
    assert career.get(conn, cid)["total_rounds"] == 0
    gravar_sessao(conn, 45, "quali", [0, 2, 3, 4, 5, 1])
    ev = career.sync(conn, cid)
    assert any(e["tipo"] == "etapa_criada" for e in ev)
    gravar_sessao(conn, 45, "corrida", [2, 0, 3, 4, 5, 1])
    career.sync(conn, cid)
    c = career.get(conn, cid)
    assert c["total_rounds"] == 1 and not c["finished"]
    assert c["current_round"] == 2
    gravar_sessao(conn, 7, "sprint", [0, 2, 3, 4, 5, 1])
    gravar_sessao(conn, 7, "corrida", [0, 2, 3, 4, 5, 1])
    career.sync(conn, cid)
    cal = career.calendar(conn, cid)
    assert [(r["track_id"], r["has_sprint"]) for r in cal] == [(45, 0), (7, 1)]
    assert "sprint" in cal[1]["results"]
    career.encerrar_temporada(conn, cid)
    assert career.get(conn, cid)["finished"]


def test_equipe_nova_do_jogo_entra_no_grid_da_carreira(conn):
    cid = _carreira_mod(conn)
    uid = gravar_sessao(conn, 0, "corrida", [0, 2, 3, 4, 5, 1])
    # sessao com 12 carros: a equipe 232 apareceu (mod)
    linhas = [(uid, i, f"P{i}", 232 if i >= 10 else i % 10,
               "Equipe 232" if i >= 10 else f"T{i}", i, 1) for i in range(12)]
    db.upsert_drivers(conn, uid, linhas)
    career.sync(conn, cid)
    times = career.get(conn, cid)["teams"]
    assert any(t["id"] == 232 for t in times)


def test_proxima_temporada_leva_grid_e_calendario(conn):
    cid = _carreira_mod(conn, calendario=[{"track_id": 0}])
    gravar_sessao(conn, 0, "corrida", [0, 2, 3, 4, 5, 1])
    career.sync(conn, cid)
    antiga = career.get(conn, cid)
    assert antiga["finished"]
    novo = career.next_season(conn, cid)
    c = career.get(conn, novo)
    # a sessao de teste mostra o jogador na Williams: a troca foi detectada
    assert c["season_year"] == 2026 and c["team_name"] == antiga["team_name"]
    assert any(t["name"] == "Andretti" for t in c["teams"])
    assert c["grid_do_jogo"] and c["total_rounds"] == 1


def test_carreira_antiga_segue_com_grid_fixo(conn):
    cid = career.create(conn, "Jogador", 27, 3, 2025)
    c = career.get(conn, cid)
    assert not c["grid_do_jogo"] and c["total_rounds"] == 24
    assert c["team"]["name"] == "Williams"
