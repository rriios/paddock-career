"""Coletiva aprofundada, rede social com rivais/provocados e a cerimonia de
fim de temporada."""

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from racecontrol import career, cerimonia, coletiva, db, halldafama, news, social  # noqa: E402
from test_news import PADRAO, corrida, _proxima, _fechar_temporada  # noqa: E402

VENCE = [0] + [i for i in PADRAO if i != 0]
# Verstappen (2) logo a frente do jogador; jogador a frente dele
ATRAS_DO_MAX = [8, 2, 0, 4, 6, 9, 3, 1, 7, 5]
FRENTE_DO_MAX = [8, 0, 2, 4, 6, 9, 3, 1, 7, 5]


@pytest.fixture()
def conn(tmp_path):
    c = db.connect(tmp_path / "t.db")
    career.init(c)
    return c


def nova(conn):
    return career.create(conn, "Jogador", 27, 3, 2025)


def responder_tudo(conn, cid, escolha=0, por_tema=None):
    p = coletiva.pendente(conn, cid)
    for q in p["perguntas"]:
        i = (por_tema or {}).get(q["tema"].split(":")[0], escolha)
        p = coletiva.responder(conn, cid, p["id"], q["id"], i)
    return p


def manchetes(conn, cid):
    return [n["manchete"] for n in news.listar(conn, cid)["noticias"]]


# ------------------------------------------------------------ coletiva

def test_jornalista_puxa_o_assunto_da_especialidade(conn):
    cid = nova(conn)
    corrida(conn, 0, VENCE)
    p = coletiva.pendente(conn, cid)
    q = p["perguntas"][0]
    assert q["tema"] == "vitoria"
    assert q["jornalista"] == "Marta Leal"          # tecnica
    assert "a primeira da sua carreira" in q["pergunta"]
    nomes = [q["jornalista"] for q in p["perguntas"]]
    assert len(set(nomes)) == len(nomes)            # um jornalista por pergunta


def test_pole_perdida_vira_pergunta(conn):
    cid = nova(conn)
    career.manual_result(conn, cid, 1, {"position": 6, "grid": 1})
    temas = [q["tema"] for q in coletiva.pendente(conn, cid)["perguntas"]]
    assert "pole" in temas


def test_provocacao_abre_atrito_e_replica_usa_o_duelo_real(conn):
    cid = nova(conn)
    corrida(conn, 0, PADRAO)
    # lider do campeonato (Verstappen) provocado na pergunta do campeonato
    p = coletiva.pendente(conn, cid)
    assert any(q["tema"] == "campeonato" for q in p["perguntas"])
    responder_tudo(conn, cid, 0, por_tema={"campeonato": 2})
    rel = coletiva.relacoes(conn, cid)
    assert rel[0]["alvo"] == "Max Verstappen" and rel[0]["estado"] == "Provocado"
    rep = coletiva.listar(conn, cid)["historico"][0]["repercussao"]
    assert any(r["efeito"] == "atrito" for r in rep["relacoes"])
    assert rep["manchetes"]

    # proxima corrida: Verstappen chega na frente -> ele provoca nas redes e a
    # imprensa cobra a replica com o resultado real
    corrida(conn, 2, ATRAS_DO_MAX)
    posts = social.listar(conn, cid)["posts"]
    assert any(x["autor"] == "Max Verstappen" and x["humor"] == "negativo" for x in posts)
    assert any("Quem fala muito" in x["texto"] for x in posts)
    p = coletiva.pendente(conn, cid)
    q = next(q for q in p["perguntas"] if q["tema"] == "replica:Max Verstappen")
    assert "terminou à sua frente, em P2" in q["pergunta"]
    responder_tudo(conn, cid, 1, por_tema={"replica": 0})
    assert coletiva.atritos(conn, cid) == []
    assert "Jogador encerra a polêmica com Max Verstappen" in manchetes(conn, cid)

    # atrito encerrado: nao pergunta de novo
    corrida(conn, 13, FRENTE_DO_MAX)
    temas = [q["tema"] for q in coletiva.pendente(conn, cid)["perguntas"]]
    assert not any(t.startswith("replica") for t in temas)


