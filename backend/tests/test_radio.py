"""Radio do engenheiro: quando fala, e que sem clipe fica calado."""

import copy
import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from racecontrol import importar_crewchief as imp, radio  # noqa: E402
from test_career import conn, gravar_sessao  # noqa: E402,F401

CARRO = {"grid_pos": 0, "status": "ativo", "pit": 0, "punicao_s": 0, "melhor_volta_ms": 0,
         "ultima_volta_ms": 0, "gap_lider_ms": 0, "gap_frente_ms": 0, "drs_liberado": False,
         "bandeira": 0, "dano_asa": 0, "dano_traseira": 0, "dano_piso": 0, "dano_cambio": 0,
         "drs_falha": False, "ers_falha": False, "pneu_desgaste": 0, "bateria_pct": 80}


def retrato(*ordem, volta=5, **extra):
    return {"ativo": True, "session_uid": "s", "player_idx": 0, "categoria": "corrida",
            "volta": volta, "total_voltas": 20, "clima_atual": 0, "safety_car": "",
            "previsao": [], "evento_voz": None, "engenheiro": None,
            "torre": [{**CARRO, "idx": i, "pos": p, "piloto": f"Piloto {i}"}
                      for p, i in enumerate(ordem, start=1)], **extra}


def falas(antes, depois):
    a = radio.Analista()
    a.analisar(antes)
    return [partes for partes, _u in a.analisar(depois)]


def muda(d, idx, **campos):
    d = copy.deepcopy(d)
    next(c for c in d["torre"] if c["idx"] == idx).update(campos)
    return d


def test_fala_so_quando_muda():
    assert falas(retrato(1, 0, 2), retrato(1, 0, 2)) == []
    assert falas(retrato(1, 2, 0), retrato(1, 0, 2)) == [[("frase", "ultrapassando")]]


def test_dano_so_do_proprio_carro_e_uma_vez():
    base = retrato(1, 0, 2)
    assert falas(base, muda(base, 1, dano_asa=90)) == []
    a = radio.Analista()
    a.analisar(base)
    ruim = muda(base, 0, dano_asa=90)
    assert a.analisar(ruim) == [([("frase", "dano_asa")], False)]
    assert a.analisar(ruim) == []


def test_combustivel_usa_a_conta_do_engenheiro():
    base = retrato(1, 0, 2)
    falta = {**base, "engenheiro": {"combustivel": {"estado": "falta"}}}
    assert falas(base, falta) == [[("frase", "combustivel_baixo")]]


def test_gap_no_fim_da_volta():
    d = muda(retrato(1, 0, 2, volta=6), 0, gap_frente_ms=2300)
    assert [("frase", "gap_frente_intro"), ("num", 2.3)] in falas(retrato(1, 0, 2), d)


def test_restart_nao_anuncia_fim_de_corrida(conn):
    conn.execute("INSERT INTO sessions (session_uid, player_idx) VALUES ('r', 0)")
    assert radio.fala_do_resultado(conn, "r") is None
    uid = gravar_sessao(conn, 0, "corrida", [2, 0, 3, 4, 5, 1])
    assert radio.fala_do_resultado(conn, uid) == "podio"


@pytest.fixture
def pack(tmp_path, monkeypatch):
    """Pasta Sounds de mentira, com a estrutura do CrewChief."""
    sounds = tmp_path / "Sounds"
    for rel in ("voice/radio_check", "voice/timings/gap_in_front_is_now", "voice/numbers/2point3",
                "voice/numbers/seconds", "voice/opponents/has_just_retired"):
        (sounds / rel).mkdir(parents=True)
        (sounds / rel / "1.wav").write_bytes(b"RIFF")
    (sounds / "driver_names").mkdir()
    (sounds / "driver_names" / "norris.wav").write_bytes(b"RIFF")
    dest = tmp_path / "audio"
    monkeypatch.setattr(imp, "DEST", dest)
    return sounds, dest


def test_importa_e_resolve_frases_completas(pack):
    sounds, dest = pack
    r = imp.importar(str(sounds))
    assert (r["frases"], r["nomes"]) == (4, 1)      # abandono e rival_abandonou usam a mesma pasta
    i = radio.ler_indice(dest)
    gap = radio.resolver([("frase", "gap_frente_intro"), ("num", 2.3)], i, dest)
    assert [p.name for p in gap] == ["gap_frente_intro_1.wav", "2_p3.wav", "seconds.wav"]
    assert radio.resolver([("nome", "Lando Norris"), ("frase", "abandono")], i, dest)


def test_sem_clipe_fica_calado(pack):
    sounds, dest = pack
    imp.importar(str(sounds))
    r = radio.Radio(tocar=None, pasta=dest)
    assert not r.falar([("frase", "vitoria")])                                    # sem a frase
    assert not r.falar([("nome", "Piloto De Mod"), ("frase", "abandono")])         # sem o nome
    assert not r.falar([("frase", "gap_frente_intro"), ("num", 2.9)])              # sem o numero
    assert r.proxima() is None


def test_reimportar_nao_apaga_wav_gravado_a_mao(pack):
    sounds, dest = pack
    imp.importar(str(sounds))
    (dest / "meu.wav").write_bytes(b"x")
    imp.importar(str(sounds))
    assert (dest / "meu.wav").exists()
    with pytest.raises(FileNotFoundError):
        imp.importar(str(dest))
    assert json.loads((dest / "crewchief_index.json").read_text())["frases"]


def test_urgente_fura_a_fila_e_aviso_velho_cai(pack, monkeypatch):
    sounds, dest = pack
    imp.importar(str(sounds))
    r = radio.Radio(tocar=None, pasta=dest)
    r.falar([("frase", "abandono")])
    r.falar([("frase", "radio_ativo")], True)
    assert r.proxima()[0].name.startswith("radio_ativo")
    agora = radio.time.monotonic()
    monkeypatch.setattr(radio.time, "monotonic", lambda: agora + 60)
    assert r.proxima() is None
