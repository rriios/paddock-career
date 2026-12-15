"""Coletiva de imprensa pos-corrida da carreira.

Quando a corrida de uma etapa fecha, a imprensa (jornalistas ficticios dos
veiculos do Paddock) prepara ate 3 perguntas. As perguntas saem so do que foi
capturado ou lancado pelo jogador: posicao, grid, pole, volta mais rapida,
punicoes, duelo com o companheiro, campeonato, sequencias, rumores abertos,
o rival da temporada e as polemicas que o proprio jogador comprou.

Cada jornalista tem uma especialidade (tecnica, campeonato, mercado, bastidor)
e puxa as perguntas do seu assunto.

Cada pergunta tem 3 respostas com tons diferentes:

    diplomatica - agrada a equipe e o paddock (reputacao sobe), torcida morna
    confiante   - meio termo, a torcida gosta
    polemica    - vira manchete e engaja os fas, mas custa reputacao

A resposta mexe em:
    - reputacao (soma exposta em `ajuste_reputacao`, usada pelo season.py)
    - interesse das equipes (flertar com uma equipe / jurar lealdade)
    - noticias (declaracao vira manchete, flerte vira rumor aberto que o grid
      do jogo confirma ou nao, como qualquer outro rumor)
    - redes sociais (fas, jornalistas e o alvo da declaracao reagem)
    - relacoes (career_feuds): provocar um piloto ou criticar a equipe abre um
      atrito. O alvo rebate nas redes, a imprensa cobra a replica na coletiva
      seguinte (com o resultado real do duelo naquela corrida) e a equipe
      chama o piloto pra conversa se as criticas se repetem. Uma resposta
      diplomatica encerra o atrito.

Pular a coletiva (ou deixar uma pendente quando a proxima corrida fecha)
conta como "saiu sem falar com a imprensa".
"""

from __future__ import annotations

import json
import random

from . import career_data as cd
from . import news

SCHEMA = """
CREATE TABLE IF NOT EXISTS career_press (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    career_id   INTEGER,
    round       INTEGER,
    gp_name     TEXT,
    status      TEXT DEFAULT 'pendente',   -- pendente | respondida | pulada
    rep_delta   INTEGER DEFAULT 0,          -- so a penalidade de pular
    repercussao TEXT,                       -- json, preenchido ao encerrar
    criada_em   TEXT DEFAULT CURRENT_TIMESTAMP,
    UNIQUE (career_id, round)
);

CREATE TABLE IF NOT EXISTS career_press_q (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    career_id   INTEGER,
    round       INTEGER,                   -- liga com career_press (sobrevive ao import)
    ordem       INTEGER,
    tema        TEXT,
    jornalista  TEXT,
    veiculo     TEXT,
    pergunta    TEXT,
    opcoes      TEXT,                      -- json: [{tom, texto, rep, fas, efeito}]
    escolha     INTEGER,                   -- indice da opcao escolhida
    rep_delta   INTEGER DEFAULT 0,
    fas_delta   INTEGER DEFAULT 0
);

-- atritos abertos pelo jogador (coletiva ou post nas redes)
CREATE TABLE IF NOT EXISTS career_feuds (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    career_id    INTEGER,
    alvo         TEXT,                     -- nome do piloto, da equipe ou 'Comissários'
    tipo         TEXT,                     -- piloto | companheiro | equipe | comissarios
    round_inicio INTEGER,
    round_ultima INTEGER,
    intensidade  INTEGER DEFAULT 1,
    status       TEXT DEFAULT 'ativa',     -- ativa | encerrada
    UNIQUE (career_id, alvo)
);
"""

# (nome, veiculo, especialidade)
JORNALISTAS = [
    ("Marta Leal", "Bandeira Quadriculada", "tecnica"),
    ("Otávio Prado", "Revista Curva 1", "campeonato"),
    ("Duda Ventura", "Zona de DRS", "mercado"),
    ("Renata Sampaio", "Canal Pit Lane", "bastidor"),
]

ESPECIALIDADE = {
    "vitoria": "tecnica", "podio": "tecnica", "pontos_acima": "tecnica",
    "pontos_abaixo": "tecnica", "fora_pontos": "tecnica", "pole": "tecnica",
    "volta_rapida": "tecnica", "recuperacao": "tecnica", "queda": "tecnica",
    "campeonato": "campeonato", "titulo": "campeonato", "final_temporada": "campeonato",
    "sequencia": "campeonato", "jejum": "campeonato",
    "interesse": "mercado", "pressao": "mercado", "clima": "mercado",
    "companheiro": "bastidor", "punicao": "bastidor", "rival": "bastidor",
    "replica": "bastidor", "abandono": "bastidor",
}

TONS = ("diplomatica", "confiante", "polemica")
PENALIDADE_PULAR = -1
MAX_PERGUNTAS = 3
CLIMA_MINIMO = 2          # criticas a equipe pra virar "clima ruim"


def init(conn):
    conn.executescript(SCHEMA)
    cols = {r[1] for r in conn.execute("PRAGMA table_info(career_press)")}
    if "repercussao" not in cols:
        conn.execute("ALTER TABLE career_press ADD COLUMN repercussao TEXT")
    conn.commit()


# ------------------------------------------------------------ helpers

def _rows(conn, sql, params=()):
    return [dict(r) for r in conn.execute(sql, params).fetchall()]


def _one(conn, sql, params=()):
    r = conn.execute(sql, params).fetchone()
    return dict(r) if r else None


def _op(tom, texto, rep, fas, **efeito) -> dict:
    return {"tom": tom, "texto": texto, "rep": rep, "fas": fas, "efeito": efeito}


def _season():
    """Modulo do Pacote 2 (rival/reputacao), se existir."""
    try:
        from . import season  # noqa: WPS433
        return season
    except Exception:
        return None


def _meta(ano: int, equipe: str) -> int:
    for t in cd.SEASONS.get(ano, {}).get("teams", []):
        if t["name"] == equipe:
            return cd.TIER_TARGET.get(t["tier"], 8)
    return 8


def _linhagem(conn, cid: int) -> list[int]:
    out, atual = [], cid
    while atual and atual not in out:
        out.append(atual)
        c = _one(conn, "SELECT parent_id FROM careers WHERE id = ?", (atual,))
        atual = c and c["parent_id"]
    return out


def _plural(n: int, um: str, varios: str) -> str:
    return f"{n} {um if n == 1 else varios}"


