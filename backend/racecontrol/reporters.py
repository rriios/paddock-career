"""Cobertura da corrida por quatro reporteres ficticios.

Cada persona tem um angulo proprio: olha a MESMA corrida por uma lente
diferente, entao os quatro textos se complementam em vez de repetir. Os nomes
sao inventados de proposito - nao se passam por jornalistas reais, pelo mesmo
motivo que as entrevistas nao se passam por falas de pilotos reais.

Dois motores, como no resto da coletiva: template (offline) e IA (Ollama ou
API), com queda automatica pro template se a IA falhar.
"""

import random

from . import press


# Cada reporter: id, nome ficticio, funcao, e a "pauta" que define o que ele
# olha na ficha da corrida.
REPORTERES = [
    {
        "id": "pista",
        "nome": "Helena Braga",
        "funcao": "Reporter de pista",
        "pauta": "a emocao da corrida: o vencedor, a disputa pelo podio, "
                 "quem comemorou e quem se decepcionou",
    },
    {
        "id": "analise",
        "nome": "Rui Salgado",
        "funcao": "Comentarista de analise",
        "pauta": "a estrategia: paradas, undercut e overcut, quem ganhou ou "
                 "perdeu posicao no jogo de pneus",
    },
    {
        "id": "direcao",
        "nome": "Teresa Vidal",
        "funcao": "Setor de direcao de prova",
        "pauta": "os incidentes: toques, punicoes, safety car e abandonos, "
                 "o lado do regulamento",
    },
    {
        "id": "bastidor",
        "nome": "Otavio Rangel",
        "funcao": "Reporter de bastidores",
        "pauta": "os bastidores das equipes: quem se recuperou de tras, quem "
                 "caiu no grid, o desempenho por equipe",
    },
]


# ------------------------------------------------------ motor de template

def _pista(fc, rnd):
    p = []
    if fc["vencedor"]:
        onde = (f", que largou em P{fc['grid_vencedor']}," 
                if fc["grid_vencedor"] and fc["grid_vencedor"] > 1 else "")
        p.append(f"{fc['vencedor']}{onde} cruzou a linha na frente em "
                 f"{fc['pista']} e levou a melhor pela {fc['equipe_vencedora']}.")
    if len(fc["podio"]) >= 3:
        p.append(f"No podio, {fc['podio'][1]} e {fc['podio'][2]} completaram "
                 f"o top 3 depois de {fc['voltas']} voltas.")
    if fc["abandonos"]:
        if len(fc["abandonos"]) == 1:
            p.append(f"A decepcao ficou com {fc['abandonos'][0]}, que nao viu "
                     f"a bandeira quadriculada.")
        else:
            p.append(f"Ficaram pelo caminho {', '.join(fc['abandonos'])} — "
                     f"um dia pra esquecer pra esses pilotos.")
    if not p:
        p.append(f"Corrida decidida em {fc['pista']}, ao longo de "
                 f"{fc['voltas']} voltas.")
    return " ".join(p)


def _analise(fc, rnd):
    p = []
    if fc["estrategia"]:
        m = fc["estrategia"][0]
        p.append(f"O momento estrategico da corrida veio quando {m['quem']} "
                 f"fez {m['tipo']} em {m['sobre']}, parando na volta "
                 f"{m['volta_parada']} e saindo na frente.")
        if len(fc["estrategia"]) > 1:
            m2 = fc["estrategia"][1]
            p.append(f"Nao foi o unico: {m2['quem']} tambem ganhou posicao "
                     f"com {m2['tipo']} sobre {m2['sobre']}.")
    else:
        p.append("Foi uma corrida sem grandes jogadas de estrategia — as "
                 "posicoes se definiram mais na pista do que nos boxes.")
    if fc["volta_rapida"]:
        p.append(f"A volta mais rapida ficou com {fc['volta_rapida']}, sinal "
                 f"de que o ritmo estava la.")
    if fc["teve_safety_car"]:
        p.append("O safety car reembaralhou as janelas de parada e obrigou "
                 "todo mundo a recalcular.")
    return " ".join(p)


