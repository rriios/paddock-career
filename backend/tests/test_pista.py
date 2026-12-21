"""Engenheiro (pneu/combustivel), botoes UDP Action e briefing."""

import socket
import struct
import sys
import threading
import time
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from racecontrol import buttons, career, db, engineer, listener, packets  # noqa: E402
from test_career import conn, gravar_sessao, nova  # noqa: E402,F401


# ------------------------------------------------------------ engenheiro

def _corrida(eng, voltas, desgaste_por_volta=3.0, kg_por_volta=1.5, kg_inicial=30.0):
    for v in range(1, voltas + 1):
        eng.fim_de_volta(v, v * desgaste_por_volta, kg_inicial - v * kg_por_volta,
                         17, v)


def snap(eng, volta, total=20, desgaste=None, kg=None, corrida=True, limite=70):
    return eng.snapshot(volta_atual=volta, total_voltas=total, progresso_volta=0.0,
                        desgaste_agora=desgaste, combustivel_agora=kg,
                        mfd_voltas=None, pit_ideal=8, pit_limite=12,
                        corrida=corrida, limite_pneu=limite)


def test_sem_volta_medida_nao_preve():
    s = snap(engineer.Engineer(), 1, desgaste=2.0, kg=30.0)
    assert s["pneu"]["estado"] == "medindo"
    assert s["pneu"]["voltas_ate_limite"] is None
    assert s["combustivel"]["estado"] == "medindo"


def test_previsao_de_pneu():
    eng = engineer.Engineer()
    _corrida(eng, 5)                       # 3% por volta, 15% na volta 5
    s = snap(eng, 6, desgaste=15.0, kg=22.5)
    assert s["pneu"]["por_volta"] == 3.0
    assert s["pneu"]["voltas_ate_limite"] == pytest.approx(55 / 3, abs=0.05)
    assert s["pneu"]["volta_limite"] == 6 + 18
    assert s["pneu"]["estado"] == "ok"
    assert s["janela_pit"] == {"ideal": 8, "ultima": 12}


def test_troca_de_pneu_comeca_stint_novo():
    eng = engineer.Engineer()
    _corrida(eng, 5)
    eng.fim_de_volta(6, 1.0, 21.0, 18, 0)  # parou: composto e idade mudaram
    assert eng.desgaste_por_volta() is None
    eng.fim_de_volta(7, 3.0, 19.5, 18, 1)
    assert eng.desgaste_por_volta() == 2.0


def test_flashback_descarta_voltas_futuras():
    eng = engineer.Engineer()
    _corrida(eng, 6)
    eng.fim_de_volta(4, 12.0, 24.0, 17, 4)  # voltou pra volta 4
    assert [a.volta for a in eng.pneu] == [1, 2, 3, 4]


def test_combustivel_estados():
    eng = engineer.Engineer()
    _corrida(eng, 5, kg_por_volta=1.5)
    # volta 6 de 20: faltam 15 voltas; 1,5 kg/volta
    assert snap(eng, 6, kg=24.0)["combustivel"]["estado"] == "ok"        # 16 voltas
    apertado = snap(eng, 6, kg=22.8)["combustivel"]                      # 15,2
    assert apertado["estado"] == "apertado"
    falta = snap(eng, 6, kg=21.0)["combustivel"]                         # 14
    assert falta["estado"] == "falta"
    assert falta["sobra_voltas"] == pytest.approx(-1.0)
    assert falta["alvo_por_volta"] == pytest.approx(21.0 / 15, abs=0.001)


def test_consumo_usa_mediana():
    eng = engineer.Engineer()
    for v, kg in enumerate([30.0, 28.5, 27.0, 26.6, 25.1, 23.6], start=1):
        eng.fim_de_volta(v, None, kg, 17, v)   # volta 4 foi de safety car
    assert eng.consumo_por_volta() == pytest.approx(1.5)


def test_quali_nao_tem_combustivel():
    eng = engineer.Engineer()
    _corrida(eng, 3)
    s = snap(eng, 4, desgaste=9.0, kg=25.0, corrida=False)
    assert s["combustivel"] is None and s["janela_pit"] is None


def test_limite_do_usuario_refaz_previsao():
    pneu = engineer.prever_pneu({"desgaste": 40.0, "por_volta": 5.0, "volta": 10,
                                 "progresso": 0.5}, 60)
    assert pneu["voltas_ate_limite"] == 4.0
    assert pneu["volta_limite"] == 14
    assert engineer.prever_pneu({**pneu}, 42)["estado"] == "atencao"
    assert engineer.prever_pneu({**pneu}, 35)["estado"] == "fim"


# ------------------------------------------------------------ botoes

def test_udp_actions_bitmask():
    assert packets.udp_actions(0x00100000) == {1}
    assert packets.udp_actions(0x80000000 | 0x00200000 | 0x1) == {2, 12}


def test_botao_registra_so_na_borda():
    buttons._reset()
    s = listener.Session("x")
    listener._botoes(s, 0x00100000)        # aperta 1
    listener._botoes(s, 0x00100000 | 0x00200000)  # segura 1, aperta 2
    listener._botoes(s, 0)                 # solta tudo
    listener._botoes(s, 0x00100000)        # aperta 1 de novo
    _seq, ev = buttons.desde(0)
    assert [e["acao"] for e in ev] == [1, 2, 1]
    assert buttons.contagem(1) == 2


