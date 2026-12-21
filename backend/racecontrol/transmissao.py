"""O que a TV do Paddock mostra: campeonato ao vivo, cartoes de destaque e as
telas de antes e depois da corrida.

Tudo sai do que a telemetria ja gravou. Onde nao ha dado, a chave vem None e a
tela some; nada e estimado sem dizer que e.
"""

from __future__ import annotations

import json

from . import acentos, career, resultados, season
from . import grid as game_grid

EM_PROVA = ("ativo", "terminou")     # status de quem ainda pode pontuar
BRIGA_MS = 1000                      # distancia pra virar cartao de briga
CARTAO_SEG = 15                      # por quanto tempo um evento vira cartao
POS_MIN = 30                         # minutos de tela de pos-corrida


def _rows(conn, sql, params=()):
    return [dict(r) for r in conn.execute(sql, params).fetchall()]


def _one(conn, sql, params=()):
    r = conn.execute(sql, params).fetchone()
    return dict(r) if r else None


def _colorir(conn, *listas):
    cores = game_grid.cores(conn, (x["equipe"] for lista in listas for x in lista))
    for lista in listas:
        for x in lista:
            x["cor"] = cores.get(x["equipe"])


# ------------------------------------------------------------ campeonato

def _vale_pra_carreira(conn, c: dict, live: dict) -> bool:
    """A corrida na pista e de uma etapa que ainda nao fechou?"""
    if c["finished"] or live.get("categoria") not in career.PONTUAVEIS:
        return False
    if c["calendario_livre"]:
        return True
    teste = career.get_settings(conn)["aceitar_circuito_teste"] == "1"
    return any(career._pista_bate(r, live.get("track_id"), teste) for r in _rows(
        conn, """SELECT * FROM career_rounds WHERE career_id = ? AND status = 'pending'
                 AND round BETWEEN ? AND ?""",
        (c["id"], c["current_round"], c["current_round"] + career.LOOKAHEAD)))


def _ordenar(tabela: list[dict]) -> list[dict]:
    tabela.sort(key=lambda p: (-p["pontos"], -p["vitorias"]))
    for i, p in enumerate(tabela, start=1):
        p["pos"] = i
    return tabela


def campeonato_ao_vivo(conn, live: dict) -> dict | None:
    """Tabela do campeonato se a prova acabasse com as posicoes de agora.
    Punicao de tempo ainda nao cumprida nao entra na conta."""
    cid = career.active_id(conn)
    if not cid or not live.get("ativo") or not live.get("torre"):
        return None
    c = _one(conn, "SELECT * FROM careers WHERE id = ?", (cid,))
    if not _vale_pra_carreira(conn, c, live):
        return None
    base = career.standings(conn, cid)
    ja_pontuou = any(p["pontos"] for p in base["pilotos"])
    pilotos = {p["piloto"]: {**p, "pos_antes": p["pos"] if ja_pontuou else None, "ganho": 0}
               for p in base["pilotos"]}
    equipes = {e["equipe"]: {**e, "pos_antes": e["pos"] if ja_pontuou else None, "ganho": 0}
               for e in base["construtores"]}
    for x in live["torre"]:
        eu = x["idx"] == live.get("player_idx")
        nome = c["driver_name"] if eu else x["piloto"]
        equipe = c["team_name"] if eu else x["equipe"]
        pts = career._pontos(live["categoria"], x["pos"]) if x.get("status") in EM_PROVA else 0
        venceu = live["categoria"] == "corrida" and x["pos"] == 1
        p = pilotos.setdefault(nome, {"piloto": nome, "equipe": equipe, "pontos": 0,
                                      "vitorias": 0, "podios": 0, "jogador": eu,
                                      "pos_antes": None, "ganho": 0})
        e = equipes.setdefault(equipe, {"equipe": equipe, "pontos": 0, "vitorias": 0,
                                        "pos_antes": None, "ganho": 0})
        for alvo in (p, e):
            alvo["pontos"] += pts
            alvo["ganho"] += pts
            alvo["vitorias"] += venceu
    pil, eq = _ordenar(list(pilotos.values())), _ordenar(list(equipes.values()))
    _colorir(conn, pil, eq)
    return {"pilotos": pil, "construtores": eq}


def campeonato_overlay(conn, live: dict) -> dict | None:
    """O pedaco da tabela que cabe no overlay: o lider e quem esta perto."""
    t = campeonato_ao_vivo(conn, live)
    eu = t and next((p for p in t["pilotos"] if p["jogador"]), None)
    if not eu:
        return None
    perto = [p for p in t["pilotos"] if p["pos"] == 1 or abs(p["pos"] - eu["pos"]) <= 2]
    return {"pos": eu["pos"], "pos_antes": eu["pos_antes"], "pontos": eu["pontos"],
            "ganho": eu["ganho"], "perto": perto}


# ------------------------------------------------------------ cartoes

