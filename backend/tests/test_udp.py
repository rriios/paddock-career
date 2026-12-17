"""Formato UDP 2026 (F1 25 com o 2026 Season Pack), compatibilidade com o 2025
e convivencia com outros programas de telemetria (porta exclusiva + repasse)."""

import socket
import struct
import sys
import threading
import time
import types
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from racecontrol import appendix as ap  # noqa: E402
from racecontrol import career, db, listener, packets, simulate, system  # noqa: E402
from test_career import conn  # noqa: E402,F401

# tamanhos oficiais do PDF "Data Output from F1 25 2026 Season Pack"
TAMANHOS_2026 = {
    "session": 926, "participants": 1470, "lap_data": 1399, "motion": 1325,
    "car_status": 1445, "car_damage": 1133, "lap_positions": 1231,
    "classification": 1134, "session_history": 1460,
}
# tamanhos oficiais do formato 2025
TAMANHOS_2025 = {
    "session": 753, "participants": 1284, "lap_data": 1285, "motion": 1349,
    "car_status": 1239, "car_damage": 1041, "lap_positions": 1131,
    "classification": 1042, "session_history": 1460,
}


@pytest.fixture
def formato(request, monkeypatch):
    monkeypatch.setattr(simulate, "FORMATO", request.param)
    return request.param


def _pacotes():
    s = simulate
    return {
        "session": s.session_packet(0, 0),
        "participants": s.participants_packet(0, 0),
        "lap_data": s.lap_data_packet(0, 0, 1, [1, 2, 3]),
        "motion": s.motion_packet(0, 0, 0.1),
        "car_status": s.car_status_packet(0, 0, 3),
        "car_damage": s.car_damage_packet(0, 0, 3),
        "lap_positions": s.lap_positions_packet(0, 0, [[1, 2, 3]]),
        "classification": s.classification_packet(0, 0, list(range(len(s.GRID)))),
        "session_history": s.session_history_packet(0, 0, 0, 2),
    }


@pytest.mark.parametrize("formato,tamanhos", [(2025, TAMANHOS_2025),
                                              (2026, TAMANHOS_2026)],
                         indirect=["formato"])
def test_simulador_gera_tamanhos_oficiais(formato, tamanhos):
    assert {k: len(v) for k, v in _pacotes().items()} == tamanhos


@pytest.mark.parametrize("formato", [2025, 2026], indirect=True)
def test_parsers_leem_os_dois_formatos(formato):
    p = _pacotes()
    carros = 24 if formato == 2026 else 22

    parts = packets.parse_participants(p["participants"])
    assert [x.driver_id for x in parts] == [d for _i, d, _t in simulate.GRID]
    # equipe chega com o id do formato, mas o nome tem que ser o mesmo
    assert [ap.TEAMS[x.team_id] for x in parts[:3]] == \
        ["Red Bull Racing", "McLaren", "Ferrari"]

    laps = packets.parse_lap_data(p["lap_data"])
    assert len(laps) == carros
    assert [l.car_position for l in laps[:4]] == [1, 2, 3, 0]

    st = packets.parse_car_status(p["car_status"])
    assert len(st) == carros
    assert st[0].fuel_in_tank == pytest.approx(32.5 - 3 * 1.6)
    assert st[0].ers_store_energy == 4_000_000.0
    assert (st[0].visual_tyre, st[0].tyre_age_laps) == (17, 3)

    assert len(packets.parse_motion_xz(p["motion"])) == carros
    assert len(packets.parse_car_damage(p["car_damage"])) == carros
    _ini, grade = packets.parse_lap_positions(p["lap_positions"])
    assert grade[0][:4] == [1, 2, 3, 0] and len(grade[0]) == carros
    assert len(packets.parse_final_classification(p["classification"])) == \
        len(simulate.GRID)
    s = packets.parse_session(p["session"])
    assert (s.ai_difficulty, s.pit_ideal_lap, s.pit_latest_lap) == (85, 8, 12)
    assert len(s.forecasts) == 5


def test_participantes_2026_lidos_como_2025_saem_errados(monkeypatch):
    """Prova do bug que o usuario via: layout 2025 em pacote 2026 desalinha."""
    monkeypatch.setattr(simulate, "FORMATO", 2026)
    data = bytearray(simulate.participants_packet(0, 0))
    data[0:2] = struct.pack("<H", 2025)     # finge que e 2025
    errados = packets.parse_participants(bytes(data))
    assert [x.driver_id for x in errados] != [d for _i, d, _t in simulate.GRID]


