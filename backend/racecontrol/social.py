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
    origem        TEXT,          -- resultado | coletiva | temporada | jogador | marco
    tipo_autor    TEXT,          -- fa | torcida | jornalista | equipe | piloto | jogador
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
MARCOS = (50_000, 100_000, 250_000, 500_000, 1_000_000, 2_000_000, 5_000_000)

# post do proprio jogador depois da corrida (fracao de seguidores)
VARIACAO_MEU_POST = {"equipe": 0.004, "torcida": 0.006, "desabafo": 0.002,
                     "provocar": 0.012}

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
    for m in MARCOS:
        if atual < m <= novo:
            _marco(conn, cid, rnd, m)
    return novo - atual


def compacto(n: int) -> str:
    if abs(n) >= 1_000_000:
        v = n / 1_000_000
        return (f"{v:.1f}".rstrip("0").rstrip(".") + " mi").replace(".", ",")
    if abs(n) >= 1_000:
        return f"{round(n / 1_000)} mil"
    return str(n)


def _marco(conn, cid: int, rnd: int, m: int):
    from . import news
    c = _one(conn, "SELECT * FROM careers WHERE id = ?", (cid,))
    rng = random.Random(f"marco:{cid}:{m}")
    pag, h = rng.choice(PAGINAS)
    _post(conn, cid, rnd, "marco", "torcida", pag, f"@{h}",
          f"{c['driver_name']} acaba de passar de {compacto(m)} seguidores na "
          f"{NOME_REDE}! 🚀", [_tag(_sobrenome(c["driver_name"]))], m * 0.01,
          "positivo", rng)
    news._publicar(conn, cid, rnd, "fato", "redes", f"redes:marco:{m}",
                   f"{c['driver_name']} passa de {compacto(m)} seguidores",
                   f"Marca atingida na {NOME_REDE}, a rede fictícia do Paddock.",
                   sujeito=c["driver_name"], origem=c["team_name"])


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
    venc = comp = eu = None
    res: list[dict] = []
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

    n += _duelos(conn, cid, rnd, c, r, res, eu, total, tag_gp, rng)
    n += _analise(conn, cid, rnd, c, r, gp, eu, standings, total, tag_gp, rng)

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


def _volta(ms: int | None) -> str | None:
    if not ms:
        return None
    m, resto = divmod(ms, 60_000)
    return f"{m}:{resto // 1000:02d}.{resto % 1000:03d}"


def _duelos(conn, cid, rnd, c, r, res, eu, total, tag_gp, rng) -> int:
    """Rival da temporada e quem o jogador provocou reagem ao duelo real da
    corrida (quem chegou na frente sai do resultado gravado)."""
    if not res or not eu:
        return 0
    from . import coletiva, season
    sob = _sobrenome(c["driver_name"])
    n = 0

    def frente(nome):
        x = next((x for x in res if x["driver_name"] == nome
                  and x["vehicle_idx"] != eu["vehicle_idx"]), None)
        if not x or not x["position"]:
            return None, None
        if r["dnf"]:
            return False, x
        return r["position"] < x["position"], x

    feitos = set()
    for a in coletiva.atritos(conn, cid):
        if a["tipo"] not in ("piloto", "companheiro") or a["round_ultima"] >= rnd:
            continue
        ganhei, x = frente(a["alvo"])
        if ganhei is None:
            continue
        feitos.add(a["alvo"])
        alvo_sob = _sobrenome(a["alvo"])
        if ganhei:
            _post(conn, cid, rnd, "resultado", "piloto", a["alvo"], None,
                  rng.choice(["Dia ruim. Semana que vem tem mais.",
                              "Não foi o resultado que eu queria. Seguimos."]),
                  [tag_gp], total * 0.004, "neutro", rng)
            nome, h = _fa(rng)
            _post(conn, cid, rnd, "resultado", "fa", nome, h,
                  f"{sob} falou e cumpriu: terminou à frente do {alvo_sob} 🔥",
                  [tag_gp, _tag(sob)], total * 0.004, "positivo", rng)
        else:
            _post(conn, cid, rnd, "resultado", "piloto", a["alvo"], None,
                  rng.choice(["Falar é fácil. Na pista é outra coisa. 😉",
                              f"P{x['position']}. Alguém aí tinha falado alguma coisa?",
                              "Respondi onde importa."]),
                  [tag_gp], total * 0.008, "negativo", rng)
            nome, h = _fa(rng)
            _post(conn, cid, rnd, "resultado", "fa", nome, h,
                  f"Quem fala muito... {sob} ficou atrás do {alvo_sob} hoje.",
                  [tag_gp, _tag(sob)], total * 0.003, "negativo", rng)
        n += 2

    rv = season.rival_atual(conn, cid)
    if rv and rv["piloto"] not in feitos:
        ganhei, x = frente(rv["piloto"])
        if ganhei is not None:
            pl = season.placar_rival(conn, cid, rv["piloto"])["corrida"]
            rv_sob = _sobrenome(rv["piloto"])
            if ganhei:
                txt = rng.choice([f"P{x['position']} hoje. Tem dia que não encaixa.",
                                  "Não foi o nosso domingo. Bora pra próxima."])
            else:
                txt = rng.choice([f"P{x['position']} e mais um duelo pra conta. 😎",
                                  "Boa corrida hoje. A disputa segue!"])
            _post(conn, cid, rnd, "resultado", "piloto", rv["piloto"], None, txt,
                  [tag_gp], total * 0.006, "neutro" if ganhei else "positivo", rng)
            pag, h = rng.choice(PAGINAS)
            _post(conn, cid, rnd, "resultado", "torcida", pag, f"@{h}",
                  f"Duelo {sob} x {rv_sob} na temporada: {pl['voce']} a {pl['rival']}. "
                  + ("Hoje deu " + (sob if ganhei else rv_sob) + "."),
                  [tag_gp, _tag(sob), _tag(rv_sob)], total * 0.005, "neutro", rng)
            n += 2
    return n


