"""Rede social ficticia da carreira ("Arquibancada").

Fas, paginas de torcida, jornalistas ficticios, equipes e pilotos reagem ao
que aconteceu na etapa e ao que o jogador disse na coletiva. Tudo e ficcao
rotulada, gerada a partir do resultado capturado: ninguem posta sobre algo
que nao aconteceu. Nao usa marca de rede social real.

O jogador tem um perfil com seguidores. O numero sobe ou desce com o
resultado (vitoria, podio, abandono...), com o titulo e com o tom das
respostas na coletiva (polemica engaja, diplomacia nao). Na temporada
seguinte o perfil continua de onde parou.
"""

from __future__ import annotations

import random
import re
import unicodedata

from . import career_data as cd

SCHEMA = """
CREATE TABLE IF NOT EXISTS career_social_posts (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    career_id     INTEGER,
    round         INTEGER,
    origem        TEXT,          -- resultado | coletiva | temporada
    tipo_autor    TEXT,          -- fa | torcida | jornalista | equipe | piloto
    autor         TEXT,
    handle        TEXT,
    texto         TEXT,
    hashtags      TEXT,          -- separadas por espaco
    curtidas      INTEGER,
    repostagens   INTEGER,
    humor         TEXT,          -- positivo | negativo | neutro
    criada_em     TEXT DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS career_social_followers (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    career_id   INTEGER,
    round       INTEGER,
    seguidores  INTEGER,
    delta       INTEGER,
    motivo      TEXT
);
"""

NOME_REDE = "Arquibancada"

BASE_SEGUIDORES = {1: 180_000, 2: 70_000, 3: 30_000}

# variacao de seguidores pelo resultado da corrida (fracao)
VARIACAO_RESULTADO = {
    "vitoria": 0.05, "podio": 0.025, "pontos_acima": 0.015, "pontos": 0.007,
    "fora": -0.003, "abandono": -0.005,
}
VARIACAO_TITULO = 0.15
VARIACAO_POR_FA = 0.004      # cada ponto de "fas" da coletiva
VARIACAO_PULAR = -0.003

FAS = ["Lu Carvalho", "Pedro Henrique", "Bia Torres", "Caio Mendes", "Jéssica Rocha",
       "Thiago Freitas", "Nanda Souza", "Rafa Oliveira", "Gui Batista", "Carol Nunes",
       "Vini Arantes", "Malu Prates"]
PAGINAS = [("Curva do Sol", "curvadosol"), ("Box Box Brasil", "boxboxbr"),
           ("Volta Rápida Podcast", "voltarapidapod"), ("Zebra Alta", "zebraalta"),
           ("Pneu Macio", "pneumacio"), ("Bandeira Amarela", "bandeiraamarela")]
JORNALISTAS = [("Marta Leal", "martaleal_bq", "Bandeira Quadriculada"),
               ("Otávio Prado", "otavioprado_c1", "Revista Curva 1"),
               ("Duda Ventura", "dudaventura_drs", "Zona de DRS"),
               ("Renata Sampaio", "renatasampaio_tv", "Canal Pit Lane")]


def init(conn):
    conn.executescript(SCHEMA)
    conn.commit()


# ------------------------------------------------------------ helpers

def _rows(conn, sql, params=()):
    return [dict(r) for r in conn.execute(sql, params).fetchall()]


def _one(conn, sql, params=()):
    r = conn.execute(sql, params).fetchone()
    return dict(r) if r else None


def _slug(txt: str) -> str:
    t = unicodedata.normalize("NFKD", txt or "").encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z0-9]", "", t.lower())


def _tag(txt: str) -> str:
    t = unicodedata.normalize("NFKD", txt or "").encode("ascii", "ignore").decode()
    return "#" + "".join(w[:1].upper() + w[1:] for w in re.split(r"[^A-Za-z0-9]+", t) if w)


def _tag_gp(gp: str) -> str:
    return _tag(gp.replace("GP da ", "GP ").replace("GP do ", "GP ")
                .replace("GP de ", "GP ").replace("GP dos ", "GP "))


def _sobrenome(nome: str) -> str:
    return (nome or "").strip().split(" ")[-1]


def _handle_jogador(c: dict) -> str:
    return f"@{_slug(c['driver_name'])}{c['driver_number']}"


def _tier(ano: int, equipe: str) -> int:
    for t in cd.SEASONS.get(ano, {}).get("teams", []):
        if t["name"] == equipe:
            return t["tier"]
    return 2


def _meta(ano: int, equipe: str) -> int:
    return cd.TIER_TARGET.get(_tier(ano, equipe), 8)


