"""Noticias e rumores da carreira (o "mercado" do Paddock).

Tres tipos de texto, com regras diferentes:

    fato     - manchete montada so com o que foi capturado: vencedor, lider,
               duelo de companheiros, matematica do titulo. Nada inventado.
    rumor    - ficcao rotulada, publicada por veiculos ficticios com
               confiabilidade alta/media/baixa. Os rumores de alta e media
               nascem dos numeros reais (quem apanha do companheiro, quem
               rende acima do carro); os de baixa sao fofoca.
    oficial  - troca de equipe que o JOGO fez, detectada pelo grid que chega
               na telemetria. E a unica fonte de verdade sobre o mercado:
               o Paddock nao troca ninguem de lugar.

"futuro" e a categoria do que fala do proprio jogador (interesse de equipes,
pressao, e o que ele registra pelo botao "Aconteceu no jogo").

Rumor fica 'aberto' ate o grid decidir: troca que bate vira 'confirmado' na
hora; na virada de temporada o que sobrou aberto vira 'confirmado' ou
'nao_confirmado' conforme o grid da primeira corrida do ano novo.
"""

from __future__ import annotations

import random

from . import career_data as cd

SCHEMA = """
CREATE TABLE IF NOT EXISTS career_news (
    id             INTEGER PRIMARY KEY AUTOINCREMENT,
    career_id      INTEGER,
    round          INTEGER,
    categoria      TEXT,          -- fato | rumor | futuro | oficial
    tipo           TEXT,          -- vencedor, lider, pressao, monitora, ...
    chave          TEXT,          -- evita publicar a mesma noticia duas vezes
    manchete       TEXT,
    texto          TEXT,
    veiculo        TEXT,          -- so rumor
    confiabilidade TEXT,          -- alta | media | baixa
    sujeito        TEXT,          -- piloto de quem a noticia fala
    equipe_origem  TEXT,
    equipe_alvo    TEXT,
    status         TEXT,          -- rumor: aberto | confirmado | nao_confirmado
    urgente        INTEGER DEFAULT 0,
    lida           INTEGER DEFAULT 0,
    criada_em      TEXT DEFAULT CURRENT_TIMESTAMP
);
CREATE UNIQUE INDEX IF NOT EXISTS career_news_chave ON career_news (career_id, chave);
"""

VEICULOS = {
    "alta": "Bandeira Quadriculada",
    "media": "Revista Curva 1",
    "baixa": "Zona de DRS",
}

EVENTOS_JOGO = {
    "reuniao_secreta": "Reunião secreta",
    "proposta": "Proposta de contrato",
    "renovacao": "Conversa de renovação",
}

# fatias da temporada (etapa / total) em que cada coisa acontece
INICIO_PRESSAO, FIM_PRESSAO = 0.15, 0.70
INICIO_FUTURO = 0.30
INICIO_RENOVACAO = 0.55
ETAPAS_MATEMATICA = 4     # matematica do titulo nas ultimas N etapas


def init(conn):
    conn.executescript(SCHEMA)
    conn.commit()


# ------------------------------------------------------------ helpers

def _rows(conn, sql, params=()):
    return [dict(r) for r in conn.execute(sql, params).fetchall()]


def _one(conn, sql, params=()):
    r = conn.execute(sql, params).fetchone()
    return dict(r) if r else None


