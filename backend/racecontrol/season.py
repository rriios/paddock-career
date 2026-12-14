"""Pacote 2 da carreira: rival, metas da equipe, reputacao, contratos e
sugestao de dificuldade da IA.

Regras:
    - Tudo que e numero sai da telemetria capturada (ou do resultado que o
      jogador lancou a mao). Salario e texto de e-mail sao ficcao rotulada.
    - O Paddock nunca troca o jogador de equipe. A proposta e um objetivo:
      o jogador decide e faz a troca no proprio jogo. A troca so vale quando
      a telemetria mostra o jogador no carro novo (career._detectar_troca).
    - Assinar/recusar proposta no Paddock e opcional (imersao). Assinou com
      uma equipe e apareceu em outra (ou ficou onde estava) = quebra de
      contrato, que vira noticia.
"""

from __future__ import annotations

import json
import random
import statistics

from . import career_data as cd
from . import news

SCHEMA = """
CREATE TABLE IF NOT EXISTS career_rivals (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    career_id   INTEGER,
    piloto      TEXT,
    equipe      TEXT,
    desde_round INTEGER,
    ate_round   INTEGER            -- NULL = rival atual
);

CREATE TABLE IF NOT EXISTS career_goals (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    career_id  INTEGER,
    code       TEXT,
    tipo       TEXT,               -- principal | bonus
    titulo     TEXT,
    alvo       INTEGER,
    equipe     TEXT,
    status     TEXT DEFAULT 'aberta',   -- aberta | cumprida | falhou
    valor      INTEGER
);

CREATE TABLE IF NOT EXISTS career_offers (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    career_id   INTEGER,           -- temporada em que a proposta chegou
    equipe      TEXT,
    tipo        TEXT,              -- renovacao | proposta
    papel       TEXT,              -- primeiro | segundo
    anos        INTEGER,
    salario_mi  REAL,
    para_ano    INTEGER,
    email       TEXT,
    status      TEXT DEFAULT 'aberta',
    -- aberta | assinada | recusada | cumprida | quebrada | expirada
    criada_em   TEXT DEFAULT CURRENT_TIMESTAMP,
    decidida_em TEXT
);

CREATE TABLE IF NOT EXISTS career_team_changes (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    career_id   INTEGER,
    round       INTEGER,
    de          TEXT,
    para        TEXT,
    session_uid TEXT,
    visto_em    TEXT,              -- started_at da sessao que mostrou a troca
    desfeita    INTEGER DEFAULT 0,
    criada_em   TEXT DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS career_reputation (
    career_id INTEGER PRIMARY KEY,
    valor     INTEGER,             -- reputacao no fim da temporada
    detalhe   TEXT
);
"""

TABELAS = ("career_rivals", "career_goals", "career_offers",
           "career_team_changes", "career_reputation")

# reputacao minima pra uma equipe de cada tier fazer proposta
REQUISITO_TIER = {1: 75, 2: 50, 3: 25}
SALARIO_BASE_MI = {1: 9.0, 2: 3.5, 3: 1.2}
REPUTACAO_ESTREANTE = 40
CORRIDAS_PRA_PESO_TOTAL = 8
RIVAL_MIN_CORRIDAS = 2
RIVAL_TROCA_DISTANCIA = 4   # posicoes de distancia na tabela pra trocar de rival
RIVAL_TROCA_ETAPAS = 3      # rival fica pelo menos isso antes de trocar

NIVEIS_REPUTACAO = [(85, "Estrela"), (70, "Disputado"), (50, "Respeitado"),
                    (30, "Promessa"), (0, "Desconhecido")]


def init(conn):
    conn.executescript(SCHEMA)
    conn.commit()


# ------------------------------------------------------------ helpers

def _rows(conn, sql, params=()):
    return [dict(r) for r in conn.execute(sql, params).fetchall()]


def _one(conn, sql, params=()):
    r = conn.execute(sql, params).fetchone()
    return dict(r) if r else None


def _carreira(conn, cid):
    return _one(conn, "SELECT * FROM careers WHERE id = ?", (cid,))


def _tier(ano: int, equipe: str | None) -> int:
    for t in cd.SEASONS.get(ano, {}).get("teams", []):
        if t["name"] == equipe:
            return t["tier"]
    return 2


def _total_rounds(conn, cid) -> int:
    return _one(conn, "SELECT COUNT(*) n FROM career_rounds WHERE career_id = ?",
                (cid,))["n"] or 1


def _resultados(conn, cid, kind="corrida") -> list[dict]:
    return _rows(conn, "SELECT * FROM career_results WHERE career_id = ? AND kind = ? "
                       "ORDER BY round", (cid, kind))


# ------------------------------------------------------------ rival

def rival_atual(conn, cid: int) -> dict | None:
    return _one(conn, "SELECT * FROM career_rivals WHERE career_id = ? AND "
                      "ate_round IS NULL ORDER BY id DESC LIMIT 1", (cid,))


def _sessoes_ligadas(conn, cid, categorias=("quali", "corrida")) -> list[dict]:
    marcas = ",".join("?" * len(categorias))
    return _rows(conn, f"""SELECT cs.round, cs.categoria, cs.session_uid, s.player_idx
                           FROM career_sessions cs
                           JOIN sessions s ON s.session_uid = cs.session_uid
                           WHERE cs.career_id = ? AND cs.round IS NOT NULL
                             AND cs.categoria IN ({marcas})
                           ORDER BY cs.round""", (cid, *categorias))


