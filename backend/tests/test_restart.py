"""Corrida reiniciada nao vira GP novo.

O jogo troca o session_uid a cada restart e manda SEND sem classificacao final.
O GP so conclui com a classificacao: bandeirada ou abandono do jogador."""

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from racecontrol import career, db, fimdesemana, listener, packets, simulate  # noqa: E402
from test_career import FDS_NORMAL, FDS_SPRINT, gravar_sessao, nova  # noqa: E402

AUSTRALIA, CHINA = 0, 2


@pytest.fixture()
def conn(tmp_path):
    c = db.connect(tmp_path / "t.db")
    career.init(c)
    return c


def tentativa(conn, track, categoria="corrida", stype=None, weekend="auto"):
    """Sessao reiniciada: capturada, mas sem classificacao final."""
    uid = gravar_sessao(conn, track, categoria, [0, 1, 2, 3, 4, 5], stype=stype,
                        weekend=weekend)
    conn.execute("DELETE FROM results WHERE session_uid = ?", (uid,))
    conn.commit()
    return uid


def gps(conn):
    return [(w["track_id"], [s["session_type"] for s in w["sessoes"]], w["reinicios"])
            for w in fimdesemana.visiveis(conn)]


# ------------------------------------------------------------ captura

def _pacote(conn, sessao, dados):
    listener._handle(conn, sessao, 1, packets.parse_header(dados), dados, False)


def test_send_do_restart_nao_conclui_e_a_classificacao_conclui(conn):
    reiniciada, valendo = listener.Session("1"), listener.Session("2")
    for s in (reiniciada, valendo):
        _pacote(conn, s, simulate.session_packet(0.0, 0, stype=15, voltas=20,
                                                 weekend=FDS_NORMAL))
        _pacote(conn, s, simulate.participants_packet(0.0, 1))
    _pacote(conn, reiniciada, simulate.event_packet(60.0, 2, "SEND", b""))
    _pacote(conn, valendo, simulate.classification_packet(
        1800.0, 2, list(range(len(simulate.GRID)))))
    _pacote(conn, valendo, simulate.event_packet(1801.0, 3, "SEND", b""))
    fim = {r["session_uid"]: r["finished_at"]
           for r in conn.execute("SELECT session_uid, finished_at FROM sessions")}
    assert fim["1"] is None and fim["2"] is not None
    assert len(gps(conn)) == 1 and gps(conn)[0][2] == 1


# ------------------------------------------------------------ lista de GPs

def test_restarts_ficam_num_gp_so(conn):
    gravar_sessao(conn, CHINA, "quali", [0, 1, 2, 3, 4, 5], stype=5)
    for _ in range(4):
        tentativa(conn, CHINA)
    boa = gravar_sessao(conn, CHINA, "corrida", [0, 1, 2, 3, 4, 5])
    assert gps(conn) == [(CHINA, [5, 15], 4)]
    assert fimdesemana.visiveis(conn)[0]["corrida"]["session_uid"] == boa


def test_corrida_em_andamento_aparece_como_nao_concluida(conn):
    tentativa(conn, CHINA)
    tentativa(conn, CHINA)
    w, = fimdesemana.visiveis(conn)
    assert w["corrida"] is None and w["reinicios"] == 1
    assert w["sessoes"][0]["situacao"] == "nao_concluida"


def test_restart_da_sprint_e_da_corrida_no_mesmo_fim_de_semana(conn):
    gravar_sessao(conn, CHINA, "quali", [0, 1, 2, 3, 4, 5], stype=10, weekend=FDS_SPRINT)
    tentativa(conn, CHINA, "sprint")
    gravar_sessao(conn, CHINA, "sprint", [0, 1, 2, 3, 4, 5])
    gravar_sessao(conn, CHINA, "quali", [0, 1, 2, 3, 4, 5], stype=5, weekend=FDS_SPRINT)
    tentativa(conn, CHINA, stype=16, weekend=FDS_SPRINT)
    gravar_sessao(conn, CHINA, "corrida", [0, 1, 2, 3, 4, 5], stype=16, weekend=FDS_SPRINT)
    assert gps(conn) == [(CHINA, [10, 15, 5, 16], 2)]


