"""Fim de semana inteiro em texto corrido, pronto pra copiar e colar.

So entra o que esta gravado no banco. O que o jogo nao mandou aparece como
"nao gravado", nunca como zero ou estimativa. Tentativa reiniciada fica fora,
igual ao resto do app.
"""

import re
import unicodedata
from datetime import datetime, timezone

from . import acentos, career, fimdesemana, narrator
from . import appendix as ap

PONTUA = ("corrida", "sprint")
FORA = {"nao terminou": "não terminou", "abandonou": "abandonou",
        "desclassificado": "foi desclassificado", "nao classificado": "não se classificou"}


# ------------------------------------------------------------- formatos

def _tempo(ms) -> str:
    if not ms:
        return "sem tempo"
    m, resto = divmod(round(ms), 60_000)
    h, m = divmod(m, 60)
    s = f"{resto // 1000:02d}.{resto % 1000:03d}"
    return f"{h}:{m:02d}:{s}" if h else f"{m}:{s}"


def _seg(ms) -> str:
    return f"{ms / 1000:.3f}s" if ms else "sem tempo"


def _hora(texto: str | None) -> str:
    """O banco grava em UTC; o texto sai no horario deste PC."""
    if not texto:
        return "não gravado"
    d = datetime.fromisoformat(texto).replace(tzinfo=timezone.utc).astimezone()
    return d.strftime("%d/%m/%Y às %H:%M")


def _n(n, um: str, varios: str) -> str:
    return f"{n} {um if n == 1 else varios}"


def _pneu(codigo) -> str:
    return acentos.acentuar(ap.TYRE_VISUAL.get(codigo, "pneu não identificado"))


def _clima(codigo) -> str:
    texto = narrator.descrever_clima(codigo)
    return "não gravado" if texto == "-" else acentos.acentuar(texto)


def _titulo(texto: str, linha: str = "-") -> list[str]:
    return ["", texto, linha * len(texto)]


# -------------------------------------------------------------- leitura

def _linhas(conn, sql, *params) -> list[dict]:
    return [dict(r) for r in conn.execute(sql, params)]


def _por_carro(linhas: list[dict]) -> dict[int, list[dict]]:
    out: dict[int, list[dict]] = {}
    for x in linhas:
        out.setdefault(x["vehicle_idx"], []).append(x)
    return out


# --------------------------------------------------------------- blocos

def _resultado(s: dict, res: list[dict]) -> list[str]:
    corrida = s["categoria"] in PONTUA
    out = _titulo("Resultado final" if corrida else "Classificação da sessão")
    if not res:
        return out + ["O jogo não mandou a classificação final desta sessão."]
    vencedor = res[0]
    total_1 = (vencedor["total_time"] or 0) + (vencedor["penalties_time"] or 0)
    melhor = min((r["best_lap_ms"] for r in res if r["best_lap_ms"]), default=None)
    for r in res:
        pos, frases = r["position"], []
        cabeca = f"P{pos} - {r['driver_name']} ({r['team_name']}):"
        if corrida:
            fora = FORA.get(r["result_status"])
            grid = r["grid_position"]
            if grid:
                dif = grid - pos
                saldo = ("manteve a posição" if not dif else
                         f"{'ganhou' if dif > 0 else 'perdeu'} "
                         + _n(abs(dif), "posição", "posições"))
                frases.append(f"largou em P{grid}" + ("" if fora else f" e {saldo}"))
            frases.append((f"{fora}, com " if fora else "completou ")
                          + _n(r["num_laps"], "volta", "voltas"))
            tempo = r["total_time"] or 0
            if tempo and not fora:
                frases.append(f"tempo de corrida {_tempo(tempo * 1000)}")
                dif = tempo + (r["penalties_time"] or 0) - total_1
                if pos > 1 and total_1 and r["num_laps"] == vencedor["num_laps"]:
                    frases.append(f"chegou {dif:.3f}s atrás do vencedor")
                elif pos > 1 and r["num_laps"] < vencedor["num_laps"]:
                    frases.append(_n(vencedor["num_laps"] - r["num_laps"], "volta", "voltas")
                                  + " atrás do vencedor")
            frases.append(_n(r["num_pit_stops"], "parada", "paradas") + " nos boxes")
        volta = f"melhor volta {_tempo(r['best_lap_ms'])}"
        if r["best_lap_ms"] and melhor:
            volta += (" (a mais rápida da sessão)" if r["best_lap_ms"] == melhor
                      else f" (+{(r['best_lap_ms'] - melhor) / 1000:.3f}s da mais rápida)")
        frases.append(volta)
        if not corrida:
            frases.append(_n(r["num_laps"], "volta", "voltas") + " na sessão")
        if r["num_penalties"]:
            frases.append(_n(r["num_penalties"], "punição", "punições"))
        if r["penalties_time"]:
            frases.append(f"{r['penalties_time']}s de punição somados ao tempo")
        if corrida and not r["num_penalties"] and not r["penalties_time"]:
            frases.append("sem punições")
        if corrida:
            pts = 0 if FORA.get(r["result_status"]) else career._pontos(s["categoria"], pos)
            frases.append(_n(pts, "ponto", "pontos"))
        out.append(f"{cabeca} {'; '.join(frases)}.")
    return out


