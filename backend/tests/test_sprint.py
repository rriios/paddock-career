"""Fim de semana com sprint e classificacao completa lancada a mao.

O F1 25 nao tem um tipo de sessao "Sprint": a sprint chega como 15 ("Race") e
a corrida principal como 16 ("Race 2"). Quem separa e a estrutura do fim de
semana (m_weekendStructure) do pacote Session."""

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from racecontrol import appendix as ap  # noqa: E402
from racecontrol import career, db, packets, simulate  # noqa: E402
from test_career import FDS_SPRINT, gravar_sessao  # noqa: E402

CHINA = 2


@pytest.fixture()
def conn(tmp_path):
    c = db.connect(tmp_path / "t.db")
    career.init(c)
    return c


def nova_na_china(conn):
    cid = career.create(conn, "Jogador", 27, 3, 2025)
    career.skip_round(conn, cid, 1)       # etapa 2 = China, com sprint
    return cid


# ------------------------------------------------------------ pacote e regra

def test_pacote_session_traz_estrutura_do_fim_de_semana():
    for formato in (2025, 2026):
        simulate.FORMATO = formato
        p = simulate.session_packet(0.0, 0, stype=15, voltas=10, weekend=FDS_SPRINT)
        assert packets.parse_session(p).weekend == FDS_SPRINT
    simulate.FORMATO = 2026


def test_regra_da_sprint():
    assert ap.categoria(15, FDS_SPRINT) == "sprint"
    assert ap.categoria(16, FDS_SPRINT) == "corrida"
    assert ap.categoria(15, [1, 2, 3, 5, 6, 7, 15]) == "corrida"
    assert ap.categoria(15) == "corrida"          # sem estrutura: corrida
    assert ap.categoria(16) == "corrida"          # "Race 2" nunca foi sprint
    assert ap.rotulo_sessao(15, FDS_SPRINT) == "Sprint"


# ------------------------------------------------------------ captura

def test_fim_de_semana_com_sprint_completo(conn):
    cid = nova_na_china(conn)
    gravar_sessao(conn, CHINA, "quali", [2, 3, 0, 4, 5, 1], stype=10, weekend=FDS_SPRINT)
    gravar_sessao(conn, CHINA, "sprint", [2, 3, 4, 5, 1, 0])          # jogador P6
    career.sync(conn)
    c = career.get(conn, cid)
    assert c["current_round"] == 2                                     # sprint nao fecha
    res = career.calendar(conn, cid)[1]["results"]
    assert res["sprint"]["points"] == 3
    assert "shootout" in res and "quali" not in res                    # shootout nao e a quali

    gravar_sessao(conn, CHINA, "quali", [0, 2, 3, 4, 5, 1], stype=5, weekend=FDS_SPRINT)
    gravar_sessao(conn, CHINA, "corrida", [0, 2, 3, 4, 5, 1], stype=16, weekend=FDS_SPRINT)
    career.sync(conn)
    c = career.get(conn, cid)
    assert c["current_round"] == 3                                     # corrida fecha
    assert c["stats"]["pontos"] == 3 + 25
    assert c["stats"]["poles"] == 1
    tabela = {p["piloto"]: p["pontos"] for p in career.standings(conn, cid)["pilotos"]}
    assert tabela["Max Verstappen"] == 8 + 18                          # sprint + corrida


def test_sprint_reiniciada_conta_uma_vez(conn):
    cid = nova_na_china(conn)
    gravar_sessao(conn, CHINA, "sprint", [2, 3, 4, 5, 1, 0])
    gravar_sessao(conn, CHINA, "sprint", [3, 2, 4, 5, 1, 0])
    career.sync(conn)
    tabela = {p["piloto"]: p["pontos"] for p in career.standings(conn, cid)["pilotos"]}
    assert tabela["Lando Norris"] == 8 and tabela["Max Verstappen"] == 7


def test_sessao_antiga_sem_estrutura_depois_do_shootout_e_sprint(conn):
    cid = nova_na_china(conn)
    gravar_sessao(conn, CHINA, "quali", [2, 3, 0, 4, 5, 1], stype=11, weekend=None)
    gravar_sessao(conn, CHINA, "corrida", [2, 3, 4, 5, 1, 0], stype=15, weekend=None)
    career.sync(conn)
    assert career.get(conn, cid)["current_round"] == 2
    assert "sprint" in career.calendar(conn, cid)[1]["results"]


def _caso_do_usuario(conn):
    """Como ficou no banco do Rodrigo: shootout ligado como quali e a sprint
    (tipo 15, sem estrutura) ligada como corrida, fechando a etapa."""
    cid = nova_na_china(conn)
    q = gravar_sessao(conn, CHINA, "quali", [2, 3, 0, 4, 5, 1], stype=11, weekend=None)
    s = gravar_sessao(conn, CHINA, "corrida", [2, 3, 4, 5, 1, 0], stype=15, weekend=None)
    for uid, cat in ((q, "quali"), (s, "corrida")):
        conn.execute("INSERT INTO career_sessions (career_id, session_uid, round, "
                     "categoria) VALUES (?, ?, 2, ?)", (cid, uid, cat))
        career._gravar_resultado(conn, cid, 2, cat, uid)
    conn.execute("UPDATE career_results SET kind = 'quali' WHERE kind = 'shootout'")
    career._fechar_etapa(conn, cid, 2, {"position": 6, "grid": 3, "dnf": 0,
                                        "fastest_lap": 0, "num_penalties": 0,
                                        "teammate_pos": 5}, s)
    assert career.get(conn, cid)["current_round"] == 3
    return cid


