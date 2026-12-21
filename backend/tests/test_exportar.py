"""Fim de semana inteiro em texto: tudo que esta no banco entra, e o que nao
foi gravado e dito, nunca inventado."""

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from fastapi import HTTPException  # noqa: E402

from racecontrol import api, career, db, listener  # noqa: E402
from test_career import conn, gravar_sessao, nova  # noqa: E402,F401


@pytest.fixture()
def gp(conn, monkeypatch):
    monkeypatch.setattr(api, "conn", conn)
    cid = nova(conn)
    quali = gravar_sessao(conn, 0, "quali", [0, 2, 3, 4, 5, 1])
    corrida = gravar_sessao(conn, 0, "corrida", [2, 0, 3, 4, 5, 1], grid=[0, 2, 3, 4, 5, 1],
                            status={1: "nao terminou"}, penalidades={0: 1})
    db.upsert_laps(conn, corrida, [
        (corrida, 0, 1, 91234, 30000, 31000, 30234, 1),
        (corrida, 0, 2, 90111, 29900, 30111, 30100, 0)])
    db.replace_stints(conn, corrida, 0, [(corrida, 0, 1, 1, 17), (corrida, 0, 2, 255, 18)])
    db.upsert_lap_positions(conn, corrida, [(corrida, 1, 0, 1), (corrida, 1, 2, 2)])
    db.insert_event(conn, corrida, 95.0, 2, "SCAR", "Safety car acionado",
                    "Volta 2: direcao de prova comunicou safety car acionado.", "aviso", {})
    career.sync(conn)
    return cid, quali, corrida


def test_texto_traz_todas_as_sessoes_e_os_dados(gp):
    _cid, quali, corrida = gp
    d = api.export_weekend(quali)
    t = d["texto"]
    assert d["arquivo"].endswith(".txt")
    assert t == api.export_weekend(corrida)["texto"]      # qualquer sessao do GP serve
    assert t.index("QUALI") < t.index("CORRIDA\n")
    assert "P2 - Jogador (Williams): largou em P1 e perdeu 1 posição" in t
    assert "Volta 1: 1:31.234 (setor 1 30.000s, setor 2 31.000s, setor 3 30.234s)" in t
    assert "Volta 2: 1:30.111" in t and "volta anulada" in t
    assert "Jogador: médio na volta 1, depois duro na volta 2." in t
    assert "Volta 1: P1 Jogador, P2 Max Verstappen." in t
    assert "[1:35] Safety car acionado. Volta 2: direção de prova" in t


def test_abandono_nao_pontua_e_campeonato_vem_da_carreira(gp):
    t = api.export_weekend(gp[2])["texto"]
    t = t[t.index("CORRIDA\n"):]
    linha = next(x for x in t.splitlines() if x.startswith("P6 - Alexander Albon"))
    assert "não terminou" in linha and "0 pontos" in linha
    assert "CAMPEONATO DEPOIS DA ETAPA 1" in t
    assert "P1 - Max Verstappen (Red Bull Racing): 25 pontos, 1 vitória, 1 pódio." in t


def test_o_que_falta_e_dito(gp):
    t = api.export_weekend(gp[2])["texto"]
    assert "Temperatura, desgaste, combustível e dano por volta não foram gravados" in t
    assert "None" not in t


def test_condicoes_por_volta_entram_no_texto(gp, conn):
    s = listener.Session(gp[2])
    s.weather, s.temps = 3, (31, 22)
    s.tyres[0], s.fuel_kg[0] = (7, 4), 40.25
    s.damage[0] = {"pneu_max_real": 12.34, "front_wing": 10, "rear_wing": 0,
                   "floor": 0, "gearbox": 0, "engine": 0}
    listener._gravar_condicoes(conn, s, 5)
    t = api.export_weekend(gp[2])["texto"]
    assert ("Volta 5: clima chuva fraca; pista a 31 °C e ar a 22 °C; pneu intermediário com "
            "4 voltas de uso; desgaste de 12.3% no pneu mais gasto; 40.2 kg de combustível; "
            "dano e desgaste do carro: asa dianteira 10%.") in t


def test_dado_que_o_jogo_nao_mandou_fica_nulo(conn):
    listener._gravar_condicoes(conn, listener.Session("vazia"), 1)
    r = dict(conn.execute("SELECT * FROM condicoes WHERE session_uid = 'vazia'").fetchone())
    assert {k for k, v in r.items() if v is not None} == {"session_uid", "lap", "safety_car"}


def test_sessao_desconhecida_da_404(gp):
    with pytest.raises(HTTPException):
        api.export_weekend("nao existe")
