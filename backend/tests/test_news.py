"""Noticias e rumores: grava corridas direto no banco (como o listener faria)
e confere o que o Paddock publica."""

import itertools
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from racecontrol import career, db, news  # noqa: E402

_uid = itertools.count(5000)
_minuto = itertools.count(1)

# (idx, nome, equipe) - o idx 0 e o jogador
GRID = {
    0: ("Jogador", "Williams"), 1: ("Alexander Albon", "Williams"),
    2: ("Max Verstappen", "Red Bull Racing"), 3: ("Yuki Tsunoda", "Red Bull Racing"),
    4: ("Fernando Alonso", "Aston Martin"), 5: ("Lance Stroll", "Aston Martin"),
    6: ("Oliver Bearman", "Haas"), 7: ("Esteban Ocon", "Haas"),
    8: ("Lando Norris", "McLaren"), 9: ("Oscar Piastri", "McLaren"),
}

# Calendario 2025: track_id das etapas na ordem
PISTAS_2025 = [0, 2, 13, 3, 29, 30, 27, 5, 4, 6]


@pytest.fixture()
def conn(tmp_path):
    c = db.connect(tmp_path / "t.db")
    career.init(c)
    return c


def corrida(conn, track_id, ordem, grid=None, equipes=None):
    """ordem: vehicle_idx na ordem de chegada. equipes: {idx: equipe} pra
    simular troca de assento feita pelo jogo."""
    uid = str(next(_uid))
    equipes = equipes or {}
    db.upsert_session(conn, uid, 1, track_id, f"pista {track_id}", 15, "corrida", 20, 0)
    db.set_player_idx(conn, uid, 0)
    eq = {i: equipes.get(i, e) for i, (_n, e) in GRID.items()}
    db.upsert_drivers(conn, uid, [(uid, i, GRID[i][0], 0, eq[i], i, int(i != 0))
                                  for i in ordem])
    grid = grid or ordem
    rows = [(uid, idx, pos, GRID[idx][0], eq[idx], grid.index(idx) + 1, 20, 0, 1,
             90000 + pos * 100, 0.0, 0, 0, "terminou")
            for pos, idx in enumerate(ordem, start=1)]
    db.replace_results(conn, uid, rows)
    db.finish_session(conn, uid)
    conn.execute("UPDATE sessions SET started_at = datetime('now', ?) "
                 "WHERE session_uid = ?", (f"+{next(_minuto)} minutes", uid))
    conn.commit()
    return career.sync(conn)


# chegada padrao: Verstappen vence, jogador a frente do Albon, Alonso a frente
# do Stroll, Bearman a frente do Ocon
PADRAO = [2, 8, 0, 4, 6, 9, 3, 1, 7, 5]


def manchetes(conn, cid, categoria=None):
    return [n["manchete"] for n in news.listar(conn, cid, categoria)["noticias"]]


def test_previa_ao_criar(conn):
    cid = career.create(conn, "Jogador", 27, 3, 2025)
    m = manchetes(conn, cid)
    assert m == ["Temporada 2025: Williams começa mirando P8"]


def test_vencedor_e_lider_depois_da_corrida(conn):
    cid = career.create(conn, "Jogador", 27, 3, 2025)
    corrida(conn, 0, PADRAO)
    m = manchetes(conn, cid, "fato")
    assert "Max Verstappen vence o GP da Austrália" in m
    assert "Max Verstappen assume a liderança do campeonato" in m
    # a mesma lideranca nao vira noticia de novo
    corrida(conn, 2, PADRAO)
    assert sum("liderança" in x for x in manchetes(conn, cid)) == 1


def test_jogador_vence(conn):
    cid = career.create(conn, "Jogador", 27, 3, 2025)
    corrida(conn, 0, [0] + [i for i in PADRAO if i != 0])
    assert "Jogador vence o GP da Austrália com a Williams" in manchetes(conn, cid)


def test_pressao_rumores_e_duelo(conn):
    cid = career.create(conn, "Jogador", 27, 3, 2025)
    for t in PISTAS_2025[:6]:
        corrida(conn, t, PADRAO)
    tudo = news.listar(conn, cid)["noticias"]
    m = [n["manchete"] for n in tudo]
    # Stroll perdeu as 6 pro Alonso: sob pressao, com o placar no texto
    pressao = next(n for n in tudo if n["manchete"] == "Lance Stroll sob pressão na Aston Martin")
    assert "atrás de Fernando Alonso" in pressao["texto"]
    # o jogador bateu o Albon em todas
    assert any(x.startswith("Jogador bate Alexander Albon pela") for x in m)
    rumores = [n for n in tudo if n["categoria"] == "rumor"]
    assert rumores, "rumores comecam a partir da etapa 2"
    for r in rumores:
        assert r["veiculo"] in news.VEICULOS.values()
        assert r["status"] == "aberto"
        assert r["sujeito"] != "Jogador"
    # cada chave so uma vez
    chaves = [n["chave"] for n in tudo]
    assert len(chaves) == len(set(chaves))


