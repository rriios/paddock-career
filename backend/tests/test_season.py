"""Pacote 2: rival, metas da equipe, reputacao, propostas de contrato, troca de
equipe detectada pela telemetria e sugestao de dificuldade da IA."""

import itertools
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from racecontrol import career, db, news, season  # noqa: E402

_uid = itertools.count(9000)
_minuto = itertools.count(1)

GRID = {
    0: ("Jogador", "Williams"), 1: ("Alexander Albon", "Williams"),
    2: ("Max Verstappen", "Red Bull Racing"), 3: ("Yuki Tsunoda", "Red Bull Racing"),
    4: ("Fernando Alonso", "Aston Martin"), 5: ("Lance Stroll", "Aston Martin"),
    6: ("Oliver Bearman", "Haas"), 7: ("Esteban Ocon", "Haas"),
    8: ("Lando Norris", "McLaren"), 9: ("Oscar Piastri", "McLaren"),
}
PISTAS_2025 = [0, 2, 13, 3, 29, 30, 27, 5, 4, 6]
PADRAO = [2, 8, 0, 4, 6, 9, 3, 1, 7, 5]   # jogador P3, a frente do Albon
TIPO = {"corrida": 15, "quali": 9, "treino": 1}


@pytest.fixture()
def conn(tmp_path):
    c = db.connect(tmp_path / "t.db")
    career.init(c)
    return c


def sessao(conn, track_id, ordem, categoria="corrida", equipes=None,
           dificuldade=None, voltas=None):
    """Grava uma sessao como o listener. voltas: {idx: melhor volta em ms}."""
    uid = str(next(_uid))
    equipes = equipes or {}
    db.upsert_session(conn, uid, 1, track_id, f"pista {track_id}", TIPO[categoria],
                      categoria, 20, 0)
    db.set_player_idx(conn, uid, 0)
    if dificuldade is not None:
        db.set_ai_difficulty(conn, uid, dificuldade)
    eq = {i: equipes.get(i, e) for i, (_n, e) in GRID.items()}
    db.upsert_drivers(conn, uid, [(uid, i, GRID[i][0], 0, eq[i], i, int(i != 0))
                                  for i in ordem])
    if categoria != "treino":
        voltas = voltas or {}
        rows = [(uid, idx, pos, GRID[idx][0], eq[idx], pos, 20, 0, 1,
                 voltas.get(idx, 90000 + pos * 100), 0.0, 0, 0, "terminou")
                for pos, idx in enumerate(ordem, start=1)]
        db.replace_results(conn, uid, rows)
    db.finish_session(conn, uid)
    conn.execute("UPDATE sessions SET started_at = datetime('now', ?) "
                 "WHERE session_uid = ?", (f"+{next(_minuto)} minutes", uid))
    conn.commit()
    return career.sync(conn)


def nova(conn):
    return career.create(conn, "Jogador", 27, 3, 2025)   # Williams 2025


def fechar_temporada(conn, cid):
    while not career.get(conn, cid)["finished"]:
        career.skip_round(conn, cid, career.get(conn, cid)["current_round"])


def proxima(conn, cid):
    novo = career.next_season(conn, cid)
    conn.execute("UPDATE careers SET created_at = datetime('now', ?) WHERE id = ?",
                 (f"+{next(_minuto)} minutes", novo))
    conn.commit()
    return novo


def manchetes(conn, cid, categoria=None):
    return [n["manchete"] for n in news.listar(conn, cid, categoria)["noticias"]]


# ------------------------------------------------------------ rival

def test_rival_aparece_na_segunda_corrida_e_conta_placar(conn):
    cid = nova(conn)
    sessao(conn, 0, PADRAO)
    assert season.rival(conn, cid) is None
    sessao(conn, 2, PADRAO, "quali")
    sessao(conn, 2, [0] + [i for i in PADRAO if i != 0])   # jogador vence
    r = season.rival(conn, cid)
    # Verstappen 43 x 40 do jogador: o mais perto na tabela
    assert r["piloto"] == "Max Verstappen"
    p = r["placar"]
    assert p["corrida"] == {"voce": 1, "rival": 1}
    assert p["quali"] == {"voce": 0, "rival": 1}
    assert any(m.startswith("Rival da temporada: Jogador x") for m in manchetes(conn, cid))
    ov = career.overlay(conn, {})
    assert ov["rival"]["piloto"] == r["piloto"]