def placar_rival(conn, cid: int, piloto: str) -> dict:
    """Quem ficou na frente, voce ou o rival, em cada quali e corrida capturada."""
    out = {"quali": {"voce": 0, "rival": 0}, "corrida": {"voce": 0, "rival": 0},
           "etapas": []}
    for s in _sessoes_ligadas(conn, cid):
        res = _rows(conn, "SELECT vehicle_idx, driver_name, position, result_status "
                          "FROM results WHERE session_uid = ?", (s["session_uid"],))
        eu = next((r for r in res if r["vehicle_idx"] == s["player_idx"]), None)
        ele = next((r for r in res if r["driver_name"] == piloto
                    and r["vehicle_idx"] != s["player_idx"]), None)
        if not eu or not ele or not eu["position"] or not ele["position"]:
            continue
        cat = s["categoria"]
        if cat == "corrida":
            dnf_eu = eu["result_status"] not in ("terminou", "ativo")
            dnf_ele = ele["result_status"] not in ("terminou", "ativo")
            if dnf_eu and dnf_ele:
                continue
            ganhei = dnf_ele if dnf_eu != dnf_ele else eu["position"] < ele["position"]
        else:
            ganhei = eu["position"] < ele["position"]
        out[cat]["voce" if ganhei else "rival"] += 1
        out["etapas"].append({"round": s["round"], "categoria": cat,
                              "voce": eu["position"], "rival": ele["position"],
                              "ganhou": ganhei})
    return out


def _escolher_rival(tabela: dict, eu: dict) -> dict | None:
    candidatos = [p for p in tabela["pilotos"]
                  if not p["jogador"] and p["equipe"] != eu["equipe"]]
    if not candidatos:
        return None
    return min(candidatos, key=lambda p: (abs(p["pos"] - eu["pos"]),
                                          abs(p["pontos"] - eu["pontos"]),
                                          p["pos"]))


def _atualizar_rival(conn, cid: int, rnd: int, tabela: dict) -> list[dict]:
    c = _carreira(conn, cid)
    corridas = [r for r in _resultados(conn, cid) if r["source"] == "telemetria"]
    if len(corridas) < RIVAL_MIN_CORRIDAS:
        return []
    eu = next((p for p in tabela["pilotos"] if p["jogador"]), None)
    if not eu:
        return []
    atual = rival_atual(conn, cid)
    novo = _escolher_rival(tabela, eu)
    if not novo:
        return []
    out = []
    if atual:
        linha = next((p for p in tabela["pilotos"] if p["piloto"] == atual["piloto"]), None)
        longe = linha is None or abs(linha["pos"] - eu["pos"]) >= RIVAL_TROCA_DISTANCIA
        if not longe or novo["piloto"] == atual["piloto"] \
                or rnd - atual["desde_round"] < RIVAL_TROCA_ETAPAS:
            return []
        conn.execute("UPDATE career_rivals SET ate_round = ? WHERE id = ?",
                     (rnd, atual["id"]))
        pl = placar_rival(conn, cid, atual["piloto"])
        texto = (f"{atual['piloto']} ficou para trás na tabela. Placar final do duelo: "
                 f"{pl['corrida']['voce']} a {pl['corrida']['rival']} em corridas. "
                 f"Agora a briga é com {novo['piloto']} ({novo['equipe']}), "
                 f"P{novo['pos']} com {novo['pontos']} pontos.")
        manchete = f"Novo rival: {c['driver_name']} x {novo['piloto']}"
    else:
        texto = (f"{novo['piloto']} ({novo['equipe']}) é o piloto mais perto de você "
                 f"no campeonato: P{novo['pos']} com {novo['pontos']} pontos, contra "
                 f"P{eu['pos']} e {eu['pontos']} seus. O placar de quali e corrida "
                 "entre os dois começa a contar agora.")
        manchete = f"Rival da temporada: {c['driver_name']} x {novo['piloto']}"
    conn.execute("INSERT INTO career_rivals (career_id, piloto, equipe, desde_round) "
                 "VALUES (?, ?, ?, ?)", (cid, novo["piloto"], novo["equipe"], rnd))
    n = news._publicar(conn, cid, rnd, "futuro", "rival",
                       f"rival:{novo['piloto']}:{rnd}", manchete, texto,
                       sujeito=c["driver_name"], origem=c["team_name"],
                       alvo=novo["equipe"])
    if n:
        out.append(n)
    return out


def rival(conn, cid: int, tabela: dict | None = None) -> dict | None:
    r = rival_atual(conn, cid)
    if not r:
        return None
    if tabela is None:
        from . import career
        tabela = career.standings(conn, cid)
    linha = next((p for p in tabela["pilotos"] if p["piloto"] == r["piloto"]), None)
    eu = next((p for p in tabela["pilotos"] if p["jogador"]), None)
    return {
        "piloto": r["piloto"], "equipe": linha["equipe"] if linha else r["equipe"],
        "desde_round": r["desde_round"],
        "pos": linha and linha["pos"], "pontos": linha["pontos"] if linha else 0,
        "seus_pontos": eu["pontos"] if eu else 0, "sua_pos": eu and eu["pos"],
        "placar": placar_rival(conn, cid, r["piloto"]),
    }