def _analise(conn, cid, rnd, c, r, gp, eu, standings, total, tag_gp, rng) -> int:
    """Jornalistas postam numeros reais da corrida e do campeonato."""
    p = c["driver_name"]
    n = 0
    jornal = rng.sample(JORNALISTAS, k=len(JORNALISTAS))
    if eu:
        partes = [f"largou P{eu['grid_position']}" if eu["grid_position"] else None,
                  "abandonou" if r["dnf"] else f"terminou P{eu['position']}",
                  _plural_paradas(eu["num_pit_stops"]),
                  f"melhor volta {_volta(eu['best_lap_ms'])}" if eu["best_lap_ms"] else None]
        txt = f"Números de {p} no {gp}: " + ", ".join(x for x in partes if x) + "."
        jn, jh, jv = next(j for j in jornal if j[0] == "Marta Leal")
        _post(conn, cid, rnd, "resultado", "jornalista", f"{jn} · {jv}", f"@{jh}", txt,
              [tag_gp], total * 0.002, "neutro", rng)
        n += 1
    pil = (standings or {}).get("pilotos") or []
    me = next((x for x in pil if x["jogador"]), None)
    if pil and me:
        lider = pil[0]
        if me is lider:
            txt = f"Campeonato depois do {gp}: {p} lidera com {lider['pontos']} pontos"                   + (f", {_pts(lider['pontos'] - pil[1]['pontos'])} à frente de "
                     f"{pil[1]['piloto']}." if len(pil) > 1 else ".")
        else:
            txt = f"Campeonato depois do {gp}: {lider['piloto']} lidera com "                   f"{lider['pontos']} pontos. {p} é P{me['pos']}, com {me['pontos']}."
        jn, jh, jv = next(j for j in jornal if j[0] == "Otávio Prado")
        _post(conn, cid, rnd, "resultado", "jornalista", f"{jn} · {jv}", f"@{jh}", txt,
              [tag_gp, "#Campeonato"], total * 0.002, "neutro", rng)
        n += 1
    return n


def _pts(n: int) -> str:
    return f"{n} ponto" if n == 1 else f"{n} pontos"


def _plural_paradas(n: int | None) -> str | None:
    if n is None:
        return None
    return "sem parar nos boxes" if n == 0 else \
        f"{n} parada{'s' if n > 1 else ''} nos boxes"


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
        "termometro": termometro(conn, cid),
        "meu_post": opcoes_post(conn, cid),
    }


def ultimos(conn, cid: int, n: int = 3) -> list[dict]:
    return _rows(conn, "SELECT * FROM career_social_posts WHERE career_id = ? "
                       "ORDER BY id DESC LIMIT ?", (cid, n))


# ------------------------------------------------------------ termometro da torcida

def _rotulo_humor(v: int) -> str:
    return ("Em êxtase" if v >= 80 else "Animada" if v >= 60 else "Dividida" if v >= 40
            else "Impaciente" if v >= 20 else "Revoltada")


