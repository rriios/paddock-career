"""Hall da fama: a historia do piloto em todas as temporadas e carreiras.

Uma "carreira" aqui e uma linhagem: a temporada criada do zero e as
temporadas seguintes ligadas a ela (parent_id). Tudo sai do que foi gravado
(career_results, campeonato da carreira, coletivas): nada e inventado.
"""

from __future__ import annotations

import json

from . import career
from . import cerimonia


def _rows(conn, sql, params=()):
    return [dict(r) for r in conn.execute(sql, params).fetchall()]


def _one(conn, sql, params=()):
    r = conn.execute(sql, params).fetchone()
    return dict(r) if r else None


def _raiz(conn, cid: int) -> int:
    atual, vistos = cid, set()
    while atual and atual not in vistos:
        vistos.add(atual)
        c = _one(conn, "SELECT parent_id FROM careers WHERE id = ?", (atual,))
        if not c or not c["parent_id"]:
            return atual
        atual = c["parent_id"]
    return atual


def _temporadas(conn, raiz: int) -> list[int]:
    """Ids da linhagem em ordem, a partir da raiz."""
    out, fila = [], [raiz]
    while fila:
        cid = fila.pop(0)
        if cid in out:
            continue
        out.append(cid)
        fila += [r["id"] for r in _rows(conn, "SELECT id FROM careers WHERE parent_id = ? "
                                              "ORDER BY id", (cid,))]
    return out


SOMAVEIS = ("corridas", "vitorias", "podios", "poles", "voltas_rapidas", "pontos",
            "abandonos", "vitorias_sprint", "titulos_temporada")


def _temporada(conn, cid: int) -> dict:
    c = _one(conn, "SELECT * FROM careers WHERE id = ?", (cid,))
    st = career.stats(conn, cid)
    tabela = career.standings(conn, cid)
    eu = next((p for p in tabela["pilotos"] if p["jogador"]), None)
    eq = next((e for e in tabela["construtores"] if e["equipe"] == c["team_name"]), None)
    return {
        "career_id": cid, "ano": c["season_year"], "equipe": c["team_name"],
        "numero": c["driver_number"], "terminada": bool(c["finished"]),
        "campeao": bool(c["champion"]),
        "posicao": eu["pos"] if eu and eu["pontos"] > 0 else None,
        "posicao_equipe": eq["pos"] if eq and eq["pontos"] > 0 else None,
        **{k: st[k] for k in SOMAVEIS if k in st},
        "titulos_temporada": int(bool(c["champion"])),
        "premios": [p["titulo"] for p in cerimonia.premios_do_jogador(conn, cid)
                    if p["codigo"] != "campeao"],
    }


def _resultados(conn, ids: list[int]) -> list[dict]:
    """Todas as corridas da linhagem em ordem cronologica."""
    out = []
    for cid in ids:
        c = _one(conn, "SELECT season_year, team_name FROM careers WHERE id = ?", (cid,))
        res = _rows(conn, """SELECT cr.*, r.gp_name FROM career_results cr
                             JOIN career_rounds r ON r.career_id = cr.career_id
                                                 AND r.round = cr.round
                             WHERE cr.career_id = ? ORDER BY cr.round""", (cid,))
        quali = {r["round"]: r for r in res if r["kind"] == "quali"}
        for r in res:
            if r["kind"] != "corrida":
                continue
            q = quali.get(r["round"])
            pole = (q and q["position"] == 1) or (not q and r["grid"] == 1)
            out.append({**r, "ano": c["season_year"], "equipe": c["team_name"],
                        "pole": bool(pole)})
    return out


def _seq(corridas: list[dict], cond) -> tuple[int, dict | None, dict | None]:
    melhor, ini_m, fim_m, atual, ini = 0, None, None, 0, None
    for r in corridas:
        if cond(r):
            atual += 1
            ini = ini or r
            if atual > melhor:
                melhor, ini_m, fim_m = atual, ini, r
        else:
            atual, ini = 0, None
    return melhor, ini_m, fim_m


def _onde(r: dict | None) -> str:
    return f"{r['gp_name']} {r['ano']}" if r else ""