# ------------------------------------------------------------ atritos

def registrar_atrito(conn, cid: int, rnd: int, alvo: str, tipo: str) -> dict:
    """Abre ou esquenta um atrito do jogador com alguem."""
    f = _one(conn, "SELECT * FROM career_feuds WHERE career_id = ? AND alvo = ?",
             (cid, alvo))
    if f:
        intensidade = f["intensidade"] + 1 if f["status"] == "ativa" else 1
        conn.execute("UPDATE career_feuds SET intensidade = ?, round_ultima = ?, "
                     "status = 'ativa', tipo = ?, round_inicio = ? WHERE id = ?",
                     (intensidade, rnd, tipo,
                      f["round_inicio"] if f["status"] == "ativa" else rnd, f["id"]))
    else:
        conn.execute("INSERT INTO career_feuds (career_id, alvo, tipo, round_inicio, "
                     "round_ultima) VALUES (?, ?, ?, ?, ?)", (cid, alvo, tipo, rnd, rnd))
    return _one(conn, "SELECT * FROM career_feuds WHERE career_id = ? AND alvo = ?",
                (cid, alvo))


def encerrar_atrito(conn, cid: int, alvo: str):
    conn.execute("UPDATE career_feuds SET status = 'encerrada' WHERE career_id = ? "
                 "AND alvo = ?", (cid, alvo))


def atritos(conn, cid: int, so_ativos: bool = True) -> list[dict]:
    sql = "SELECT * FROM career_feuds WHERE career_id = ?"
    if so_ativos:
        sql += " AND status = 'ativa'"
    return _rows(conn, sql + " ORDER BY intensidade DESC, round_ultima DESC", (cid,))


# ------------------------------------------------------------ fatos da etapa

def _fatos(conn, cid: int, rnd: int, standings: dict) -> dict | None:
    c = _one(conn, "SELECT * FROM careers WHERE id = ?", (cid,))
    r = _one(conn, "SELECT * FROM career_results WHERE career_id = ? AND round = ? "
                   "AND kind = 'corrida'", (cid, rnd))
    if not c or not r:
        return None
    gp = (_one(conn, "SELECT gp_name FROM career_rounds WHERE career_id = ? AND "
                     "round = ?", (cid, rnd)) or {}).get("gp_name") or f"etapa {rnd}"
    f = {"c": c, "r": r, "gp": gp, "rnd": rnd, "piloto": c["driver_name"],
         "equipe": c["team_name"], "companheiro": None, "vencedor": None,
         "equipe_vencedora": None, "chegada": {}}
    # nomes que so a telemetria tem: companheiro, vencedor e a chegada de todos
    if r["session_uid"]:
        s = _one(conn, "SELECT player_idx FROM sessions WHERE session_uid = ?",
                 (r["session_uid"],))
        res = _rows(conn, "SELECT * FROM results WHERE session_uid = ? ORDER BY position",
                    (r["session_uid"],))
        eu = next((x for x in res if s and x["vehicle_idx"] == s["player_idx"]), None)
        f["chegada"] = {x["driver_name"]: x for x in res
                        if not (eu and x["vehicle_idx"] == eu["vehicle_idx"])}
        if eu:
            f["equipe"] = eu["team_name"] or f["equipe"]
            comp = next((x for x in res if x["team_name"] == eu["team_name"]
                         and x["vehicle_idx"] != eu["vehicle_idx"]), None)
            f["companheiro"] = comp and comp["driver_name"]
        venc = next((x for x in res if x["position"] == 1), None)
        if venc and not (eu and venc["vehicle_idx"] == eu["vehicle_idx"]):
            f["vencedor"], f["equipe_vencedora"] = venc["driver_name"], venc["team_name"]
    f["quali"] = _one(conn, "SELECT * FROM career_results WHERE career_id = ? AND "
                            "round = ? AND kind = 'quali'", (cid, rnd))
    # corridas da temporada ate aqui (sequencias)
    f["corridas"] = _rows(conn, "SELECT * FROM career_results WHERE career_id = ? AND "
                                "kind = 'corrida' AND round <= ? ORDER BY round",
                          (cid, rnd))
    # primeiras da carreira (linhagem inteira)
    ids = _linhagem(conn, cid)
    marcas = ",".join("?" * len(ids))
    antes = _rows(conn, f"""SELECT position, dnf FROM career_results WHERE kind = 'corrida'
                           AND career_id IN ({marcas})
                           AND NOT (career_id = ? AND round >= ?)""",
                  (*ids, cid, rnd))
    f["vitorias_antes"] = sum(1 for x in antes if not x["dnf"] and x["position"] == 1)
    f["podios_antes"] = sum(1 for x in antes if not x["dnf"] and x["position"] <= 3)
    # duelo interno na temporada
    duelo = _rows(conn, "SELECT position, dnf, teammate_pos FROM career_results WHERE "
                        "career_id = ? AND kind = 'corrida' AND teammate_pos IS NOT NULL",
                  (cid,))
    f["duelo_v"] = sum(1 for d in duelo if not d["dnf"] and d["position"] < d["teammate_pos"])
    f["duelo_d"] = len(duelo) - f["duelo_v"]
    # campeonato
    pil = standings.get("pilotos", [])
    eu = next((p for p in pil if p["jogador"]), None)
    f["tabela"] = pil
    f["eu_tabela"] = eu
    # rumores abertos sobre o jogador
    f["interesse"] = _one(conn, """SELECT * FROM career_news WHERE career_id = ? AND
                                   categoria = 'futuro' AND status = 'aberto' AND
                                   equipe_alvo IS NOT NULL AND equipe_alvo != ?
                                   ORDER BY id DESC LIMIT 1""", (cid, c["team_name"]))
    f["pressao"] = _one(conn, "SELECT * FROM career_news WHERE career_id = ? AND "
                              "tipo = 'pressao' AND categoria = 'futuro'", (cid,))
    f["meta"] = _meta(c["season_year"], c["team_name"])
    f["rival"] = None
    s = _season()
    if s and hasattr(s, "rival"):
        try:
            f["rival"] = s.rival(conn, cid)
        except Exception:
            f["rival"] = None
    f["atritos"] = [a for a in atritos(conn, cid) if a["round_ultima"] < rnd]
    return f