# ------------------------------------------------------------ metas da equipe

def _escala(conn, cid, n: int) -> int:
    """Metas de contagem foram pensadas pra 24 etapas."""
    return max(1, round(n * _total_rounds(conn, cid) / 24))


POOL_BONUS = {
    1: ["vitorias", "podios", "companheiro", "pontos"],
    2: ["podios", "pontos", "pontuar", "companheiro", "sem_abandono", "rival"],
    3: ["pontos", "pontuar", "companheiro", "sem_abandono", "rival"],
}
ALVOS = {
    "vitorias": {1: 4},
    "podios": {1: 10, 2: 2},
    "pontos": {1: 250, 2: 60, 3: 15},
    "pontuar": {2: 12, 3: 5},
}
TITULOS = {
    "campeonato": "Terminar o campeonato de pilotos em P{t} ou melhor",
    "vitorias": "Vencer {t} corridas",
    "podios": "Conquistar {t} pódios",
    "pontos": "Somar {t} pontos",
    "pontuar": "Pontuar em {t} corridas",
    "companheiro": "Vencer o duelo interno contra o companheiro",
    "sem_abandono": "No máximo {t} abandono na temporada",
    "rival": "Terminar o ano à frente do rival na tabela",
}


def gerar_metas(conn, cid: int):
    """Meta principal + 2 bonus, pela equipe atual da carreira. Refaz se ainda
    nao houve corrida (troca de equipe antes da primeira etapa)."""
    c = _carreira(conn, cid)
    if _resultados(conn, cid):
        if _one(conn, "SELECT id FROM career_goals WHERE career_id = ?", (cid,)):
            return
    conn.execute("DELETE FROM career_goals WHERE career_id = ?", (cid,))
    tier = _tier(c["season_year"], c["team_name"])
    rng = random.Random(f"metas:{cid}:{c['team_name']}")
    metas = [("campeonato", "principal", cd.TIER_TARGET[tier])]
    for code in rng.sample(POOL_BONUS[tier], 2):
        alvo = ALVOS.get(code, {}).get(tier)
        if code in ("vitorias", "podios", "pontuar") and alvo:
            alvo = _escala(conn, cid, alvo)
        elif code == "pontos" and alvo:
            alvo = _escala(conn, cid, alvo)
        elif code == "sem_abandono":
            alvo = 1
        metas.append((code, "bonus", alvo or 0))
    for code, tipo, alvo in metas:
        conn.execute("INSERT INTO career_goals (career_id, code, tipo, titulo, alvo, "
                     "equipe) VALUES (?, ?, ?, ?, ?, ?)",
                     (cid, code, tipo, TITULOS[code].format(t=alvo), alvo,
                      c["team_name"]))
    conn.commit()


def _valor_meta(conn, cid, code, st, tabela, duelo) -> int | None:
    eu = next((p for p in tabela["pilotos"] if p["jogador"]), None)
    if code == "campeonato":
        return eu["pos"] if eu else None
    if code == "vitorias":
        return st["vitorias"]
    if code == "podios":
        return st["podios"]
    if code == "pontos":
        return st["pontos"]
    if code == "pontuar":
        return sum(1 for r in _resultados(conn, cid) if (r["points"] or 0) > 0)
    if code == "companheiro":
        return duelo["voce"] - duelo["companheiro"]
    if code == "sem_abandono":
        return st["abandonos"]
    if code == "rival":
        r = rival(conn, cid, tabela)
        if not r or not r["pos"] or not eu:
            return None
        return r["pos"] - eu["pos"]   # positivo = voce na frente
    return None


def _duelo_companheiro(conn, cid) -> dict:
    voce = comp = 0
    for r in _resultados(conn, cid):
        if r["teammate_pos"] is None or not r["position"]:
            continue
        if not r["dnf"] and r["position"] < r["teammate_pos"]:
            voce += 1
        else:
            comp += 1
    return {"voce": voce, "companheiro": comp}


def _avaliar_meta(code, alvo, valor, fim: bool) -> str:
    """cumprida | falhou | aberta"""
    if valor is None:
        return "falhou" if fim else "aberta"
    if code in ("vitorias", "podios", "pontos", "pontuar"):
        return "cumprida" if valor >= alvo else ("falhou" if fim else "aberta")
    if code == "sem_abandono":
        if valor > alvo:
            return "falhou"
        return "cumprida" if fim else "aberta"
    if code == "campeonato":
        ok = valor <= alvo
    else:   # companheiro, rival
        ok = valor > 0
    return ("cumprida" if ok else "falhou") if fim else "aberta"


def _no_ritmo(code, alvo, valor, progresso: float) -> bool:
    if valor is None:
        return False
    if code in ("vitorias", "podios", "pontos", "pontuar"):
        return valor >= alvo * progresso
    if code == "sem_abandono":
        return valor <= alvo
    if code == "campeonato":
        return valor <= alvo
    return valor > 0