def test_corrida_completa_fecha_o_gp(conn):
    gravar_sessao(conn, CHINA, "corrida", [0, 1, 2, 3, 4, 5])
    gravar_sessao(conn, CHINA, "corrida", [0, 1, 2, 3, 4, 5])
    assert len(gps(conn)) == 2


def test_abandono_conta_e_restart_em_seguida_substitui(conn):
    a = gravar_sessao(conn, CHINA, "corrida", [1, 2, 3, 4, 5, 0], status={0: "abandonou"})
    assert fimdesemana.visiveis(conn)[0]["corrida"]["session_uid"] == a
    tentativa(conn, CHINA)
    assert fimdesemana.visiveis(conn)[0]["corrida"]["session_uid"] == a
    b = gravar_sessao(conn, CHINA, "corrida", [0, 1, 2, 3, 4, 5])
    w, = fimdesemana.visiveis(conn)
    assert w["corrida"]["session_uid"] == b and a in fimdesemana.reiniciadas(conn)


def test_abandono_nao_e_substituido_por_outro_fim_de_semana(conn):
    gravar_sessao(conn, CHINA, "corrida", [1, 2, 3, 4, 5, 0], status={0: "abandonou"})
    gravar_sessao(conn, CHINA, "quali", [0, 1, 2, 3, 4, 5], stype=5)
    gravar_sessao(conn, CHINA, "corrida", [0, 1, 2, 3, 4, 5])
    assert len(gps(conn)) == 2


# Sequencia real do banco do usuario (antes de a estrutura do fim de semana ser
# gravada). "." = reiniciada, sem classificacao; "C" = concluida; "A" = abandono.
REAL = """
Miami 1C 10C 11C 12C 15. 15. 15. 15C 16. 16. 16. 16. 16C
Montreal 15. 15. 15. 15. 15. 15C 16. 16.
Jeddah 15.
Montreal 16. 16. 16. 16C
Monaco 1C 2C 5C 15. 15C
Catalunya 1C 5C 6C 7C 15. 15. 15C
RedBull 5C 6C 7C 15. 15.
Catalunya 15A
RedBull 15. 15. 15. 15. 15. 15. 15. 15. 15. 15. 15. 15.
Melbourne 1. 2. 2C 3C 5. 5C 15. 15C
Xangai 1. 1C 10C 11C 15. 15C 5. 5C 16. 16. 16. 16C
"""


def test_sequencia_real_do_usuario(conn):
    pistas = {}
    for linha in REAL.split("\n"):
        if not linha:
            continue
        nome, *sessoes = linha.split()
        tid = pistas.setdefault(nome, len(pistas) + 1)
        for s in sessoes:
            tipo, fim = int(s[:-1]), s[-1]
            cat = "treino" if tipo < 5 else "quali" if tipo < 15 else "corrida"
            uid = gravar_sessao(conn, tid, "quali" if cat == "treino" else cat,
                                [0, 1, 2, 3, 4, 5], stype=tipo, weekend=None,
                                status={0: "nao terminou"} if fim == "A" else None)
            if fim == ".":
                conn.execute("DELETE FROM results WHERE session_uid = ?", (uid,))
    conn.commit()
    fimdesemana.corrigir_sprints_antigas(conn)
    nomes = {v: k for k, v in pistas.items()}
    assert [(nomes[t], tipos) for t, tipos, _n in gps(conn)] == [
        ("Miami", [1, 10, 11, 12, 15, 16]),
        ("Montreal", [15, 16]),
        ("Monaco", [1, 2, 5, 15]),
        ("Catalunya", [1, 5, 6, 7, 15]),
        ("RedBull", [5, 6, 7, 15]),
        ("Catalunya", [15]),                 # largou e abandonou: GP com abandono
        ("Melbourne", [1, 2, 3, 5, 15]),
        ("Xangai", [1, 10, 11, 15, 5, 16]),
    ]


# ------------------------------------------------------------ carreira

def test_carreira_ignora_restart_e_fecha_na_bandeirada(conn):
    cid = nova(conn)
    tentativa(conn, AUSTRALIA)
    tentativa(conn, AUSTRALIA)
    assert career.sync(conn) == [] and career.get(conn, cid)["current_round"] == 1
    gravar_sessao(conn, AUSTRALIA, "corrida", [0, 1, 2, 3, 4, 5])
    career.sync(conn)
    assert career.get(conn, cid)["current_round"] == 2