def _ja_perguntado(conn, cid: int, tema: str, desde_round: int | None = None) -> int:
    sql = "SELECT COUNT(*) n FROM career_press_q WHERE career_id = ? AND tema = ?"
    params: tuple = (cid, tema)
    if desde_round is not None:
        sql += " AND round > ?"
        params += (desde_round,)
    return _one(conn, sql, params)["n"]


def _duelo_na_corrida(f, nome: str) -> str | None:
    """'frente' | 'atras' | None, pelo resultado gravado desta corrida."""
    x = f["chegada"].get(nome)
    r = f["r"]
    if not x or not x["position"]:
        return None
    if r["dnf"]:
        return "atras"
    return "frente" if r["position"] < x["position"] else "atras"


# ------------------------------------------------------------ banco de perguntas

def _pergunta_resultado(f, rng) -> tuple[str, str, list[dict]]:
    r, gp, eq = f["r"], f["gp"], f["equipe"]
    pos, grid = r["position"], r["grid"]
    if r["dnf"]:
        perg = rng.choice([f"Abandono no {gp}. O que aconteceu?",
                           f"A corrida terminou mais cedo no {gp}. Como você explica?"])
        return "abandono", perg, [
            _op("diplomatica", f"Faz parte do esporte. A {eq} vai entender o que houve "
                               "e a gente volta mais forte.", 2, 0),
            _op("confiante", "Estávamos numa boa posição e o ritmo era forte. Fica a "
                             "frustração, mas o carro tem potencial.", 0, 1),
            _op("polemica", "Não posso perder pontos assim. Alguém da equipe vai ter "
                            "que me explicar isso.", -2, 2,
                manchete=f"{f['piloto']} cobra explicações da {eq} após abandono no {gp}",
                alvo="equipe"),
        ]
    if pos == 1:
        largada = f", largando de P{grid}" if grid and grid > 1 else ""
        if f["vitorias_antes"] == 0:
            perg = f"Vitória no {gp}{largada}, a primeira da sua carreira. Já caiu a ficha?"
        else:
            n = f["vitorias_antes"] + 1
            perg = rng.choice([f"Vitória no {gp}{largada}. O que decidiu a corrida?",
                               f"Vitória no {gp}, a {n}ª da carreira. "
                               "Qual foi o momento-chave?"])
        return "vitoria", perg, [
            _op("diplomatica", f"O carro estava perfeito hoje. Essa vitória é de todo "
                               f"mundo na {eq}, do box à fábrica.", 2, 1),
            _op("confiante", "Hoje ninguém tinha o meu ritmo. Fiz exatamente a corrida "
                             "que eu queria.", 0, 3),
            _op("polemica", "Recado dado pro grid: daqui pra frente vai ser assim.", -1, 4,
                manchete=f"{f['piloto']} manda recado ao grid após vencer no {gp}",
                alvo="grid"),
        ]
    if pos <= 3:
        quem = f"o carro da {f['equipe_vencedora']}" if f["equipe_vencedora"] \
            else "o carro de quem venceu"
        if f["podios_antes"] == 0:
            perg = f"P{pos} no {gp}, o primeiro pódio da sua carreira. Como foi subir lá?"
        else:
            perg = rng.choice([f"P{pos} no {gp}. Dá pra sonhar com a vitória?",
                               f"Mais um pódio, P{pos} no {gp}. O que faltou pro topo?"])
        return "podio", perg, [
            _op("diplomatica", "Pódio é resultado de equipe. Vamos passo a passo.", 1, 1),
            _op("confiante", "Faltou pouco. Na próxima a gente briga pelo topo.", 0, 2),
            _op("polemica", f"Com {quem} eu tinha vencido hoje, fácil.", -2, 3,
                manchete=f"{f['piloto']} reclama do carro mesmo com pódio no {gp}",
                alvo="equipe"),
        ]
    if pos <= 10:
        if pos <= f["meta"]:
            perg = rng.choice([f"P{pos}, acima do que se espera da {eq}. "
                               "Esse carro rende mais do que parece?",
                               f"P{pos} com a {eq}. É o piloto que está fazendo a "
                               "diferença?"])
            return "pontos_acima", perg, [
                _op("diplomatica", "A equipe trabalhou muito nesse fim de semana. "
                                   "Pontos importantes.", 2, 0),
                _op("confiante", "O carro é bom, mas hoje teve muito piloto também.", 0, 2),
                _op("polemica", "Com resultado assim, acho que já mereço um carro "
                                "melhor.", -2, 2,
                    manchete=f"{f['piloto']} diz que já merece um carro melhor",
                    alvo="equipe", mercado=True),
            ]
        perg = rng.choice([f"Pontuou com P{pos}, mas a {eq} esperava mais. O que faltou?",
                           f"P{pos} no {gp}. Ponto na tabela, mas abaixo da meta da "
                           f"{eq}. Satisfeito?"])
        return "pontos_abaixo", perg, [
            _op("diplomatica", "Ponto é ponto. A gente analisa os dados e volta mais "
                               "forte.", 1, 0),
            _op("confiante", "Tirei tudo do carro. O resultado foi o que dava hoje.", 0, 1),
            _op("polemica", "Pergunta pra estratégia. Eu fiz a minha parte.", -3, 2,
                manchete=f"{f['piloto']} critica a estratégia da {eq} no {gp}",
                alvo="equipe"),
        ]
    perg = rng.choice([f"P{pos} e nenhum ponto no {gp}. Corrida pra esquecer?",
                       f"Fora dos pontos no {gp}, em P{pos}. Onde a corrida escapou?"])
    return "fora_pontos", perg, [
        _op("diplomatica", "Dia difícil. Assumo a minha parte e a gente vira a página.", 1, 0),
        _op("confiante", "Uma corrida ruim não muda nada. O ritmo está lá.", 0, 1),
        _op("polemica", "Com esse carro não tinha o que fazer.", -2, 1,
            manchete=f"{f['piloto']} culpa o carro após passar em branco no {gp}",
            alvo="equipe"),
    ]


