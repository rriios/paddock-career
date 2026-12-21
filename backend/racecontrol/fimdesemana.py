"""Agrupa as sessoes capturadas em fins de semana (GPs) e separa a que vale
das tentativas reiniciadas.

O jogo nao manda um id de fim de semana e troca o session_uid a cada restart,
entao uma corrida reiniciada chega como varias sessoes. O que diferencia uma
da outra e a classificacao final: o jogo so manda esse pacote quando a corrida
termina (bandeirada) ou quando o jogador abandona de verdade. No restart vem
so o evento SEND, sem classificacao. Conferido no banco do usuario: as
corridas reiniciadas tem SEND e nenhuma linha em results.

O evento RTMT nao serve de sinal de abandono: ele sai pra qualquer carro e
tambem aparece em corrida que foi reiniciada logo depois.

Nada e apagado: a tentativa reiniciada continua no banco, so nao vira GP nem
conta em campeonato e estatistica.
"""

from . import appendix as ap

# situacao de cada sessao dentro do fim de semana
CONCLUIDA = "concluida"            # tem classificacao final e e a que vale
NAO_CONCLUIDA = "nao_concluida"    # ultima tentativa, sem classificacao (ainda)
REINICIADA = "reiniciada"          # substituida por uma tentativa posterior

ABANDONO = ("nao terminou", "abandonou", "desclassificado", "nao classificado")

# corridas concluidas em outras pistas que encerram um GP deixado pela metade
OUTRAS_CORRIDAS = 2


def _sessoes(conn) -> list[dict]:
    return [dict(r) for r in conn.execute(
        """SELECT s.*,
                  (SELECT COUNT(*) FROM results r
                    WHERE r.session_uid = s.session_uid) AS tem_resultado,
                  (SELECT driver_name FROM results r
                    WHERE r.session_uid = s.session_uid AND r.position = 1) AS winner,
                  eu.result_status AS eu_status, eu.num_laps AS eu_voltas
             FROM sessions s
             LEFT JOIN results eu ON eu.session_uid = s.session_uid
                                 AND eu.vehicle_idx = s.player_idx
            ORDER BY s.started_at, s.rowid""").fetchall()]


def _concluida(s: dict) -> bool:
    if not s["tem_resultado"]:
        return False
    # classificacao com o jogador ainda correndo e antes da ultima volta
    if s["categoria"] in ("corrida", "sprint") and s["eu_status"] == "ativo":
        return (s["eu_voltas"] or 0) >= (s["total_laps"] or 0)
    return True


def _abandonou(s: dict) -> bool:
    return _concluida(s) and s["eu_status"] in ABANDONO


def _volta_atras(tem: set, s: dict) -> bool:
    """A sessao e de uma fase anterior a que o GP ja alcancou?"""
    if "corrida" in tem:
        return s["categoria"] != "corrida"
    return "sprint" in tem and (s["categoria"] == "treino"
                                or s["session_type"] in ap.SPRINT_SHOOTOUT)


def _continua(w: dict, s: dict, anterior: dict | None, corridas: int) -> bool:
    """A sessao `s` pertence ao fim de semana `w` (o ultimo naquela pista)?"""
    if w["corrida"]:
        # GP com corrida concluida esta fechado, a nao ser que o jogador tenha
        # abandonado e reiniciado a corrida na sequencia
        return (_abandonou(w["corrida"]) and s["categoria"] == "corrida"
                and s["session_type"] == w["corrida"]["session_type"]
                and anterior is w["todas"][-1])
    if corridas - w["corridas_antes"] >= OUTRAS_CORRIDAS:
        return False
    return not _volta_atras({x["categoria"] for x in w["todas"]}, s)


