"""Cerimonia de fim de temporada ("Gala do Paddock").

Quando a ultima etapa fecha, o Paddock monta a noite de premiacao da
temporada:

    - abertura: campeao do mundo, campeao de construtores, sua posicao final
    - retrospectiva: seus numeros, a evolucao no campeonato etapa a etapa,
      melhor corrida, duelo com o rival e os momentos marcantes do ano
    - premios: piloto do ano, rei da classificacao, recuperacao do ano,
      volta mais rapida, mais regular, duelo interno mais dominante e
      "cartao amarelo". Todos calculados so com as sessoes ligadas a carreira
      (telemetria). A "votacao" do piloto do ano e ficcao com formula aberta.
    - avaliacao da equipe: nota de 0 a 10 a partir das metas, do resultado
      contra a expectativa do carro e do duelo interno, com a fala (ficticia)
      do chefe de equipe
    - encerramento: frase do ano na coletiva, redes sociais, reputacao e
      propostas recebidas

A parte calculada no fim do ano fica gravada (career_ceremony). Coletiva e
redes sao lidas na hora, porque a coletiva da ultima corrida ainda pode ser
respondida depois da gala.
"""

from __future__ import annotations

import json
import math
import random

from . import career_data as cd
from . import news

SCHEMA = """
CREATE TABLE IF NOT EXISTS career_ceremony (
    career_id  INTEGER PRIMARY KEY,
    dados      TEXT,
    vista      INTEGER DEFAULT 0,
    criada_em  TEXT DEFAULT CURRENT_TIMESTAMP
);
"""

NOME_GALA = "Gala do Paddock"


def init(conn):
    conn.executescript(SCHEMA)
    conn.commit()


def _rows(conn, sql, params=()):
    return [dict(r) for r in conn.execute(sql, params).fetchall()]


def _one(conn, sql, params=()):
    r = conn.execute(sql, params).fetchone()
    return dict(r) if r else None


def _tier(ano: int, equipe: str | None) -> int:
    for t in cd.SEASONS.get(ano, {}).get("teams", []):
        if t["name"] == equipe:
            return t["tier"]
    return 2


def _br(x: float) -> str:
    return f"{x:.1f}".replace(".", ",")


def _plural(n: int, um: str, varios: str) -> str:
    return f"{n} {um if n == 1 else varios}"


# ------------------------------------------------------------ dados do grid

def _sessoes(conn, cid: int, c: dict, categoria: str) -> list[dict]:
    """Sessoes ligadas da categoria, com a chegada normalizada (o jogador
    aparece com o nome e a equipe da carreira, como no campeonato)."""
    out = []
    for s in _rows(conn, """SELECT cs.round, cs.session_uid, s.player_idx, r.gp_name
                            FROM career_sessions cs
                            JOIN sessions s ON s.session_uid = cs.session_uid
                            JOIN career_rounds r ON r.career_id = cs.career_id
                                                AND r.round = cs.round
                            WHERE cs.career_id = ? AND cs.round IS NOT NULL
                              AND cs.categoria = ?
                            ORDER BY cs.round""", (cid, categoria)):
        linhas = []
        for x in _rows(conn, "SELECT * FROM results WHERE session_uid = ?",
                       (s["session_uid"],)):
            jog = x["vehicle_idx"] == s["player_idx"]
            linhas.append({
                "piloto": c["driver_name"] if jog else x["driver_name"],
                "equipe": c["team_name"] if jog else x["team_name"],
                "pos": x["position"], "grid": x["grid_position"],
                "dnf": x["result_status"] not in ("terminou", "ativo"),
                "best": x["best_lap_ms"], "pen": x["num_penalties"] or 0,
                "jogador": jog,
            })
        out.append({"round": s["round"], "gp": s["gp_name"], "linhas": linhas})
    return out


def _premio(codigo, titulo, vencedor, equipe, detalhe, criterio, jogador_nome,
            finalistas=None) -> dict:
    return {"codigo": codigo, "titulo": titulo, "vencedor": vencedor, "equipe": equipe,
            "detalhe": detalhe, "criterio": criterio,
            "jogador": vencedor == jogador_nome, "finalistas": finalistas or []}