def _momentos(conn, ids: list[int], corridas: list[dict], temporadas: list[dict]) -> list[dict]:
    out = []

    def add(r, tipo, titulo, texto=""):
        out.append({"ano": r["ano"], "round": r["round"], "gp": r["gp_name"],
                    "tipo": tipo, "titulo": titulo, "texto": texto})

    if corridas:
        r = corridas[0]
        add(r, "estreia", f"Estreia no {r['gp_name']}",
            f"P{r['position']} pela {r['equipe']}." if not r["dnf"] else
            f"Abandono na primeira corrida, pela {r['equipe']}.")
    primeiros = [
        ("pontos", "Primeiros pontos", lambda r: not r["dnf"] and r["points"]),
        ("podio", "Primeiro pódio", lambda r: not r["dnf"] and r["position"] <= 3),
        ("vitoria", "Primeira vitória", lambda r: not r["dnf"] and r["position"] == 1),
        ("pole", "Primeira pole", lambda r: r["pole"]),
        ("volta_rapida", "Primeira volta mais rápida", lambda r: r["fastest_lap"]),
    ]
    for tipo, titulo, cond in primeiros:
        r = next((x for x in corridas if cond(x)), None)
        if r:
            add(r, tipo, f"{titulo}: {r['gp_name']} {r['ano']}",
                f"P{r['position']} largando de P{r['grid']}." if r["grid"] else
                f"P{r['position']}.")

    vitorias = 0
    equipes_com_vitoria = set()
    for r in corridas:
        venceu = not r["dnf"] and r["position"] == 1
        if venceu:
            vitorias += 1
            if vitorias in (10, 25, 50, 100):
                add(r, "marco", f"{vitorias}ª vitória da carreira", f"No {r['gp_name']}.")
            if r["equipe"] not in equipes_com_vitoria and equipes_com_vitoria:
                add(r, "vitoria", f"Primeira vitória pela {r['equipe']}",
                    f"No {r['gp_name']} {r['ano']}.")
            equipes_com_vitoria.add(r["equipe"])
            if r["pole"] and r["fastest_lap"]:
                add(r, "hat_trick", f"Hat-trick no {r['gp_name']} {r['ano']}",
                    "Pole, vitória e volta mais rápida.")
            if r["grid"] and r["grid"] >= 8:
                add(r, "remontada", f"Vitória largando de P{r['grid']}",
                    f"{r['gp_name']} {r['ano']}.")
        elif not r["dnf"] and r["grid"] and r["grid"] - r["position"] >= 10:
            add(r, "remontada", f"Remontada de {r['grid'] - r['position']} posições",
                f"De P{r['grid']} a P{r['position']} no {r['gp_name']} {r['ano']}.")
    n = 0
    for r in corridas:
        n += 1
        if n in (50, 100, 200):
            add(r, "marco", f"{n}ª corrida da carreira", f"{r['gp_name']} {r['ano']}.")

    anterior = None
    for t in temporadas:
        ultima = next((r for r in reversed(corridas) if r["ano"] == t["ano"]
                       and r["career_id"] == t["career_id"]), None)
        base = ultima or {"ano": t["ano"], "round": 99, "gp_name": ""}
        if anterior and t["equipe"] != anterior["equipe"]:
            primeira = next((r for r in corridas if r["career_id"] == t["career_id"]), None)
            out.append({"ano": t["ano"], "round": 0, "gp": "", "tipo": "equipe",
                        "titulo": f"Muda para a {t['equipe']} em {t['ano']}",
                        "texto": f"Depois de correr pela {anterior['equipe']}."
                        + (f" Estreia no {primeira['gp_name']}." if primeira else "")})
        for titulo in t.get("premios", []):
            out.append({"ano": t["ano"], "round": base["round"], "gp": base["gp_name"],
                        "tipo": "premio", "titulo": f"{titulo} {t['ano']}",
                        "texto": "Prêmio da Gala do Paddock."})
        if t["campeao"]:
            out.append({"ano": t["ano"], "round": base["round"], "gp": base["gp_name"],
                        "tipo": "titulo", "titulo": f"Campeão do mundo {t['ano']}",
                        "texto": f"{t['pontos']} pontos e "
                                 f"{t['vitorias']} vitórias pela {t['equipe']}."})
        anterior = t

    # frases polemicas da coletiva (cada frase uma vez, as que mais engajaram)
    frases: set[str] = set()
    marcas = ",".join("?" * len(ids))
    for q in _rows(conn, f"""SELECT q.*, p.round, p.gp_name, ca.season_year ano
                             FROM career_press_q q
                             JOIN career_press p ON p.career_id = q.career_id
                                                  AND p.round = q.round
                             JOIN careers ca ON ca.id = q.career_id
                             WHERE q.career_id IN ({marcas}) AND q.escolha IS NOT NULL
                             ORDER BY q.fas_delta DESC, q.id LIMIT 30""", tuple(ids)):
        o = json.loads(q["opcoes"])[q["escolha"]]
        if o["tom"] == "polemica" and o["efeito"].get("manchete") \
                and o["texto"] not in frases and len(frases) < 5:
            frases.add(o["texto"])
            out.append({"ano": q["ano"], "round": q["round"], "gp": q["gp_name"],
                        "tipo": "frase", "titulo": o["efeito"]["manchete"],
                        "texto": f"\"{o['texto']}\""})
    out.sort(key=lambda m: (m["ano"], m["round"]))
    return out