def test_evento_do_jogo(conn):
    cid = career.create(conn, "Jogador", 27, 3, 2025)
    n = news.registrar_evento_jogo(conn, cid, "reuniao_secreta", "Ferrari")
    assert n["manchete"] == "Jogador teria se reunido com a Ferrari"
    assert n["categoria"] == "futuro" and n["status"] == "aberto"
    assert n["equipe_alvo"] == "Ferrari"
    with pytest.raises(ValueError):
        news.registrar_evento_jogo(conn, cid, "proposta", "Williams")
    with pytest.raises(ValueError):
        news.registrar_evento_jogo(conn, cid, "proposta", "Equipe Inventada")
    r = news.registrar_evento_jogo(conn, cid, "renovacao", "Ferrari")
    assert r["equipe_alvo"] == "Williams"


def _fechar_temporada(conn, cid):
    while not career.get(conn, cid)["finished"]:
        career.skip_round(conn, cid, career.get(conn, cid)["current_round"])


def _proxima(conn, cid):
    """Nova temporada criada depois das sessoes ja gravadas (as sessoes do teste
    ficam no futuro, entao a carreira nova tambem)."""
    novo = career.next_season(conn, cid)
    conn.execute("UPDATE careers SET created_at = datetime('now', ?) WHERE id = ?",
                 (f"+{next(_minuto)} minutes", novo))
    conn.commit()
    return novo


def test_troca_de_equipe_no_jogo_vira_oficial_e_decide_rumores(conn):
    cid = career.create(conn, "Jogador", 27, 3, 2025)
    corrida(conn, 0, PADRAO)
    acerta = news._publicar(conn, cid, 1, "rumor", "monitora", "t:1",
                            "Williams monitora Bearman", "", "alta",
                            "Oliver Bearman", "Haas", "Williams")
    erra = news._publicar(conn, cid, 1, "rumor", "fofoca", "t:2",
                          "Ocon na McLaren", "", "baixa",
                          "Esteban Ocon", "Haas", "McLaren")
    eu = news.registrar_evento_jogo(conn, cid, "proposta", "Ferrari")
    conn.commit()
    _fechar_temporada(conn, cid)
    novo = _proxima(conn, cid)
    # 2026: o jogo colocou o Bearman na Williams e o Albon na Haas
    eventos = corrida(conn, 0, PADRAO, equipes={6: "Williams", 1: "Haas"})
    urgentes = [e["manchete"] for e in eventos if e["tipo"] == "noticia_urgente"]
    assert "OFICIAL: Oliver Bearman agora corre pela Williams" in urgentes
    assert "OFICIAL: Alexander Albon agora corre pela Haas" in urgentes
    oficial = next(n for n in news.listar(conn, novo, "oficial")["noticias"]
                   if n["sujeito"] == "Oliver Bearman")
    assert "Bandeira Quadriculada tinha antecipado" in oficial["texto"]
    status = {r["id"]: r["status"] for r in conn.execute(
        "SELECT id, status FROM career_news WHERE id IN (?, ?, ?)",
        (acerta["id"], erra["id"], eu["id"]))}
    assert status[acerta["id"]] == "confirmado"
    assert status[erra["id"]] == "nao_confirmado"
    assert status[eu["id"]] == "nao_confirmado"   # jogador seguiu na Williams
    placar = {p["confiabilidade"]: p for p in news.placar(conn, novo)}
    assert placar["alta"]["confirmados"] >= 1
    assert placar["baixa"]["nao_confirmados"] >= 1


def test_retrospectiva_no_fim_da_temporada(conn):
    cid = career.create(conn, "Jogador", 27, 3, 2025)
    corrida(conn, 0, PADRAO)
    _fechar_temporada(conn, cid)
    # etapa pulada nao tem corrida: a retrospectiva sai quando ha uma corrida
    # na ultima etapa ou, sem ela, pela etapa pulada que fecha o ano
    m = manchetes(conn, cid)
    assert "Retrospectiva 2025: Max Verstappen é o campeão" in m
    assert "Red Bull Racing fica com o título de construtores" in m


def test_export_import_leva_noticias(conn, tmp_path):
    cid = career.create(conn, "Jogador", 27, 3, 2025)
    corrida(conn, 0, PADRAO)
    dump = career.export(conn, cid)
    assert dump["career_news"]
    outro = db.connect(tmp_path / "outro.db")
    career.init(outro)
    novo = career.import_(outro, dump)
    assert len(manchetes(outro, novo)) == len(dump["career_news"])


def test_overlay_e_briefing_trazem_noticias(conn):
    cid = career.create(conn, "Jogador", 27, 3, 2025)
    corrida(conn, 0, PADRAO)
    assert career.briefing(conn, cid, {})["noticias"]
    assert "noticias_urgentes" in career.overlay(conn, {})