def metas(conn, cid: int, tabela: dict | None = None) -> list[dict]:
    from . import career
    c = _carreira(conn, cid)
    linhas = _rows(conn, "SELECT * FROM career_goals WHERE career_id = ? "
                         "ORDER BY tipo DESC, id", (cid,))
    if not linhas:
        return []
    tabela = tabela or career.standings(conn, cid)
    st = career.stats(conn, cid)
    duelo = _duelo_companheiro(conn, cid)
    feitas = _one(conn, "SELECT COUNT(*) n FROM career_rounds WHERE career_id = ? "
                        "AND status != 'pending'", (cid,))["n"]
    progresso = feitas / _total_rounds(conn, cid)
    for m in linhas:
        valor = _valor_meta(conn, cid, m["code"], st, tabela, duelo)
        if m["status"] == "aberta":
            m["status"] = _avaliar_meta(m["code"], m["alvo"], valor,
                                        fim=bool(c["finished"]))
        m["atual"] = valor
        m["no_ritmo"] = _no_ritmo(m["code"], m["alvo"], valor, progresso) \
            if m["status"] == "aberta" else m["status"] == "cumprida"
    return linhas


def _fechar_metas(conn, cid: int, tabela: dict) -> list[dict]:
    out = []
    for m in metas(conn, cid, tabela):
        conn.execute("UPDATE career_goals SET status = ?, valor = ? WHERE id = ?",
                     (m["status"], m["atual"], m["id"]))
        out.append(m)
    conn.commit()
    return out


# ------------------------------------------------------------ reputacao

def _coletiva():
    """Modulo de coletivas (outro pacote). Opcional: sem ele, nada muda."""
    try:
        from . import coletiva
        return coletiva
    except ImportError:
        return None


def _ajuste_coletiva(conn, cid: int) -> int:
    mod = _coletiva()
    fn = getattr(mod, "ajuste_reputacao", None) if mod else None
    if not fn:
        return 0
    try:
        return max(-10, min(10, int(fn(conn, cid))))
    except Exception:
        return 0


def _interesse_coletiva(conn, cid: int) -> dict[str, int]:
    mod = _coletiva()
    fn = getattr(mod, "interesse_por_equipe", None) if mod else None
    if not fn:
        return {}
    try:
        return {str(k): int(v) for k, v in (fn(conn, cid) or {}).items()}
    except Exception:
        return {}


def _nivel(valor: int) -> str:
    return next(nome for corte, nome in NIVEIS_REPUTACAO if valor >= corte)


def _reputacao_temporada(conn, cid: int, tabela: dict) -> tuple[float, dict] | None:
    c = _carreira(conn, cid)
    corridas = _resultados(conn, cid)
    if not corridas:
        return None
    meta = cd.TIER_TARGET[_tier(c["season_year"], c["team_name"])]
    chegadas = [20 if r["dnf"] else (r["position"] or 20) for r in corridas]
    media = sum(chegadas) / len(chegadas)
    desempenho = max(0.0, min(1.0, 0.5 + (meta - media) / 10)) * 40

    duelo = _duelo_companheiro(conn, cid)
    total = duelo["voce"] + duelo["companheiro"]
    companheiro = (duelo["voce"] / total if total else 0.5) * 20

    lista = metas(conn, cid, tabela)
    if lista:
        pesos = {"principal": 2, "bonus": 1}
        soma = sum(pesos[m["tipo"]] for m in lista)
        pts = sum(pesos[m["tipo"]] * (1.0 if m["status"] == "cumprida" else
                                      0.5 if m["status"] == "aberta" and m["no_ritmo"]
                                      else 0.0) for m in lista)
        metas_pts = pts / soma * 25
    else:
        metas_pts = 12.5

    abandonos = sum(1 for r in corridas if r["dnf"])
    punicoes = sum(r["num_penalties"] or 0 for r in corridas)
    disciplina = (1 - min(1.0, (abandonos + punicoes * 0.5) / len(corridas))) * 15

    total_pts = desempenho + companheiro + metas_pts + disciplina
    detalhe = {"desempenho": round(desempenho), "companheiro": round(companheiro),
               "metas": round(metas_pts), "disciplina": round(disciplina),
               "media_chegada": round(media, 1), "meta_equipe": meta,
               "corridas": len(corridas)}
    return total_pts, detalhe


def _reputacao_anterior(conn, cid: int) -> int | None:
    c = _carreira(conn, cid)
    if not c or not c["parent_id"]:
        return None
    r = _one(conn, "SELECT valor FROM career_reputation WHERE career_id = ?",
             (c["parent_id"],))
    return r["valor"] if r else None


def reputacao(conn, cid: int, tabela: dict | None = None) -> dict:
    """0 a 100. Mistura a temporada atual com a base (fim do ano anterior ou
    estreante). Quanto mais corridas no ano, mais pesa o ano."""
    from . import career
    tabela = tabela or career.standings(conn, cid)
    anterior = _reputacao_anterior(conn, cid)
    base = anterior if anterior is not None else REPUTACAO_ESTREANTE
    temporada = _reputacao_temporada(conn, cid, tabela)
    if temporada is None:
        valor, detalhe, peso = float(base), {}, 0.0
    else:
        pts, detalhe = temporada
        peso = min(1.0, detalhe["corridas"] / CORRIDAS_PRA_PESO_TOTAL)
        if anterior is not None:
            peso *= 0.6      # carreira longa: o passado segura 40%
        valor = base * (1 - peso) + pts * peso
    coletiva = _ajuste_coletiva(conn, cid)
    valor = int(round(max(0, min(100, valor + coletiva))))
    return {"valor": valor, "nivel": _nivel(valor), "base": base,
            "anterior": anterior, "peso_temporada": round(peso, 2),
            "coletiva": coletiva, "detalhe": detalhe}