def test_companheiro_nao_vira_rival(conn):
    cid = nova(conn)
    # Albon colado no jogador a corrida toda
    ordem = [2, 8, 0, 1, 4, 6, 9, 3, 7, 5]
    for t in PISTAS_2025[:2]:
        sessao(conn, t, ordem)
    assert season.rival(conn, cid)["piloto"] != "Alexander Albon"


def test_rival_troca_quando_fica_longe(conn):
    cid = nova(conn)
    for t in PISTAS_2025[:2]:
        sessao(conn, t, PADRAO)
    primeiro = season.rival(conn, cid)["piloto"]
    # o rival despenca pro fim nas proximas corridas
    idx = next(i for i, (n, _e) in GRID.items() if n == primeiro)
    pior = [i for i in PADRAO if i != idx] + [idx]
    melhor = [0] + [i for i in pior if i != 0]
    for t in PISTAS_2025[2:7]:
        sessao(conn, t, melhor)
    assert season.rival(conn, cid)["piloto"] != primeiro
    assert any(m.startswith("Novo rival: Jogador x") for m in manchetes(conn, cid))


# ------------------------------------------------------------ metas

def test_metas_da_equipe(conn):
    cid = nova(conn)
    m = season.metas(conn, cid)
    assert m[0]["tipo"] == "principal"
    assert m[0]["titulo"] == "Terminar o campeonato de pilotos em P8 ou melhor"
    assert len([x for x in m if x["tipo"] == "bonus"]) == 2
    for t in PISTAS_2025[:3]:
        sessao(conn, t, PADRAO)
    m = season.metas(conn, cid)
    assert m[0]["atual"] == 3 and m[0]["no_ritmo"] and m[0]["status"] == "aberta"
    fechar_temporada(conn, cid)
    m = season.metas(conn, cid)
    assert m[0]["status"] == "cumprida"
    conquistas = {a["code"]: a["unlocked"] for a in career.achievements(conn, cid)}
    assert conquistas["missao_cumprida"]


# ------------------------------------------------------------ reputacao e propostas

def _temporada_boa(conn):
    cid = nova(conn)
    for t in PISTAS_2025[:8]:
        sessao(conn, t, PADRAO)
    return cid


def test_reputacao_sobe_com_resultado(conn):
    cid = nova(conn)
    assert season.reputacao(conn, cid)["valor"] == season.REPUTACAO_ESTREANTE
    for t in PISTAS_2025[:8]:
        sessao(conn, t, PADRAO)
    rep = season.reputacao(conn, cid)
    assert rep["valor"] > 70 and rep["peso_temporada"] == 1.0
    assert rep["detalhe"]["companheiro"] == 20


def test_propostas_no_fim_do_ano(conn):
    cid = _temporada_boa(conn)
    assert season.propostas(conn, cid) == []
    fechar_temporada(conn, cid)
    ofertas = season.propostas(conn, cid)
    equipes = {o["equipe"]: o for o in ofertas}
    assert "Williams" in equipes and equipes["Williams"]["tipo"] == "renovacao"
    assert any(o["tipo"] == "proposta" for o in ofertas)
    for o in ofertas:
        assert o["status"] == "aberta" and o["para_ano"] == 2026
        assert "Seu empresário" in o["email"]
        assert "dentro do jogo" in o["email"]
    assert any("faz proposta a Jogador para 2026" in m for m in manchetes(conn, cid))
    rep = career.get(conn, cid)
    assert conn.execute("SELECT valor FROM career_reputation WHERE career_id = ?",
                        (cid,)).fetchone()[0] > 0
    assert rep["finished"]


def test_temporada_ruim_sem_renovacao(conn):
    cid = nova(conn)
    lanterna = [i for i in PADRAO if i != 0] + [0]
    for t in PISTAS_2025[:8]:
        sessao(conn, t, lanterna)
    fechar_temporada(conn, cid)
    ofertas = season.propostas(conn, cid)
    assert all(o["tipo"] != "renovacao" for o in ofertas)
    assert "Williams não oferece renovação a Jogador" in manchetes(conn, cid)


def _proposta(conn, cid, tipo="proposta"):
    return next(o for o in season.propostas(conn, cid) if o["tipo"] == tipo)