def _pneus(stints: dict, voltas: dict, ordem: list[int], nomes: dict) -> list[str]:
    out = _titulo("Pneus usados por piloto")
    antes = len(out)
    for i in ordem:
        fim = max((v["lap"] for v in voltas.get(i, [])), default=0)
        de, trechos = 0, []
        for st in stints.get(i, []):
            ate = fim if st["end_lap"] in (0, 255) else min(st["end_lap"], fim)
            if ate > de:
                trechos.append(_pneu(st["visual_tyre"]) + (
                    f" na volta {ate}" if ate == de + 1 else
                    f" da volta {de + 1} à {ate} ({ate - de} voltas)"))
                de = ate
        if trechos:
            out.append(f"{nomes[i]}: {', depois '.join(trechos)}.")
    return out if len(out) > antes else out + ["O jogo não mandou os pneus desta sessão."]


def _posicoes(linhas: list[dict], nomes: dict) -> list[str]:
    out = _titulo("Posições volta a volta")
    if not linhas:
        return out + ["O jogo não mandou as posições por volta desta sessão."]
    por_volta: dict[int, list[dict]] = {}
    for x in linhas:
        por_volta.setdefault(x["lap"], []).append(x)
    for volta, xs in sorted(por_volta.items()):
        out.append(f"Volta {volta}: " + ", ".join(
            f"P{x['position']} {nomes.get(x['vehicle_idx'], 'Carro sem nome')}"
            for x in sorted(xs, key=lambda x: x["position"])) + ".")
    return out


def _condicoes(linhas: list[dict], s: dict, nome: str) -> list[str]:
    """Clima e carro do jogador no fim de cada volta."""
    if not linhas:
        return _titulo("Clima e carro do jogador volta a volta") + [
            f"Clima no último registro da sessão: {_clima(s['weather'])}.",
            "Temperatura, desgaste, combustível e dano por volta não foram gravados "
            "nesta sessão."]
    out = _titulo(f"Clima e carro de {nome} no fim de cada volta")
    for x in linhas:
        p = [f"clima {_clima(x['weather'])}"]
        if x["pista_c"] is not None:
            p.append(f"pista a {x['pista_c']} °C e ar a {x['ar_c']} °C")
        if x["safety_car"]:
            p.append(acentos.acentuar(ap.SAFETY_CAR_TYPES.get(x["safety_car"], "safety car")))
        if x["visual_tyre"]:
            p.append(f"pneu {_pneu(x['visual_tyre'])} com "
                     + _n(x["tyre_age"], "volta", "voltas") + " de uso")
        if x["desgaste"] is not None:
            p.append(f"desgaste de {x['desgaste']:.1f}% no pneu mais gasto")
        if x["combustivel_kg"] is not None:
            p.append(f"{x['combustivel_kg']:.1f} kg de combustível")
        if x["asa_dianteira"] is not None:
            partes = [f"{rotulo} {x[c]}%" for c, rotulo in (
                ("asa_dianteira", "asa dianteira"), ("asa_traseira", "asa traseira"),
                ("assoalho", "assoalho"), ("cambio", "câmbio"), ("motor", "motor")) if x[c]]
            p.append("dano e desgaste do carro: " + ", ".join(partes) if partes
                     else "carro sem dano")
        out.append(f"Volta {x['lap']}: {'; '.join(p)}.")
    return out


def _setores(pilotos: list[dict]) -> list[str]:
    out = _titulo("Melhores setores, volta ideal e regularidade")
    if not pilotos:
        return out + ["Nenhuma volta válida gravada nesta sessão."]
    for p in pilotos:
        trechos = [f"setor {n} em {_seg(p[f's{n}'])}"
                   + (" (melhor da sessão)" if n in p["roxo"] else "") for n in (1, 2, 3)]
        trechos.append(f"melhor volta {_tempo(p['melhor_ms'])}")
        if p["ideal_ms"]:
            trechos.append("igual à volta ideal" if not p["perdido_ms"] else
                           f"volta ideal {_tempo(p['ideal_ms'])}, "
                           f"{p['perdido_ms'] / 1000:.3f}s abaixo da melhor")
        if p["desvio_ms"] is not None:
            trechos.append(f"variação de {p['desvio_ms'] / 1000:.3f}s entre as "
                           f"{p['voltas_limpas']} voltas de ritmo")
        out.append(f"{p['nome']} ({p['equipe']}): {'; '.join(trechos)}.")
    return out