def test_colisao_2026_traz_severidade(monkeypatch):
    monkeypatch.setattr(simulate, "FORMATO", 2026)
    code, d = packets.parse_event(
        simulate.event_packet(0, 0, "COLL", struct.pack("<BBB", 4, 6, 2)))
    assert (code, d) == ("COLL", {"vehicle1_idx": 4, "vehicle2_idx": 6, "severity": 2})


def test_appendix_2026():
    assert ap.TEAMS[485] == "Audi" and ap.TEAMS[486] == "Cadillac"
    assert ap.TEAMS[229] == "Audi"            # mesmo time no formato 2025
    assert ap.TRACKS[42] == "Madrid"
    assert ap.DRIVERS[188] == "Arvid Lindblad"


def test_madring_liga_com_id_novo_e_com_etapa_antiga():
    assert career._pista_bate({"track_id": 42}, 42, False)
    assert career._pista_bate({"track_id": None}, 42, False)   # carreira antiga
    assert not career._pista_bate({"track_id": None}, 7, False)


# ------------------------------------------------------------ porta e repasse

def _porta_livre() -> int:
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    s.bind(("127.0.0.1", 0))
    porta = s.getsockname()[1]
    s.close()
    return porta


def test_porta_ocupada_da_erro_claro():
    outro = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    outro.bind(("127.0.0.1", 0))
    porta = outro.getsockname()[1]
    try:
        with pytest.raises(listener.PortaOcupada, match=str(porta)):
            listener.abrir_socket("127.0.0.1", porta)
    finally:
        outro.close()


def test_parse_destinos():
    assert listener.parse_destinos("20778, 192.168.0.5:20779;20778") == \
        [("127.0.0.1", 20778), ("192.168.0.5", 20779)]
    assert listener.parse_destinos("") == []
    with pytest.raises(ValueError):
        listener.parse_destinos("abc")
    with pytest.raises(ValueError):
        listener.parse_destinos("20777", 20777)       # loop no proprio Paddock


def test_settings_validam_porta_e_repasse(conn):
    with pytest.raises(ValueError):
        career.set_settings(conn, {"udp_porta": "80"})
    with pytest.raises(ValueError):
        career.set_settings(conn, {"udp_repassar": "20777"})   # = porta do app
    career.set_settings(conn, {"udp_repassar": "20778, 20779"})
    assert career.get_settings(conn)["udp_repassar"] == "20778, 20779"


def _rodar(tmp_path, monkeypatch, porta, repasse=None):
    conectar = db.connect
    monkeypatch.setattr(db, "connect", lambda *a, **k: conectar(tmp_path / "t.db"))
    t = threading.Thread(target=listener.run, daemon=True,
                         kwargs={"port": porta, "host": "127.0.0.1",
                                 "verbose": False, "repasse": repasse})
    t.start()
    for _ in range(50):
        if listener.estado["escutando"] and listener.estado["porta"] == porta:
            break
        time.sleep(0.02)
    return t


def test_repasse_copia_cada_pacote_e_reinicio_solta_a_porta(tmp_path, monkeypatch):
    destino = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    destino.bind(("127.0.0.1", 0))
    destino.settimeout(2)
    porta = _porta_livre()
    t = _rodar(tmp_path, monkeypatch, porta, [destino.getsockname()])

    monkeypatch.setattr(simulate, "FORMATO", 2026)
    enviado = simulate.participants_packet(0, 0)
    tx = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    tx.sendto(enviado, ("127.0.0.1", porta))
    recebido, _ = destino.recvfrom(4096)
    assert recebido == enviado                     # copia byte a byte
    assert listener.estado["formato"] == 2026 and listener.estado["formato_ok"]

    listener.reiniciar()
    t.join(3)
    assert not t.is_alive() and not listener.estado["escutando"]
    listener.abrir_socket("127.0.0.1", porta).close()   # porta foi liberada
    destino.close()
    tx.close()