# ------------------------------------------------------------ propostas

def _email(c, equipe, tipo, papel, anos, salario, para_ano, rep) -> str:
    nome = c["driver_name"].split(" ")[0]
    papel_txt = "primeiro piloto" if papel == "primeiro" else "segundo piloto"
    anos_txt = f"{anos} ano" + ("s" if anos > 1 else "")
    if tipo == "renovacao":
        abre = (f"{nome}, a {equipe} quer seguir com você. Mandaram a renovação "
                f"hoje cedo.")
    else:
        abre = (f"{nome}, a {equipe} entrou em contato. Querem você no carro em "
                f"{para_ano}.")
    return (f"{abre}\n\nContrato de {anos_txt}, como {papel_txt}, salário de "
            f"US$ {salario:.1f} milhões por temporada.\n\n"
            f"Sua reputação no paddock hoje: {rep['valor']} ({rep['nivel']}).\n\n"
            "Se quiser fechar, resolve isso dentro do jogo. Assim que você aparecer "
            "com o carro novo na pista, a gente oficializa por aqui.\n\n"
            "Abraço,\nSeu empresário")


def _gerar_propostas(conn, cid: int, rep: dict, principal_ok: bool) -> list[dict]:
    c = _carreira(conn, cid)
    if _one(conn, "SELECT id FROM career_offers WHERE career_id = ?", (cid,)):
        return []
    ano = c["season_year"]
    para_ano = ano + 1
    valor = rep["valor"]
    minha = c["team_name"]
    rng = random.Random(f"propostas:{cid}")
    times = cd.season(ano)["teams"]
    ofertas = []

    interesse = _interesse_coletiva(conn, cid)
    # o que foi dito na coletiva aproxima (ou afasta) cada equipe
    rep_para = lambda equipe: valor + 5 * interesse.get(equipe, 0)
    meu_tier = _tier(ano, minha)
    if principal_ok or rep_para(minha) >= REQUISITO_TIER[meu_tier] - 10:
        ofertas.append((minha, "renovacao"))
    outras = [t for t in times if t["name"] != minha
              and rep_para(t["name"]) >= REQUISITO_TIER[t["tier"]]]
    rng.shuffle(outras)
    outras.sort(key=lambda t: t["tier"])   # as maiores primeiro
    for t in outras[:3]:
        ofertas.append((t["name"], "proposta"))

    novas = []
    for equipe, tipo in ofertas:
        tier = _tier(ano, equipe)
        papel = "primeiro" if rep_para(equipe) >= REQUISITO_TIER[tier] + 15 \
            else "segundo"
        anos = rng.choice([1, 2, 2, 3])
        salario = round(SALARIO_BASE_MI[tier] * (0.6 + valor / 100) *
                        rng.uniform(0.9, 1.1), 1)
        email = _email(c, equipe, tipo, papel, anos, salario, para_ano, rep)
        cur = conn.execute(
            """INSERT INTO career_offers (career_id, equipe, tipo, papel, anos,
                                          salario_mi, para_ano, email)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
            (cid, equipe, tipo, papel, anos, salario, para_ano, email))
        oid = cur.lastrowid
        if tipo == "renovacao":
            manchete = f"{minha} oferece renovação a {c['driver_name']}"
        else:
            manchete = f"{equipe} faz proposta a {c['driver_name']} para {para_ano}"
        n = news._publicar(conn, cid, c["current_round"], "futuro", "contrato",
                           f"contrato:{oid}", manchete,
                           f"Chegou por e-mail do seu empresário: {anos} ano(s) como "
                           f"{'primeiro' if papel == 'primeiro' else 'segundo'} piloto. "
                           "A decisão é sua, dentro do jogo.",
                           sujeito=c["driver_name"], origem=minha, alvo=equipe,
                           urgente=True)
        if n:
            novas.append(n)
    if not any(t == "renovacao" for _e, t in ofertas):
        n = news._publicar(conn, cid, c["current_round"], "futuro", "sem_renovacao",
                           "contrato:sem_renovacao",
                           f"{minha} não oferece renovação a {c['driver_name']}",
                           f"Reputação de {valor} ({rep['nivel']}) e meta principal "
                           "não cumprida. Se continuar na equipe no jogo, o Paddock "
                           "segue com você normalmente.",
                           sujeito=c["driver_name"], origem=minha, urgente=True)
        if n:
            novas.append(n)
    conn.commit()
    return novas


def _ofertas_relevantes(conn, cid: int) -> list[dict]:
    """Propostas desta temporada e da anterior (as do fim do ano passado valem
    pra temporada atual)."""
    c = _carreira(conn, cid)
    ids = [cid] + ([c["parent_id"]] if c and c["parent_id"] else [])
    marcas = ",".join("?" * len(ids))
    return _rows(conn, f"SELECT * FROM career_offers WHERE career_id IN ({marcas}) "
                       "ORDER BY id", tuple(ids))


def propostas(conn, cid: int) -> list[dict]:
    if not _carreira(conn, cid):
        raise KeyError("carreira não existe")
    return list(reversed(_ofertas_relevantes(conn, cid)))


def decidir_proposta(conn, cid: int, oid: int, acao: str) -> dict:
    """Assinar ou recusar no Paddock. Opcional: so muda a historia, nao o jogo."""
    if acao not in ("assinar", "recusar", "reabrir"):
        raise ValueError("ação inválida")
    o = next((x for x in _ofertas_relevantes(conn, cid) if x["id"] == oid), None)
    if not o:
        raise KeyError("proposta não existe")
    if o["status"] not in ("aberta", "assinada", "recusada"):
        raise ValueError("essa proposta já foi resolvida pela telemetria")
    c = _carreira(conn, cid)
    if acao == "assinar":
        # so um contrato assinado por vez
        conn.execute("UPDATE career_offers SET status = 'aberta', decidida_em = NULL "
                     "WHERE career_id = ? AND status = 'assinada'", (o["career_id"],))
        conn.execute("UPDATE career_offers SET status = 'assinada', "
                     "decidida_em = CURRENT_TIMESTAMP WHERE id = ?", (oid,))
        if o["tipo"] == "renovacao":
            manchete = f"{c['driver_name']} renova com a {o['equipe']}"
            texto = (f"Acordo de {o['anos']} ano(s). Sem mudança de carro: "
                     "é só seguir no jogo.")
        else:
            manchete = f"Pré-contrato: {c['driver_name']} acerta com a {o['equipe']}"
            texto = (f"Acordo de {o['anos']} ano(s) para {o['para_ano']}. Vira "
                     "oficial quando você aparecer com o carro da "
                     f"{o['equipe']} no jogo.")
        news._publicar(conn, cid, c["current_round"], "futuro", "pre_contrato",
                       f"pre_contrato:{oid}", manchete, texto,
                       sujeito=c["driver_name"], origem=c["team_name"],
                       alvo=o["equipe"], urgente=True)
    elif acao == "recusar":
        conn.execute("UPDATE career_offers SET status = 'recusada', "
                     "decidida_em = CURRENT_TIMESTAMP WHERE id = ?", (oid,))
    else:
        conn.execute("UPDATE career_offers SET status = 'aberta', decidida_em = NULL "
                     "WHERE id = ?", (oid,))
    conn.commit()
    return next(x for x in _ofertas_relevantes(conn, cid) if x["id"] == oid)


def _resolver_propostas(conn, cid: int, rnd: int, equipe_atual: str,
                        trocou: bool) -> list[dict]:
    """A telemetria decidiu onde o jogador esta. Fecha as propostas em aberto."""
    c = _carreira(conn, cid)
    out = []
    pendentes = [o for o in _ofertas_relevantes(conn, cid)
                 if o["status"] in ("aberta", "assinada", "recusada")]
    for o in pendentes:
        bate = o["equipe"] == equipe_atual
        if bate and (trocou or o["tipo"] == "renovacao"):
            status = "cumprida"
        elif o["status"] == "assinada":
            status = "quebrada"
            n = news._publicar(
                conn, cid, rnd, "oficial", "quebra_contrato", f"quebra:{o['id']}",
                f"Quebra de contrato: {c['driver_name']} não vai para a {o['equipe']}",
                f"O pré-contrato de {o['anos']} ano(s) com a {o['equipe']} não se "
                f"cumpriu. Na pista, {c['driver_name']} apareceu pela {equipe_atual}.",
                sujeito=c["driver_name"], origem=o["equipe"], alvo=equipe_atual,
                urgente=True)
            if n:
                out.append(n)
        else:
            status = "expirada"
        conn.execute("UPDATE career_offers SET status = ?, decidida_em = "
                     "COALESCE(decidida_em, CURRENT_TIMESTAMP) WHERE id = ?",
                     (status, o["id"]))
    conn.commit()
    return out


# ------------------------------------------------------------ troca de equipe

def registrar_troca(conn, cid: int, rnd: int, gp: str, de: str, para: str) -> list[dict]:
    """Chamado por career._detectar_troca depois de atualizar a equipe."""
    c = _carreira(conn, cid)
    oferta = next((o for o in _ofertas_relevantes(conn, cid)
                   if o["equipe"] == para and o["status"] in ("aberta", "assinada",
                                                                "recusada")), None)
    if oferta and oferta["status"] == "assinada":
        texto = (f"Contrato de {oferta['anos']} ano(s) cumprido: o carro da {para} "
                 f"apareceu na telemetria no {gp}. Antes: {de}.")
    elif oferta:
        texto = (f"A proposta da {para} virou realidade: o carro novo apareceu na "
                 f"telemetria no {gp}. Antes: {de}.")
    else:
        texto = f"Confirmado pela telemetria no {gp}. Antes: {de}."
    out = []
    # mesma chave que news._grid_real usa pro jogador: nao sai duplicada
    n = news._publicar(conn, cid, rnd, "oficial", "troca",
                       f"oficial:{c['driver_name']}:{para}",
                       f"OFICIAL: {c['driver_name']} agora corre pela {para}", texto,
                       sujeito=c["driver_name"], origem=de, alvo=para, urgente=True)
    if n:
        out.append(n)
    out += _resolver_propostas(conn, cid, rnd, para, trocou=True)
    gerar_metas(conn, cid)
    if not _resultados(conn, cid):
        n = news._publicar(conn, cid, rnd, "fato", "previa_troca", f"previa:{para}",
                           f"Temporada {c['season_year']}: {para} começa mirando "
                           f"P{cd.TIER_TARGET[_tier(c['season_year'], para)]}",
                           "Metas da equipe refeitas para o carro novo.",
                           sujeito=c["driver_name"], origem=para)
        if n:
            out.append(n)
    conn.commit()
    return out


def desfazer_troca(conn, cid: int) -> dict:
    """Troca detectada por engano (ex.: corrida rapida com outra equipe na mesma
    pista). Volta a equipe e ignora as sessoes ate aquela."""
    t = _one(conn, "SELECT * FROM career_team_changes WHERE career_id = ? AND "
                   "desfeita = 0 ORDER BY id DESC LIMIT 1", (cid,))
    if not t:
        raise ValueError("nenhuma troca para desfazer")
    c = _carreira(conn, cid)
    equipe = next((x for x in cd.season(c["season_year"])["teams"]
                   if x["name"] == t["de"]), None)
    conn.execute("UPDATE career_team_changes SET desfeita = 1 WHERE id = ?", (t["id"],))
    conn.execute("UPDATE careers SET team_name = ?, team_id = ? WHERE id = ?",
                 (t["de"], equipe["id"] if equipe else c["team_id"], cid))
    conn.execute("DELETE FROM career_news WHERE career_id = ? AND chave = ?",
                 (cid, f"oficial:{c['driver_name']}:{t['para']}"))
    # propostas que a troca tinha fechado voltam a valer
    conn.execute("""UPDATE career_offers SET status = 'aberta', decidida_em = NULL
                    WHERE status IN ('cumprida', 'expirada', 'quebrada')
                      AND career_id IN (?, ?)""", (cid, c["parent_id"] or -1))
    conn.commit()
    gerar_metas(conn, cid)
    return {"ok": True, "equipe": t["de"]}


def trocas(conn, cid: int) -> list[dict]:
    return _rows(conn, "SELECT * FROM career_team_changes WHERE career_id = ? "
                       "ORDER BY id DESC", (cid,))


# ------------------------------------------------------------ ganchos

def ao_criar(conn, cid: int):
    gerar_metas(conn, cid)


def ao_fechar_etapa(conn, cid: int, rnd: int, tabela: dict) -> list[dict]:
    c = _carreira(conn, cid)
    novas = _atualizar_rival(conn, cid, rnd, tabela)
    # primeira corrida de uma temporada nova sem troca: ficou na equipe
    corridas = _resultados(conn, cid)
    if c["parent_id"] and len(corridas) == 1 and corridas[0]["round"] == rnd:
        novas += _resolver_propostas(conn, cid, rnd, c["team_name"], trocou=False)
    conn.commit()
    return novas


def fim_temporada(conn, cid: int, tabela: dict) -> list[dict]:
    """Fecha metas, grava a reputacao do ano e manda as propostas."""
    lista = _fechar_metas(conn, cid, tabela)
    rep = reputacao(conn, cid, tabela)
    conn.execute("INSERT OR REPLACE INTO career_reputation (career_id, valor, detalhe) "
                 "VALUES (?, ?, ?)", (cid, rep["valor"], json.dumps(rep["detalhe"])))
    principal = next((m for m in lista if m["tipo"] == "principal"), None)
    principal_ok = bool(principal and principal["status"] == "cumprida")
    c = _carreira(conn, cid)
    cumpridas = sum(1 for m in lista if m["status"] == "cumprida")
    novas = []
    if lista:
        n = news._publicar(conn, cid, c["current_round"], "futuro", "balanco_metas",
                           "metas:balanco",
                           f"{c['team_name']} fecha o ano com {cumpridas} de "
                           f"{len(lista)} metas cumpridas",
                           f"Meta principal: {principal['titulo'] if principal else '-'}"
                           f" ({'cumprida' if principal_ok else 'não cumprida'}). "
                           f"Reputação: {rep['valor']} ({rep['nivel']}).",
                           sujeito=c["driver_name"], origem=c["team_name"])
        if n:
            novas.append(n)
    novas += _gerar_propostas(conn, cid, rep, principal_ok)
    conn.commit()
    return novas


# ------------------------------------------------------------ dificuldade da IA

def _melhores_voltas(conn, uid: str, player_idx: int) -> tuple[int | None, list[int]]:
    res = _rows(conn, "SELECT vehicle_idx, best_lap_ms FROM results WHERE "
                      "session_uid = ? AND best_lap_ms > 0", (uid,))
    eu = next((r["best_lap_ms"] for r in res if r["vehicle_idx"] == player_idx), None)
    ia = sorted(r["best_lap_ms"] for r in res if r["vehicle_idx"] != player_idx)
    return eu, ia


def _sessoes_com_dificuldade(conn, track_id: int | None = None) -> list[dict]:
    sql = """SELECT session_uid, track_id, categoria, ai_difficulty, player_idx,
                    started_at FROM sessions
             WHERE finished_at IS NOT NULL AND ai_difficulty > 0
               AND player_idx IS NOT NULL
               AND categoria IN ('quali', 'corrida', 'sprint')"""
    params: tuple = ()
    if track_id is not None:
        sql += " AND track_id = ?"
        params = (track_id,)
    return _rows(conn, sql + " ORDER BY started_at DESC", params)


def _calibracao(conn) -> dict | None:
    """Quanto (em % da volta) voce perde pra mediana da IA a cada nivel a mais,
    medido nas suas proprias sessoes. Precisa de pelo menos 2 dificuldades
    diferentes."""
    pontos = []
    for s in _sessoes_com_dificuldade(conn):
        eu, ia = _melhores_voltas(conn, s["session_uid"], s["player_idx"])
        if not eu or len(ia) < 5:
            continue
        med = statistics.median(ia)
        pontos.append((s["ai_difficulty"], (eu - med) / med * 100))
    niveis = {x for x, _y in pontos}
    if len(pontos) < 3 or len(niveis) < 2:
        return None
    mx = sum(x for x, _ in pontos) / len(pontos)
    my = sum(y for _, y in pontos) / len(pontos)
    sxx = sum((x - mx) ** 2 for x, _ in pontos)
    if not sxx:
        return None
    slope = sum((x - mx) * (y - my) for x, y in pontos) / sxx
    if slope <= 0.005:    # dado ruidoso: nao confia
        return None
    return {"pct_por_nivel": round(slope, 4), "sessoes": len(pontos),
            "niveis": sorted(niveis)}


PASSO_SEM_CALIBRACAO = 2   # niveis por posicao de diferenca, ate calibrar


def dificuldade(conn, cid: int) -> dict | None:
    """Sugestao de dificuldade da IA pra pista da etapa atual, pra brigar pela
    meta de posicao da equipe."""
    from . import career
    c = _carreira(conn, cid)
    rnd = _one(conn, "SELECT * FROM career_rounds WHERE career_id = ? AND round = ?",
               (cid, c["current_round"]))
    if not rnd or c["finished"]:
        return None
    meta = career._meta_posicao(conn, cid)
    cal = _calibracao(conn)

    def analisar(sessoes):
        # prefere quali (ritmo puro); senao a corrida mais recente
        sessoes = sorted(sessoes, key=lambda s: (s["categoria"] != "quali",
                                                 s["started_at"]), reverse=False)
        quali = [s for s in sessoes if s["categoria"] == "quali"]
        escolha = (sorted(quali, key=lambda s: s["started_at"], reverse=True) or
                   sorted(sessoes, key=lambda s: s["started_at"], reverse=True))
        for s in escolha:
            eu, ia = _melhores_voltas(conn, s["session_uid"], s["player_idx"])
            if eu and len(ia) >= max(5, meta):
                return s, eu, ia
        return None

    pista = analisar(_sessoes_com_dificuldade(conn, rnd["track_id"])) \
        if rnd["track_id"] is not None else None
    escopo = "pista"
    if not pista:
        pista = analisar(_sessoes_com_dificuldade(conn))
        escopo = "geral"
    if not pista:
        return {"pista": rnd["gp_name"], "sugerida": None, "escopo": None,
                "motivo": "Ainda não há quali ou corrida gravada com a dificuldade da "
                          "IA. Corra uma sessão e a sugestão aparece aqui."}
    s, eu, ia = pista
    atual = s["ai_difficulty"]
    ritmo = 1 + sum(1 for t in ia if t < eu)       # posicao pelo ritmo puro
    ref = ia[meta - 1]       # carro que voce precisa bater pra ficar em P{meta}
    delta_pct = (ref - eu) / eu * 100   # positivo = voce sobra
    if cal:
        niveis = delta_pct / cal["pct_por_nivel"]
        base = (f"Na sua calibração, cada nível vale "
                f"{str(round(cal['pct_por_nivel'], 3)).replace('.', ',')}% "
                f"da volta ({cal['sessoes']} sessões em {len(cal['niveis'])} "
                "dificuldades).")
    else:
        niveis = (meta - ritmo) * PASSO_SEM_CALIBRACAO
        base = (f"Sem calibração ainda: {PASSO_SEM_CALIBRACAO} níveis por posição. "
                "Fica preciso depois que você correr em 2 dificuldades diferentes.")
    niveis = int(round(max(-10, min(10, niveis))))
    sugerida = max(0, min(110, atual + niveis))
    onde = "nesta pista" if escopo == "pista" else "na última sessão (outra pista)"
    if niveis > 0:
        acao = f"Suba para {sugerida}."
    elif niveis < 0:
        acao = f"Baixe para {sugerida}."
    else:
        acao = f"Mantenha {atual}."
    lado = "mais rápido" if delta_pct >= 0 else "mais lento"
    pct = f"{abs(delta_pct):.2f}".replace(".", ",")
    motivo = (f"Com IA {atual} {onde}, seu ritmo de {s['categoria']} daria P{ritmo}. "
              f"A meta da equipe é P{meta} e você foi {pct}% {lado} que o carro "
              f"em P{meta}. {acao} {base}")
    return {"pista": rnd["gp_name"], "escopo": escopo, "atual": atual,
            "sugerida": sugerida, "ajuste": niveis, "ritmo_pos": ritmo,
            "meta": meta, "delta_pct": round(delta_pct, 2),
            "calibrada": bool(cal), "calibracao": cal, "motivo": motivo,
            "sessao": s["categoria"]}


# ------------------------------------------------------------ resumo

def resumo(conn, cid: int) -> dict:
    from . import career
    if not _carreira(conn, cid):
        raise KeyError("carreira não existe")
    tabela = career.standings(conn, cid)
    return {
        "rival": rival(conn, cid, tabela),
        "metas": metas(conn, cid, tabela),
        "reputacao": reputacao(conn, cid, tabela),
        "propostas": propostas(conn, cid),
        "trocas": trocas(conn, cid),
        "dificuldade": dificuldade(conn, cid),
    }
