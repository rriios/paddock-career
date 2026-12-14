"""Coletiva de imprensa, redes sociais e hall da fama."""

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from racecontrol import career, coletiva, db, halldafama, news, social  # noqa: E402
from test_news import GRID, PADRAO, PISTAS_2025, corrida, _proxima, _fechar_temporada  # noqa: E402,F401


@pytest.fixture()
def conn(tmp_path):
    c = db.connect(tmp_path / "t.db")
    career.init(c)
    return c


VENCE = [0] + [i for i in PADRAO if i != 0]


def test_coletiva_nasce_com_a_corrida(conn):
    cid = career.create(conn, "Jogador", 27, 3, 2025)
    assert coletiva.pendente(conn, cid) is None
    eventos = corrida(conn, 0, VENCE)
    assert any(e["tipo"] == "coletiva" for e in eventos)
    p = coletiva.pendente(conn, cid)
    assert p["gp_name"] == "GP da Austrália"
    assert 1 <= len(p["perguntas"]) <= coletiva.MAX_PERGUNTAS
    primeira = p["perguntas"][0]
    assert primeira["tema"] == "vitoria"
    assert "Vitória no GP da Austrália" in primeira["pergunta"]
    assert [o["tom"] for o in primeira["opcoes"]] == list(coletiva.TONS)
    # o efeito (reputacao/fas) nao vai pra tela antes de responder
    assert "rep" not in primeira["opcoes"][0]
    # companheiro vem da telemetria
    temas = {q["tema"] for q in p["perguntas"]}
    if "companheiro" in temas:
        q = next(q for q in p["perguntas"] if q["tema"] == "companheiro")
        assert "Alexander Albon" in q["pergunta"]
    assert career.overlay(conn, {})["coletiva_pendente"]["id"] == p["id"]


def test_responder_mexe_em_reputacao_noticias_e_redes(conn):
    cid = career.create(conn, "Jogador", 27, 3, 2025)
    corrida(conn, 0, VENCE)
    p = coletiva.pendente(conn, cid)
    seg_antes = social.seguidores(conn, cid)
    for q in p["perguntas"]:
        p = coletiva.responder(conn, cid, p["id"], q["id"], 2)   # tudo polemico
    assert p["status"] == "respondida"
    assert coletiva.pendente(conn, cid) is None
    assert coletiva.ajuste_reputacao(conn, cid) < 0
    m = [n["manchete"] for n in news.listar(conn, cid)["noticias"]]
    assert "Jogador manda recado ao grid após vencer no GP da Austrália" in m
    posts = social.listar(conn, cid)["posts"]
    assert any(x["origem"] == "coletiva" for x in posts)
    assert social.seguidores(conn, cid) > seg_antes
    with pytest.raises(ValueError):
        coletiva.responder(conn, cid, p["id"], p["perguntas"][0]["id"], 0)


def test_diplomatico_sobe_reputacao(conn):
    cid = career.create(conn, "Jogador", 27, 3, 2025)
    corrida(conn, 0, PADRAO)
    p = coletiva.pendente(conn, cid)
    for q in p["perguntas"]:
        coletiva.responder(conn, cid, p["id"], q["id"], 0)
    assert coletiva.ajuste_reputacao(conn, cid) > 0
    assert coletiva.tons(conn, cid)["diplomatica"] == len(p["perguntas"])
    # sem polemica sai uma declaracao-resumo
    assert any(n["tipo"] == "declaracao" for n in news.listar(conn, cid)["noticias"])


def test_pular_e_esquecer_custam_reputacao(conn):
    cid = career.create(conn, "Jogador", 27, 3, 2025)
    corrida(conn, 0, PADRAO)
    p = coletiva.pendente(conn, cid)
    coletiva.pular(conn, cid, p["id"])
    assert coletiva.ajuste_reputacao(conn, cid) == coletiva.PENALIDADE_PULAR
    corrida(conn, 2, PADRAO)          # deixa a da China pendente...
    corrida(conn, 13, PADRAO)         # ...e ela vira pulada quando o Japão fecha
    hist = coletiva.listar(conn, cid)["historico"]
    assert [h["status"] for h in hist] == ["pulada", "pulada"]
    assert coletiva.ajuste_reputacao(conn, cid) == 2 * coletiva.PENALIDADE_PULAR
    m = [n["manchete"] for n in news.listar(conn, cid)["noticias"]]
    assert "Jogador deixa o GP da China sem falar com a imprensa" in m