ROTULO = {"FTLP": "Volta mais rápida", "PENA": "Punição", "RTMT": "Abandono",
          "COLL": "Toque", "SCAR": "Safety car", "RDFL": "Bandeira vermelha",
          "RCWN": "Vitória", "OVTK": "Ultrapassagem"}


def _envolvidos(d: dict) -> list[int]:
    return [d[k] for k in ("vehicle_idx", "vehicle1_idx", "vehicle2_idx",
                           "overtaking_idx", "overtaken_idx") if d.get(k) is not None]


def _cartoes_evento(conn, live: dict, por_idx: dict, meus: set) -> list[dict]:
    out = []
    for e in acentos.eventos(_rows(conn, """
            SELECT * FROM events WHERE session_uid = ?
              AND created_at >= datetime('now', ?) ORDER BY id DESC""",
                                   (live["session_uid"], f"-{CARTAO_SEG} seconds"))):
        if e["code"] not in ROTULO:
            continue
        quem = _envolvidos(json.loads(e["payload"] or "{}"))
        # advertencia e volta anulada so interessam se forem suas ou do rival
        if e["code"] == "PENA" and e["severity"] != "grave" and not meus & set(quem):
            continue
        # ultrapassagem acontece toda hora: so as suas, do rival e no podio
        if e["code"] == "OVTK" and not meus & set(quem) \
                and min((por_idx[i]["pos"] for i in quem if i in por_idx), default=99) > 3:
            continue
        carro = por_idx.get(quem[0]) if quem else None
        out.append({"id": f"ev{e['id']}", "tipo": e["code"].lower(),
                    "rotulo": ROTULO[e["code"]], "titulo": e["headline"],
                    "texto": e["body"], "cor": carro and carro.get("cor"),
                    "urgente": True})
    return out


def cartoes(conn, live: dict, rival: str | None) -> list[dict]:
    """Destaques do momento. Os urgentes aparecem uma vez, na hora; os outros
    revezam enquanto continuarem valendo."""
    torre = live["torre"]
    por_idx = {x["idx"]: x for x in torre}
    eu = por_idx.get(live.get("player_idx"))
    ele = next((x for x in torre if x["piloto"] == rival and x is not eu), None)
    meus = {x["idx"] for x in (eu, ele) if x}
    out = _cartoes_evento(conn, live, por_idx, meus)
    if live.get("categoria") not in career.PONTUAVEIS:
        return out

    for x in torre:
        if x["pit"] and x["status"] == "ativo":
            out.append({"id": f"box{x['idx']}-{x['paradas']}", "tipo": "box",
                        "rotulo": "Nos boxes", "titulo": x["piloto"],
                        "texto": f"Entrou em P{x['pos']} com pneu de {x['pneu_voltas']} voltas",
                        "cor": x.get("cor"), "urgente": True})

    brigas = []
    if not live.get("safety_car") and (live.get("volta") or 0) >= 2:
        por_pos = {x["pos"]: x for x in torre if x["status"] == "ativo"}
        for x in por_pos.values():
            frente = por_pos.get(x["pos"] - 1)
            if not frente or x["pit"] or frente["pit"] \
                    or not 0 < x["gap_frente_ms"] <= BRIGA_MS:
                continue
            donos = {x["idx"], frente["idx"]}
            peso = 0 if eu and eu["idx"] in donos else 1 if donos & meus else 2
            brigas.append((peso, x["pos"], {
                "id": f"briga{frente['idx']}-{x['idx']}", "tipo": "briga",
                "rotulo": "Briga pela liderança" if frente["pos"] == 1
                          else f"Briga pelo P{frente['pos']}",
                "titulo": f"{frente['piloto']} x {x['piloto']}",
                "texto": f"{x['gap_frente_ms'] / 1000:.1f}".replace(".", ",") + " s entre os dois",
                "cor": x.get("cor"), "urgente": False}))
    brigas.sort(key=lambda b: b[:2])
    out += [b[2] for b in brigas[:4]]

    if eu and ele and ele["status"] == "ativo" and eu["status"] == "ativo":
        dif = (ele["gap_lider_ms"] or 0) - (eu["gap_lider_ms"] or 0)
        onde = "atrás de você" if dif > 0 else "à sua frente"
        seg = f"{abs(dif) / 1000:.1f}".replace(".", ",")
        out.append({"id": "rival", "tipo": "rival", "rotulo": "Seu rival",
                    "titulo": ele["piloto"], "texto": f"P{ele['pos']}, {seg} s {onde}",
                    "cor": ele.get("cor"), "urgente": False})
    return out


# ------------------------------------------------------------ antes da corrida

def _no_grid(conn, live: dict) -> bool:
    """Corrida aberta, mas as luzes ainda nao apagaram."""
    if live.get("categoria") not in career.PONTUAVEIS or (live.get("volta") or 0) > 1 \
            or any(x["gap_lider_ms"] for x in live["torre"]):
        return False
    return not _one(conn, "SELECT 1 FROM events WHERE session_uid = ? AND code = 'LGOT'",
                    (live["session_uid"],))