def test_assinar_e_trocar_no_jogo(conn):
    cid = _temporada_boa(conn)
    fechar_temporada(conn, cid)
    oferta = _proposta(conn, cid)
    destino = oferta["equipe"]
    season.decidir_proposta(conn, cid, oferta["id"], "assinar")
    assert f"Pré-contrato: Jogador acerta com a {destino}" in manchetes(conn, cid)
    novo = proxima(conn, cid)
    assert career.get(conn, novo)["team_name"] == "Williams"   # Paddock nao troca
    # primeiro treino do ano: o jogo ja colocou o jogador no carro novo
    eventos = sessao(conn, 0, PADRAO, "treino", equipes={0: destino})
    assert {"tipo": "troca_equipe", "de": "Williams", "para": destino,
            "round": 1} in eventos
    c = career.get(conn, novo)
    assert c["team_name"] == destino and c["team"]["name"] == destino
    assert f"OFICIAL: Jogador agora corre pela {destino}" in manchetes(conn, novo)
    status = {o["equipe"]: o["status"] for o in season.propostas(conn, novo)}
    assert status[destino] == "cumprida"
    assert status["Williams"] == "expirada"
    # metas refeitas pro carro novo (nenhuma corrida ainda)
    assert season.metas(conn, novo)[0]["equipe"] == destino
    # a corrida com o carro novo nao duplica a noticia oficial
    sessao(conn, 0, PADRAO, equipes={0: destino})
    assert manchetes(conn, novo).count(f"OFICIAL: Jogador agora corre pela {destino}") == 1
    conquistas = {a["code"]: a["unlocked"] for a in career.achievements(conn, novo)}
    assert conquistas["nova_casa"]


def test_troca_sem_assinar_tambem_vale(conn):
    """O jogador esqueceu de mexer no Paddock: a telemetria resolve sozinha."""
    cid = _temporada_boa(conn)
    fechar_temporada(conn, cid)
    destino = _proposta(conn, cid)["equipe"]
    novo = proxima(conn, cid)
    sessao(conn, 0, PADRAO, "treino", equipes={0: destino})
    assert career.get(conn, novo)["team_name"] == destino
    status = {o["equipe"]: o["status"] for o in season.propostas(conn, novo)}
    assert status[destino] == "cumprida"


def test_quebra_de_contrato_quando_fica(conn):
    cid = _temporada_boa(conn)
    fechar_temporada(conn, cid)
    oferta = _proposta(conn, cid)
    season.decidir_proposta(conn, cid, oferta["id"], "assinar")
    novo = proxima(conn, cid)
    eventos = sessao(conn, 0, PADRAO)   # correu pela Williams mesmo
    urgentes = [e["manchete"] for e in eventos if e["tipo"] == "noticia_urgente"]
    assert (f"Quebra de contrato: Jogador não vai para a {oferta['equipe']}"
            in urgentes)
    status = {o["equipe"]: o["status"] for o in season.propostas(conn, novo)}
    assert status[oferta["equipe"]] == "quebrada"
    assert status["Williams"] == "cumprida"   # renovacao: ficou


def test_troca_em_outra_pista_e_ignorada(conn):
    cid = nova(conn)
    # corrida rapida em Monaco com a Ferrari: nao e etapa proxima da carreira
    sessao(conn, 5, PADRAO, "treino", equipes={0: "Ferrari"})
    assert career.get(conn, cid)["team_name"] == "Williams"
    # equipe que nao existe na temporada tambem nao
    sessao(conn, 0, PADRAO, "treino", equipes={0: "APXGP '25"})
    assert career.get(conn, cid)["team_name"] == "Williams"


def test_desfazer_troca(conn):
    cid = nova(conn)
    sessao(conn, 0, PADRAO, "treino", equipes={0: "Ferrari"})
    assert career.get(conn, cid)["team_name"] == "Ferrari"
    season.desfazer_troca(conn, cid)
    c = career.get(conn, cid)
    assert c["team_name"] == "Williams" and c["team_id"] == 3
    assert "OFICIAL: Jogador agora corre pela Ferrari" not in manchetes(conn, cid)
    # a mesma sessao nao dispara de novo
    career.sync(conn)
    assert career.get(conn, cid)["team_name"] == "Williams"
    with pytest.raises(ValueError):
        season.desfazer_troca(conn, cid)