def _linhagem(conn, cid: int) -> list[int]:
    out, atual = [], cid
    while atual and atual not in out:
        out.append(atual)
        c = _one(conn, "SELECT parent_id FROM careers WHERE id = ?", (atual,))
        atual = c and c["parent_id"]
    return out


# ------------------------------------------------------------ seguidores

def seguidores(conn, cid: int) -> int:
    """Seguidores atuais do perfil do jogador (herda da temporada anterior)."""
    for i in _linhagem(conn, cid):
        r = _one(conn, "SELECT seguidores FROM career_social_followers WHERE "
                       "career_id = ? ORDER BY id DESC LIMIT 1", (i,))
        if r:
            return r["seguidores"]
    c = _one(conn, "SELECT * FROM careers WHERE id = ?", (cid,))
    raiz = _one(conn, "SELECT * FROM careers WHERE id = ?", (_linhagem(conn, cid)[-1],))
    return BASE_SEGUIDORES.get(_tier(raiz["season_year"], raiz["team_name"]), 50_000) \
        if c else 0


def _variar(conn, cid: int, rnd: int, fracao: float, motivo: str) -> int:
    atual = seguidores(conn, cid)
    delta = int(round(atual * fracao))
    if delta == 0 and fracao:
        delta = 1 if fracao > 0 else -1
    novo = max(1_000, atual + delta)
    conn.execute("INSERT INTO career_social_followers (career_id, round, seguidores, "
                 "delta, motivo) VALUES (?, ?, ?, ?, ?)",
                 (cid, rnd, novo, novo - atual, motivo))
    return novo - atual