def test_funcao_do_botao_e_pagina(conn):
    buttons._reset()
    nova(conn)
    assert career.funcao_do_botao(conn, 1) == "overlay"
    assert career.funcao_do_botao(conn, 2) == "pagina"
    assert career.funcao_do_botao(conn, 5) is None
    assert career.overlay(conn, {"ativo": False})["pagina"] == "corrida"
    buttons.registrar(2)
    assert career.overlay(conn, {"ativo": False})["pagina"] == "estrategia"
    buttons.registrar(2)
    assert career.overlay(conn, {"ativo": False})["pagina"] == "campeonato"
    career.set_settings(conn, {"botao_pagina": "0"})
    assert career.overlay(conn, {"ativo": False})["pagina"] == "corrida"
    with pytest.raises(ValueError):
        career.set_settings(conn, {"botao_overlay": "13"})
    with pytest.raises(ValueError):
        career.set_settings(conn, {"limite_pneu": "10"})


# ------------------------------------------------------------ briefing

def test_briefing_com_historico_e_vizinhos(conn):
    cid = nova(conn)
    gravar_sessao(conn, 0, "corrida", [2, 0, 3, 4, 5, 1])   # Austrália: P2
    career.sync(conn)
    b = career.briefing(conn, cid, {"ativo": False})
    assert b["etapa"]["round"] == 2 and b["etapa"]["track_id"] == 2
    assert b["clima"] is None and b["ao_vivo"] is False
    assert b["campeonato"]["pos"] == 2
    assert b["campeonato"]["frente"]["piloto"] == "Max Verstappen"
    assert b["campeonato"]["frente"]["diferenca"] == 7
    assert b["campeonato"]["atras"]["diferenca"] == -3
    assert len(b["desafios"]) == 3
    assert b["historico"] == []                             # nunca correu na China


def test_briefing_mostra_clima_quando_jogo_esta_na_pista(conn):
    cid = nova(conn)
    live = {"ativo": True, "track_id": 0, "sessao": "Treino 1",
            "previsao": [{"minutos": 5, "chuva": 40}], "dificuldade_ia": 90}
    b = career.briefing(conn, cid, live)
    assert b["ao_vivo"] is True
    assert b["clima"]["previsao"][0]["chuva"] == 40
    assert b["clima"]["dificuldade_ia"] == 90
    assert career.briefing(conn, cid, {**live, "track_id": 5})["clima"] is None


def test_briefing_historico_da_temporada_anterior(conn):
    cid = nova(conn)
    for rnd in range(1, 25):
        career.skip_round(conn, cid, rnd)
    novo = career.next_season(conn, cid)
    conn.execute("""INSERT INTO career_results (career_id, round, kind, position, grid,
                    points, dnf, source) VALUES (?, 1, 'corrida', 4, 6, 12, 0, 'manual')""",
                 (cid,))
    conn.commit()
    b = career.briefing(conn, novo, {"ativo": False})
    assert b["etapa"]["track_id"] == 0
    assert b["historico"] == [{"ano": 2025, "corrida": {
        "posicao": 4, "grid": 6, "dnf": False, "melhor_volta_ms": None}}]


# ------------------------------------------------------------ ponta a ponta

def test_simulador_gera_engenheiro_e_botao(tmp_path, monkeypatch):
    """Roda o listener de verdade e manda a corrida do simulador por UDP."""
    import json
    import types

    from racecontrol import simulate
    buttons._reset()
    conectar = db.connect
    monkeypatch.setattr(db, "connect", lambda *a, **k: conectar(tmp_path / "sim.db"))
    # simulador 5x mais rapido, mantendo os respiros pro socket nao estourar
    monkeypatch.setattr(simulate, "time",
                        types.SimpleNamespace(sleep=lambda s: time.sleep(s / 5)))

    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    sock.bind(("127.0.0.1", 0))
    porta = sock.getsockname()[1]
    sock.close()
    monkeypatch.setattr(simulate, "PORT", porta)

    retratos = []
    original = listener._maybe_write_live

    def espiar(c, session):
        session.last_live_write = 0.0          # grava sempre, sem esperar 1s
        original(c, session)
        row = c.execute("SELECT payload FROM live WHERE id = 1").fetchone()
        if row:
            retratos.append(json.loads(row["payload"]))
    monkeypatch.setattr(listener, "_maybe_write_live", espiar)

    threading.Thread(target=listener.run, daemon=True,
                     kwargs={"port": porta, "host": "127.0.0.1",
                             "verbose": False}).start()
    time.sleep(0.3)
    simulate.simular(stype=15, voltas=20)
    time.sleep(0.5)

    volta11 = [r["engenheiro"] for r in retratos if r.get("volta") == 11]
    assert volta11, "listener nao gravou a volta 11"
    e = volta11[-1]
    assert e["janela_pit"] == {"ideal": 8, "ultima": 12}
    assert e["pneu"]["por_volta"] == 4.0            # stint novo depois do pit
    assert e["combustivel"]["por_volta"] == pytest.approx(1.6, abs=0.001)
    # volta 11 a 35% (1500 m de 4309): 16,5 kg / 1,6 = 10,3 voltas pra 9,65
    assert e["combustivel"]["sobra_voltas"] == pytest.approx(0.66, abs=0.01)
    assert e["combustivel"]["estado"] == "ok"
    assert [x["acao"] for x in buttons.desde(0)[1]] == [2]