def _premios(conn, cid: int, c: dict, tabela: dict) -> list[dict]:
    ano, eu = c["season_year"], c["driver_name"]
    corridas = _sessoes(conn, cid, c, "corrida")
    qualis = _sessoes(conn, cid, c, "quali")
    pil, eq = tabela["pilotos"], tabela["construtores"]
    out = []
    if pil:
        p = pil[0]
        out.append(_premio("campeao", "Campeão do mundo", p["piloto"], p["equipe"],
                           f"{p['pontos']} pontos, {_plural(p['vitorias'], 'vitória', 'vitórias')}",
                           "Maior pontuação no campeonato da carreira.", eu))
    if eq:
        e = eq[0]
        out.append(_premio("construtores", "Campeã de construtores", e["equipe"], e["equipe"],
                           f"{e['pontos']} pontos", "Soma dos dois carros da equipe.", eu))
    if not corridas:
        return out

    # agregados por piloto
    ag: dict[str, dict] = {}
    for s in corridas:
        for x in s["linhas"]:
            a = ag.setdefault(x["piloto"], {"piloto": x["piloto"], "equipe": x["equipe"],
                                            "corridas": 0, "chegadas": [], "pontuou": 0,
                                            "pen": 0})
            a["equipe"] = x["equipe"]
            a["corridas"] += 1
            a["chegadas"].append(20 if x["dnf"] or not x["pos"] else x["pos"])
            a["pontuou"] += int(not x["dnf"] and bool(x["pos"]) and x["pos"] <= 10)
            a["pen"] += x["pen"]
    pts = {p["piloto"]: p for p in pil}
    max_pts = max((p["pontos"] for p in pil), default=0) or 1
    minimo = max(1, math.ceil(len(corridas) / 2))

    # piloto do ano (votacao ficticia, formula aberta)
    notas = []
    for a in ag.values():
        if a["corridas"] < minimo:
            continue
        t = pts.get(a["piloto"], {"pontos": 0, "vitorias": 0})
        alvo = cd.TIER_TARGET.get(_tier(ano, a["equipe"]), 8)
        acima = sum(alvo - x for x in a["chegadas"]) / len(a["chegadas"])
        nota = 50 * t["pontos"] / max_pts + min(20, 3 * t["vitorias"]) \
            + 2 * max(-5, min(10, acima))
        notas.append((round(nota, 1), a["piloto"], a["equipe"], round(acima, 1)))
    notas.sort(key=lambda n: (-n[0], n[1]))
    if notas:
        n, nome, equipe, acima = notas[0]
        if acima > 0:
            rel = f"{_br(acima)} posições por corrida acima da meta do carro"
        elif acima < 0:
            rel = f"{_br(-acima)} posições por corrida abaixo da meta do carro"
        else:
            rel = "exatamente o que o carro prometia"
        out.append(_premio("piloto_do_ano", "Piloto do ano", nome, equipe,
                           f"Nota {_br(n)} dos jurados: {rel}",
                           "Votação fictícia da imprensa do Paddock: 50% pontos, até 20 "
                           "pelas vitórias e até 20 pelo resultado acima da meta do carro.",
                           eu, [{"piloto": x[1], "equipe": x[2], "nota": x[0]}
                                for x in notas[:3]]))

    # rei da classificacao
    poles: dict[str, list] = {}
    fonte = qualis if qualis else corridas
    for s in fonte:
        chave = "pos" if qualis else "grid"
        x = next((x for x in s["linhas"] if x[chave] == 1), None)
        if x:
            poles.setdefault(x["piloto"], [x["equipe"], 0])[1] += 1
    if poles:
        nome, (equipe, n) = max(poles.items(),
                                key=lambda kv: (kv[1][1], pts.get(kv[0], {}).get("pontos", 0)))
        out.append(_premio("rei_da_quali", "Rei da classificação", nome, equipe,
                           f"{_plural(n, 'pole', 'poles')}",
                           "Mais poles nas classificações capturadas"
                           + ("." if qualis else " (pelo grid da corrida)."), eu))

    # recuperacao do ano
    ganhos = [(x["grid"] - x["pos"], x, s) for s in corridas for x in s["linhas"]
              if not x["dnf"] and x["grid"] and x["pos"] and x["grid"] > x["pos"]]
    if ganhos:
        g, x, s = max(ganhos, key=lambda t: (t[0], -t[1]["pos"]))
        out.append(_premio("recuperacao", "Recuperação do ano", x["piloto"], x["equipe"],
                           f"P{x['grid']} → P{x['pos']} no {s['gp']} (+{g})",
                           "Mais posições ganhas da largada à bandeirada numa corrida.", eu))

    # volta mais rapida
    vr: dict[str, list] = {}
    for s in corridas:
        com = [x for x in s["linhas"] if x["best"]]
        if com:
            x = min(com, key=lambda x: x["best"])
            vr.setdefault(x["piloto"], [x["equipe"], 0])[1] += 1
    if vr:
        nome, (equipe, n) = max(vr.items(),
                                key=lambda kv: (kv[1][1], pts.get(kv[0], {}).get("pontos", 0)))
        out.append(_premio("volta_rapida", "Relâmpago do ano", nome, equipe,
                           f"{_plural(n, 'volta mais rápida', 'voltas mais rápidas')}",
                           "Mais voltas mais rápidas nas corridas capturadas.", eu))

    # regularidade
    reg = [a for a in ag.values() if a["pontuou"]]
    if reg:
        a = max(reg, key=lambda a: (a["pontuou"], -sum(a["chegadas"]) / len(a["chegadas"])))
        out.append(_premio("regularidade", "Mais regular", a["piloto"], a["equipe"],
                           f"Pontuou em {a['pontuou']} de {a['corridas']} corridas",
                           "Mais corridas terminadas no top 10.", eu))

    # duelo interno mais dominante
    duelos: dict[tuple, list] = {}
    for s in corridas:
        por_eq: dict[str, list] = {}
        for x in s["linhas"]:
            por_eq.setdefault(x["equipe"], []).append(x)
        for equipe, dupla in por_eq.items():
            if len(dupla) != 2:
                continue
            a, b = sorted(dupla, key=lambda x: x["piloto"])
            if a["dnf"] and b["dnf"]:
                continue
            a_ganhou = b["dnf"] if a["dnf"] != b["dnf"] else (a["pos"] or 99) < (b["pos"] or 99)
            d = duelos.setdefault((equipe, a["piloto"], b["piloto"]), [0, 0])
            d[0 if a_ganhou else 1] += 1
    candidatos = []
    for (equipe, a, b), (va, vb) in duelos.items():
        tot = va + vb
        if tot >= 3:
            ven, per, v, d = (a, b, va, vb) if va >= vb else (b, a, vb, va)
            candidatos.append((v / tot, v, equipe, ven, per, d))
    if candidatos:
        _share, v, equipe, ven, per, d = max(candidatos)
        out.append(_premio("duelo_interno", "Duelo interno mais dominante", ven, equipe,
                           f"{v} a {d} sobre {per}",
                           "Maior vantagem no confronto entre companheiros (mín. 3 corridas).",
                           eu))

    # cartao amarelo
    pen = [a for a in ag.values() if a["pen"]]
    if pen:
        a = max(pen, key=lambda a: (a["pen"], a["piloto"]))
        out.append(_premio("cartao_amarelo", "Cartão amarelo do ano", a["piloto"], a["equipe"],
                           f"{_plural(a['pen'], 'punição', 'punições')}",
                           "Mais punições somadas nas corridas capturadas. Prêmio irônico.",
                           eu))
    return out