def _post(conn, cid, rnd, origem, tipo_autor, autor, handle, texto, hashtags,
          alcance, humor, rng):
    curtidas = max(3, int(alcance * rng.uniform(0.6, 1.4)))
    conn.execute("""INSERT INTO career_social_posts (career_id, round, origem, tipo_autor,
                        autor, handle, texto, hashtags, curtidas, repostagens, humor)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                 (cid, rnd, origem, tipo_autor, autor, handle, texto, " ".join(hashtags),
                  curtidas, int(curtidas * rng.uniform(0.05, 0.2)), humor))


def _fa(rng):
    nome = rng.choice(FAS)
    return nome, f"@{_slug(nome)}{rng.randint(7, 99)}"


# ------------------------------------------------------------ resultado da etapa

def _classe(r: dict, meta: int) -> str:
    if r["dnf"]:
        return "abandono"
    if r["position"] == 1:
        return "vitoria"
    if r["position"] <= 3:
        return "podio"
    if r["position"] <= 10:
        return "pontos_acima" if r["position"] <= meta else "pontos"
    return "fora"


FRASES_FA = {
    "vitoria": ["QUE CORRIDA! {p} vencendo no {gp}, eu tô sem voz 🏆",
                "Chorei. {p} merece demais essa vitória.",
                "Avisei que {p} ia ganhar uma hoje. Ninguém acreditou."],
    "podio": ["Pódio! {p} tá voando com essa {e} 🔥",
              "P{pos} no {gp}. Esse menino é diferenciado.",
              "Pódio pro {p}! Tá chegando a vitória."],
    "pontos_acima": ["P{pos} com esse carro? {p} tá tirando leite de pedra.",
                     "Resultado acima do carro de novo. A {e} tem joia nas mãos."],
    "pontos": ["P{pos}. Pontuou, mas dava pra mais, né {p}?",
               "Pontinho é pontinho, mas a gente quer mais."],
    "fora": ["Domingo pra esquecer. Força, {p}.",
             "P{pos} no {gp}... alguém explica o que houve?",
             "Corrida apagada do {p} hoje. Bora reagir."],
    "abandono": ["Não acredito nesse abandono 😭",
                 "De novo esse carro deixando o {p} na mão?",
                 "Abandono no {gp}. Dia triste pra torcida."],
}
HUMOR = {"vitoria": "positivo", "podio": "positivo", "pontos_acima": "positivo",
         "pontos": "neutro", "fora": "negativo", "abandono": "negativo"}


def ao_fechar_etapa(conn, cid: int, rnd: int, standings: dict) -> int:
    """Posts sobre a etapa encerrada. Devolve quantos posts saíram."""
    if _one(conn, "SELECT id FROM career_social_posts WHERE career_id = ? AND round = ? "
                  "AND origem = 'resultado'", (cid, rnd)):
        return 0
    c = _one(conn, "SELECT * FROM careers WHERE id = ?", (cid,))
    r = _one(conn, "SELECT * FROM career_results WHERE career_id = ? AND round = ? "
                   "AND kind = 'corrida'", (cid, rnd))
    if not c or not r:
        return 0
    gp = (_one(conn, "SELECT gp_name FROM career_rounds WHERE career_id = ? AND "
                     "round = ?", (cid, rnd)) or {}).get("gp_name") or f"etapa {rnd}"
    rng = random.Random(f"social:{cid}:{rnd}")
    p, e = c["driver_name"], c["team_name"]
    sob = _sobrenome(p)
    classe = _classe(r, _meta(c["season_year"], e))
    total = seguidores(conn, cid)
    tag_gp, tag_p, tag_e = _tag_gp(gp), _tag(sob), _tag(e)
    fmt = {"p": sob, "gp": gp, "e": e, "pos": r["position"]}
    n = 0

    # torcida
    for frase in rng.sample(FRASES_FA[classe], k=min(2, len(FRASES_FA[classe]))):
        nome, h = _fa(rng)
        _post(conn, cid, rnd, "resultado", "fa", nome, h, frase.format(**fmt),
              [tag_gp, tag_p], total * 0.004, HUMOR[classe], rng)
        n += 1
    pag, h = rng.choice(PAGINAS)
    if classe in ("vitoria", "podio"):
        txt = f"{p} em P{r['position']} no {gp}. Largou em P{r['grid']}." if r["grid"] \
            else f"{p} em P{r['position']} no {gp}."
    elif classe == "abandono":
        txt = f"Abandono de {p} no {gp}. Zero ponto pra {e}."
    else:
        txt = f"{p} termina o {gp} em P{r['position']}."
    _post(conn, cid, rnd, "resultado", "torcida", pag, f"@{h}", txt,
          [tag_gp], total * 0.006, "neutro", rng)
    n += 1

    # telemetria: vencedor, companheiro
    venc = comp = None
    if r["session_uid"]:
        s = _one(conn, "SELECT player_idx FROM sessions WHERE session_uid = ?",
                 (r["session_uid"],))
        res = _rows(conn, "SELECT * FROM results WHERE session_uid = ? ORDER BY position",
                    (r["session_uid"],))
        eu = next((x for x in res if s and x["vehicle_idx"] == s["player_idx"]), None)
        venc = next((x for x in res if x["position"] == 1
                     and not (eu and x["vehicle_idx"] == eu["vehicle_idx"])), None)
        if eu:
            comp = next((x for x in res if x["team_name"] == eu["team_name"]
                         and x["vehicle_idx"] != eu["vehicle_idx"]), None)

    jn, jh, jv = rng.choice(JORNALISTAS)
    if venc:
        txt = f"{venc['driver_name']} vence o {gp} pela {venc['team_name']}. " \
              f"{p} cruza em " + ("abandono." if r["dnf"] else f"P{r['position']}.")
    else:
        txt = f"{p} vence o {gp} pela {e}." if classe == "vitoria" else \
            f"{p} termina o {gp} em " + ("abandono." if r["dnf"] else f"P{r['position']}.")
    _post(conn, cid, rnd, "resultado", "jornalista", f"{jn} · {jv}", f"@{jh}", txt,
          [tag_gp], total * 0.003, "neutro", rng)
    n += 1

    if venc:
        _post(conn, cid, rnd, "resultado", "piloto", venc["driver_name"], None,
              rng.choice([f"Que domingo! P1 no {gp}. Obrigado, {venc['team_name']}! 🏆",
                          f"Vitória no {gp}. Trabalho incrível de toda a equipe.",
                          "Uma das melhores corridas da minha vida. Valeu, time!"]),
              [tag_gp], total * 0.01, "positivo", rng)
        n += 1
    if comp and r["teammate_pos"]:
        ganhei = not r["dnf"] and r["position"] < r["teammate_pos"]
        txt = rng.choice(["Não foi o nosso dia. Bora pra próxima.",
                          "Domingo difícil. Vamos entender e voltar."]) if ganhei else \
            rng.choice(["Bom resultado pra equipe hoje. Seguimos!",
                        f"Corrida sólida no {gp}. Obrigado, time."])
        _post(conn, cid, rnd, "resultado", "piloto", comp["driver_name"], None, txt,
              [tag_gp, tag_e], total * 0.004, "positivo" if not ganhei else "neutro", rng)
        n += 1

    # conta oficial da equipe
    if classe in ("vitoria", "podio"):
        txt = f"P{r['position']} para {p} no {gp}! Que trabalho, equipe. 🙌"
    elif classe == "abandono":
        txt = f"Abandono de {p} no {gp}. Vamos investigar e voltar mais fortes."
    else:
        txt = f"Fim de corrida no {gp}: {p} P{r['position']}."
    _post(conn, cid, rnd, "resultado", "equipe", e, f"@{_slug(e)}", txt, [tag_e, tag_gp],
          total * 0.008, HUMOR[classe], rng)
    n += 1

    _variar(conn, cid, rnd, VARIACAO_RESULTADO[classe], f"resultado no {gp}")

    # titulo decidido
    if c["finished"] and c["champion"]:
        _post(conn, cid, rnd, "temporada", "torcida", rng.choice(PAGINAS)[0], "@paddock",
              f"{p.upper()} É CAMPEÃO DO MUNDO {c['season_year']}! 🏆🏆🏆",
              [tag_p, "#Campeao"], total * 0.05, "positivo", rng)
        _variar(conn, cid, rnd, VARIACAO_TITULO, f"título de {c['season_year']}")
        n += 1
    conn.commit()
    return n


# ------------------------------------------------------------ coletiva

A_FAVOR = ["{p} falou o que todo mundo pensa. Sem papas na língua 🔥",
           "É disso que a F1 precisa. Piloto com personalidade!",
           "Amei a resposta do {p} kkkkk",
           "{p} não tem medo de ninguém. Sigo fechado."]
CONTRA = ["Precisava disso? Fala menos e anda mais.",
          "Resposta desnecessária do {p}. Vai pegar mal no paddock.",
          "Isso aí vai ter troco na pista.",
          "Menos marra, {p}. Mais resultado."]


def reagir_coletiva(conn, cid: int, rnd: int, respostas: list[dict],
                    pulada: bool = False) -> int:
    c = _one(conn, "SELECT * FROM careers WHERE id = ?", (cid,))
    if not c:
        return 0
    rng = random.Random(f"social:coletiva:{cid}:{rnd}")
    p, e = c["driver_name"], c["team_name"]
    sob = _sobrenome(p)
    total = seguidores(conn, cid)
    tag_p = _tag(sob)
    n = 0
    jn, jh, jv = rng.choice(JORNALISTAS)
    if pulada:
        _post(conn, cid, rnd, "coletiva", "jornalista", f"{jn} · {jv}", f"@{jh}",
              f"Sala de imprensa esperando {p}... e nada. Saiu sem falar.",
              [tag_p, "#Coletiva"], total * 0.003, "negativo", rng)
        nome, h = _fa(rng)
        _post(conn, cid, rnd, "coletiva", "fa", nome, h,
              f"{sob} fugiu da coletiva kkkkk", [tag_p], total * 0.002, "neutro", rng)
        _variar(conn, cid, rnd, VARIACAO_PULAR, "faltou à coletiva")
        conn.commit()
        return 2

    soma_fas = 0
    polemicas = [r for r in respostas if r["tom"] == "polemica"]
    for r in respostas:
        soma_fas += r["fas"]
    if not polemicas:
        txt = rng.choice([f"Coletiva protocolar de {p}. Nenhuma manchete hoje.",
                          f"{p} calmo na coletiva. Discurso de equipe."])
        _post(conn, cid, rnd, "coletiva", "jornalista", f"{jn} · {jv}", f"@{jh}", txt,
              [tag_p, "#Coletiva"], total * 0.002, "neutro", rng)
        n += 1
        conf = [r for r in respostas if r["tom"] == "confiante"]
        if conf:
            nome, h = _fa(rng)
            _post(conn, cid, rnd, "coletiva", "fa", nome, h,
                  f"\"{conf[0]['texto']}\" Esse é o {sob} que eu gosto 😎",
                  [tag_p], total * 0.003, "positivo", rng)
            n += 1
    a_favor = rng.sample(A_FAVOR, k=len(A_FAVOR))
    contra = rng.sample(CONTRA, k=len(CONTRA))
    jornal = rng.sample(JORNALISTAS, k=len(JORNALISTAS))
    for i, r in enumerate(polemicas):
        alvo = r["efeito"].get("alvo")
        jn, jh, jv = jornal[i % len(jornal)]
        _post(conn, cid, rnd, "coletiva", "jornalista", f"{jn} · {jv}", f"@{jh}",
              rng.choice([f"{p} na coletiva: \"{r['texto']}\" Vai dar o que falar.",
                          f"Anotem: \"{r['texto']}\", disse {p} agora há pouco.",
                          f"Frase do dia, de {p}: \"{r['texto']}\""]),
              [tag_p, "#Coletiva"], total * 0.006, "neutro", rng)
        a, ha = _fa(rng)
        b, hb = _fa(rng)
        _post(conn, cid, rnd, "coletiva", "fa", a, ha,
              a_favor[i % len(a_favor)].format(p=sob), [tag_p], total * 0.005,
              "positivo", rng)
        _post(conn, cid, rnd, "coletiva", "fa", b, hb,
              contra[i % len(contra)].format(p=sob), [tag_p], total * 0.003,
              "negativo", rng)
        n += 3
        if alvo == "equipe":
            _post(conn, cid, rnd, "coletiva", "equipe", e, f"@{_slug(e)}",
                  f"Conversamos internamente com {p}. Seguimos juntos e focados.",
                  [_tag(e)], total * 0.004, "neutro", rng)
            n += 1
        elif alvo == "comissarios":
            nome, h = _fa(rng)
            _post(conn, cid, rnd, "coletiva", "fa", nome, h,
                  "Os comissários hoje estavam de brincadeira. Ele tem razão.",
                  [tag_p], total * 0.003, "positivo", rng)
            n += 1
        elif alvo == "companheiro":
            comp = _companheiro(conn, cid, rnd)
            if comp:
                _post(conn, cid, rnd, "coletiva", "piloto", comp, None,
                      rng.choice(["Prefiro responder na pista. 🤐",
                                  "Mesmo carro, mesma equipe. Simples assim.",
                                  "Cada um fala o que quer. Eu sigo trabalhando."]),
                      [tag_p], total * 0.006, "negativo", rng)
                n += 1
        elif alvo and alvo != "grid":
            _post(conn, cid, rnd, "coletiva", "piloto", alvo, None,
                  rng.choice(["Te vejo na pista. 😉", "Quem fala muito...",
                              "Bom saber. Na próxima a gente conversa na curva 1."]),
                  [tag_p], total * 0.006, "negativo", rng)
            n += 1
    if soma_fas:
        _variar(conn, cid, rnd, soma_fas * VARIACAO_POR_FA, "repercussão da coletiva")
    conn.commit()
    return n


def _companheiro(conn, cid, rnd) -> str | None:
    r = _one(conn, "SELECT session_uid FROM career_results WHERE career_id = ? AND "
                   "round = ? AND kind = 'corrida'", (cid, rnd))
    if not r or not r["session_uid"]:
        return None
    s = _one(conn, "SELECT player_idx FROM sessions WHERE session_uid = ?",
             (r["session_uid"],))
    res = _rows(conn, "SELECT * FROM results WHERE session_uid = ?", (r["session_uid"],))
    eu = next((x for x in res if s and x["vehicle_idx"] == s["player_idx"]), None)
    if not eu:
        return None
    comp = next((x for x in res if x["team_name"] == eu["team_name"]
                 and x["vehicle_idx"] != eu["vehicle_idx"]), None)
    return comp and comp["driver_name"]


# ------------------------------------------------------------ consultas

def em_alta(conn, cid: int, n: int = 5) -> list[dict]:
    """Hashtags da ultima etapa com post, pesadas pelas curtidas."""
    ult = _one(conn, "SELECT MAX(round) r FROM career_social_posts WHERE career_id = ?",
               (cid,))
    if not ult or ult["r"] is None:
        return []
    soma: dict[str, dict] = {}
    for p in _rows(conn, "SELECT hashtags, curtidas FROM career_social_posts WHERE "
                         "career_id = ? AND round = ?", (cid, ult["r"])):
        for t in (p["hashtags"] or "").split():
            d = soma.setdefault(t, {"tag": t, "posts": 0, "curtidas": 0})
            d["posts"] += 1
            d["curtidas"] += p["curtidas"]
    return sorted(soma.values(), key=lambda d: -d["curtidas"])[:n]


def listar(conn, cid: int, limite: int = 80) -> dict:
    c = _one(conn, "SELECT * FROM careers WHERE id = ?", (cid,))
    if not c:
        raise KeyError("carreira não existe")
    hist = _rows(conn, "SELECT round, seguidores, delta, motivo FROM "
                       "career_social_followers WHERE career_id = ? ORDER BY id", (cid,))
    return {
        "rede": NOME_REDE,
        "perfil": {"nome": c["driver_name"], "handle": _handle_jogador(c),
                   "equipe": c["team_name"], "seguidores": seguidores(conn, cid)},
        "historico": hist,
        "posts": _rows(conn, "SELECT * FROM career_social_posts WHERE career_id = ? "
                             "ORDER BY id DESC LIMIT ?", (cid, limite)),
        "em_alta": em_alta(conn, cid),
    }


def ultimos(conn, cid: int, n: int = 3) -> list[dict]:
    return _rows(conn, "SELECT * FROM career_social_posts WHERE career_id = ? "
                       "ORDER BY id DESC LIMIT ?", (cid, n))