def test_reparo_reabre_a_etapa_com_a_sprint(conn):
    cid = _caso_do_usuario(conn)
    assert career.get(conn, cid)["stats"]["pontos"] == 8               # P6 com tabela da corrida
    career.init(conn)                                                   # app atualizado abre
    c = career.get(conn, cid)
    assert c["current_round"] == 2
    res = career.calendar(conn, cid)[1]["results"]
    assert set(res) == {"sprint", "shootout"}
    assert res["sprint"]["points"] == 3 and c["stats"]["pontos"] == 3
    assert career.calendar(conn, cid)[1]["status"] == "pending"
    assert not career.challenges(conn, cid, 3)
    assert all(d["status"] == "pending" for d in career.challenges(conn, cid, 2))
    # a corrida principal chega depois e fecha a etapa
    gravar_sessao(conn, CHINA, "corrida", [0, 2, 3, 4, 5, 1], stype=16, weekend=FDS_SPRINT)
    career.sync(conn)
    c = career.get(conn, cid)
    assert c["current_round"] == 3 and c["stats"]["pontos"] == 28
    career.init(conn)                                                   # reparo e idempotente
    assert career.get(conn, cid)["stats"]["pontos"] == 28


# ------------------------------------------------------------ lancamento manual

def test_grid_em_branco_traz_todos_os_pilotos(conn):
    cid = nova_na_china(conn)
    cl = career.classificacao(conn, cid, 2, "corrida")
    assert cl["origem"] == "grid" and cl["linhas"][0]["jogador"]
    assert len(cl["linhas"]) >= 20


def _linhas(nomes, jogador="Jogador"):
    return [{"piloto": n, "equipe": "Williams" if n in ("Jogador", "Alexander Albon")
             else "Outra " + n, "largada": i, "dnf": False, "jogador": n == jogador}
            for i, n in enumerate(nomes, start=1)]


def test_sprint_e_corrida_lancadas_com_grid_inteiro(conn):
    cid = nova_na_china(conn)
    ordem = ["Max Verstappen", "Jogador", "Lando Norris", "Alexander Albon"]
    ev = career.salvar_classificacao(conn, cid, 2, "sprint", {"linhas": _linhas(ordem)})
    assert ev[0]["tipo"] == "sprint_lancada"
    assert career.get(conn, cid)["current_round"] == 2
    ordem = ["Jogador", "Lando Norris", "Max Verstappen", "Alexander Albon"]
    linhas = _linhas(ordem)
    linhas[3]["dnf"] = True
    career.salvar_classificacao(conn, cid, 2, "corrida", {"linhas": linhas,
                                                         "volta_rapida": True})
    c = career.get(conn, cid)
    assert c["current_round"] == 3
    assert c["stats"]["pontos"] == 7 + 25 and c["stats"]["voltas_rapidas"] == 1
    tabela = {p["piloto"]: p["pontos"] for p in career.standings(conn, cid)["pilotos"]}
    assert tabela["Max Verstappen"] == 8 + 15
    assert tabela["Alexander Albon"] == 5           # sprint P4; abandonou a corrida
    eu = career.calendar(conn, cid)[1]["results"]["corrida"]
    assert eu["grid"] == 1 and eu["teammate_pos"] == 4 and eu["source"] == "manual"


def test_editar_etapa_ja_corrida_por_telemetria(conn):
    cid = nova_na_china(conn)
    gravar_sessao(conn, CHINA, "corrida", [2, 0, 3, 4, 5, 1], weekend=[1, 5, 15])
    career.sync(conn)
    cl = career.classificacao(conn, cid, 2, "corrida")
    assert cl["origem"] == "telemetria" and cl["linhas"][1]["jogador"]
    linhas = cl["linhas"]
    linhas[0], linhas[1] = linhas[1], linhas[0]       # punicao tirou a vitoria do Max
    career.salvar_classificacao(conn, cid, 2, "corrida", {"linhas": linhas})
    c = career.get(conn, cid)
    assert c["current_round"] == 3 and c["stats"]["vitorias"] == 1
    tabela = {p["piloto"]: p["pontos"] for p in career.standings(conn, cid)["pilotos"]}
    assert tabela["Max Verstappen"] == 18 and tabela["Jogador"] == 25
    assert career.classificacao(conn, cid, 2, "corrida")["origem"] == "manual"


def test_validacoes(conn):
    cid = nova_na_china(conn)
    with pytest.raises(ValueError):
        career.salvar_classificacao(conn, cid, 2, "corrida",
                                    {"linhas": _linhas(["A", "B"], jogador="X")})
    dup = _linhas(["Jogador", "B"])
    dup[1]["largada"] = 1
    with pytest.raises(ValueError):
        career.salvar_classificacao(conn, cid, 2, "corrida", {"linhas": dup})
    with pytest.raises(ValueError):                    # etapa futura
        career.salvar_classificacao(conn, cid, 5, "corrida",
                                    {"linhas": _linhas(["Jogador", "B"])})


def test_corrida_sem_resultado_parte_dos_pilotos_da_sprint(conn):
    cid = nova_na_china(conn)
    gravar_sessao(conn, CHINA, "sprint", [2, 3, 4, 5, 1, 0])
    career.sync(conn)
    cl = career.classificacao(conn, cid, 2, "corrida")
    assert cl["origem"] == "grid" and len(cl["linhas"]) == 6
    assert cl["linhas"][0]["piloto"] == "Max Verstappen"
    assert all(l["largada"] is None for l in cl["linhas"])