# ------------------------------------------------------------ jogador

def _evolucao(conn, cid: int) -> list[dict]:
    from . import career
    rounds = [r["round"] for r in _rows(conn, """SELECT DISTINCT cr.round FROM career_results cr
                                                 WHERE cr.career_id = ? AND cr.kind = 'corrida'
                                                 ORDER BY cr.round""", (cid,))]
    gps = {r["round"]: r["gp_name"] for r in _rows(
        conn, "SELECT round, gp_name FROM career_rounds WHERE career_id = ?", (cid,))}
    out = []
    for rnd in rounds:
        t = career.standings(conn, cid, ate_round=rnd)
        eu = next((p for p in t["pilotos"] if p["jogador"]), None)
        if eu:
            out.append({"round": rnd, "gp": gps.get(rnd, ""), "pos": eu["pos"],
                        "pontos": eu["pontos"]})
    return out


def _melhor_corrida(conn, cid: int) -> dict | None:
    res = _rows(conn, """SELECT cr.*, r.gp_name FROM career_results cr
                         JOIN career_rounds r ON r.career_id = cr.career_id
                                             AND r.round = cr.round
                         WHERE cr.career_id = ? AND cr.kind = 'corrida' AND cr.dnf = 0""",
                (cid,))
    if not res:
        return None
    r = min(res, key=lambda r: (r["position"], -((r["grid"] or r["position"]) - r["position"])))
    return {"gp": r["gp_name"], "round": r["round"], "pos": r["position"], "grid": r["grid"]}