def test_criticas_repetidas_azedam_o_clima_com_a_equipe(conn):
    cid = nova(conn)
    fora = [2, 8, 4, 6, 9, 3, 1, 7, 5, 0]     # jogador em P10, fora da meta
    corrida(conn, 0, fora)
    responder_tudo(conn, cid, 0, por_tema={"pontos_abaixo": 2})
    corrida(conn, 2, fora)
    responder_tudo(conn, cid, 0, por_tema={"pontos_abaixo": 2})
    assert "Williams chama Jogador para conversa depois das críticas" in manchetes(conn, cid)
    clima = next(r for r in coletiva.relacoes(conn, cid) if r["alvo"] == "Williams")
    assert clima["estado"] == "Clima ruim"
    corrida(conn, 13, fora)
    p = coletiva.pendente(conn, cid)
    q = next(q for q in p["perguntas"] if q["tema"] == "clima")
    assert q["jornalista"] == "Duda Ventura"        # mercado
    responder_tudo(conn, cid, 0)
    assert not any(a["alvo"] == "Williams" for a in coletiva.atritos(conn, cid))


def test_ultima_corrida_pergunta_o_balanco_e_titulo(conn):
    cid = nova(conn)
    corrida(conn, 0, VENCE)
    responder_tudo(conn, cid)
    # pula ate a ultima etapa e vence
    while career.get(conn, cid)["current_round"] < 24:
        career.skip_round(conn, cid, career.get(conn, cid)["current_round"])
    corrida(conn, 14, VENCE)                       # Abu Dhabi
    c = career.get(conn, cid)
    assert c["finished"]
    temas = [q["tema"] for q in coletiva.pendente(conn, cid)["perguntas"]]
    assert ("titulo" in temas) if c["champion"] else ("final_temporada" in temas)


# ------------------------------------------------------------ redes

def test_rival_reage_ao_duelo_e_jornalistas_postam_numeros(conn):
    from racecontrol import season
    cid = nova(conn)
    corrida(conn, 0, PADRAO)
    corrida(conn, 2, PADRAO)
    rv = season.rival_atual(conn, cid)
    corrida(conn, 13, PADRAO)
    posts = social.listar(conn, cid)["posts"]
    assert any(x["texto"].startswith("Números de Jogador no GP do Japão: largou P3, "
                                      "terminou P3") for x in posts)
    assert any(x["texto"].startswith("Campeonato depois do GP do Japão") for x in posts)
    if rv:
        assert any(x["autor"] == rv["piloto"] and x["round"] == 3 for x in posts)
        assert any(x["texto"].startswith("Duelo Jogador x") for x in posts)


def test_post_do_jogador(conn):
    cid = nova(conn)
    corrida(conn, 0, PADRAO)
    d = social.listar(conn, cid)["meu_post"]
    ids = [o["id"] for o in d["opcoes"]]
    assert {"equipe", "torcida", "provocar"} <= set(ids)
    prov = next(o for o in d["opcoes"] if o["id"] == "provocar")
    antes = social.seguidores(conn, cid)
    r = social.postar(conn, cid, "provocar")
    assert r["delta"] > 0 and social.seguidores(conn, cid) > antes
    posts = social.listar(conn, cid)["posts"]
    assert any(x["tipo_autor"] == "jogador" for x in posts)
    assert any(x["autor"] == prov["alvo"] for x in posts)
    assert any(a["alvo"] == prov["alvo"] for a in coletiva.atritos(conn, cid))
    # um post por etapa
    assert social.listar(conn, cid)["meu_post"] is None
    with pytest.raises(ValueError):
        social.postar(conn, cid, "equipe")


def test_termometro_e_marco_de_seguidores(conn):
    cid = nova(conn)
    corrida(conn, 0, VENCE)
    t = social.termometro(conn, cid)
    assert t["por_etapa"][0]["round"] == 1 and t["atual"] >= 60
    # empurra o perfil pra perto de 100 mil
    conn.execute("UPDATE career_social_followers SET seguidores = 99_000 WHERE career_id = ?",
                 (cid,))
    conn.commit()
    corrida(conn, 2, VENCE)
    assert "Jogador passa de 100 mil seguidores" in manchetes(conn, cid)
    assert any(x["origem"] == "marco" for x in social.listar(conn, cid)["posts"])