def test_proposta_assinar_recusar(conn):
    cid = _temporada_boa(conn)
    fechar_temporada(conn, cid)
    a, b = season.propostas(conn, cid)[:2]
    season.decidir_proposta(conn, cid, a["id"], "assinar")
    season.decidir_proposta(conn, cid, b["id"], "assinar")   # troca de ideia
    st = {o["id"]: o["status"] for o in season.propostas(conn, cid)}
    assert st[a["id"]] == "aberta" and st[b["id"]] == "assinada"
    season.decidir_proposta(conn, cid, a["id"], "recusar")
    assert {o["id"]: o["status"] for o in season.propostas(conn, cid)}[a["id"]] \
        == "recusada"
    with pytest.raises(ValueError):
        season.decidir_proposta(conn, cid, a["id"], "rasgar")
    with pytest.raises(KeyError):
        season.decidir_proposta(conn, cid, 99999, "assinar")


# ------------------------------------------------------------ dificuldade da IA

def _voltas(eu_ms, base=90000):
    """IA com 100 ms entre cada carro; jogador com o tempo pedido."""
    v = {i: base + k * 100 for k, i in enumerate(i for i in PADRAO if i != 0)}
    v[0] = eu_ms
    return v


def test_dificuldade_sem_dados(conn):
    cid = nova(conn)
    d = season.dificuldade(conn, cid)
    assert d["sugerida"] is None and "Corra uma sessão" in d["motivo"]


def test_dificuldade_sem_calibracao(conn):
    cid = nova(conn)
    # quali na Australia com IA 80: ritmo de P3 (2 carros mais rapidos)
    sessao(conn, 0, PADRAO, "quali", dificuldade=80, voltas=_voltas(90150))
    d = season.dificuldade(conn, cid)
    assert d["escopo"] == "pista" and d["atual"] == 80
    assert d["ritmo_pos"] == 3 and d["meta"] == 8
    assert not d["calibrada"]
    assert d["sugerida"] == 90        # (8 - 3) posicoes x 2 niveis
    assert "Suba para 90" in d["motivo"]


def test_dificuldade_calibrada_pelos_seus_dados(conn):
    cid = nova(conn)
    # outras pistas fora da carreira, so pra calibrar: a IA 90 te deixa
    # 0,4% mais lento contra a mediana do que a IA 70 => 0,02% por nivel
    mediana = 90400
    for dif, pct in ((70, -0.2), (70, -0.2), (90, 0.2), (90, 0.2)):
        sessao(conn, 7, PADRAO, "quali", dificuldade=dif,
               voltas=_voltas(round(mediana * (1 + pct / 100))))
    cal = season._calibracao(conn)
    assert cal and abs(cal["pct_por_nivel"] - 0.02) < 0.002
    # na pista da etapa voce esta exatamente no 0,1% mais rapido que o carro em P8
    sessao(conn, 0, PADRAO, "quali", dificuldade=80,
           voltas=_voltas(round(90700 / 1.001)))
    d = season.dificuldade(conn, cid)
    assert d["calibrada"] and d["escopo"] == "pista"
    assert d["ajuste"] == 5 and d["sugerida"] == 85


def test_briefing_e_resumo(conn):
    cid = nova(conn)
    for t in PISTAS_2025[:2]:
        sessao(conn, t, PADRAO)
    b = career.briefing(conn, cid, {})
    assert b["rival"] and "dificuldade" in b
    r = season.resumo(conn, cid)
    assert set(r) == {"rival", "metas", "reputacao", "propostas", "trocas",
                      "dificuldade"}


def test_export_import_e_delete_levam_tabelas_novas(conn, tmp_path):
    cid = _temporada_boa(conn)
    fechar_temporada(conn, cid)
    dump = career.export(conn, cid)
    assert dump["career_offers"] and dump["career_goals"] and dump["career_rivals"]
    outro = db.connect(tmp_path / "outro.db")
    career.init(outro)
    novo = career.import_(outro, dump)
    assert len(season.propostas(outro, novo)) == len(dump["career_offers"])
    career.delete(conn, cid)
    for t in season.TABELAS:
        assert not conn.execute(f"SELECT 1 FROM {t} WHERE career_id = ?",
                                (cid,)).fetchone()
