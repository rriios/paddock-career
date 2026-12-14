"""Transforma eventos crus do jogo em texto de boletim.

Cada evento vira (manchete, corpo, severidade). Severidade e so um rotulo
que o site usa pra colorir: 'info', 'aviso', 'grave', 'bom'.

Tudo aqui e template puro, sem IA - roda offline, e instantaneo e sempre da
o mesmo resultado. Se quiser texto mais solto depois, o gancho esta no
final do arquivo.
"""

from . import appendix as ap


def _fmt_time(seconds: float) -> str:
    m, s = divmod(seconds, 60)
    return f"{int(m)}:{s:06.3f}" if m else f"{s:.3f}s"


def narrate(code: str, d: dict, drivers: dict[int, str], lap: int | None):
    """Retorna (manchete, corpo, severidade) ou None se o evento nao vira noticia."""
    who = lambda i: drivers.get(i, f"Carro #{i}")
    volta = f"Volta {lap}" if lap else "Sessao"

    if code == "SSTA":
        return ("Sessao iniciada", "A direcao de prova liberou a pista.", "info")

    if code == "SEND":
        return ("Sessao encerrada", "Fim da sessao. Resultados abaixo.", "info")

    if code == "LGOT":
        return ("Luzes apagadas", "Largada! A corrida esta em andamento.", "info")

    if code == "FTLP":
        t = _fmt_time(d["lap_time"])
        return (f"{who(d['vehicle_idx'])} faz a volta mais rapida",
                f"{volta}: novo melhor tempo da sessao, {t}.", "bom")

    if code == "RTMT":
        motivo = ap.RETIREMENT_REASONS.get(d["reason"], "motivo desconhecido")
        if d["reason"] == 2:  # terminou normalmente, nao e abandono
            return None
        return (f"{who(d['vehicle_idx'])} esta fora",
                f"{volta}: abandono registrado - {motivo}.", "grave")

    if code == "PENA":
        pen = ap.PENALTY_TYPES.get(d["penalty_type"], "punicao")
        inf = ap.INFRINGEMENTS.get(d["infringement_type"], "infracao nao especificada")
        alvo = who(d["vehicle_idx"])
        corpo = f"Volta {d['lap_num']}: {inf}."
        if d["other_vehicle_idx"] != 255:
            corpo += f" Outro envolvido: {who(d['other_vehicle_idx'])}."
        if d["time"]:
            corpo += f" {d['time']}s aplicados."
        sev = "aviso" if d["penalty_type"] in (3, 5, 10, 11, 12, 13, 14, 15) else "grave"
        return (f"{alvo} leva {pen}", corpo, sev)

    if code == "COLL":
        a, b = who(d["vehicle1_idx"]), who(d["vehicle2_idx"])
        return (f"Toque entre {a} e {b}",
                f"{volta}: os comissarios registraram contato entre os dois carros.",
                "aviso")

    if code == "OVTK":
        a, b = who(d["overtaking_idx"]), who(d["overtaken_idx"])
        return (f"{a} passa {b}", f"{volta}: mudanca de posicao na pista.", "info")

    if code == "SCAR":
        tipo = ap.SAFETY_CAR_TYPES.get(d["sc_type"], "safety car")
        estado = ap.SAFETY_CAR_EVENTS.get(d["event_type"], "atualizado")
        sev = "aviso" if d["event_type"] == 0 else "info"
        return (f"{tipo.capitalize()} {estado}",
                f"{volta}: direcao de prova comunicou {tipo} {estado}.", sev)

    if code == "RDFL":
        return ("Bandeira vermelha",
                f"{volta}: sessao interrompida pela direcao de prova.", "grave")

    if code == "CHQF":
        return ("Bandeira quadriculada", "A corrida chegou ao fim.", "info")

    if code == "RCWN":
        return (f"{who(d['vehicle_idx'])} venceu",
                "Vitoria confirmada pela direcao de prova.", "bom")

    if code == "SPTP" and d.get("is_session_fastest"):
        return (f"{who(d['vehicle_idx'])} crava a maior velocidade",
                f"{volta}: {d['speed']:.1f} km/h no radar, recorde da sessao.", "bom")

    if code == "DRSD":
        motivo = ap.DRS_DISABLED_REASONS.get(d["reason"], "motivo nao informado")
        return ("DRS desabilitado", f"{volta}: {motivo}.", "aviso")

    if code == "DRSE":
        return ("DRS liberado", f"{volta}: uso do DRS autorizado.", "info")

    if code == "DTSV":
        return (f"{who(d['vehicle_idx'])} cumpriu drive-through",
                f"{volta}: punicao servida.", "info")

    if code == "SGSV":
        return (f"{who(d['vehicle_idx'])} cumpriu stop and go",
                f"{volta}: {d['stop_time']:.1f}s parado nos boxes.", "info")

    # STLG, BUTN, FLBK, TMPT: ruido, nao publica
    return None