def test_formato_desconhecido_e_ignorado(tmp_path, monkeypatch):
    porta = _porta_livre()
    t = _rodar(tmp_path, monkeypatch, porta)
    monkeypatch.setattr(simulate, "FORMATO", 2025)
    data = bytearray(simulate.participants_packet(0, 0))
    data[0:2] = struct.pack("<H", 2024)
    tx = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    tx.sendto(bytes(data), ("127.0.0.1", porta))
    time.sleep(0.3)
    assert listener.estado["formato"] == 2024
    assert listener.estado["formato_ok"] is False
    c = db.connect()
    assert c.execute("SELECT COUNT(*) FROM drivers").fetchone()[0] == 0
    listener.reiniciar()
    t.join(3)
    tx.close()


def test_corrida_2026_ponta_a_ponta(tmp_path, monkeypatch):
    """Corrida inteira no formato 2026: nomes, equipes e resultado certos."""
    monkeypatch.setattr(simulate, "FORMATO", 2026)
    monkeypatch.setattr(simulate, "time",
                        types.SimpleNamespace(sleep=lambda s: time.sleep(s / 5)))
    porta = _porta_livre()
    monkeypatch.setattr(simulate, "PORT", porta)
    t = _rodar(tmp_path, monkeypatch, porta)
    simulate.simular(stype=15, voltas=4)
    time.sleep(0.5)

    c = db.connect()
    equipes = {r["vehicle_idx"]: r["team_name"]
               for r in c.execute("SELECT vehicle_idx, team_name FROM drivers")}
    assert equipes[0] == "Red Bull Racing" and equipes[9] == "Alpine"
    assert equipes[8] == "Aston Martin"
    res = c.execute("SELECT COUNT(*) FROM results").fetchone()[0]
    assert res == len(simulate.GRID)
    assert c.execute("SELECT COUNT(*) FROM lap_positions").fetchone()[0] > 0
    listener.reiniciar()
    t.join(3)


# ------------------------------------------------------------ config do jogo

def test_config_do_jogo_aceita_2025_e_2026_e_corrige_o_resto():
    base = {"enabled": "true", "broadcast": "false", "ip": "127.0.0.1",
            "port": "20777", "sendRate": "20"}
    assert system._ajustes(base | {"format": "2026"}, 20777) == {}
    assert system._ajustes(base | {"format": "2025"}, 20777) == {}
    assert system._ajustes(base | {"format": "2024"}, 20777) == \
        {"format": ("2024", "2025")}


# ------------------------------------------------------------ porta compartilhada

def test_compartilhar_deixa_dois_programas_na_mesma_porta():
    outro = listener.abrir_socket("127.0.0.1", 0, compartilhar=True)   # "SimHub"
    porta = outro.getsockname()[1]
    try:
        nosso = listener.abrir_socket("127.0.0.1", porta, compartilhar=True)
        nosso.close()
        # sem compartilhar continua recusando com erro claro
        with pytest.raises(listener.PortaOcupada):
            listener.abrir_socket("127.0.0.1", porta)
    finally:
        outro.close()


def test_compartilhar_nao_fura_porta_exclusiva():
    exclusivo = listener.abrir_socket("127.0.0.1", 0)
    porta = exclusivo.getsockname()[1]
    try:
        with pytest.raises(listener.PortaOcupada):
            listener.abrir_socket("127.0.0.1", porta, compartilhar=True)
    finally:
        exclusivo.close()


def test_mensagem_de_porta_ocupada_nomeia_o_programa_e_as_saidas():
    m = listener.mensagem_porta_ocupada(20777, "SimHubWPF.exe", False)
    assert "SimHubWPF.exe" in m and "Repassar para" in m and "Compartilhar porta" in m
    assert "Broadcast" in m
    sem_nome = listener.mensagem_porta_ocupada(20777, None, True)
    assert "SimHub" in sem_nome and "exclusivo" in sem_nome


def test_settings_compartilhar(conn):
    assert career.get_settings(conn)["udp_compartilhar"] == "0"
    career.set_settings(conn, {"udp_compartilhar": "1"})
    assert career.get_settings(conn)["udp_compartilhar"] == "1"
    with pytest.raises(ValueError):
        career.set_settings(conn, {"udp_compartilhar": "sim"})


def test_config_do_jogo_em_broadcast_quando_compartilha():
    attrs = {"enabled": "true", "broadcast": "false", "ip": "192.168.0.9",
             "port": "20777", "sendRate": "20", "format": "2026"}
    assert system._ajustes(attrs, 20777, broadcast=True) == \
        {"broadcast": ("false", "true")}          # IP nao importa em broadcast
    assert system._ajustes(attrs, 20777) == \
        {"ip": ("192.168.0.9", "127.0.0.1")}