def _extras(conn, f, rng) -> list[tuple[int, str, str, list[dict]]]:
    """(prioridade, tema, pergunta, opcoes) das perguntas que dependem do contexto."""
    out = []
    r, eq, p, c = f["r"], f["equipe"], f["piloto"], f["c"]
    cid, rnd, gp = c["id"], f["rnd"], f["gp"]
    eu, pil = f["eu_tabela"], f["tabela"]

    # titulo e fim de temporada
    if c["finished"] and c["champion"]:
        out.append((9, "titulo", f"Campeão do mundo {c['season_year']}! O que passa pela "
                                 "sua cabeça agora?", [
            _op("diplomatica", f"Só gratidão. Esse título é de cada pessoa da {eq}.", 3, 2),
            _op("confiante", "Eu sempre soube que ia chegar aqui. E não vou parar.", 1, 4),
            _op("polemica", "Pra quem duvidou: tá aí a resposta.", -1, 5,
                manchete=f"Campeão, {p} manda recado: \"pra quem duvidou, tá aí\"",
                alvo="grid"),
        ]))
    elif c["finished"] and eu:
        out.append((7, "final_temporada",
                    f"Última corrida de {c['season_year']}. P{eu['pos']} no campeonato. "
                    "Que balanço você faz do ano?", [
            _op("diplomatica", f"Aprendi muito. A {eq} me deu tudo e eu dei tudo de "
                               "volta.", 2, 0),
            _op("confiante", "Foi um ano de base. O ano que vem é pra brigar por mais.",
                0, 2),
            _op("polemica", "Com o carro que eu tive, fiz até demais.", -2, 3,
                manchete=f"{p} fecha {c['season_year']} criticando o carro da {eq}",
                alvo="equipe", mercado=True),
        ]))

    # replica de quem foi provocado
    for a in f["atritos"]:
        if a["tipo"] not in ("piloto", "companheiro"):
            continue
        if _ja_perguntado(conn, cid, f"replica:{a['alvo']}", desde_round=a["round_ultima"]):
            continue
        duelo = _duelo_na_corrida(f, a["alvo"])
        x = f["chegada"].get(a["alvo"])
        if duelo == "frente":
            hoje = f" Hoje você terminou à frente dele, que foi P{x['position']}."
            conf = "Respondi na pista. Não preciso falar mais nada."
        elif duelo == "atras":
            hoje = f" Hoje ele terminou à sua frente, em P{x['position']}."
            conf = "Uma corrida não muda o que eu disse. A temporada é longa."
        else:
            hoje = ""
            conf = "A pista vai responder por mim."
        out.append((6, f"replica:{a['alvo']}",
                    f"{a['alvo']} rebateu as suas declarações nas redes.{hoje} "
                    "Vai responder?", [
            _op("diplomatica", f"Já passou. Tenho respeito pelo {a['alvo']} e o assunto "
                               "está encerrado.", 2, 0, encerra=a["alvo"],
                manchete=f"{p} encerra a polêmica com {a['alvo']}"),
            _op("confiante", conf, 0, 2),
            _op("polemica", "Ele fala porque sentiu. E vai continuar sentindo.", -2, 4,
                manchete=f"{p} volta a provocar {a['alvo']}: \"ele sentiu\"",
                alvo=a["alvo"]),
        ]))

    # clima com a equipe depois de criticas repetidas
    clima = next((a for a in f["atritos"] if a["tipo"] == "equipe" and a["alvo"] == eq
                  and a["intensidade"] >= CLIMA_MINIMO), None)
    if clima and not _ja_perguntado(conn, cid, "clima", desde_round=clima["round_ultima"]):
        out.append((5, "clima", f"Foram {clima['intensidade']} críticas públicas à {eq} "
                                "nesta temporada. A relação com a equipe está desgastada?", [
            _op("diplomatica", "Conversamos e está tudo resolvido. Somos uma equipe.",
                3, 0, encerra=eq, manchete=f"{p} e {eq} selam a paz"),
            _op("confiante", "Cobro porque quero ganhar. Quem quer ganhar entende.", 0, 1),
            _op("polemica", "Desgastada está a paciência. Eu sei do que sou capaz.", -3, 3,
                manchete=f"Crise na {eq}: \"desgastada está a paciência\", diz {p}",
                alvo="equipe", mercado=True),
        ]))

    i = f["interesse"]
    if i and i["equipe_alvo"]:
        x = i["equipe_alvo"]
        fonte = i["veiculo"] or "a imprensa"
        out.append((5, f"interesse:{x}",
                    f"{fonte} diz que a {x} está de olho em você. Existe conversa?", [
                        _op("diplomatica", f"Meu foco é 100% na {eq}. Não existe conversa "
                                           "nenhuma.", 2, 0, lealdade=eq,
                            manchete=f"{p} jura lealdade à {eq}"),
                        _op("confiante", "Não comento especulação. Quem cuida disso é o "
                                         "meu empresário.", 0, 1),
                        _op("polemica", f"Seria mentira dizer que não fico feliz. A {x} é "
                                        "uma grande equipe.", -1, 2, interesse=x,
                            manchete=f"{p} não descarta a {x}: \"é uma grande equipe\"",
                            alvo="equipe"),
                    ]))

    if r["num_penalties"]:
        n = r["num_penalties"]
        txt = "uma punição" if n == 1 else f"{n} punições"
        out.append((4, "punicao", f"Você levou {txt} hoje. Foi justo?", [
            _op("diplomatica", "Regra é regra. Aceito e aprendo com isso.", 1, 0),
            _op("confiante", "Achei rigoroso, mas não muda o meu jeito de pilotar.", 0, 1),
            _op("polemica", "Os comissários precisam de critério. Aquilo foi corrida.", -2, 3,
                manchete=f"{p} detona os comissários após punição no {gp}",
                alvo="comissarios"),
        ]))

    q = f["quali"]
    pole = (q and q["position"] == 1) or (not q and r["grid"] == 1)
    if pole and (r["dnf"] or r["position"] > 1):
        fim = "abandonou" if r["dnf"] else f"terminou em P{r['position']}"
        out.append((4, "pole", f"Você largou da pole e {fim}. O que escapou?", [
            _op("diplomatica", "A pole mostra o potencial. Domingo não encaixou e a "
                               "gente vai entender por quê.", 1, 0),
            _op("confiante", "O mais difícil, que é a volta perfeita, eu fiz. O resto "
                             "vem.", 0, 1),
            _op("polemica", "Larguei na frente e a estratégia me jogou pra trás.", -2, 2,
                manchete=f"{p} culpa a estratégia após perder a pole no {gp}",
                alvo="equipe"),
        ]))

    comp = f["companheiro"]
    if r["teammate_pos"] and not r["dnf"]:
        nome = comp or "seu companheiro"
        placar = f"Duelo interno {f['duelo_v']} a {f['duelo_d']}."
        if r["position"] < r["teammate_pos"]:
            out.append((3, "companheiro", f"Você terminou à frente de {nome}. {placar} "
                                          f"Quem é o primeiro piloto da {eq}?", [
                _op("diplomatica", "Somos dois trabalhando pela equipe. O placar interno "
                                   "não importa.", 2, 0),
                _op("confiante", "Os números falam por si.", 0, 2),
                _op("polemica", "Acho que já ficou claro quem é o número 1 aqui.", -2, 3,
                    manchete=f"{p} provoca {nome}: \"já ficou claro quem é o número 1\"",
                    alvo="companheiro"),
            ]))
        else:
            out.append((3, "companheiro", f"{nome} terminou à sua frente hoje. {placar} "
                                          "Isso preocupa?", [
                _op("diplomatica", "Ele fez uma ótima corrida. É bom pra equipe.", 2, 0),
                _op("confiante", "É uma fase. A temporada é longa e eu sei o que posso "
                                 "fazer.", 0, 1),
                _op("polemica", "Ele teve a estratégia melhor hoje. Vou cobrar isso "
                                "internamente.", -3, 2,
                    manchete=f"{p} insinua tratamento desigual na {eq}",
                    alvo="companheiro"),
            ]))

    if eu and eu["pontos"] > 0 and len(pil) > 1 and not c["finished"]:
        if eu["pos"] == 1:
            vice = pil[1]
            gap = eu["pontos"] - vice["pontos"]
            out.append((3, "campeonato", f"Líder do campeonato, {gap} pontos à frente de "
                                         f"{vice['piloto']}. Já dá pra pensar no título?", [
                _op("diplomatica", "Ainda falta muito. É corrida a corrida.", 1, 0),
                _op("confiante", "Estamos no controle. Quem quiser, que venha buscar.", 0, 2),
                _op("polemica", f"{vice['piloto']} pode esquecer, esse título é nosso.", -1, 4,
                    manchete=f"{p} provoca {vice['piloto']}: \"esse título é nosso\"",
                    alvo=vice["piloto"]),
            ]))
        elif eu["pos"] <= 5:
            lider = pil[0]
            gap = lider["pontos"] - eu["pontos"]
            out.append((2, "campeonato", f"P{eu['pos']} no campeonato, {gap} pontos atrás "
                                         f"de {lider['piloto']}. Ainda dá?", [
                _op("diplomatica", "Vamos fazer o nosso trabalho e ver onde isso leva.", 1, 0),
                _op("confiante", "Dá, sim. A temporada está longe de acabar.", 0, 2),
                _op("polemica", f"{lider['piloto']} já está sentindo a pressão. "
                                "Pode escrever.", -1, 3,
                    manchete=f"{p}: \"{lider['piloto']} já está sentindo a pressão\"",
                    alvo=lider["piloto"]),
            ]))

    rv = f["rival"]
    if rv and rv.get("piloto") and not any(a["alvo"] == rv["piloto"] for a in f["atritos"]):
        nome = rv["piloto"]
        duelo = _duelo_na_corrida(f, nome)
        pl = (rv.get("placar") or {}).get("corrida") or {}
        placar = f" No confronto direto está {pl['voce']} a {pl['rival']}." \
            if "voce" in pl and "rival" in pl else ""
        if duelo == "frente":
            perg = f"Você bateu {nome}, seu rival na temporada, hoje.{placar} O que muda?"
        elif duelo == "atras":
            perg = f"{nome}, seu rival na temporada, terminou à sua frente hoje.{placar} " \
                   "Ele está um passo adiante?"
        else:
            perg = f"{nome} é apontado como seu rival nesta temporada.{placar} " \
                   "Como é a relação de vocês?"
        out.append((2, "rival", perg, [
            _op("diplomatica", f"Respeito muito o {nome}. Disputa limpa é bom pra todo "
                               "mundo.", 2, 0),
            _op("confiante", "Rival é quem está na minha frente. Eu olho pra mim.", 0, 2),
            _op("polemica", "Na pista eu resolvo. Fora dela, nem cumprimento.", -2, 3,
                manchete=f"Clima pesado: {p} diz que nem cumprimenta {nome}",
                alvo=nome),
        ]))

    # sequencias da temporada
    corridas = f["corridas"]
    seq_podio = 0
    for x in reversed(corridas):
        if x["dnf"] or x["position"] > 3:
            break
        seq_podio += 1
    seq_branco = 0
    for x in reversed(corridas):
        if not x["dnf"] and x["position"] <= 10:
            break
        seq_branco += 1
    if seq_podio >= 3:
        out.append((3, "sequencia", f"São {seq_podio} pódios seguidos. Qual o segredo "
                                    "dessa fase?", [
            _op("diplomatica", "Consistência da equipe. Todo mundo no mesmo ritmo.", 2, 0),
            _op("confiante", "Estou no melhor momento da carreira. E dá pra mais.", 0, 2),
            _op("polemica", "Segredo nenhum. Os outros é que estão devagar.", -1, 3,
                manchete=f"{p}, em sequência de pódios: \"os outros estão devagar\"",
                alvo="grid"),
        ]))
    elif seq_branco >= 3:
        out.append((3, "jejum", f"São {seq_branco} corridas seguidas sem pontuar. "
                                "Como sair dessa?", [
            _op("diplomatica", "Trabalhando junto com a equipe. Vai virar.", 2, 0),
            _op("confiante", "Fase. Piloto bom não desaprende a andar.", 0, 1),
            _op("polemica", "Do meu lado está tudo certo. Precisam me dar um carro.", -3, 2,
                manchete=f"{p}, em jejum: \"precisam me dar um carro\"",
                alvo="equipe", mercado=True),
        ]))

    if r["grid"] and not r["dnf"] and r["grid"] - r["position"] >= 5:
        out.append((2, "recuperacao", f"Largou em P{r['grid']} e terminou em "
                                      f"P{r['position']}. A melhor corrida do ano?", [
            _op("diplomatica", "A estratégia da equipe foi perfeita hoje.", 2, 1),
            _op("confiante", "Ultrapassagem é comigo. Hoje deu pra mostrar isso.", 0, 3),
            _op("polemica", "Se eu largo mais na frente, ganhava fácil.", -1, 3),
        ]))
    elif r["grid"] and not r["dnf"] and r["position"] - r["grid"] >= 5:
        out.append((3, "queda", f"Largou em P{r['grid']} e caiu para P{r['position']}. "
                                "O que aconteceu na corrida?", [
            _op("diplomatica", "Não tivemos ritmo hoje. A gente vai estudar os dados.", 1, 0),
            _op("confiante", "Corrida é longa e hoje não foi a nossa. Acontece.", 0, 1),
            _op("polemica", "Pergunta pra quem fez a estratégia.", -3, 2,
                manchete=f"{p} perde {r['position'] - r['grid']} posições e culpa a "
                         f"estratégia da {eq}",
                alvo="equipe"),
        ]))

    if r["fastest_lap"] and not r["dnf"] and r["position"] > 1:
        out.append((1, "volta_rapida", f"Volta mais rápida da corrida, mas P{r['position']} "
                                       "no fim. Faltou o quê?", [
            _op("diplomatica", "O ritmo apareceu. Agora é juntar tudo num domingo só.", 1, 0),
            _op("confiante", "Ninguém foi mais rápido que eu hoje. Isso diz muito.", 0, 2),
            _op("polemica", "Faltou a equipe acertar o resto. Velocidade eu tenho.", -2, 2,
                manchete=f"{p}: \"velocidade eu tenho, faltou a equipe\"", alvo="equipe"),
        ]))

    if f["pressao"] and not r["dnf"] and r["position"] > f["meta"]:
        out.append((2, "pressao", f"Fala-se em pressão na {eq} sobre o seu rendimento. "
                                  "Sua vaga está garantida?", [
            _op("diplomatica", "Tenho o apoio da equipe e vou responder na pista.", 1, 0),
            _op("confiante", "Ninguém conhece meu potencial melhor do que eu. "
                             "Estou tranquilo.", 0, 1),
            _op("polemica", "Se a equipe não confia em mim, tem quem confie.", -2, 2,
                manchete=f"{p} rebate pressão: \"se a equipe não confia, tem quem confie\"",
                alvo="equipe", mercado=True),
        ]))
    return out