def test_classificacao_parcial_nao_fecha_a_etapa(conn):
    cid = nova(conn)
    uid = gravar_sessao(conn, AUSTRALIA, "corrida", [0, 1, 2, 3, 4, 5],
                        status={0: "ativo"})
    conn.execute("UPDATE results SET num_laps = 7 WHERE session_uid = ?", (uid,))
    career.sync(conn)
    assert career.get(conn, cid)["current_round"] == 1
    conn.execute("UPDATE results SET num_laps = 20 WHERE session_uid = ?", (uid,))
    career.sync(conn)
    assert career.get(conn, cid)["current_round"] == 2


@pytest.mark.parametrize("livre", [False, True])
def test_abandono_fecha_e_restart_troca_o_resultado(conn, livre):
    cid = nova(conn)
    conn.execute("UPDATE careers SET calendario_livre = ? WHERE id = ?", (int(livre), cid))
    if livre:
        conn.execute("DELETE FROM career_rounds WHERE career_id = ? AND round > 1", (cid,))
    gravar_sessao(conn, AUSTRALIA, "corrida", [1, 2, 3, 4, 5, 0],
                  status={0: "abandonou"})
    career.sync(conn)
    c = career.get(conn, cid)
    assert c["current_round"] == 2 and c["stats"]["pontos"] == 0
    tentativa(conn, AUSTRALIA)
    gravar_sessao(conn, AUSTRALIA, "corrida", [0, 1, 2, 3, 4, 5])
    eventos = career.sync(conn)
    assert {"tipo": "corrida_reiniciada", "round": 1} in eventos
    c = career.get(conn, cid)
    assert c["current_round"] == 2 and c["stats"]["pontos"] == 25
    feitas = [r for r in career.calendar(conn, cid) if r["status"] == "done"]
    assert len(feitas) == 1 and feitas[0]["results"]["corrida"]["dnf"] == 0
    tabela = {p["piloto"]: p["pontos"] for p in career.standings(conn, cid)["pilotos"]}
    assert tabela["Max Verstappen"] == 15                # P3, uma corrida so
    n = conn.execute("SELECT COUNT(*) FROM career_press WHERE career_id = ? AND "
                     "round = 1", (cid,)).fetchone()[0]
    assert n == 1


def test_corrida_da_china_ignorada_volta_pra_etapa_reaberta(conn):
    """A sprint fechou a etapa por engano, a corrida chegou depois e foi
    ignorada; o reparo reabriu a etapa mas a corrida ficou de fora."""
    cid = career.create(conn, "Jogador", 27, 3, 2025)
    career.skip_round(conn, cid, 1)
    gravar_sessao(conn, CHINA, "sprint", [2, 3, 4, 5, 1, 0])
    career.sync(conn)
    q = gravar_sessao(conn, CHINA, "quali", [0, 2, 3, 4, 5, 1], stype=5, weekend=None)
    r = gravar_sessao(conn, CHINA, "corrida", [2, 0, 3, 4, 5, 1], stype=16, weekend=None)
    for i, uid in enumerate((q, r), start=2):
        conn.execute("UPDATE sessions SET started_at = datetime('now', ?) WHERE "
                     "session_uid = ?", (f"+{i} minutes", uid))
        conn.execute("INSERT INTO career_sessions (career_id, session_uid, round, "
                     "categoria) VALUES (?, ?, NULL, 'x')", (cid, uid))
    outra = career.create(conn, "Outro", 27, 3, 2025)     # a ativa agora e outra
    conn.commit()
    career.init(conn)
    c = career.get(conn, cid)
    assert c["current_round"] == 3 and c["stats"]["pontos"] == 3 + 18
    assert career.get(conn, outra)["current_round"] == 1
    career.init(conn)
    assert career.get(conn, cid)["stats"]["pontos"] == 3 + 18


def test_abrir_o_app_nao_deixa_o_banco_travado(tmp_path):
    """Transacao aberta no arranque trava a captura, que escreve por outra conexao."""
    c = db.connect(tmp_path / "t.db")
    career.init(c)
    assert not c.in_transaction
