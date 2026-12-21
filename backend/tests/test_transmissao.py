"""TV: campeonato ao vivo, cartoes de destaque, telas antes e depois da corrida."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from racecontrol import career, db, transmissao as tv  # noqa: E402
from test_career import GRID, conn, gravar_sessao, nova  # noqa: E402,F401


def ao_vivo(ordem, track=2, categoria="corrida", volta=5, gap=2000, uid="viva", **extra):
    """Retrato como o listener grava. gap: ms entre um carro e o proximo."""
    torre = [{"idx": i, "pos": p, "grid_pos": p, "piloto": GRID[i][1], "equipe": GRID[i][2],
              "status": "ativo", "pit": 0, "paradas": 0, "pneu_voltas": 4,
              "gap_frente_ms": gap if p > 1 else 0, "gap_lider_ms": gap * (p - 1)}
             for p, i in enumerate(ordem, start=1)]
    return {"ativo": True, "session_uid": uid, "track_id": track, "categoria": categoria,
            "player_idx": 0, "volta": volta, "safety_car": "", "torre": torre, "mapa": [],
            "previsao": [], **extra}


def _depois_da_australia(conn):
    cid = nova(conn)
    gravar_sessao(conn, 0, "corrida", [2, 3, 0, 4, 5, 1])     # voce 15, Max 25
    career.sync(conn)
    return cid


def test_campeonato_soma_os_pontos_de_agora(conn):
    _depois_da_australia(conn)
    t = tv.campeonato_ao_vivo(conn, ao_vivo([0, 3, 4, 2, 5, 1]))
    eu = t["pilotos"][0]
    assert (eu["piloto"], eu["pontos"], eu["ganho"]) == ("Jogador", 40, 25)
    assert (eu["pos"], eu["pos_antes"]) == (1, 3)
    assert {p["piloto"]: p["pontos"] for p in t["pilotos"]}["Max Verstappen"] == 37
    williams = next(e for e in t["construtores"] if e["equipe"] == "Williams")
    assert williams["pontos"] == 15 + 8 + 25 + 8


def test_campeonato_sprint_usa_tabela_da_sprint_e_abandono_zera(conn):
    _depois_da_australia(conn)
    live = ao_vivo([0, 2, 3, 4, 5, 1], categoria="sprint")
    live["torre"][1]["status"] = "abandonou"
    por = {p["piloto"]: p["ganho"] for p in tv.campeonato_ao_vivo(conn, live)["pilotos"]}
    assert por["Jogador"] == 8 and por["Max Verstappen"] == 0


def test_campeonato_so_com_corrida_da_carreira(conn):
    _depois_da_australia(conn)
    assert tv.campeonato_ao_vivo(conn, ao_vivo([0, 1], track=16)) is None      # fora do calendario proximo
    assert tv.campeonato_ao_vivo(conn, ao_vivo([0, 1], categoria="quali")) is None
    assert tv.campeonato_ao_vivo(conn, {"ativo": False}) is None


def test_overlay_mostra_lider_e_vizinhos(conn):
    _depois_da_australia(conn)
    r = tv.campeonato_overlay(conn, ao_vivo([2, 3, 4, 5, 1, 0]))
    assert r["pos_antes"] == 3
    assert r["perto"][0]["pos"] == 1
    assert any(p["jogador"] for p in r["perto"])


def test_cartoes_poem_sua_briga_primeiro_e_respeitam_safety_car(conn):
    live = ao_vivo([2, 3, 4, 0, 5, 1], gap=700)
    c = [x for x in tv.cartoes(conn, live, None) if x["tipo"] == "briga"]
    assert "Jogador" in c[0]["titulo"] and "Jogador" in c[1]["titulo"]
    assert c[0]["texto"] == "0,7 s entre os dois"
    assert len(c) == 4
    live["safety_car"] = "VSC"
    assert not [x for x in tv.cartoes(conn, live, None) if x["tipo"] == "briga"]


def test_cartoes_filtram_eventos_dos_outros(conn):
    live = ao_vivo([2, 3, 4, 0, 5, 1])
    conn.execute("INSERT INTO sessions (session_uid) VALUES ('viva')")
    ev = lambda code, sev, **d: db.insert_event(conn, "viva", 0.0, 5, code, code, "", sev, d)
    ev("OVTK", "info", overtaking_idx=5, overtaken_idx=1)     # briga la atras: nao
    ev("OVTK", "info", overtaking_idx=0, overtaken_idx=5)     # voce: sim
    ev("PENA", "aviso", vehicle_idx=1, other_vehicle_idx=255)  # advertencia alheia: nao
    ev("PENA", "grave", vehicle_idx=1, other_vehicle_idx=255)
    ev("DRSE", "info")
    assert [c["tipo"] for c in tv.cartoes(conn, live, None) if c["urgente"]] == ["pena", "ovtk"]


def test_cartao_do_rival_diz_de_que_lado_ele_esta(conn):
    live = ao_vivo([2, 3, 4, 0, 5, 1])
    c = next(x for x in tv.cartoes(conn, live, "Lando Norris") if x["tipo"] == "rival")
    assert c["texto"] == "P2, 4,0 s à sua frente"


def test_fases_da_tv(conn):
    nova(conn)
    d = tv.tv(conn, {"ativo": False})
    assert d["fase"] == "pre" and d["pre"]["briefing"]["etapa"]["round"] == 1
    # corrida aberta, luzes acesas
    grid = ao_vivo([2, 0, 3, 4, 5, 1], track=0, volta=1, gap=0)
    d = tv.tv(conn, grid)
    assert d["fase"] == "grid" and d["pre"]["grid"][1]["jogador"]
    conn.execute("INSERT INTO sessions (session_uid) VALUES ('viva')")
    db.insert_event(conn, "viva", 0.0, 1, "LGOT", "", "", "info", {})
    assert tv.tv(conn, grid)["fase"] == "pista"


def test_pre_usa_a_quali_como_grid(conn):
    nova(conn)
    gravar_sessao(conn, 0, "quali", [2, 0, 3, 4, 5, 1])
    career.sync(conn)
    p = tv.tv(conn, {"ativo": False})["pre"]
    assert p["origem_grid"] == "quali"
    assert [g["piloto"] for g in p["grid"][:2]] == ["Max Verstappen", "Jogador"]


def test_pos_corrida_traz_podio_manchetes_e_movimento(conn):
    _depois_da_australia(conn)
    career.skip_round(conn, career.active_id(conn), 2)
    gravar_sessao(conn, 13, "corrida", [0, 3, 4, 2, 5, 1])
    career.sync(conn)
    d = tv.tv(conn, {"ativo": False})
    assert d["fase"] == "pos"
    p = d["pos"]
    assert p["resultado"][0]["jogador"] and p["resultado"][0]["pontos"] == 25
    assert p["manchetes"]
    eu = next(x for x in p["campeonato"] if x["jogador"])
    assert (eu["pos"], eu["pos_antes"]) == (1, 3)
    # meia hora depois a TV volta pra proxima etapa
    conn.execute("UPDATE sessions SET finished_at = datetime('now', '-31 minutes')")
    assert tv.tv(conn, {"ativo": False})["fase"] == "pre"


def test_sem_carreira_a_tv_funciona(conn):
    assert tv.tv(conn, {"ativo": False})["fase"] == "espera"
    d = tv.tv(conn, ao_vivo([2, 0, 3, 4, 5, 1]))
    assert d["fase"] == "pista" and d["campeonato"] is None