def _avaliacao(conn, cid: int, c: dict, tabela: dict) -> dict:
    from . import coletiva, season
    metas = season.metas(conn, cid, tabela)
    pesos = {"principal": 2, "bonus": 1}
    if metas:
        soma = sum(pesos[m["tipo"]] for m in metas)
        metas_v = sum(pesos[m["tipo"]] for m in metas if m["status"] == "cumprida") / soma
    else:
        metas_v = 0.5
    rep = season.reputacao(conn, cid, tabela)
    det = rep.get("detalhe") or {}
    desempenho = (det.get("desempenho", 20)) / 40
    companheiro = (det.get("companheiro", 10)) / 20
    nota = round(10 * (0.5 * metas_v + 0.3 * desempenho + 0.2 * companheiro), 1)
    if nota >= 8.5:
        veredito = "Temporada excepcional"
    elif nota >= 7:
        veredito = "Acima das expectativas"
    elif nota >= 5:
        veredito = "Dentro do esperado"
    elif nota >= 3.5:
        veredito = "Abaixo do esperado"
    else:
        veredito = "Temporada decepcionante"
    eq, nome = c["team_name"], c["driver_name"].split(" ")[0]
    clima = next((a for a in coletiva.atritos(conn, cid)
                  if a["tipo"] == "equipe" and a["alvo"] == eq), None)
    rng = random.Random(f"chefe:{cid}")
    if nota >= 7:
        fala = rng.choice([f"{nome} entregou mais do que pedimos. Temos orgulho do ano que "
                           "fizemos juntos.",
                           f"Foi um ano para guardar. {nome} elevou o nível de toda a equipe."])
    elif nota >= 5:
        fala = rng.choice([f"Cumprimos parte do plano. {nome} sabe onde precisa evoluir, e "
                           "nós também.",
                           "Um ano honesto. Agora é transformar o aprendizado em resultado."])
    else:
        fala = rng.choice(["Não foi o ano que a gente queria. Todo mundo aqui, piloto "
                           "incluído, precisa entregar mais.",
                           f"Os números não mentem. {nome} e a equipe ficaram devendo."])
    if clima and clima["intensidade"] >= coletiva.CLIMA_MINIMO:
        fala += " E críticas em público não ajudam ninguém; isso se resolve dentro de casa."
    elif clima is None and any(a["alvo"] == eq and a["status"] == "encerrada"
                               for a in coletiva.atritos(conn, cid, so_ativos=False)):
        fala += " Tivemos nossas diferenças, mas saímos mais unidos."
    return {
        "nota": nota, "veredito": veredito, "fala": fala,
        "fala_autor": f"Chefe de equipe da {eq}",
        "componentes": {"metas": round(metas_v * 10, 1), "desempenho": round(desempenho * 10, 1),
                        "companheiro": round(companheiro * 10, 1)},
        "metas": [{"titulo": m["titulo"], "tipo": m["tipo"], "status": m["status"],
                   "atual": m.get("atual")} for m in metas],
        "reputacao": {"valor": rep["valor"], "nivel": rep["nivel"],
                      "anterior": rep.get("anterior")},
    }


# ------------------------------------------------------------ gerar

def _momentos(conn, cid: int, ano: int) -> list[dict]:
    from . import halldafama
    ids = halldafama._temporadas(conn, halldafama._raiz(conn, cid))
    temporadas = [halldafama._temporada(conn, i) for i in ids]
    corridas = halldafama._resultados(conn, ids)
    return [m for m in halldafama._momentos(conn, ids, corridas, temporadas)
            if m["ano"] == ano and m["tipo"] not in ("frase", "premio")]