def test_flerte_vira_rumor_e_interesse(conn):
    cid = career.create(conn, "Jogador", 27, 3, 2025)
    corrida(conn, 0, PADRAO)
    news.registrar_evento_jogo(conn, cid, "reuniao_secreta", "Ferrari")
    corrida(conn, 2, PADRAO)
    p = coletiva.pendente(conn, cid)
    q = next(q for q in p["perguntas"] if q["tema"] == "interesse:Ferrari")
    coletiva.responder(conn, cid, p["id"], q["id"], 2)
    assert coletiva.interesse_por_equipe(conn, cid) == {"Ferrari": 1}
    for q in coletiva.pendente(conn, cid)["perguntas"]:
        if q["escolha"] is None:
            coletiva.responder(conn, cid, p["id"], q["id"], 1)
    rumor = next(n for n in news.listar(conn, cid)["noticias"]
                 if n["chave"].startswith("coletiva:interesse:Ferrari"))
    assert rumor["status"] == "aberto" and rumor["equipe_alvo"] == "Ferrari"
    # a mesma equipe nao rende pergunta de novo
    corrida(conn, 13, PADRAO)
    temas = [q["tema"] for q in coletiva.pendente(conn, cid)["perguntas"]]
    assert "interesse:Ferrari" not in temas


def test_redes_reagem_ao_resultado(conn):
    cid = career.create(conn, "Jogador", 27, 3, 2025)
    base = social.seguidores(conn, cid)
    assert base == social.BASE_SEGUIDORES[2]
    corrida(conn, 0, VENCE)
    d = social.listar(conn, cid)
    autores = {p["tipo_autor"] for p in d["posts"]}
    assert {"fa", "torcida", "jornalista", "equipe"} <= autores
    assert d["perfil"]["seguidores"] > base
    assert d["perfil"]["handle"] == "@jogador27"
    assert d["em_alta"] and d["em_alta"][0]["tag"].startswith("#")
    # vencedor de outra corrida posta
    corrida(conn, 2, PADRAO)
    assert any(p["autor"] == "Max Verstappen" for p in social.listar(conn, cid)["posts"])


def test_seguidores_continuam_na_temporada_seguinte(conn):
    cid = career.create(conn, "Jogador", 27, 3, 2025)
    corrida(conn, 0, VENCE)
    seg = social.seguidores(conn, cid)
    _fechar_temporada(conn, cid)
    novo = _proxima(conn, cid)
    assert social.seguidores(conn, novo) == seg


def test_hall_da_fama(conn):
    cid = career.create(conn, "Jogador", 27, 3, 2025)
    corrida(conn, 0, VENCE)
    corrida(conn, 2, VENCE)
    corrida(conn, 13, PADRAO)
    p = coletiva.pendente(conn, cid)
    for q in p["perguntas"]:
        coletiva.responder(conn, cid, p["id"], q["id"], 2)
    _fechar_temporada(conn, cid)
    novo = _proxima(conn, cid)
    corrida(conn, 0, VENCE)
    h = halldafama.linhagem(conn, novo)
    assert [t["ano"] for t in h["temporadas"]] == [2025, 2026]
    assert h["totais"]["vitorias"] == 3
    assert h["totais"]["temporadas"] == 2
    assert h["equipes"] == ["Williams"]
    tipos = [m["tipo"] for m in h["momentos"]]
    assert tipos[0] == "estreia"
    assert "vitoria" in tipos and "podio" in tipos
    rec = {r["titulo"]: r for r in h["recordes"]}
    assert rec["Vitórias seguidas"]["valor"] == 2
    assert rec["Mais vitórias numa temporada"]["detalhe"].startswith("2025")
    # a mesma linhagem vista de qualquer temporada
    assert halldafama.linhagem(conn, cid)["raiz"] == cid
    tudo = halldafama.todas(conn)
    assert len(tudo["carreiras"]) == 1
    assert tudo["geral"]["vitorias"] == 3


def test_export_import_leva_coletiva_e_redes(conn, tmp_path):
    cid = career.create(conn, "Jogador", 27, 3, 2025)
    corrida(conn, 0, VENCE)
    p = coletiva.pendente(conn, cid)
    coletiva.responder(conn, cid, p["id"], p["perguntas"][0]["id"], 0)
    dump = career.export(conn, cid)
    outro = db.connect(tmp_path / "outro.db")
    career.init(outro)
    novo = career.import_(outro, dump)
    p2 = coletiva.pendente(outro, novo)
    assert len(p2["perguntas"]) == len(p["perguntas"])
    assert p2["perguntas"][0]["escolha"] == 0
    assert social.seguidores(outro, novo) == social.seguidores(conn, cid)
    career.delete(outro, novo)
    assert not outro.execute("SELECT 1 FROM career_press_q").fetchall()


def test_coletiva_entra_na_reputacao_e_traz_o_rival(conn):
    from racecontrol import season
    cid = career.create(conn, "Jogador", 27, 3, 2025)
    corrida(conn, 0, PADRAO)
    corrida(conn, 2, PADRAO)
    antes = season.reputacao(conn, cid)["valor"]
    p = coletiva.pendente(conn, cid)
    rival = season.rival(conn, cid)
    if rival:
        assert any(q["tema"] == "rival" and rival["piloto"] in q["pergunta"]
                   for q in p["perguntas"]) or len(p["perguntas"]) == coletiva.MAX_PERGUNTAS
    for q in p["perguntas"]:
        coletiva.responder(conn, cid, p["id"], q["id"], 2)
    assert season.reputacao(conn, cid)["valor"] < antes