# Limiares de dano que viram noticia. Cada carro dispara cada limiar uma vez
# so - senao o boletim vira spam de "asa danificada" a cada pacote.
DANOS = [
    ("front_wing", 35, "aviso", "danificou a asa dianteira",
     "Volta {volta}: a asa dianteira esta comprometida."),
    ("front_wing", 70, "grave", "esta com a asa dianteira destruida",
     "Volta {volta}: dano severo na asa dianteira, provavel parada nos boxes."),
    ("rear_wing", 40, "aviso", "danificou a asa traseira",
     "Volta {volta}: dano na asa traseira, perda de estabilidade esperada."),
    ("floor", 50, "aviso", "danificou o assoalho",
     "Volta {volta}: dano no assoalho, perda de rendimento aerodinamico."),
    ("gearbox", 50, "aviso", "esta com o cambio castigado",
     "Volta {volta}: desgaste de cambio na faixa de risco."),
    ("engine", 50, "aviso", "esta com o motor castigado",
     "Volta {volta}: desgaste de motor na faixa de risco."),
    ("engine", 80, "grave", "esta com o motor no limite",
     "Volta {volta}: desgaste critico de motor, abandono e possibilidade real."),
]

FALHAS = [
    ("drs_fault", "grave", "esta com o DRS travado",
     "Volta {volta}: falha no DRS comunicada pela equipe."),
    ("ers_fault", "grave", "esta com falha no ERS",
     "Volta {volta}: falha no sistema de energia."),
    ("engine_blown", "grave", "estourou o motor",
     "Volta {volta}: motor estourado, fim de corrida."),
    ("engine_seized", "grave", "fundiu o motor",
     "Volta {volta}: motor travado, fim de corrida."),
]


def narrate_damage(nome: str, campo: str, limiar: int, volta) -> tuple:
    """Monta o comunicado de um limiar de dano cruzado."""
    v = volta or "-"
    for c, lim, sev, manchete, corpo in DANOS:
        if c == campo and lim == limiar:
            return (f"{nome} {manchete}", corpo.format(volta=v), sev)
    for c, sev, manchete, corpo in FALHAS:
        if c == campo:
            return (f"{nome} {manchete}", corpo.format(volta=v), sev)
    return (f"{nome}: dano registrado", f"Volta {v}.", "aviso")


def descrever_clima(codigo: int) -> str:
    return {0: "ceu limpo", 1: "poucas nuvens", 2: "encoberto",
            3: "chuva fraca", 4: "chuva forte", 5: "tempestade"}.get(codigo, "-")


def build_prompt(session_row, events) -> str:
    """Monta um prompt pra um LLM escrever a materia da corrida.

    Nao chama nenhuma API - so devolve o texto. Voce pluga onde quiser
    (Ollama local, API da Anthropic, o que for).
    """
    linhas = [f"[{e['lap'] or '-'}] {e['headline']}: {e['body']}" for e in events]
    return (
        "Voce e reporter de uma liga amadora de F1. Escreva uma materia curta "
        "(3 paragrafos, portugues do Brasil, tom de cronica esportiva) sobre "
        "a corrida abaixo. Use so os fatos listados, nao invente nada.\n\n"
        f"Pista: {session_row['track_name']}\n"
        f"Sessao: {session_row['session_label']}\n"
        f"Voltas: {session_row['total_laps']}\n\n"
        "Eventos:\n" + "\n".join(linhas)
    )