def termometro(conn, cid: int) -> dict:
    """Humor da torcida por etapa (0 a 100), pelos posts de fas e paginas."""
    linhas = _rows(conn, """SELECT round, humor, COUNT(*) n FROM career_social_posts
                            WHERE career_id = ? AND tipo_autor IN ('fa', 'torcida')
                            GROUP BY round, humor ORDER BY round""", (cid,))
    por: dict[int, dict] = {}
    for x in linhas:
        por.setdefault(x["round"], {"positivo": 0, "neutro": 0, "negativo": 0})[x["humor"]] \
            = x["n"]
    serie = []
    for rnd, h in sorted(por.items()):
        tot = sum(h.values())
        v = round(100 * (h["positivo"] + 0.5 * h["neutro"]) / tot) if tot else 50
        serie.append({"round": rnd, "valor": v})
    atual = serie[-1]["valor"] if serie else 50
    return {"atual": atual, "rotulo": _rotulo_humor(atual), "por_etapa": serie}


# ------------------------------------------------------------ post do jogador

def _ultima_corrida(conn, cid: int) -> dict | None:
    """Ultima etapa com corrida e posts de resultado: e sobre ela que o jogador posta."""
    x = _one(conn, "SELECT MAX(round) r FROM career_social_posts WHERE career_id = ? "
                   "AND origem = 'resultado'", (cid,))
    if not x or x["r"] is None:
        return None
    r = _one(conn, "SELECT * FROM career_results WHERE career_id = ? AND round = ? AND "
                   "kind = 'corrida'", (cid, x["r"]))
    if not r:
        return None
    r["gp_name"] = (_one(conn, "SELECT gp_name FROM career_rounds WHERE career_id = ? "
                               "AND round = ?", (cid, x["r"])) or {}).get("gp_name") \
        or f"etapa {x['r']}"
    return r


def _alvo_provocacao(conn, cid: int, r: dict) -> tuple[str, str, int | None] | None:
    """(nome, tipo, posicao dele na corrida). Rival da temporada, ou o companheiro."""
    from . import season
    if not r["session_uid"]:
        return None
    s = _one(conn, "SELECT player_idx FROM sessions WHERE session_uid = ?",
             (r["session_uid"],))
    res = _rows(conn, "SELECT * FROM results WHERE session_uid = ?", (r["session_uid"],))
    eu = next((x for x in res if s and x["vehicle_idx"] == s["player_idx"]), None)
    if not eu:
        return None
    rv = season.rival_atual(conn, cid)
    if rv:
        x = next((x for x in res if x["driver_name"] == rv["piloto"]
                  and x["vehicle_idx"] != eu["vehicle_idx"]), None)
        if x:
            return x["driver_name"], "piloto", x["position"]
    x = next((x for x in res if x["team_name"] == eu["team_name"]
              and x["vehicle_idx"] != eu["vehicle_idx"]), None)
    return (x["driver_name"], "companheiro", x["position"]) if x else None


def opcoes_post(conn, cid: int) -> dict | None:
    """O que o jogador pode postar sobre a ultima corrida (uma vez por etapa)."""
    c = _one(conn, "SELECT * FROM careers WHERE id = ?", (cid,))
    r = _ultima_corrida(conn, cid)
    if not c or not r:
        return None
    if _one(conn, "SELECT id FROM career_social_posts WHERE career_id = ? AND round = ? "
                  "AND tipo_autor = 'jogador'", (cid, r["round"])):
        return None
    e, gp = c["team_name"], r["gp_name"]
    prox = _one(conn, "SELECT gp_name FROM career_rounds WHERE career_id = ? AND "
                      "round > ? AND status = 'pending' ORDER BY round LIMIT 1",
                (cid, r["round"]))
    res_txt = "Abandono hoje" if r["dnf"] else f"P{r['position']} no {gp}"
    ops = [{"id": "equipe", "texto": f"{res_txt}. Obrigado, {e}, pelo trabalho do fim de "
                                     "semana inteiro. 💪"}]
    if prox:
        ops.append({"id": "torcida", "texto": f"Que energia dessa torcida no {gp}! "
                                              f"Próxima parada: {prox['gp_name']}. 🙌"})
    else:
        ops.append({"id": "torcida", "texto": "Obrigado por cada mensagem nessa temporada. "
                                              "Vocês são demais! 🙌"})
    if r["dnf"] or r["position"] > 10:
        ops.append({"id": "desabafo", "texto": "Domingo duro. Cabeça erguida, que eu "
                                               "volto mais forte."})
    alvo = _alvo_provocacao(conn, cid, r)
    if alvo:
        nome, tipo_alvo, pos_ele = alvo
        sob = _sobrenome(nome)
        if not r["dnf"] and pos_ele and r["position"] < pos_ele:
            txt = f"P{r['position']} hoje. Alguém viu o {sob} por aí? 👀"
        else:
            txt = f"Hoje foi do {sob}. Aproveita, que dura pouco. 😉"
        ops.append({"id": "provocar", "texto": txt, "alvo": nome, "tipo_alvo": tipo_alvo})
    for o in ops:
        o["alcance"] = "alto" if o["id"] == "provocar" else \
            "médio" if o["id"] == "torcida" else "baixo"
    return {"round": r["round"], "gp": gp, "opcoes": ops}