def _publicar(conn, cid: int, rnd: int | None, categoria: str, tipo: str, chave: str,
              manchete: str, texto: str = "", veiculo_conf: str | None = None,
              sujeito: str | None = None, origem: str | None = None,
              alvo: str | None = None, urgente: bool = False) -> dict | None:
    """Grava a noticia se a chave ainda nao existe. Devolve a noticia ou None."""
    if _one(conn, "SELECT id FROM career_news WHERE career_id = ? AND chave = ?",
            (cid, chave)):
        return None
    status = "aberto" if categoria in ("rumor", "futuro") and veiculo_conf else None
    cur = conn.execute(
        """INSERT INTO career_news (career_id, round, categoria, tipo, chave, manchete,
                                    texto, veiculo, confiabilidade, sujeito,
                                    equipe_origem, equipe_alvo, status, urgente)
           VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
        (cid, rnd, categoria, tipo, chave, manchete, texto,
         VEICULOS.get(veiculo_conf) if veiculo_conf else None, veiculo_conf,
         sujeito, origem, alvo, status, int(urgente)))
    return _one(conn, "SELECT * FROM career_news WHERE id = ?", (cur.lastrowid,))


def _carreira(conn, cid):
    return _one(conn, "SELECT * FROM careers WHERE id = ?", (cid,))


def _linhagem(conn, cid: int) -> list[int]:
    out, atual = [], cid
    while atual and atual not in out:
        out.append(atual)
        c = _one(conn, "SELECT parent_id FROM careers WHERE id = ?", (atual,))
        atual = c and c["parent_id"]
    return out


def _tier(c: dict | int, equipe: str | None) -> int:
    """c: a carreira (grid dela) ou o ano, nas chamadas antigas."""
    return cd.tier_of(c, equipe)


def _progresso(conn, cid: int, rnd: int) -> float:
    total = _one(conn, "SELECT COUNT(*) n FROM career_rounds WHERE career_id = ?",
                 (cid,))["n"] or 1
    return rnd / total


def _corridas(conn, cid: int) -> list[dict]:
    """Corridas capturadas da carreira, com o resultado de todo o grid.
    O carro do jogador sai com o nome da carreira."""
    c = _carreira(conn, cid)
    sessoes = _rows(conn, """SELECT cs.round, cs.session_uid, s.player_idx
                             FROM career_sessions cs
                             JOIN sessions s ON s.session_uid = cs.session_uid
                             WHERE cs.career_id = ? AND cs.round IS NOT NULL
                               AND cs.categoria = 'corrida'
                             ORDER BY cs.round""", (cid,))
    out = []
    for s in sessoes:
        linhas = []
        for r in _rows(conn, "SELECT * FROM results WHERE session_uid = ? "
                             "ORDER BY position", (s["session_uid"],)):
            jogador = r["vehicle_idx"] == s["player_idx"]
            # equipe sempre a da telemetria: e ela que mostra troca de assento,
            # inclusive a do jogador
            linhas.append({
                "nome": c["driver_name"] if jogador else r["driver_name"],
                "equipe": r["team_name"],
                "pos": r["position"], "grid": r["grid_position"],
                "dnf": r["result_status"] not in ("terminou", "ativo"),
                "jogador": jogador,
            })
        out.append({"round": s["round"], "uid": s["session_uid"], "linhas": linhas})
    return out


def _duelos(corridas: list[dict]) -> dict[str, dict]:
    """Duelo interno de cada piloto contra o companheiro, nas corridas capturadas.
    Chave = nome do piloto."""
    out: dict[str, dict] = {}
    for corr in corridas:
        por_equipe: dict[str, list] = {}
        for l in corr["linhas"]:
            por_equipe.setdefault(l["equipe"], []).append(l)
        for equipe, dupla in por_equipe.items():
            if len(dupla) != 2:
                continue
            a, b = dupla
            if a["dnf"] and b["dnf"]:
                continue
            if a["dnf"] != b["dnf"]:
                venc, perd = (b, a) if a["dnf"] else (a, b)
            else:
                venc, perd = (a, b) if a["pos"] < b["pos"] else (b, a)
            for eu, outro, ganhou in ((venc, perd, True), (perd, venc, False)):
                d = out.setdefault(eu["nome"], {
                    "piloto": eu["nome"], "equipe": equipe, "companheiro": outro["nome"],
                    "vitorias": 0, "derrotas": 0, "seq": 0, "jogador": eu["jogador"],
                    "chegadas": []})
                d["equipe"], d["companheiro"] = equipe, outro["nome"]
                if ganhou:
                    d["vitorias"] += 1
                    d["seq"] = d["seq"] + 1 if d["seq"] > 0 else 1
                else:
                    d["derrotas"] += 1
                    d["seq"] = d["seq"] - 1 if d["seq"] < 0 else -1
                if not eu["dnf"]:
                    d["chegadas"].append(eu["pos"])
    for d in out.values():
        d["total"] = d["vitorias"] + d["derrotas"]
        d["media"] = (sum(d["chegadas"]) / len(d["chegadas"])) if d["chegadas"] else None
    return out


def _ordinal(n: int) -> str:
    return f"{n}ª"


def _plural(n: int, um: str, varios: str) -> str:
    return f"{n} {um if n == 1 else varios}"


def _marco(seq: int) -> bool:
    """Sequencias que viram manchete: 3, 5, 10, 15..."""
    return seq in (3, 5) or (seq >= 10 and seq % 5 == 0)


# ------------------------------------------------------------ fatos

def _fatos(conn, cid, rnd, c, corridas, duelos, tabela, gp) -> list[dict]:
    novas = []
    corrida = next((x for x in corridas if x["round"] == rnd), None)
    pub = lambda *a, **kw: novas.append(_publicar(conn, cid, rnd, *a, **kw))

    if corrida:
        chegada = [l for l in corrida["linhas"] if not l["dnf"]]
        if chegada:
            v = chegada[0]
            podio = [l["nome"] for l in chegada[1:3]]
            largou = f"Largou em P{v['grid']}. " if v["grid"] else ""
            resto = f"{' e '.join(podio)} completam o pódio." if podio else ""
            if v["jogador"]:
                pub("fato", "vencedor", f"vencedor:{rnd}",
                    f"{v['nome']} vence o {gp} com a {v['equipe']}", largou + resto,
                    sujeito=v["nome"], origem=v["equipe"])
            else:
                pub("fato", "vencedor", f"vencedor:{rnd}",
                    f"{v['nome']} vence o {gp}", largou + resto,
                    sujeito=v["nome"], origem=v["equipe"])
        eu = next((l for l in corrida["linhas"] if l["jogador"]), None)
        if eu and not (chegada and chegada[0] is eu):
            if eu["dnf"]:
                pub("fato", "abandono", f"abandono:{rnd}",
                    f"Abandono custa caro a {eu['nome']} no {gp}",
                    "O carro não chegou à bandeirada e a etapa termina sem pontos.",
                    sujeito=eu["nome"], origem=eu["equipe"])
            elif eu["pos"] <= 3:
                pub("fato", "podio", f"podio:{rnd}",
                    f"Pódio para {eu['nome']} no {gp}: P{eu['pos']}",
                    f"Largou em P{eu['grid']}." if eu["grid"] else "",
                    sujeito=eu["nome"], origem=eu["equipe"])

    # duelo interno do jogador
    meu = next((d for d in duelos.values() if d["jogador"]), None)
    if corrida and meu and _marco(abs(meu["seq"])):
        placar = f"Duelo interno na temporada: {meu['vitorias']} a {meu['derrotas']}."
        if meu["seq"] > 0:
            pub("fato", "duelo", f"duelo:{rnd}",
                f"{meu['piloto']} bate {meu['companheiro']} pela "
                f"{_ordinal(meu['seq'])} vez seguida", placar,
                sujeito=meu["piloto"], origem=meu["equipe"])
        else:
            pub("fato", "duelo", f"duelo:{rnd}",
                f"{meu['companheiro']} leva a melhor sobre {meu['piloto']} pela "
                f"{_ordinal(-meu['seq'])} vez seguida", placar,
                sujeito=meu["piloto"], origem=meu["equipe"])

    # lider do campeonato
    pil = tabela["pilotos"]
    if corrida and pil and pil[0]["pontos"] > 0:
        lider = pil[0]
        ultima = _one(conn, "SELECT sujeito FROM career_news WHERE career_id = ? AND "
                            "tipo = 'lider' ORDER BY id DESC LIMIT 1", (cid,))
        if not ultima or ultima["sujeito"] != lider["piloto"]:
            vice = pil[1] if len(pil) > 1 else None
            texto = f"{lider['pontos']} pontos"
            if vice:
                texto += f", {lider['pontos'] - vice['pontos']} à frente de {vice['piloto']}"
            pub("fato", "lider", f"lider:{rnd}",
                f"{lider['piloto']} assume a liderança do campeonato", texto + ".",
                sujeito=lider["piloto"], origem=lider["equipe"])

    # sob pressao: apanha do companheiro com frequencia
    prog = _progresso(conn, cid, rnd)
    if INICIO_PRESSAO <= prog <= FIM_PRESSAO:
        # os mais surrados primeiro, no maximo 2 por etapa
        sob = sorted((d for d in duelos.values()
                      if d["total"] >= 5 and d["vitorias"] <= d["total"] * 0.25),
                     key=lambda d: (d["vitorias"] / d["total"], d["piloto"]))
        publicadas = 0
        for d in sob:
            if publicadas >= 2:
                break
            if _one(conn, "SELECT id FROM career_news WHERE career_id = ? AND chave = ?",
                    (cid, f"pressao:{d['piloto']}")):
                continue
            publicadas += 1
            cat = "futuro" if d["jogador"] else "fato"
            pub(cat, "pressao", f"pressao:{d['piloto']}",
                f"{d['piloto']} sob pressão na {d['equipe']}",
                f"Terminou atrás de {d['companheiro']} em {d['derrotas']} das "
                f"{d['total']} corridas da temporada.",
                sujeito=d["piloto"], origem=d["equipe"])

    # matematica do titulo
    pendentes = _rows(conn, "SELECT has_sprint FROM career_rounds WHERE career_id = ? "
                            "AND status = 'pending'", (cid,))
    if pil and pil[0]["pontos"] > 0:
        if pendentes and len(pendentes) <= ETAPAS_MATEMATICA:
            maximo = sum(25 + (8 if p["has_sprint"] else 0) for p in pendentes)
            vivos = [p for p in pil if pil[0]["pontos"] - p["pontos"] <= maximo]
            if len(vivos) == 1:
                pub("fato", "titulo", "titulo:decidido",
                    f"{pil[0]['piloto']} é campeão com "
                    f"{_plural(len(pendentes), 'etapa', 'etapas')} de sobra",
                    f"Ninguém alcança mais os {pil[0]['pontos']} pontos.",
                    sujeito=pil[0]["piloto"], origem=pil[0]["equipe"], urgente=True)
            else:
                nomes = ", ".join(p["piloto"] for p in vivos)
                pub("fato", "titulo", f"titulo:{rnd}",
                    f"Matemática do título: faltando "
                    f"{_plural(len(pendentes), 'etapa', 'etapas')}, "
                    f"{len(vivos)} pilotos ainda podem ser campeões",
                    f"Ainda no páreo: {nomes}. Estão em jogo até {maximo} pontos.")
        elif not pendentes:
            novas += _retrospectiva(conn, cid, rnd, c, tabela, duelos)
    return [n for n in novas if n]


def _retrospectiva(conn, cid, rnd, c, tabela, duelos) -> list[dict]:
    out = []
    pil, eq = tabela["pilotos"], tabela["construtores"]
    ano = c["season_year"]
    pub = lambda *a, **kw: out.append(_publicar(conn, cid, rnd, *a, **kw))
    campeao = pil[0]
    pub("fato", "retrospectiva", "retro:campeao",
        f"Retrospectiva {ano}: {campeao['piloto']} é o campeão",
        f"{campeao['pontos']} pontos, "
        f"{_plural(campeao['vitorias'], 'vitória', 'vitórias')} e "
        f"{_plural(campeao['podios'], 'pódio', 'pódios')} nas corridas da carreira.",
        sujeito=campeao["piloto"], origem=campeao["equipe"], urgente=True)
    if eq:
        pub("fato", "retrospectiva", "retro:construtores",
            f"{eq[0]['equipe']} fica com o título de construtores",
            f"{eq[0]['pontos']} pontos somados pela dupla.", origem=eq[0]["equipe"])
    # decepcao: piloto de equipe de ponta mais baixo na tabela
    ponta = [p for p in pil if _tier(c, p["equipe"]) == 1 and not p["jogador"]]
    if ponta:
        pior = ponta[-1]
        pub("fato", "retrospectiva", "retro:decepcao",
            f"Decepção do ano: {pior['piloto']} termina em P{pior['pos']}",
            f"Pouco para quem tinha carro da {pior['equipe']}.",
            sujeito=pior["piloto"], origem=pior["equipe"])
    # surpresa: melhor piloto de equipe do fundo
    fundo = [p for p in pil if _tier(c, p["equipe"]) == 3 and not p["jogador"]]
    if fundo and fundo[0]["pontos"] > 0:
        s = fundo[0]
        pub("fato", "retrospectiva", "retro:surpresa",
            f"Surpresa do ano: {s['piloto']} leva a {s['equipe']} a P{s['pos']}",
            f"{s['pontos']} pontos com um carro de fim de grid.",
            sujeito=s["piloto"], origem=s["equipe"])
    eu = next((p for p in pil if p["jogador"]), None)
    if eu:
        pub("futuro", "retrospectiva", "retro:jogador",
            f"{eu['piloto']} fecha {ano} em P{eu['pos']}",
            f"{eu['pontos']} pontos e {_plural(eu['vitorias'], 'vitória', 'vitórias')} "
            f"pela {eu['equipe']}. "
            "As mudanças de grid para a próxima temporada aparecem na primeira "
            "corrida do ano novo.",
            sujeito=eu["piloto"], origem=eu["equipe"])
    return out


# ------------------------------------------------------------ rumores

def _rumores(conn, cid, rnd, c, duelos, rng) -> list[dict]:
    prog = _progresso(conn, cid, rnd)
    if rnd < 2:
        return []
    ano = c["season_year"]
    proximo = ano + 1
    equipes = sorted({d["equipe"] for d in duelos.values()})
    candidatos = []   # (prioridade, categoria, tipo, chave, manchete, conf, sujeito, origem, alvo)

    for d in duelos.values():
        if d["jogador"] or d["total"] < 3:
            continue
        taxa = d["vitorias"] / d["total"]
        tier = _tier(c, d["equipe"])
        # vaga em risco: apanha do companheiro
        if taxa <= 0.35:
            conf = "alta" if taxa <= 0.25 and d["total"] >= 5 else "media"
            manchete = rng.choice([
                f"Vaga de {d['piloto']} na {d['equipe']} entra em discussão",
                f"{d['equipe']} avalia o futuro de {d['piloto']}",
            ])
            candidatos.append((2, "rumor", "vaga", f"rumor:vaga:{d['piloto']}",
                               manchete, conf, d["piloto"], d["equipe"], None))
        # rende acima do carro: equipe maior de olho
        meta = cd.TIER_TARGET.get(tier, 8)
        if d["media"] is not None and d["media"] <= meta - 1 and taxa >= 0.5:
            maiores = [e for e in equipes if e != d["equipe"] and _tier(c, e) < tier]
            if not maiores and tier == 1:
                maiores = [e for e in equipes if e != d["equipe"] and _tier(c, e) == 1]
            if maiores:
                alvo = rng.choice(maiores)
                conf = "alta" if taxa >= 0.7 else "media"
                candidatos.append((2, "rumor", "monitora",
                                   f"rumor:monitora:{d['piloto']}:{alvo}",
                                   f"{alvo} monitora {d['piloto']} para {proximo}",
                                   conf, d["piloto"], d["equipe"], alvo))
        # renovacao: quem domina o companheiro na reta final
        if prog >= INICIO_RENOVACAO and taxa >= 0.6:
            candidatos.append((1, "rumor", "renovacao",
                               f"rumor:renovacao:{d['piloto']}",
                               f"{d['equipe']} quer renovar com {d['piloto']}",
                               "alta" if taxa >= 0.75 else "media",
                               d["piloto"], d["equipe"], d["equipe"]))

    # fofoca: qualquer um em qualquer lugar
    outros = [d for d in duelos.values() if not d["jogador"]]
    if outros and len(equipes) > 1:
        d = rng.choice(outros)
        alvo = rng.choice([e for e in equipes if e != d["equipe"]])
        manchete = rng.choice([
            f"{d['piloto']} teria sondado vaga na {alvo}",
            f"Empresário de {d['piloto']} visto no motorhome da {alvo}",
            f"{alvo} teria feito consulta por {d['piloto']}",
        ])
        candidatos.append((0, "rumor", "fofoca", f"rumor:fofoca:{d['piloto']}:{alvo}",
                           manchete, "baixa", d["piloto"], d["equipe"], alvo))

    quantos = 1 if prog < 0.35 else 2 if prog < 0.7 else 3
    rng.shuffle(candidatos)
    candidatos.sort(key=lambda x: -x[0])
    out = []
    for _p, cat, tipo, chave, manchete, conf, suj, orig, alvo in candidatos:
        if len(out) >= quantos:
            break
        texto = _texto_rumor(tipo, suj, orig, alvo, duelos.get(suj))
        n = _publicar(conn, cid, rnd, cat, tipo, chave, manchete, texto, conf,
                      suj, orig, alvo)
        if n:
            out.append(n)
    return out


def _texto_rumor(tipo, suj, orig, alvo, d) -> str:
    placar = (f" No duelo interno, {d['vitorias']} a {d['derrotas']} contra "
              f"{d['companheiro']}." if d else "")
    if tipo == "vaga":
        return f"Gente da {orig} estaria incomodada com o rendimento.{placar}"
    if tipo == "monitora":
        return f"O rendimento na {orig} teria chamado atenção.{placar}"
    if tipo == "renovacao":
        return f"A equipe quer evitar assédio de rivais.{placar}"
    return "Ninguém confirma. Fonte de bastidor."


# ------------------------------------------------------------ seu futuro

def _futuro(conn, cid, rnd, c, rng) -> list[dict]:
    prog = _progresso(conn, cid, rnd)
    if prog < INICIO_FUTURO:
        return []
    # no maximo uma noticia de futuro a cada 3 etapas
    recente = _one(conn, "SELECT round FROM career_news WHERE career_id = ? AND "
                         "categoria = 'futuro' AND tipo IN ('interesse', 'segurar') "
                         "ORDER BY id DESC LIMIT 1", (cid,))
    if recente and rnd - (recente["round"] or 0) < 3:
        return []
    res = _rows(conn, "SELECT position, dnf, teammate_pos FROM career_results WHERE "
                      "career_id = ? AND kind = 'corrida'", (cid,))
    chegadas = [r["position"] for r in res if not r["dnf"] and r["position"]]
    if len(chegadas) < 3:
        return []
    media = sum(chegadas) / len(chegadas)
    duelo = [r for r in res if r["teammate_pos"] and r["position"]]
    taxa = (sum(1 for r in duelo if not r["dnf"] and r["position"] < r["teammate_pos"])
            / len(duelo)) if duelo else 0.5
    ano = c["season_year"]
    tier = _tier(c, c["team_name"])
    meta = cd.TIER_TARGET.get(tier, 8)
    if media > meta or taxa < 0.5:
        return []
    equipes = [t["name"] for t in cd.teams_of(c) if t["name"] != c["team_name"]]
    maiores = [e for e in equipes if _tier(c, e) < tier] or \
              [e for e in equipes if _tier(c, e) == 1]
    conf = "alta" if taxa >= 0.7 and media <= meta - 1 else "media"
    resumo = (f"Média de chegada P{media:.1f} (meta da equipe P{meta}) e "
              f"{round(taxa * 100)}% de vitórias sobre o companheiro.")
    # cada equipe demonstra interesse uma vez por temporada
    ja = {r["equipe_alvo"] for r in _rows(
        conn, "SELECT equipe_alvo FROM career_news WHERE career_id = ? AND "
              "tipo = 'interesse'", (cid,))}
    maiores = [e for e in maiores if e not in ja]
    if rng.random() < 0.6 and maiores:
        alvo = rng.choice(maiores)
        n = _publicar(conn, cid, rnd, "futuro", "interesse",
                      f"futuro:interesse:{alvo}",
                      f"{alvo} acompanha de perto o piloto da {c['team_name']}",
                      f"{c['driver_name']} estaria na lista para {ano + 1}. {resumo}",
                      conf, c["driver_name"], c["team_name"], alvo)
    else:
        n = _publicar(conn, cid, rnd, "futuro", "segurar", f"futuro:segurar:{rnd}",
                      f"{c['team_name']} quer segurar {c['driver_name']}",
                      f"A equipe teme perder o piloto para um rival. {resumo}",
                      conf, c["driver_name"], c["team_name"], c["team_name"])
    return [n] if n else []


# ------------------------------------------------------------ grid real

def _grid_anterior(conn, cid: int, antes_de: str) -> dict[str, str]:
    """Ultima equipe conhecida de cada piloto, nas sessoes ligadas da linhagem
    anteriores a `antes_de` (started_at)."""
    ids = _linhagem(conn, cid)
    marcas = ",".join("?" * len(ids))
    sessoes = _rows(conn, f"""
        SELECT s.session_uid, s.player_idx, ca.driver_name
        FROM career_sessions cs
        JOIN sessions s ON s.session_uid = cs.session_uid
        JOIN careers ca ON ca.id = cs.career_id
        WHERE cs.career_id IN ({marcas}) AND cs.round IS NOT NULL
          AND s.started_at < ?
        ORDER BY s.started_at""", (*ids, antes_de))
    ultimo: dict[str, str] = {}
    for s in sessoes:
        for r in _rows(conn, "SELECT vehicle_idx, driver_name, team_name FROM results "
                             "WHERE session_uid = ?", (s["session_uid"],)):
            nome = s["driver_name"] if r["vehicle_idx"] == s["player_idx"] \
                else r["driver_name"]
            ultimo[nome] = r["team_name"]
    return ultimo


def _rumores_abertos(conn, cid: int) -> list[dict]:
    ids = _linhagem(conn, cid)
    marcas = ",".join("?" * len(ids))
    return _rows(conn, f"""SELECT n.*, ca.season_year AS ano FROM career_news n
                           JOIN careers ca ON ca.id = n.career_id
                           WHERE n.career_id IN ({marcas}) AND n.status = 'aberto'""",
                 tuple(ids))


def _rumor_bate(r: dict, equipe_atual: str | None) -> bool:
    if not equipe_atual:
        return False
    if r["equipe_alvo"]:
        return equipe_atual == r["equipe_alvo"]
    return equipe_atual != r["equipe_origem"]   # vaga em risco: saiu da equipe


def _grid_real(conn, cid, rnd, c, corridas, gp) -> list[dict]:
    corrida = next((x for x in corridas if x["round"] == rnd), None)
    if not corrida:
        return []
    s = _one(conn, "SELECT started_at FROM sessions WHERE session_uid = ?",
             (corrida["uid"],))
    antes = _grid_anterior(conn, cid, s["started_at"])
    atual = {l["nome"]: l["equipe"] for l in corrida["linhas"]}
    abertos = _rumores_abertos(conn, cid)
    out = []

    def acertos(nome, equipe):
        txt = []
        for r in abertos:
            if r["sujeito"] == nome and r["status"] == "aberto" and _rumor_bate(r, equipe):
                conn.execute("UPDATE career_news SET status = 'confirmado' WHERE id = ?",
                             (r["id"],))
                r["status"] = "confirmado"
                txt.append(f"{r['veiculo']} tinha antecipado na etapa {r['round']} "
                           f"de {r['ano']}.")
        return " ".join(txt)

    if antes:
        for nome, equipe in atual.items():
            anterior = antes.get(nome)
            if anterior == equipe:
                continue
            if anterior:
                n = _publicar(conn, cid, rnd, "oficial", "troca",
                              f"oficial:{nome}:{equipe}",
                              f"OFICIAL: {nome} agora corre pela {equipe}",
                              f"Confirmado pelo grid do jogo no {gp}. Antes: {anterior}. "
                              + acertos(nome, equipe),
                              sujeito=nome, origem=anterior, alvo=equipe, urgente=True)
            else:
                n = _publicar(conn, cid, rnd, "oficial", "estreia",
                              f"estreia:{nome}:{equipe}",
                              f"OFICIAL: {nome} estreia pela {equipe}",
                              f"Apareceu no grid do jogo no {gp}. " + acertos(nome, equipe),
                              sujeito=nome, alvo=equipe, urgente=True)
            if n:
                out.append(n)

    # primeira corrida de uma temporada nova: o grid decide o que sobrou aberto
    primeira = corridas and corridas[0]["round"] == rnd
    if primeira and c["parent_id"]:
        for r in abertos:
            if r["status"] != "aberto" or r["career_id"] == cid:
                continue
            ok = _rumor_bate(r, atual.get(r["sujeito"]))
            conn.execute("UPDATE career_news SET status = ? WHERE id = ?",
                         ("confirmado" if ok else "nao_confirmado", r["id"]))
    return out


# ------------------------------------------------------------ entradas

def ao_criar(conn, cid: int, meta: int):
    """Previa da temporada."""
    c = _carreira(conn, cid)
    total = _one(conn, "SELECT COUNT(*) n FROM career_rounds WHERE career_id = ?",
                 (cid,))["n"]
    if c.get("calendario_livre"):
        texto = ("Calendário livre: cada fim de semana que você correr no jogo vira "
                 "uma etapa. Os rumores de mercado começam depois da primeira corrida.")
    else:
        texto = (f"{total} etapas no calendário. Os rumores de mercado começam depois "
                 "da primeira corrida.")
    if c["parent_id"]:
        texto += (" Mudanças de equipe para este ano são confirmadas pelo grid do "
                  "jogo na primeira corrida.")
    _publicar(conn, cid, 1, "fato", "previa", "previa",
              f"Temporada {c['season_year']}: {c['team_name']} começa mirando P{meta}",
              texto, sujeito=c["driver_name"], origem=c["team_name"])
    conn.commit()


def ao_fechar_etapa(conn, cid: int, rnd: int, standings: dict) -> list[dict]:
    """Gera as noticias de uma etapa encerrada (corrida, resultado manual ou
    etapa pulada). Devolve as noticias urgentes, pros avisos do app."""
    c = _carreira(conn, cid)
    r = _one(conn, "SELECT gp_name FROM career_rounds WHERE career_id = ? AND round = ?",
             (cid, rnd))
    gp = r["gp_name"] if r else f"etapa {rnd}"
    corridas = _corridas(conn, cid)
    duelos = _duelos(corridas)
    rng = random.Random(f"{cid}:{rnd}")
    novas = []
    novas += _grid_real(conn, cid, rnd, c, corridas, gp)
    novas += _fatos(conn, cid, rnd, c, corridas, duelos, standings, gp)
    novas += _rumores(conn, cid, rnd, c, duelos, rng)
    novas += _futuro(conn, cid, rnd, c, rng)
    conn.commit()
    return [n for n in novas if n and n["urgente"]]


def registrar_evento_jogo(conn, cid: int, tipo: str, equipe: str) -> dict:
    """O jogador conta algo que aconteceu no jogo (o UDP nao manda isso)."""
    c = _carreira(conn, cid)
    if not c:
        raise KeyError("carreira não existe")
    if tipo not in EVENTOS_JOGO:
        raise ValueError("tipo inválido")
    nomes = [t["name"] for t in cd.teams_of(c)]
    if equipe not in nomes:
        raise ValueError("equipe inválida para a temporada")
    if tipo != "renovacao" and equipe == c["team_name"]:
        raise ValueError("escolha uma equipe diferente da sua")
    piloto, minha = c["driver_name"], c["team_name"]
    rnd = c["current_round"]
    seq = _one(conn, "SELECT COUNT(*) n FROM career_news WHERE career_id = ?",
               (cid,))["n"]
    if tipo == "reuniao_secreta":
        manchete = f"{piloto} teria se reunido com a {equipe}"
        texto = (f"Encontro longe do paddock, sem ninguém da {minha} por perto. "
                 "Nenhum dos lados comenta.")
        conf, alvo = "media", equipe
    elif tipo == "proposta":
        manchete = f"{equipe} faz proposta a {piloto}"
        texto = f"A oferta seria para {c['season_year'] + 1}. A {minha} já sabe."
        conf, alvo = "alta", equipe
    else:
        manchete = f"{minha} e {piloto} negociam renovação"
        texto = "As conversas teriam avançado nas últimas semanas."
        conf, alvo, equipe = "alta", minha, minha
    n = _publicar(conn, cid, rnd, "futuro", f"jogo_{tipo}", f"jogo:{tipo}:{seq}",
                  manchete, texto, conf, piloto, minha, alvo)
    conn.commit()
    return n


def listar(conn, cid: int, categoria: str | None = None) -> dict:
    if not _carreira(conn, cid):
        raise KeyError("carreira não existe")
    sql = "SELECT * FROM career_news WHERE career_id = ?"
    params: tuple = (cid,)
    if categoria:
        sql += " AND categoria = ?"
        params += (categoria,)
    noticias = _rows(conn, sql + " ORDER BY id DESC", params)
    nao_lidas = _one(conn, "SELECT COUNT(*) n FROM career_news WHERE career_id = ? "
                           "AND lida = 0", (cid,))["n"]
    return {"noticias": noticias, "nao_lidas": nao_lidas, "placar": placar(conn, cid)}


def placar(conn, cid: int) -> list[dict]:
    """Acertos de cada veiculo nos rumores ja decididos (toda a linhagem)."""
    ids = _linhagem(conn, cid)
    marcas = ",".join("?" * len(ids))
    out = []
    for conf, nome in VEICULOS.items():
        r = _one(conn, f"""SELECT
                SUM(status = 'confirmado') ok, SUM(status = 'nao_confirmado') falhou,
                SUM(status = 'aberto') aberto
            FROM career_news WHERE career_id IN ({marcas}) AND confiabilidade = ?""",
                 (*ids, conf))
        out.append({"veiculo": nome, "confiabilidade": conf,
                    "confirmados": r["ok"] or 0, "nao_confirmados": r["falhou"] or 0,
                    "abertos": r["aberto"] or 0})
    return out


def marcar_lidas(conn, cid: int):
    conn.execute("UPDATE career_news SET lida = 1 WHERE career_id = ?", (cid,))
    conn.commit()


def ultimas(conn, cid: int, n: int = 3) -> list[dict]:
    return _rows(conn, "SELECT * FROM career_news WHERE career_id = ? "
                       "ORDER BY id DESC LIMIT ?", (cid, n))


def urgentes_recentes(conn, cid: int) -> list[str]:
    return [r["manchete"] for r in _rows(
        conn, """SELECT manchete FROM career_news WHERE career_id = ? AND urgente = 1
                 AND criada_em >= datetime('now', '-20 seconds')""", (cid,))]