def gerar(conn, cid: int) -> dict | None:
    """Monta a gala (uma vez) quando a temporada termina."""
    from . import career, season, social
    c = _one(conn, "SELECT * FROM careers WHERE id = ?", (cid,))
    if not c or not c["finished"]:
        return None
    if _one(conn, "SELECT career_id FROM career_ceremony WHERE career_id = ?", (cid,)):
        return None
    tabela = career.standings(conn, cid)
    eu = next((p for p in tabela["pilotos"] if p["jogador"]), None)
    eq = next((e for e in tabela["construtores"] if e["equipe"] == c["team_name"]), None)
    premios = _premios(conn, cid, c, tabela)
    rv = season.rival(conn, cid, tabela)
    dados = {
        "ano": c["season_year"], "piloto": c["driver_name"], "equipe": c["team_name"],
        "numero": c["driver_number"], "campeao_jogador": bool(c["champion"]),
        "posicao": eu["pos"] if eu and eu["pontos"] > 0 else None,
        "posicao_equipe": eq["pos"] if eq and eq["pontos"] > 0 else None,
        "pontos": eu["pontos"] if eu else 0,
        "stats": career.stats(conn, cid),
        "top3": tabela["pilotos"][:3],
        "evolucao": _evolucao(conn, cid),
        "melhor_corrida": _melhor_corrida(conn, cid),
        "rival": rv and {"piloto": rv["piloto"], "equipe": rv["equipe"], "pos": rv["pos"],
                         "placar": {k: rv["placar"][k] for k in ("quali", "corrida")}},
        "momentos": _momentos(conn, cid, c["season_year"]),
        "premios": premios,
        "avaliacao": _avaliacao(conn, cid, c, tabela),
    }
    conn.execute("INSERT INTO career_ceremony (career_id, dados) VALUES (?, ?)",
                 (cid, json.dumps(dados, ensure_ascii=False)))
    _repercutir(conn, cid, c, dados)
    conn.commit()
    return dados


def _repercutir(conn, cid: int, c: dict, d: dict):
    """Noticias e posts da gala."""
    from . import social
    rnd = c["current_round"]
    ano, nome = d["ano"], c["driver_name"]
    pda = next((p for p in d["premios"] if p["codigo"] == "piloto_do_ano"), None)
    meus = [p for p in d["premios"] if p["jogador"] and p["codigo"] != "construtores"]
    if pda:
        news._publicar(conn, cid, rnd, "fato", "gala", "gala:piloto_do_ano",
                       f"{NOME_GALA} {ano}: {pda['vencedor']} é eleito o piloto do ano",
                       f"{pda['detalhe']}. {pda['criterio']}",
                       sujeito=pda["vencedor"], origem=pda["equipe"],
                       urgente=pda["jogador"])
    if meus:
        news._publicar(conn, cid, rnd, "fato", "gala", "gala:jogador",
                       f"{nome} sai da {NOME_GALA} com "
                       f"{_plural(len(meus), 'prêmio', 'prêmios')}",
                       ", ".join(p["titulo"] for p in meus) + ".",
                       sujeito=nome, origem=c["team_name"], urgente=True)
    av = d["avaliacao"]
    news._publicar(conn, cid, rnd, "futuro", "avaliacao", "gala:avaliacao",
                   f"{c['team_name']} dá nota {_br(av['nota'])} para o "
                   f"ano de {nome}",
                   f"{av['veredito']}. \"{av['fala']}\" ({av['fala_autor']}, ficção do "
                   "Paddock.)", sujeito=nome, origem=c["team_name"])
    # redes
    rng = random.Random(f"gala:{cid}")
    total = social.seguidores(conn, cid)
    tag = social._tag(social._sobrenome(nome))
    for p in meus:
        pag, h = rng.choice(social.PAGINAS)
        social._post(conn, cid, rnd, "temporada", "torcida", pag, f"@{h}",
                     f"{p['titulo']} {ano}: {nome}! 🏆 {p['detalhe']}.",
                     [tag, "#GalaDoPaddock"], total * 0.01, "positivo", rng)
    if pda and not pda["jogador"]:
        fa, hf = social._fa(rng)
        social._post(conn, cid, rnd, "temporada", "fa", fa, hf,
                     f"{pda['vencedor']} piloto do ano? Pra mim era o {social._sobrenome(nome)}. "
                     "Roubado! 😤", [tag, "#GalaDoPaddock"], total * 0.003, "negativo", rng)
    social._post(conn, cid, rnd, "temporada", "equipe", c["team_name"],
                 f"@{social._slug(c['team_name'])}",
                 f"Obrigado, {nome}, por {ano}. {av['veredito']}. 🙏",
                 [social._tag(c["team_name"]), "#GalaDoPaddock"], total * 0.006,
                 "positivo" if av["nota"] >= 5 else "neutro", rng)