def pre(conn, live: dict) -> dict | None:
    """Etapa atual antes da largada. Com a corrida aberta o grid e o do jogo;
    antes disso, o resultado da quali."""
    grid, origem = [], None
    if live.get("ativo"):
        eu = live.get("player_idx")
        grid = [{"pos": x["grid_pos"], "piloto": x["piloto"], "equipe": x["equipe"],
                 "jogador": x["idx"] == eu}
                for x in sorted(live["torre"], key=lambda x: x["grid_pos"] or 99)]
        origem = "jogo"
    cid = career.active_id(conn)
    b = None
    if cid:
        b = career.briefing(conn, cid, live)
        if not b["etapa"]:
            b = None
    if b and not grid:
        c = _one(conn, "SELECT * FROM careers WHERE id = ?", (cid,))
        _uid, linhas = resultados.telemetria(conn, cid, c["current_round"], "quali", c)
        grid = [{k: x[k] for k in ("pos", "piloto", "equipe", "jogador")} for x in linhas]
        origem = "quali" if grid else None
    if not b and not grid:
        return None
    _colorir(conn, grid)
    return {"grid": grid, "origem_grid": origem,
            "previsao": live.get("previsao") or [], "briefing": b}


# ------------------------------------------------------------ depois da corrida

def pos(conn) -> dict | None:
    """Resultado da ultima corrida, por meia hora depois da bandeirada."""
    s = _one(conn, """SELECT * FROM sessions s WHERE categoria IN ('corrida', 'sprint')
                        AND finished_at >= datetime('now', ?)
                        AND EXISTS (SELECT 1 FROM results r
                                    WHERE r.session_uid = s.session_uid)
                      ORDER BY finished_at DESC, rowid DESC LIMIT 1""",
             (f"-{POS_MIN} minutes",))
    if not s:
        return None
    linhas = [{"pos": r["position"], "piloto": r["driver_name"], "equipe": r["team_name"],
               "grid": r["grid_position"] or None, "fora": r["result_status"] not in EM_PROVA,
               # tabela do Paddock, a mesma do campeonato
               "pontos": career._pontos(s["categoria"], r["position"])
               if r["result_status"] in EM_PROVA else 0,
               "melhor_ms": r["best_lap_ms"], "jogador": r["vehicle_idx"] == s["player_idx"]}
              for r in _rows(conn, "SELECT * FROM results WHERE session_uid = ? "
                                   "ORDER BY position", (s["session_uid"],))]
    out = {"pista": s["track_name"], "sessao": s["session_label"], "resultado": linhas,
           "gp": None, "manchetes": [], "campeonato": None}
    cid = career.active_id(conn)
    liga = cid and _one(conn, """SELECT cs.round, r.gp_name FROM career_sessions cs
                                 JOIN career_rounds r ON r.career_id = cs.career_id
                                                     AND r.round = cs.round
                                 WHERE cs.career_id = ? AND cs.session_uid = ?""",
                        (cid, s["session_uid"]))
    if liga:
        rnd = liga["round"]
        antes = {p["piloto"]: p["pos"]
                 for p in career.standings(conn, cid, rnd - 1)["pilotos"] if p["pontos"]}
        tabela = career.standings(conn, cid, rnd)["pilotos"]
        for p in tabela:
            p["pos_antes"] = antes.get(p["piloto"])
        _colorir(conn, tabela)
        out["gp"] = liga["gp_name"]
        out["campeonato"] = tabela
        out["manchetes"] = _rows(conn, """
            SELECT id, categoria, manchete, texto, veiculo FROM career_news
            WHERE career_id = ? AND round = ? AND categoria IN ('fato', 'oficial', 'rumor')
            ORDER BY urgente DESC, categoria = 'rumor', id LIMIT 5""", (cid, rnd))
    _colorir(conn, linhas)
    return out


# ------------------------------------------------------------ tudo junto

def tv(conn, live: dict) -> dict:
    """fase: pista | grid | pos | pre | espera."""
    out = {"fase": "espera", "live": None, "campeonato": None, "cartoes": [],
           "pre": None, "pos": None, "rival": None}
    if live.get("ativo") and live.get("torre"):
        _colorir(conn, live["torre"], live.get("mapa") or [])
        cid = career.active_id(conn)
        r = season.rival_atual(conn, cid) if cid else None
        out["rival"] = r and r["piloto"]
        out["live"] = live
        if _no_grid(conn, live):
            return {**out, "fase": "grid", "pre": pre(conn, live)}
        return {**out, "fase": "pista", "campeonato": campeonato_ao_vivo(conn, live),
                "cartoes": cartoes(conn, live, out["rival"])}
    p = pos(conn)
    if p:
        return {**out, "fase": "pos", "pos": p}
    b = pre(conn, {"ativo": False})
    return {**out, "fase": "pre", "pre": b} if b else out