def postar(conn, cid: int, opcao: str) -> dict:
    from . import coletiva
    c = _one(conn, "SELECT * FROM careers WHERE id = ?", (cid,))
    if not c:
        raise KeyError("carreira não existe")
    d = opcoes_post(conn, cid)
    if not d:
        raise ValueError("nada pra postar agora: o próximo post abre depois da corrida")
    o = next((x for x in d["opcoes"] if x["id"] == opcao), None)
    if not o:
        raise ValueError("opção inválida")
    rnd = d["round"]
    rng = random.Random(f"meupost:{cid}:{rnd}:{opcao}")
    total = seguidores(conn, cid)
    sob = _sobrenome(c["driver_name"])
    tag_p, tag_gp = _tag(sob), _tag_gp(d["gp"])
    humor = "neutro" if opcao in ("provocar", "desabafo") else "positivo"
    _post(conn, cid, rnd, "jogador", "jogador", c["driver_name"], _handle_jogador(c),
          o["texto"], [tag_gp, tag_p], total * 0.02, humor, rng)
    if opcao == "equipe":
        _post(conn, cid, rnd, "jogador", "equipe", c["team_name"], f"@{_slug(c['team_name'])}",
              f"Juntos, {sob}! 🫡", [_tag(c["team_name"])], total * 0.006, "positivo", rng)
        nome, h = _fa(rng)
        _post(conn, cid, rnd, "jogador", "fa", nome, h,
              f"Piloto que agradece a equipe assim merece tudo. Vai, {sob}!",
              [tag_p], total * 0.003, "positivo", rng)
    elif opcao == "torcida":
        for frase in rng.sample([f"A gente tá contigo, {sob}! ❤️", "Fechado até o fim! 🏁",
                                 f"Melhor piloto do grid e ainda lembra da torcida. {sob} é "
                                 "diferente."], k=2):
            nome, h = _fa(rng)
            _post(conn, cid, rnd, "jogador", "fa", nome, h, frase, [tag_p],
                  total * 0.003, "positivo", rng)
    elif opcao == "desabafo":
        nome, h = _fa(rng)
        _post(conn, cid, rnd, "jogador", "fa", nome, h,
              f"Força, {sob}. Fase ruim passa.", [tag_p], total * 0.002, "positivo", rng)
    elif opcao == "provocar":
        alvo = o["alvo"]
        coletiva.registrar_atrito(conn, cid, rnd, alvo, o["tipo_alvo"])
        _post(conn, cid, rnd, "jogador", "piloto", alvo, None,
              rng.choice(["Print tirado. A gente conversa na pista. 📸",
                          "Engraçado. Te vejo na curva 1.", "🥱"]),
              [tag_p], total * 0.012, "negativo", rng)
        a, ha = _fa(rng)
        b, hb = _fa(rng)
        _post(conn, cid, rnd, "jogador", "fa", a, ha, f"KKKKKK {sob} não perdoa 🔥",
              [tag_p], total * 0.006, "positivo", rng)
        _post(conn, cid, rnd, "jogador", "fa", b, hb,
              "Isso aí vai dar ruim na próxima corrida...", [tag_p], total * 0.003,
              "negativo", rng)
        jn, jh, jv = rng.choice(JORNALISTAS)
        _post(conn, cid, rnd, "jogador", "jornalista", f"{jn} · {jv}", f"@{jh}",
              f"Clima esquentando: {c['driver_name']} provoca {alvo} nas redes.",
              [tag_p], total * 0.004, "neutro", rng)
    delta = _variar(conn, cid, rnd, VARIACAO_MEU_POST[opcao], "seu post da etapa")
    conn.commit()
    return {"seguidores": seguidores(conn, cid), "delta": delta}