# ------------------------------------------------------------ cerimonia

def _temporada(conn):
    cid = nova(conn)
    corrida(conn, 0, VENCE)
    responder_tudo(conn, cid, 2)                   # frase polemica do ano
    corrida(conn, 2, VENCE, grid=[5, 2, 8, 4, 6, 9, 3, 1, 0, 7])   # vence de P9
    corrida(conn, 13, PADRAO)
    _fechar_temporada(conn, cid)
    return cid


def test_cerimonia_de_fim_de_temporada(conn):
    cid = nova(conn)
    corrida(conn, 0, VENCE)
    with pytest.raises(ValueError):
        cerimonia.obter(conn, cid)
    career.delete(conn, cid)

    cid = _temporada(conn)
    assert career.overlay(conn, {})["cerimonia_pendente"] is True
    d = cerimonia.obter(conn, cid)
    assert d["ano"] == 2025 and d["posicao"] == 1 and d["campeao_jogador"]
    assert [e["pos"] for e in d["evolucao"]] == [1, 1, 1]
    premios = {p["codigo"]: p for p in d["premios"]}
    assert premios["campeao"]["vencedor"] == "Jogador" and premios["campeao"]["jogador"]
    assert premios["piloto_do_ano"]["vencedor"] == "Jogador"
    assert len(premios["piloto_do_ano"]["finalistas"]) == 3
    assert premios["recuperacao"]["vencedor"] == "Jogador"
    assert "P9 → P1 no GP da China" in premios["recuperacao"]["detalhe"]
    assert premios["construtores"]["vencedor"] == \
        career.standings(conn, cid)["construtores"][0]["equipe"]
    assert premios["duelo_interno"]["detalhe"].startswith("3 a 0")
    av = d["avaliacao"]
    assert 0 <= av["nota"] <= 10 and av["veredito"] and av["fala"]
    assert d["frase_do_ano"] and d["frase_do_ano"]["gp"] == "GP da Austrália"
    assert d["redes"]["fim"] > d["redes"]["inicio"]
    assert d["melhor_corrida"]["pos"] == 1
    assert d["proxima_temporada"] is True
    m = manchetes(conn, cid)
    assert "Gala do Paddock 2025: Jogador é eleito o piloto do ano" in m
    assert any(x.startswith("Jogador sai da Gala do Paddock com") for x in m)
    assert any(x["origem"] == "temporada" and "#GalaDoPaddock" in x["hashtags"]
               for x in social.listar(conn, cid)["posts"])
    # so gera uma vez
    assert cerimonia.gerar(conn, cid) is None
    cerimonia.marcar_vista(conn, cid)
    assert cerimonia.obter(conn, cid)["vista"]
    assert career.overlay(conn, {})["cerimonia_pendente"] is False


def test_cerimonia_entra_no_hall_da_fama(conn):
    cid = _temporada(conn)
    cerimonia.obter(conn, cid)
    novo = _proxima(conn, cid)
    h = halldafama.linhagem(conn, novo)
    t2025 = h["temporadas"][0]
    assert "Piloto do ano" in t2025["premios"]
    assert "Campeão do mundo" not in t2025["premios"]     # titulo ja conta a parte
    assert h["totais"]["premios"] == len(t2025["premios"])
    assert any(m["tipo"] == "premio" and m["titulo"] == "Piloto do ano 2025"
               for m in h["momentos"])
    assert halldafama.todas(conn)["geral"]["premios"] == h["totais"]["premios"]


def test_export_import_leva_cerimonia_e_atritos(conn, tmp_path):
    cid = _temporada(conn)
    coletiva.registrar_atrito(conn, cid, 3, "Max Verstappen", "piloto")
    conn.commit()
    dump = career.export(conn, cid)
    outro = db.connect(tmp_path / "outro.db")
    career.init(outro)
    novo = career.import_(outro, dump)
    assert cerimonia.obter(outro, novo)["premios"] == cerimonia.obter(conn, cid)["premios"]
    assert coletiva.atritos(outro, novo)[0]["alvo"] == "Max Verstappen"
    career.delete(outro, novo)
    assert not outro.execute("SELECT 1 FROM career_ceremony").fetchall()
    assert not outro.execute("SELECT 1 FROM career_feuds").fetchall()