def _recordes(corridas: list[dict], temporadas: list[dict]) -> list[dict]:
    rec = []

    def add(titulo, valor, detalhe=""):
        if valor:
            rec.append({"titulo": titulo, "valor": valor, "detalhe": detalhe})

    if temporadas:
        t = max(temporadas, key=lambda t: (t["vitorias"], t["pontos"]))
        add("Mais vitórias numa temporada", t["vitorias"], f"{t['ano']}, {t['equipe']}")
        t = max(temporadas, key=lambda t: t["pontos"])
        add("Mais pontos numa temporada", t["pontos"], f"{t['ano']}, {t['equipe']}")
        com_pos = [t for t in temporadas if t["posicao"]]
        if com_pos:
            t = min(com_pos, key=lambda t: (t["posicao"], -t["pontos"]))
            add("Melhor campeonato", f"P{t['posicao']}", f"{t['ano']}, {t['equipe']}"
                + ("" if t["terminada"] else " (em andamento)"))
    ok = lambda r: not r["dnf"]  # noqa: E731
    for titulo, cond in (("Vitórias seguidas", lambda r: ok(r) and r["position"] == 1),
                         ("Pódios seguidos", lambda r: ok(r) and r["position"] <= 3),
                         ("Corridas seguidas nos pontos",
                          lambda r: ok(r) and r["position"] <= 10)):
        n, ini, fim = _seq(corridas, cond)
        if n >= 2:
            add(titulo, n, f"de {_onde(ini)} a {_onde(fim)}")
        elif n == 1:
            add(titulo, n, _onde(ini))
    ganhos = [r for r in corridas if ok(r) and r["grid"] and r["grid"] > r["position"]]
    if ganhos:
        r = max(ganhos, key=lambda r: r["grid"] - r["position"])
        add("Maior recuperação", f"+{r['grid'] - r['position']}",
            f"P{r['grid']} → P{r['position']}, {_onde(r)}")
    por_gp: dict[str, int] = {}
    for r in corridas:
        if ok(r) and r["position"] == 1:
            por_gp[r["gp_name"]] = por_gp.get(r["gp_name"], 0) + 1
    if por_gp:
        gp, n = max(por_gp.items(), key=lambda x: x[1])
        add("Pista favorita", f"{n}x", f"vitórias no {gp}")
    if corridas:
        v = sum(1 for r in corridas if ok(r) and r["position"] == 1)
        add("Aproveitamento de vitórias", f"{round(100 * v / len(corridas))}%",
            f"{v} em {len(corridas)} corridas")
    return rec


def linhagem(conn, cid: int) -> dict:
    """Hall da fama de uma carreira (todas as temporadas dela)."""
    if not _one(conn, "SELECT id FROM careers WHERE id = ?", (cid,)):
        raise KeyError("carreira não existe")
    raiz = _raiz(conn, cid)
    ids = _temporadas(conn, raiz)
    temporadas = [_temporada(conn, i) for i in ids]
    corridas = _resultados(conn, ids)
    c = _one(conn, "SELECT * FROM careers WHERE id = ?", (ids[-1],))
    totais = {k: sum(t.get(k, 0) or 0 for t in temporadas) for k in SOMAVEIS}
    totais["titulos"] = totais.pop("titulos_temporada")
    totais["premios"] = sum(len(t.get("premios", [])) for t in temporadas)
    totais["temporadas"] = len(temporadas)
    equipes = []
    for t in temporadas:
        if t["equipe"] not in equipes:
            equipes.append(t["equipe"])
    from . import social
    return {
        "raiz": raiz, "piloto": c["driver_name"], "numero": c["driver_number"],
        "equipe_atual": c["team_name"], "temporadas": temporadas, "totais": totais,
        "equipes": equipes, "momentos": _momentos(conn, ids, corridas, temporadas),
        "recordes": _recordes(corridas, temporadas),
        "seguidores": social.seguidores(conn, ids[-1]),
    }


def todas(conn) -> dict:
    """Todas as carreiras do app, uma linha por linhagem, mais os totais."""
    raizes = [r["id"] for r in _rows(conn, "SELECT id FROM careers WHERE parent_id IS NULL "
                                           "ORDER BY id")]
    carreiras = []
    for r in raizes:
        h = linhagem(conn, r)
        carreiras.append({k: h[k] for k in ("raiz", "piloto", "numero", "equipe_atual",
                                             "totais", "equipes", "seguidores")}
                         | {"anos": [t["ano"] for t in h["temporadas"]]})
    geral = {k: sum(c["totais"].get(k, 0) for c in carreiras)
             for k in ("corridas", "vitorias", "podios", "poles", "pontos", "titulos",
                       "temporadas", "premios")}
    carreiras.sort(key=lambda c: (-c["totais"]["titulos"], -c["totais"]["vitorias"],
                                  -c["totais"]["pontos"]))
    return {"carreiras": carreiras, "geral": geral}