# ------------------------------------------------------------ gerar

def _jornalista_para(tema: str, usados: set, ordem: list) -> tuple:
    esp = ESPECIALIDADE.get(tema.split(":")[0])
    j = next((j for j in ordem if j[2] == esp and j[0] not in usados), None)
    j = j or next((j for j in ordem if j[0] not in usados), ordem[0])
    usados.add(j[0])
    return j


def ao_fechar_etapa(conn, cid: int, rnd: int, standings: dict) -> dict | None:
    """Monta a coletiva da etapa (so quando houve corrida). A pendente de antes,
    se houver, conta como pulada."""
    for p in _rows(conn, "SELECT id FROM career_press WHERE career_id = ? AND "
                         "status = 'pendente' AND round != ?", (cid, rnd)):
        _pular(conn, cid, p["id"], automatico=True)
    if _one(conn, "SELECT id FROM career_press WHERE career_id = ? AND round = ?",
            (cid, rnd)):
        return None
    f = _fatos(conn, cid, rnd, standings)
    if not f:
        return None
    rng = random.Random(f"coletiva:{cid}:{rnd}")
    perguntas = [_pergunta_resultado(f, rng)]
    extras = _extras(conn, f, rng)
    rng.shuffle(extras)
    # prioridade primeiro; tema repetido demais perde a vez
    # (prioridade 5+ e assunto quente: nao perde a vez)
    def peso(e):
        prio, tema = e[0], e[1]
        return prio if prio >= 5 else prio - min(_ja_perguntado(conn, cid, tema), 3)
    extras.sort(key=lambda e: -peso(e))
    vistos = set()
    for _prio, tema, perg, ops in extras:
        if len(perguntas) >= MAX_PERGUNTAS:
            break
        base = tema.split(":")[0]
        if base in vistos:
            continue
        if base == "interesse" and _ja_perguntado(conn, cid, tema):
            continue   # a mesma equipe so rende pergunta uma vez
        vistos.add(base)
        perguntas.append((tema, perg, ops))
    cur = conn.execute("INSERT INTO career_press (career_id, round, gp_name) "
                       "VALUES (?, ?, ?)", (cid, rnd, f["gp"]))
    pid = cur.lastrowid
    jorn = JORNALISTAS[:]
    rng.shuffle(jorn)
    usados: set = set()
    for i, (tema, perg, ops) in enumerate(perguntas):
        nome, veic, _esp = _jornalista_para(tema, usados, jorn)
        conn.execute("""INSERT INTO career_press_q (career_id, round, ordem, tema,
                            jornalista, veiculo, pergunta, opcoes)
                        VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
                     (cid, rnd, i, tema, nome, veic, perg,
                      json.dumps(ops, ensure_ascii=False)))
    conn.commit()
    return obter(conn, pid)


# ------------------------------------------------------------ responder

def obter(conn, pid: int) -> dict | None:
    p = _one(conn, "SELECT * FROM career_press WHERE id = ?", (pid,))
    if not p:
        return None
    qs = _rows(conn, "SELECT * FROM career_press_q WHERE career_id = ? AND round = ? "
                     "ORDER BY ordem", (p["career_id"], p["round"]))
    for q in qs:
        ops = json.loads(q["opcoes"])
        q["opcoes"] = [{"tom": o["tom"], "texto": o["texto"]} for o in ops]
        if q["escolha"] is not None:
            q["resposta"] = ops[q["escolha"]]["texto"]
            q["tom"] = ops[q["escolha"]]["tom"]
    p["perguntas"] = qs
    p["repercussao"] = json.loads(p["repercussao"]) if p.get("repercussao") else None
    return p


def responder(conn, cid: int, pid: int, qid: int, opcao: int) -> dict:
    p = _one(conn, "SELECT * FROM career_press WHERE id = ? AND career_id = ?", (pid, cid))
    if not p:
        raise KeyError("coletiva não existe")
    if p["status"] != "pendente":
        raise ValueError("essa coletiva já terminou")
    q = _one(conn, "SELECT * FROM career_press_q WHERE id = ? AND career_id = ? AND "
                   "round = ?", (qid, cid, p["round"]))
    if not q:
        raise KeyError("pergunta não existe")
    if q["escolha"] is not None:
        raise ValueError("pergunta já respondida")
    ops = json.loads(q["opcoes"])
    if not (0 <= opcao < len(ops)):
        raise ValueError("opção inválida")
    o = ops[opcao]
    conn.execute("UPDATE career_press_q SET escolha = ?, rep_delta = ?, fas_delta = ? "
                 "WHERE id = ?", (opcao, o["rep"], o["fas"], qid))
    conn.commit()
    falta = _one(conn, "SELECT COUNT(*) n FROM career_press_q WHERE career_id = ? AND "
                       "round = ? AND escolha IS NULL", (cid, p["round"]))["n"]
    if not falta:
        _encerrar(conn, cid, pid)
    return obter(conn, pid)


def _alvo_atrito(alvo: str, equipe: str, companheiro: str | None) -> tuple[str, str] | None:
    if not alvo or alvo == "grid":
        return None
    if alvo == "equipe":
        return equipe, "equipe"
    if alvo == "comissarios":
        return "Comissários", "comissarios"
    if alvo == "companheiro":
        return (companheiro, "companheiro") if companheiro else None
    return alvo, "piloto"


def _companheiro_da_etapa(conn, cid: int, rnd: int) -> str | None:
    from . import social
    return social._companheiro(conn, cid, rnd)


def _encerrar(conn, cid: int, pid: int):
    """Todas respondidas: publica as declaracoes, mexe nas relacoes e dispara
    as reacoes. Guarda a repercussao pra tela."""
    from . import social
    p = _one(conn, "SELECT * FROM career_press WHERE id = ?", (pid,))
    c = _one(conn, "SELECT * FROM careers WHERE id = ?", (cid,))
    rnd = p["round"]
    qs = _rows(conn, "SELECT * FROM career_press_q WHERE career_id = ? AND round = ? "
                     "ORDER BY ordem", (cid, rnd))
    respostas = []
    for q in qs:
        o = json.loads(q["opcoes"])[q["escolha"]]
        respostas.append({**o, "tema": q["tema"], "pergunta": q["pergunta"],
                          "jornalista": q["jornalista"], "veiculo": q["veiculo"],
                          "qid": q["id"]})
    piloto, equipe = c["driver_name"], c["team_name"]
    comp = _companheiro_da_etapa(conn, cid, rnd)
    manchetes: list[str] = []
    relacoes: list[dict] = []
    publicou = False
    for r in respostas:
        ef = r["efeito"]
        if ef.get("manchete"):
            n = news._publicar(conn, cid, rnd, "fato", "declaracao",
                               f"coletiva:{rnd}:{r['qid']}", ef["manchete"],
                               f"\"{r['texto']}\" Resposta a {r['jornalista']} "
                               f"({r['veiculo']}) na coletiva do {p['gp_name']}.",
                               sujeito=piloto, origem=equipe)
            if n:
                manchetes.append(n["manchete"])
            publicou = publicou or bool(n)
        if ef.get("interesse"):
            x = ef["interesse"]
            n = news._publicar(conn, cid, rnd, "futuro", "interesse",
                               f"coletiva:interesse:{x}:{rnd}",
                               f"Declaração de {piloto} na coletiva aquece interesse da {x}",
                               f"Nos bastidores, a resposta foi lida como uma porta aberta. "
                               f"O grid do jogo dirá se a {x} vai em frente.",
                               "alta", piloto, equipe, x)
            if n:
                manchetes.append(n["manchete"])
            relacoes.append({"alvo": x, "efeito": "interesse"})
        if ef.get("lealdade"):
            relacoes.append({"alvo": ef["lealdade"], "efeito": "lealdade"})
        if ef.get("mercado") and not ef.get("interesse"):
            maiores = [t["name"] for t in cd.season(c["season_year"])["teams"]
                       if t["name"] != equipe and t["tier"] == 1]
            if maiores:
                x = random.Random(f"mercado:{cid}:{rnd}").choice(maiores)
                n = news._publicar(conn, cid, rnd, "rumor", "fofoca",
                                   f"coletiva:mercado:{rnd}",
                                   f"{x} teria anotado o recado de {piloto}",
                                   "Ninguém confirma. Fonte de bastidor.",
                                   "baixa", piloto, equipe, x)
                if n:
                    manchetes.append(n["manchete"])
        if ef.get("encerra"):
            encerrar_atrito(conn, cid, ef["encerra"])
            relacoes.append({"alvo": ef["encerra"], "efeito": "encerrado"})
        if r["tom"] == "polemica":
            a = _alvo_atrito(ef.get("alvo"), equipe, comp)
            if a:
                f = registrar_atrito(conn, cid, rnd, *a)
                relacoes.append({"alvo": f["alvo"], "efeito": "atrito",
                                 "intensidade": f["intensidade"]})
                if f["tipo"] == "equipe" and f["intensidade"] == CLIMA_MINIMO:
                    n = news._publicar(conn, cid, rnd, "fato", "clima",
                                       f"coletiva:clima:{rnd}",
                                       f"{equipe} chama {piloto} para conversa depois "
                                       "das críticas",
                                       "É a segunda vez na temporada que o piloto critica "
                                       "a equipe em público. Ficção do Paddock.",
                                       sujeito=piloto, origem=equipe)
                    if n:
                        manchetes.append(n["manchete"])
    if not publicou and respostas:
        r = max(respostas, key=lambda x: x["fas"])
        n = news._publicar(conn, cid, rnd, "fato", "declaracao", f"coletiva:{rnd}:resumo",
                           f"{piloto} na coletiva: \"{r['texto']}\"",
                           f"Resposta a {r['jornalista']} ({r['veiculo']}) depois do "
                           f"{p['gp_name']}.", sujeito=piloto, origem=equipe)
        if n:
            manchetes.append(n["manchete"])
    conn.execute("UPDATE career_press SET status = 'respondida' WHERE id = ?", (pid,))
    conn.commit()
    seg_antes = social.seguidores(conn, cid)
    posts = social.reagir_coletiva(conn, cid, rnd, respostas)
    rep = {
        "reputacao": sum(r["rep"] for r in respostas),
        "torcida": sum(r["fas"] for r in respostas),
        "seguidores": social.seguidores(conn, cid) - seg_antes,
        "posts": posts,
        "manchetes": manchetes,
        "relacoes": relacoes,
    }
    conn.execute("UPDATE career_press SET repercussao = ? WHERE id = ?",
                 (json.dumps(rep, ensure_ascii=False), pid))
    conn.commit()


def _pular(conn, cid: int, pid: int, automatico: bool = False):
    from . import social
    p = _one(conn, "SELECT * FROM career_press WHERE id = ?", (pid,))
    c = _one(conn, "SELECT * FROM careers WHERE id = ?", (cid,))
    conn.execute("UPDATE career_press SET status = 'pulada', rep_delta = ? WHERE id = ?",
                 (PENALIDADE_PULAR, pid))
    n = news._publicar(conn, cid, p["round"], "fato", "declaracao",
                       f"coletiva:{p['round']}:pulada",
                       f"{c['driver_name']} deixa o {p['gp_name']} sem falar com a "
                       "imprensa",
                       "Os jornalistas esperaram na sala de imprensa, mas o piloto não "
                       "apareceu.", sujeito=c["driver_name"], origem=c["team_name"])
    conn.commit()
    seg_antes = social.seguidores(conn, cid)
    posts = social.reagir_coletiva(conn, cid, p["round"], [], pulada=True)
    rep = {"reputacao": PENALIDADE_PULAR, "torcida": 0,
           "seguidores": social.seguidores(conn, cid) - seg_antes, "posts": posts,
           "manchetes": [n["manchete"]] if n else [], "relacoes": []}
    conn.execute("UPDATE career_press SET repercussao = ? WHERE id = ?",
                 (json.dumps(rep, ensure_ascii=False), pid))
    conn.commit()


def pular(conn, cid: int, pid: int) -> dict:
    p = _one(conn, "SELECT * FROM career_press WHERE id = ? AND career_id = ?", (pid, cid))
    if not p:
        raise KeyError("coletiva não existe")
    if p["status"] != "pendente":
        raise ValueError("essa coletiva já terminou")
    _pular(conn, cid, pid)
    return obter(conn, pid)


# ------------------------------------------------------------ consultas

def pendente(conn, cid: int) -> dict | None:
    p = _one(conn, "SELECT id FROM career_press WHERE career_id = ? AND "
                   "status = 'pendente' ORDER BY round DESC LIMIT 1", (cid,))
    return obter(conn, p["id"]) if p else None


def relacoes(conn, cid: int) -> list[dict]:
    """Atritos (ativos e encerrados) pra tela, com um rotulo legivel."""
    out = []
    for a in atritos(conn, cid, so_ativos=False):
        if a["status"] == "encerrada":
            estado = "Paz selada"
        elif a["tipo"] == "equipe":
            estado = "Clima ruim" if a["intensidade"] >= CLIMA_MINIMO else "Atrito"
        elif a["intensidade"] >= 3:
            estado = "Guerra declarada"
        elif a["intensidade"] == 2:
            estado = "Rivalidade quente"
        else:
            estado = "Provocado"
        out.append({**a, "estado": estado})
    return out


def listar(conn, cid: int) -> dict:
    if not _one(conn, "SELECT id FROM careers WHERE id = ?", (cid,)):
        raise KeyError("carreira não existe")
    ids = [r["id"] for r in _rows(conn, "SELECT id FROM career_press WHERE career_id = ? "
                                        "ORDER BY round DESC", (cid,))]
    todas = [obter(conn, i) for i in ids]
    return {
        "pendente": next((p for p in todas if p["status"] == "pendente"), None),
        "historico": [p for p in todas if p["status"] != "pendente"],
        "ajuste_reputacao": ajuste_reputacao(conn, cid),
        "tons": tons(conn, cid),
        "relacoes": relacoes(conn, cid),
        "jornalistas": [{"nome": n, "veiculo": v, "especialidade": e}
                        for n, v, e in JORNALISTAS],
    }


def ajuste_reputacao(conn, cid: int) -> int:
    """Soma do que a coletiva fez com a reputacao nesta temporada."""
    a = _one(conn, "SELECT COALESCE(SUM(rep_delta), 0) s FROM career_press_q "
                   "WHERE career_id = ? AND escolha IS NOT NULL", (cid,))["s"]
    b = _one(conn, "SELECT COALESCE(SUM(rep_delta), 0) s FROM career_press "
                   "WHERE career_id = ?", (cid,))["s"]
    return int(a + b)


def fas(conn, cid: int, rnd: int | None = None) -> int:
    sql = "SELECT COALESCE(SUM(q.fas_delta), 0) s FROM career_press_q q " \
          "JOIN career_press p ON p.career_id = q.career_id AND p.round = q.round " \
          "WHERE q.career_id = ?"
    params: tuple = (cid,)
    if rnd is not None:
        sql += " AND p.round = ?"
        params += (rnd,)
    return int(_one(conn, sql, params)["s"])


def interesse_por_equipe(conn, cid: int) -> dict[str, int]:
    """+1 pra cada flerte com uma equipe e pra cada juramento de lealdade a atual."""
    out: dict[str, int] = {}
    for q in _rows(conn, "SELECT opcoes, escolha FROM career_press_q WHERE "
                         "career_id = ? AND escolha IS NOT NULL", (cid,)):
        ef = json.loads(q["opcoes"])[q["escolha"]]["efeito"]
        for k in ("interesse", "lealdade"):
            if ef.get(k):
                out[ef[k]] = out.get(ef[k], 0) + 1
    return out


def tons(conn, cid: int) -> dict[str, int]:
    """Perfil do piloto com a imprensa: quantas respostas de cada tom."""
    out = {t: 0 for t in TONS}
    for q in _rows(conn, "SELECT opcoes, escolha FROM career_press_q WHERE "
                         "career_id = ? AND escolha IS NOT NULL", (cid,)):
        out[json.loads(q["opcoes"])[q["escolha"]]["tom"]] += 1
    return out


def frase_do_ano(conn, cid: int) -> dict | None:
    """Resposta polemica que mais engajou na temporada (vira manchete)."""
    melhor = None
    for q in _rows(conn, """SELECT q.*, p.gp_name FROM career_press_q q
                            JOIN career_press p ON p.career_id = q.career_id
                                                 AND p.round = q.round
                            WHERE q.career_id = ? AND q.escolha IS NOT NULL
                            ORDER BY q.fas_delta DESC, q.id""", (cid,)):
        o = json.loads(q["opcoes"])[q["escolha"]]
        if o["tom"] == "polemica" and o["efeito"].get("manchete"):
            melhor = {"texto": o["texto"], "manchete": o["efeito"]["manchete"],
                      "gp": q["gp_name"], "round": q["round"],
                      "jornalista": q["jornalista"], "veiculo": q["veiculo"]}
            break
    return melhor