def _voltas(voltas: dict, ordem: list[int], nomes: dict) -> list[str]:
    out = _titulo("Todas as voltas de cada piloto")
    if not voltas:
        return out + ["Nenhum tempo de volta gravado nesta sessão."]
    for i in ordem:
        if i not in voltas:
            continue
        out += ["", f"{nomes[i]}:"]
        for v in voltas[i]:
            out.append(f"  Volta {v['lap']}: {_tempo(v['lap_time_ms'])} (setor 1 "
                       f"{_seg(v['sector1_ms'])}, setor 2 {_seg(v['sector2_ms'])}, setor 3 "
                       f"{_seg(v['sector3_ms'])}){'' if v['valid'] else ', volta anulada'}")
    return out


def _frase(e: dict) -> str:
    # quase todo corpo ja diz a volta; completa so quando ele nao diz
    corpo = e["body"] or ""
    volta = f"Volta {e['lap']}: " if e["lap"] and "volta " not in corpo.lower() else ""
    return f"{e['headline']}. {volta}{corpo}".rstrip()


def _comunicados(eventos: list[dict]) -> list[str]:
    out = _titulo("Direção de prova, do início ao fim")
    if not eventos:
        return out + ["Nenhum comunicado gravado nesta sessão."]
    for e in eventos:
        t = _tempo((e["session_time"] or 0) * 1000).split(".")[0]
        out.append(f"[{t}] {_frase(e)}")
    return out


def _sessao(conn, s: dict, leitura: dict) -> list[str]:
    uid, corrida = s["session_uid"], s["categoria"] in PONTUA
    res = _linhas(conn, "SELECT * FROM results WHERE session_uid = ? ORDER BY position", uid)
    carros = _linhas(conn, "SELECT * FROM drivers WHERE session_uid = ?", uid)
    voltas = _por_carro(_linhas(
        conn, "SELECT * FROM laps WHERE session_uid = ? ORDER BY vehicle_idx, lap", uid))
    stints = _por_carro(_linhas(
        conn, "SELECT * FROM stints WHERE session_uid = ? ORDER BY vehicle_idx, stint_num", uid))
    nomes = {i: f"Carro #{i}" for i in (*voltas, *stints)}
    nomes.update({d["vehicle_idx"]: d["name"] for d in carros})
    nomes.update({r["vehicle_idx"]: r["driver_name"] for r in res})
    # ordem de chegada; sem classificacao, pela melhor volta valida
    ordem = [r["vehicle_idx"] for r in res]
    resto = [i for i in nomes if i not in ordem]
    ordem += sorted(resto, key=lambda i: min(
        (v["lap_time_ms"] for v in voltas.get(i, []) if v["valid"] and v["lap_time_ms"]),
        default=10**9))
    eu = next((d for d in carros if d["vehicle_idx"] == s["player_idx"]), None)

    out = ["", ""] + _titulo(acentos.acentuar(s["session_label"] or "Sessão").upper(), "=")
    out.append(f"Início: {_hora(s['started_at'])}. Fim: {_hora(s['finished_at'])}.")
    if s["situacao"] == fimdesemana.NAO_CONCLUIDA:
        out.append("Sessão não concluída: sem classificação final gravada.")
    if corrida and s["total_laps"]:
        out.append(f"Distância prevista: {_n(s['total_laps'], 'volta', 'voltas')}.")
    if s["ai_difficulty"]:
        out.append(f"Dificuldade da IA: {s['ai_difficulty']}.")
    if eu:
        out.append(f"Carro do jogador: {eu['name']}, {eu['team_name']}, "
                   f"número {eu['race_number']}.")

    out += _resultado(s, res)
    if corrida:
        out += _titulo("Melhores momentos")
        out += [_frase(m) for m in leitura["momentos"]] or ["Corrida sem incidentes registrados."]
    out += _pneus(stints, voltas, ordem, nomes)
    if corrida:
        out += _titulo("Undercuts e overcuts")
        movs = [f"{m['tipo'].capitalize()}: {m['quem']} sobre {m['sobre']}. Parou na volta "
                f"{m['volta_parada']}, contra a volta {m['volta_parada_rival']} do rival, e foi "
                f"de P{m['posicao_antes']} para P{m['posicao_depois']}."
                for m in leitura["estrategia"]]
        out += (movs + ["Leitura automática das paradas e posições. Safety car, abandono e "
                        "punição também mudam a ordem."]) if movs else ["Nenhum identificado."]
        out += _posicoes(_linhas(
            conn, "SELECT * FROM lap_positions WHERE session_uid = ?", uid), nomes)
    out += _condicoes(_linhas(
        conn, "SELECT * FROM condicoes WHERE session_uid = ? ORDER BY lap", uid),
        s, eu["name"] if eu else "quem jogou")
    out += _setores(leitura["setores"])
    out += _voltas(voltas, ordem, nomes)
    out += _comunicados(acentos.eventos(_linhas(
        conn, "SELECT * FROM events WHERE session_uid = ? ORDER BY id", uid)))
    return out