def agrupar(conn) -> list[dict]:
    """Fins de semana em ordem cronologica. Cada um traz `todas` (todas as
    sessoes, com `situacao`), `sessoes` (as que valem, uma por tipo) e
    `reinicios`."""
    fds: list[dict] = []
    abertos: dict[tuple, dict] = {}      # (temporada, pista) -> ultimo GP
    anterior = None
    corridas = 0
    for s in _sessoes(conn):
        if s["categoria"] == "outro":    # time trial etc.: nao e parte de GP
            fds.append(_novo(s))
            continue
        chave = (s["season_id"], s["track_id"])
        w = abertos.get(chave)
        if w is None or not _continua(w, s, anterior, corridas):
            w = abertos[chave] = _novo(s)
            fds.append(w)
        else:
            w["todas"].append(s)
        if s["categoria"] == "corrida" and _concluida(s):
            w["corrida"] = s
            corridas += 1
        w["corridas_antes"] = corridas
        anterior = s
    for w in fds:
        _marcar(w)
    return fds


def _novo(s: dict) -> dict:
    return {"season_id": s["season_id"], "track_id": s["track_id"],
            "track_name": s["track_name"], "inicio": s["started_at"],
            "todas": [s], "corrida": None, "corridas_antes": 0}


def _marcar(w: dict):
    """Vale a ultima tentativa concluida de cada tipo de sessao; se nenhuma
    terminou, a ultima tentativa."""
    vale: dict = {}
    for s in w["todas"]:
        tipo = (s["categoria"], s["session_type"])
        if tipo not in vale or _concluida(s) or not _concluida(vale[tipo]):
            vale[tipo] = s
    for s in w["todas"]:
        if vale[(s["categoria"], s["session_type"])] is not s:
            s["situacao"] = REINICIADA
        else:
            s["situacao"] = CONCLUIDA if _concluida(s) else NAO_CONCLUIDA
    w["sessoes"] = [s for s in w["todas"] if s["situacao"] != REINICIADA]
    w["reinicios"] = len(w["todas"]) - len(w["sessoes"])


def visiveis(conn, season_id: int | None = None) -> list[dict]:
    """GPs que aparecem na lista: os que tem alguma sessao concluida e o mais
    recente (pode estar em andamento)."""
    fds = [w for w in agrupar(conn) if season_id is None or w["season_id"] == season_id]
    return [w for i, w in enumerate(fds) if i == len(fds) - 1
            or any(s["situacao"] == CONCLUIDA for s in w["sessoes"])]


def reiniciadas(conn) -> list[str]:
    """uids das sessoes substituidas por uma tentativa posterior."""
    return [s["session_uid"] for w in agrupar(conn) for s in w["todas"]
            if s["situacao"] == REINICIADA]


def concluida(conn, uid: str) -> bool:
    return any(s["session_uid"] == uid and _concluida(s) for s in _sessoes(conn))


def substitui(conn, uid: str, antiga: str) -> bool:
    """A corrida `uid` e o restart da corrida `antiga`, que tinha abandono?"""
    for w in agrupar(conn):
        uids = [s["session_uid"] for s in w["todas"]]
        if uid in uids:
            return antiga in uids and uids.index(antiga) < uids.index(uid)
    return False


def corrigir_sprints_antigas(conn):
    """Sessao gravada antes de o Paddock guardar a estrutura do fim de semana:
    a sprint (tipo 15) ficou como corrida e virava um GP a mais. E sprint quando,
    na mesma pista, a sessao vizinha de outro tipo e um shootout (antes) ou a
    "Race 2" (depois)."""
    por_pista: dict[tuple, list] = {}
    for r in conn.execute("SELECT session_uid, season_id, track_id, session_type, "
                          "categoria, weekend FROM sessions ORDER BY started_at, rowid"):
        por_pista.setdefault((r["season_id"], r["track_id"]), []).append(r)
    uids = []
    for lista in por_pista.values():
        for i, r in enumerate(lista):
            if r["session_type"] != 15 or r["weekend"] or r["categoria"] == "sprint":
                continue
            antes = next((x["session_type"] for x in reversed(lista[:i])
                          if x["session_type"] != 15), None)
            depois = next((x["session_type"] for x in lista[i + 1:]
                           if x["session_type"] != 15), None)
            if antes in ap.SPRINT_SHOOTOUT or depois == 16:
                uids.append((r["session_uid"],))
    if uids:
        conn.executemany("UPDATE sessions SET categoria = 'sprint', "
                         "session_label = 'Sprint' WHERE session_uid = ?", uids)
        conn.commit()