def _direcao(fc, rnd):
    p = []
    total = fc["num_incidentes_graves"] + fc["num_punicoes"]
    if total == 0 and not fc["teve_safety_car"]:
        p.append("Do ponto de vista da direcao de prova, corrida limpa: nada "
                 "de punicoes nem intervencoes dignas de nota.")
        return " ".join(p)
    if fc["teve_safety_car"]:
        p.append("A direcao de prova precisou acionar o safety car, "
                 "neutralizando a corrida e agrupando o pelotao.")
    if fc["num_punicoes"]:
        pl = "punicoes" if fc["num_punicoes"] > 1 else "punicao"
        p.append(f"Foram {fc['num_punicoes']} {pl} aplicadas ao longo da prova.")
    if fc["num_incidentes_graves"]:
        p.append(f"Os comissarios registraram {fc['num_incidentes_graves']} "
                 f"incidentes de maior gravidade, que seguem em analise.")
    if fc["abandonos"]:
        n = len(fc["abandonos"])
        if n == 1:
            p.append("Entre abandonos e problemas, um carro nao completou "
                     "a distancia.")
        else:
            p.append(f"Entre abandonos e problemas, {n} carros nao "
                     f"completaram a distancia.")
    return " ".join(p)


def _bastidor(fc, rnd):
    p = []
    if fc["maior_recuperacao"]:
        r = fc["maior_recuperacao"]
        p.append(f"O destaque de recuperacao foi {r['piloto']}, que saiu de "
                 f"P{r['grid']} e terminou em P{r['chegada']}, ganhando "
                 f"{r['ganho']} posicoes.")
    if fc["maior_queda"]:
        q = fc["maior_queda"]
        p.append(f"Do outro lado, {q['piloto']} teve o que explicar nos boxes: "
                 f"largou em P{q['grid']} e caiu para P{q['chegada']}.")
    if fc["quarto_ao_setimo"]:
        nomes = ", ".join(fc["quarto_ao_setimo"][:3])
        p.append(f"Logo atras do podio, a briga pelos pontos ficou entre "
                 f"{nomes}.")
    if not p:
        p.append("Nos bastidores, poucas mudancas em relacao ao grid de "
                 "largada — as equipes mantiveram suas posicoes.")
    return " ".join(p)


_MOTORES_TEMPLATE = {
    "pista": _pista, "analise": _analise,
    "direcao": _direcao, "bastidor": _bastidor,
}

_ASSINATURA = {
    "pista": ["De volta aos estudios.", "A emocao continua na proxima etapa."],
    "analise": ["Os numeros nao mentem.", "Estrategia sera tudo de novo na proxima."],
    "direcao": ["Seguimos de olho nos comissarios.", "Fica o registro oficial."],
    "bastidor": ["Direto dos boxes.", "As equipes ja pensam na proxima."],
}


def cobertura_template(fc: dict, semente: int = 0) -> list[dict]:
    saida = []
    for rep in REPORTERES:
        rnd = random.Random(f"{rep['id']}-{semente}")
        corpo = _MOTORES_TEMPLATE[rep["id"]](fc, rnd)
        corpo += " " + rnd.choice(_ASSINATURA[rep["id"]])
        saida.append({
            "id": rep["id"], "nome": rep["nome"], "funcao": rep["funcao"],
            "texto": corpo,
        })
    return saida


# ------------------------------------------------------------ motor de IA

def _cobertura_ia(cfg: dict, fc: dict) -> list[dict]:
    import json
    saida = []
    for rep in REPORTERES:
        prompt = (
            f"Voce e {rep['nome']}, {rep['funcao'].lower()} numa transmissao "
            f"de F1. Escreva sua fala sobre a corrida, em tom serio e "
            f"profissional de transmissao esportiva, 2 a 3 frases. "
            f"Seu foco e {rep['pauta']}. Fale so do seu angulo, nao resuma a "
            f"corrida inteira.\n\n{press.REGRAS}\n\n"
            f"Ficha da corrida:\n{json.dumps(fc, ensure_ascii=False, indent=2)}"
        )
        texto = press._chamar_ia(cfg, prompt, limite=280)
        if not texto:
            raise RuntimeError("resposta vazia da IA")
        saida.append({
            "id": rep["id"], "nome": rep["nome"], "funcao": rep["funcao"],
            "texto": texto,
        })
    return saida


def gerar_cobertura(cfg, fc, semente=0):
    if cfg.get("modo") == "template":
        return cobertura_template(fc, semente), "template"
    try:
        textos = _cobertura_ia(cfg, fc)
        if textos:
            return textos, cfg["modo"]
    except Exception as exc:
        print(f"  IA indisponivel na cobertura ({exc}), usando template")
    return cobertura_template(fc, semente), "template"