# ------------------------------------------------------------ consultas

def _ao_vivo(conn, cid: int, d: dict) -> dict:
    """Partes que mudam depois da gala (coletiva final, redes)."""
    from . import coletiva, season, social
    c = _one(conn, "SELECT * FROM careers WHERE id = ?", (cid,))
    hist = _rows(conn, "SELECT seguidores, delta FROM career_social_followers WHERE "
                       "career_id = ? ORDER BY id", (cid,))
    fim = social.seguidores(conn, cid)
    inicio = (hist[0]["seguidores"] - hist[0]["delta"]) if hist else fim
    top = _one(conn, "SELECT * FROM career_social_posts WHERE career_id = ? AND "
                     "tipo_autor != 'jogador' AND origem != 'temporada' "
                     "ORDER BY curtidas DESC LIMIT 1", (cid,))
    press = _rows(conn, "SELECT status FROM career_press WHERE career_id = ?", (cid,))
    termo = social.termometro(conn, cid)
    serie = termo["por_etapa"]
    ofertas = [o for o in season.propostas(conn, cid) if o["career_id"] == cid]
    return {
        "frase_do_ano": coletiva.frase_do_ano(conn, cid),
        "coletiva": {"tons": coletiva.tons(conn, cid),
                     "respondidas": sum(1 for p in press if p["status"] == "respondida"),
                     "puladas": sum(1 for p in press if p["status"] == "pulada"),
                     "ajuste_reputacao": coletiva.ajuste_reputacao(conn, cid)},
        "relacoes": coletiva.relacoes(conn, cid),
        "redes": {"inicio": inicio, "fim": fim, "delta": fim - inicio,
                  "humor_medio": round(sum(x["valor"] for x in serie) / len(serie))
                  if serie else None,
                  "post_do_ano": top},
        "propostas": [{"equipe": o["equipe"], "tipo": o["tipo"], "papel": o["papel"],
                       "status": o["status"]} for o in ofertas],
        "proxima_temporada": c["season_year"] + 1 in cd.SEASONS,
    }


def obter(conn, cid: int) -> dict:
    c = _one(conn, "SELECT * FROM careers WHERE id = ?", (cid,))
    if not c:
        raise KeyError("carreira não existe")
    if not c["finished"]:
        raise ValueError("a cerimônia acontece quando a temporada termina")
    gerar(conn, cid)
    row = _one(conn, "SELECT * FROM career_ceremony WHERE career_id = ?", (cid,))
    d = json.loads(row["dados"])
    return {**d, **_ao_vivo(conn, cid, d), "vista": bool(row["vista"]), "nome": NOME_GALA}


def marcar_vista(conn, cid: int) -> dict:
    if not _one(conn, "SELECT career_id FROM career_ceremony WHERE career_id = ?", (cid,)):
        raise KeyError("cerimônia não existe")
    conn.execute("UPDATE career_ceremony SET vista = 1 WHERE career_id = ?", (cid,))
    conn.commit()
    return {"ok": True}


def status(conn, cid: int) -> dict | None:
    """Pra badge/aviso: existe e ja foi vista?"""
    row = _one(conn, "SELECT vista FROM career_ceremony WHERE career_id = ?", (cid,))
    return {"vista": bool(row["vista"])} if row else None


def premios_do_jogador(conn, cid: int) -> list[dict]:
    """Premios que o jogador levou na gala da temporada (pro hall da fama)."""
    row = _one(conn, "SELECT dados FROM career_ceremony WHERE career_id = ?", (cid,))
    if not row:
        return []
    d = json.loads(row["dados"])
    return [p for p in d["premios"] if p["jogador"] and p["codigo"] != "construtores"]