def _participantes(conn, sessoes: list[dict]) -> list[str]:
    for s in reversed(sessoes):
        carros = _linhas(conn, "SELECT * FROM drivers WHERE session_uid = ? "
                               "ORDER BY team_name, race_number", s["session_uid"])
        if carros:
            return _titulo("Pilotos e equipes") + [
                f"Nº {d['race_number']} - {d['name']} ({d['team_name']})"
                + (", jogador" if d["vehicle_idx"] == s["player_idx"] else
                   "" if d["is_ai"] else ", piloto humano") for d in carros]
    return []


def _campeonatos(conn, sessoes: list[dict]) -> list[str]:
    """Tabela depois da etapa, em cada carreira que usou este fim de semana."""
    uids = [s["session_uid"] for s in sessoes if s["categoria"] in PONTUA]
    etapas = _linhas(
        conn, f"""SELECT DISTINCT c.id, c.driver_name, c.season_year, r.round
                    FROM career_results r JOIN careers c ON c.id = r.career_id
                   WHERE r.session_uid IN ({', '.join('?' * len(uids))})
                   ORDER BY c.id, r.round""", *uids)
    out: list[str] = []
    for e in etapas:
        t = career.standings(conn, e["id"], e["round"])
        out += ["", ""] + _titulo(f"CAMPEONATO DEPOIS DA ETAPA {e['round']} "
                                  f"(carreira de {e['driver_name']}, {e['season_year']})", "=")
        out += _titulo("Pilotos")
        out += [f"P{p['pos']} - {p['piloto']} ({p['equipe']}): "
                f"{_n(p['pontos'], 'ponto', 'pontos')}, {_n(p['vitorias'], 'vitória', 'vitórias')}, "
                f"{_n(p['podios'], 'pódio', 'pódios')}." for p in t["pilotos"]]
        out += _titulo("Construtores")
        out += [f"P{q['pos']} - {q['equipe']}: {_n(q['pontos'], 'ponto', 'pontos')}, "
                f"{_n(q['vitorias'], 'vitória', 'vitórias')}." for q in t["construtores"]]
    return out


def fim_de_semana(conn, gp: dict, leitura: dict) -> dict:
    """{arquivo, texto}. gp vem de fimdesemana.agrupar; leitura traz, por
    sessao, a estrategia, os setores e os momentos que a tela ja calcula."""
    sessoes = gp["sessoes"]                 # ja em ordem cronologica
    pista = acentos.acentuar(gp["track_name"]) or "Pista desconhecida"
    titulo = f"FIM DE SEMANA COMPLETO: {pista.upper()}"
    out = [titulo, "=" * len(titulo),
           f"Início: {_hora(gp['inicio'])}.",
           "Sessões: " + ", ".join(acentos.acentuar(s["session_label"] or "Sessão")
                                   for s in sessoes) + ".",
           "Dados gravados pelo Paddock a partir da telemetria do F1 25."]
    if gp["reinicios"]:
        out.append(f"Houve {_n(gp['reinicios'], 'reinício', 'reinícios')} de sessão. "
                   "As tentativas descartadas não entram neste texto.")
    out += _participantes(conn, sessoes)
    for s in sessoes:
        out += _sessao(conn, s, leitura[s["session_uid"]])
    out += _campeonatos(conn, sessoes)
    ascii_ = unicodedata.normalize("NFKD", pista).encode("ascii", "ignore").decode()
    slug = re.sub(r"[^a-z0-9]+", "-", ascii_.lower()).strip("-") or "gp"
    return {"arquivo": f"paddock-{slug}-{gp['inicio'][:10]}.txt",
            "texto": "\n".join(out).strip() + "\n"}
