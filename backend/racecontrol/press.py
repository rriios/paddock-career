"""Coletiva de imprensa e cronica da corrida.

Monta uma ficha de fatos a partir do que foi realmente capturado e transforma
em texto. Tres motores possiveis, escolhidos no config.json:

    template  - sem IA, roda offline, instantaneo (padrao)
    ollama    - modelo local via Ollama em http://localhost:11434
    openai    - qualquer API compativel com o formato da OpenAI

Nada aqui inventa fato: o motor de template so combina o que esta na ficha, e
os motores de IA recebem a ficha com instrucao explicita de nao acrescentar
nada. Ainda assim a saida e ficcao — o site rotula como tal.
"""

import json
import random
import urllib.error
import urllib.request
from pathlib import Path

from .paths import CONFIG_PATH
TIMEOUT = 120


# --------------------------------------------------------------- config

def carregar_config() -> dict:
    padrao = {
        "modo": "template",
        "ollama_url": "http://localhost:11434",
        "ollama_modelo": "llama3.1:8b",
        "api_url": "",
        "api_chave": "",
        "api_modelo": "",
    }
    if CONFIG_PATH.exists():
        try:
            padrao.update(json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
                          .get("ia", {}))
        except Exception:
            pass
    return padrao


def salvar_config(ia: dict):
    atual = {}
    if CONFIG_PATH.exists():
        try:
            atual = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
        except Exception:
            atual = {}
    atual["ia"] = ia
    CONFIG_PATH.write_text(json.dumps(atual, indent=2, ensure_ascii=False),
                           encoding="utf-8")


def testar_motor(cfg: dict) -> tuple[bool, str]:
    """Verifica se o motor configurado responde."""
    modo = cfg.get("modo", "template")
    if modo == "template":
        return True, "Motor de template, sempre disponivel."
    try:
        texto = _chamar_ia(cfg, "Responda apenas com a palavra OK.", limite=20)
        return bool(texto), f"Respondeu: {texto[:60]}"
    except Exception as exc:
        return False, str(exc)


# ------------------------------------------------------- ficha de fatos

def ficha_da_corrida(session, resultados, eventos, estrategia) -> dict:
    """Resumo objetivo da corrida, sem adjetivo nenhum."""
    vencedor = next((r for r in resultados if r["position"] == 1), None)
    abandonos = [r for r in resultados
                 if r["result_status"] in ("nao terminou", "abandonou",
                                           "desclassificado")]
    graves = [e for e in eventos if e["severity"] == "grave"]
    punicoes = [e for e in eventos if e["code"] == "PENA"]
    sc = any(e["code"] == "SCAR" for e in eventos)
    volta_rapida = min((r for r in resultados if r["best_lap_ms"]),
                       key=lambda r: r["best_lap_ms"], default=None)

    # maior recuperacao: quem mais subiu do grid pra chegada
    recuperacoes = [
        (r["grid_position"] - r["position"], r["driver_name"],
         r["grid_position"], r["position"])
        for r in resultados
        if r["grid_position"] and r["position"]
        and r["result_status"] == "terminou"
    ]
    maior_recuperacao = max(recuperacoes, default=None)
    maior_queda = min(recuperacoes, default=None)

    return {
        "pista": session["track_name"],
        "voltas": session["total_laps"],
        "vencedor": vencedor["driver_name"] if vencedor else None,
        "equipe_vencedora": vencedor["team_name"] if vencedor else None,
        "grid_vencedor": vencedor["grid_position"] if vencedor else None,
        "podio": [r["driver_name"] for r in resultados[:3]],
        "quarto_ao_setimo": [r["driver_name"] for r in resultados[3:7]],
        "volta_rapida": (volta_rapida["driver_name"] if volta_rapida else None),
        "abandonos": [r["driver_name"] for r in abandonos],
        "teve_safety_car": sc,
        "num_incidentes_graves": len(graves),
        "num_punicoes": len(punicoes),
        "estrategia": estrategia[:3],
        "maior_recuperacao": (
            {"piloto": maior_recuperacao[1], "grid": maior_recuperacao[2],
             "chegada": maior_recuperacao[3], "ganho": maior_recuperacao[0]}
            if maior_recuperacao and maior_recuperacao[0] > 0 else None),
        "maior_queda": (
            {"piloto": maior_queda[1], "grid": maior_queda[2],
             "chegada": maior_queda[3], "perda": -maior_queda[0]}
            if maior_queda and maior_queda[0] < 0 else None),
        "manchetes": [e["headline"] for e in eventos
                      if e["severity"] in ("grave", "bom")][:8],
    }


def ficha_do_piloto(nome, resultados, eventos, estrategia) -> dict:
    """Tudo que aconteceu com um piloto especifico."""
    r = next((x for x in resultados if x["driver_name"] == nome), None)
    if not r:
        return {}

    meus = [e for e in eventos if nome in (e["headline"] or "")]
    punicoes = [e for e in meus if e["code"] == "PENA"]
    danos = [e for e in meus if e["code"] == "DMGE"]
    toques = [e for e in eventos if e["code"] == "COLL" and nome in e["headline"]]
    abandonou = r["result_status"] in ("nao terminou", "abandonou",
                                       "desclassificado")
    ganho = ((r["grid_position"] - r["position"])
             if r["grid_position"] and r["position"] and not abandonou else None)
    meus_movimentos = [m for m in estrategia if m["quem"] == nome]
    sofridos = [m for m in estrategia if m["sobre"] == nome]

    return {
        "nome": nome,
        "equipe": r["team_name"],
        "grid": r["grid_position"],
        "chegada": r["position"] if not abandonou else None,
        "pontos": r["points"],
        "ganho": ganho,
        "abandonou": abandonou,
        "motivo_abandono": r["result_status"] if abandonou else None,
        "paradas": r["num_pit_stops"],
        "punicoes": [e["body"] for e in punicoes],
        "num_punicoes": len(punicoes),
        "danos": [e["headline"] for e in danos],
        "toques": [e["headline"] for e in toques],
        "undercuts": [m["sobre"] for m in meus_movimentos],
        "sofreu": [m["quem"] for m in sofridos],
        "venceu": r["position"] == 1 and not abandonou,
        "podio": bool(r["position"] and r["position"] <= 3 and not abandonou),
    }


def _humor(f: dict) -> str:
    if f.get("abandonou"):
        return "abandono"
    if f.get("venceu"):
        return "vitoria"
    if f.get("podio"):
        return "podio"
    if f.get("num_punicoes") or f.get("toques"):
        return "irritado"
    if f.get("ganho") is not None and f["ganho"] >= 3:
        return "recuperacao"
    if f.get("ganho") is not None and f["ganho"] <= -3:
        return "frustrado"
    return "neutro"


# ------------------------------------------------- motor de template

ABERTURA = {
    "vitoria": [
        "Que fim de semana. O carro estava exatamente como eu queria desde o primeiro treino.",
        "A equipe merecia isso. Trabalharam muito pra deixar o carro nesse ponto.",
        "Foi uma corrida em que tudo encaixou. Raro isso acontecer.",
    ],
    "podio": [
        "Podio e sempre bom, mas eu queria mais.",
        "Consegui o maximo que o carro dava hoje.",
        "Dei tudo que tinha. Faltou um pouco pra brigar la na frente.",
    ],
    "recuperacao": [
        "Sabia que dava pra recuperar, so precisava de paciencia.",
        "A corrida foi longa e a gente foi comendo pelas beiradas.",
        "Largar atras nunca e confortavel, mas o ritmo estava la.",
    ],
    "irritado": [
        "Prefiro nao comentar muito sobre o que aconteceu.",
        "Foi um dia complicado, e nem tudo esteve na minha mao.",
        "Tem coisas que a gente conversa internamente.",
    ],
    "frustrado": [
        "Dia dificil. Nao consegui o ritmo que tinha nos treinos.",
        "Nao foi o que a gente planejou pra hoje.",
        "Ficou aquem do que esperavamos.",
    ],
    "abandono": [
        "Uma pena terminar assim, ainda mais depois do trabalho da equipe.",
        "Frustrante. A corrida estava indo bem ate aquele momento.",
        "Vamos entender o que houve e virar a pagina.",
    ],
    "neutro": [
        "Corrida dentro do esperado, sem grandes sustos.",
        "Fizemos o que dava pra fazer com o pacote de hoje.",
        "Foi uma tarde de administrar e trazer o carro inteiro.",
    ],
}

# fechamento combina com o humor: "cabeca erguida" na boca de quem venceu
# soa estranho, e e o tipo de detalhe que denuncia texto automatico
FECHAMENTO = {
    "bom": [
        "Obrigado a todo mundo que apoiou neste fim de semana.",
        "A equipe merece cada ponto desse.",
        "Vamos manter esse nivel nas proximas.",
        "Dia pra guardar na memoria.",
    ],
    "ruim": [
        "Cabeca erguida, tem corrida daqui a pouco.",
        "Vamos analisar os dados e voltar mais fortes.",
        "O importante e que o aprendizado fica.",
        "Vira a pagina e foca na proxima.",
    ],
    "neutro": [
        "Agora e focar na proxima etapa.",
        "A temporada e longa, ainda tem muita coisa pra acontecer.",
        "Sigo confiante no trabalho da equipe.",
        "Semana de treino pesado pela frente.",
    ],
}

HUMOR_TOM = {
    "vitoria": "bom", "podio": "bom", "recuperacao": "bom",
    "abandono": "ruim", "irritado": "ruim", "frustrado": "ruim",
    "neutro": "neutro",
}


def _frases_de_fato(f: dict) -> list[tuple[int, str]]:
    """Frases ancoradas no que aconteceu, com peso de relevancia.

    O peso importa: sem ele, "fiz duas paradas" competiria de igual pra igual
    com "bati e abandonei", e toda entrevista sairia igual.
    """
    out = []

    if f.get("abandonou"):
        out.append((10, "O carro parou e nao teve o que fazer. "
                        "Corrida encerrada mais cedo do que a gente queria."))
    if f.get("num_punicoes"):
        out.append((9, "A punicao mudou completamente o rumo da minha corrida."))
    if f.get("toques"):
        out.append((8, "O contato comprometeu o carro e o resto foi "
                       "so administrar o que sobrou."))
    if f.get("danos"):
        out.append((8, "Depois do dano o carro nunca mais foi o mesmo, "
                       "ficou dificil manter o ritmo."))
    if f.get("sofreu"):
        out.append((7, f"Perdi a posicao pro {f['sofreu'][0]} no ciclo de "
                       f"paradas, e isso doi mais que perder na pista."))
    if f.get("undercuts"):
        out.append((7, f"A parada antecipada foi decisiva pra passar "
                       f"o {f['undercuts'][0]}."))

    ganho = f.get("ganho")
    if ganho is not None and ganho >= 4:
        out.append((6, f"Sair de P{f['grid']} e chegar em P{f['chegada']} "
                       f"e o tipo de corrida que da gosto."))
    elif ganho is not None and ganho <= -4:
        out.append((6, f"Larguei em P{f['grid']} e terminei em P{f['chegada']}. "
                       f"Nao da pra ficar satisfeito com isso."))
    elif ganho is not None and ganho > 0:
        out.append((3, f"Ganhei {ganho} posicao{'es' if ganho > 1 else ''} "
                       f"em relacao ao grid, entao foi um passo a frente."))
    elif ganho is not None and ganho < 0:
        out.append((3, "Perdi terreno em relacao ao grid, e isso incomoda."))

    if f.get("paradas", 0) >= 3:
        out.append((4, f"Foram {f['paradas']} paradas, uma estrategia bem "
                       f"agressiva da equipe."))
    if f.get("venceu") and f.get("grid") and f["grid"] > 2:
        out.append((6, f"Vencer largando de P{f['grid']} nao estava no "
                       f"roteiro de hoje de manha."))
    if f.get("pontos") == 0 and not f.get("abandonou"):
        out.append((2, "Terminar fora dos pontos e sempre frustrante."))

    return out


def entrevista_template(f: dict, semente: int = 0) -> str:
    if not f:
        return ""
    rnd = random.Random(f"{f['nome']}-{semente}")
    humor = _humor(f)
    partes = [rnd.choice(ABERTURA.get(humor, ABERTURA["neutro"]))]

    # os dois fatos mais relevantes; o sorteio so desempata
    fatos = _frases_de_fato(f)
    fatos.sort(key=lambda x: (-x[0], rnd.random()))
    partes.extend(frase for _peso, frase in fatos[:2])

    tom = HUMOR_TOM.get(humor, "neutro")
    partes.append(rnd.choice(FECHAMENTO[tom]))
    return " ".join(partes)


def cronica_template(fc: dict, semente: int = 0) -> str:
    rnd = random.Random(f"{fc['pista']}-{semente}")
    p = []

    if fc["vencedor"]:
        de_onde = ""
        if fc["grid_vencedor"] and fc["grid_vencedor"] > 1:
            de_onde = f", que havia largado em P{fc['grid_vencedor']},"
        p.append(f"{fc['vencedor']}{de_onde} venceu em {fc['pista']} "
                 f"pela {fc['equipe_vencedora']}.")
        if len(fc["podio"]) >= 3:
            p.append(f"Completaram o podio {fc['podio'][1]} e {fc['podio'][2]}.")

    meio = []
    if fc["teve_safety_car"]:
        meio.append("A corrida teve safety car, o que embaralhou a ordem "
                    "e obrigou as equipes a repensarem a estrategia.")
    if fc["num_incidentes_graves"]:
        meio.append(f"A direcao de prova registrou {fc['num_incidentes_graves']} "
                    f"incidentes de maior gravidade.")
    if fc["abandonos"]:
        nomes = ", ".join(fc["abandonos"])
        meio.append(f"Nao chegaram ao fim: {nomes}.")
    if fc["estrategia"]:
        m = fc["estrategia"][0]
        meio.append(f"No jogo de paradas, {m['quem']} fez {m['tipo']} "
                    f"em {m['sobre']} e ganhou a posicao.")
    if meio:
        rnd.shuffle(meio)
        p.append(" ".join(meio))

    if fc["volta_rapida"]:
        p.append(f"A volta mais rapida ficou com {fc['volta_rapida']}.")

    return "\n\n".join(x for x in p if x)


# ------------------------------------------------------ motores de IA

def _chamar_ia(cfg: dict, prompt: str, limite: int = 700) -> str:
    modo = cfg.get("modo")
    if modo == "ollama":
        req = urllib.request.Request(
            cfg["ollama_url"].rstrip("/") + "/api/generate",
            data=json.dumps({
                "model": cfg["ollama_modelo"], "prompt": prompt,
                "stream": False, "options": {"num_predict": limite},
            }).encode("utf-8"),
            headers={"Content-Type": "application/json"},
        )
        with urllib.request.urlopen(req, timeout=TIMEOUT) as r:
            return json.loads(r.read()).get("response", "").strip()

    if modo == "openai":
        req = urllib.request.Request(
            cfg["api_url"].rstrip("/") + "/chat/completions",
            data=json.dumps({
                "model": cfg["api_modelo"],
                "messages": [{"role": "user", "content": prompt}],
                "max_tokens": limite,
            }).encode("utf-8"),
            headers={"Content-Type": "application/json",
                     "Authorization": "Bearer " + cfg.get("api_chave", "")},
        )
        with urllib.request.urlopen(req, timeout=TIMEOUT) as r:
            d = json.loads(r.read())
            return d["choices"][0]["message"]["content"].strip()

    raise ValueError(f"Motor desconhecido: {modo}")


REGRAS = (
    "Regras rigidas: use SOMENTE os fatos da ficha abaixo. Nao invente "
    "ultrapassagem, tempo, clima, dialogo de radio nem qualquer detalhe que "
    "nao esteja listado. Se a ficha nao diz algo, nao mencione. Escreva em "
    "portugues do Brasil. Nao use markdown, nao use aspas, nao escreva "
    "preambulo nem titulo."
)


def entrevista_ia(cfg: dict, f: dict) -> str:
    prompt = (
        f"Voce escreve a fala de um piloto de F1 numa coletiva pos-corrida, "
        f"em primeira pessoa, com 3 a 4 frases. Tom natural de entrevista, "
        f"sem exagero.\n\n{REGRAS}\n\n"
        f"Ficha do piloto:\n{json.dumps(f, ensure_ascii=False, indent=2)}"
    )
    return _chamar_ia(cfg, prompt, limite=300)


def cronica_ia(cfg: dict, fc: dict) -> str:
    prompt = (
        f"Voce e reporter de uma liga amadora de F1. Escreva a materia da "
        f"corrida em 2 ou 3 paragrafos curtos, tom de cronica esportiva.\n\n"
        f"{REGRAS}\n\n"
        f"Ficha da corrida:\n{json.dumps(fc, ensure_ascii=False, indent=2)}"
    )
    return _chamar_ia(cfg, prompt, limite=700)


# --------------------------------------------------------------- fachada

def gerar_entrevista(cfg, ficha, semente=0):
    if cfg.get("modo") == "template":
        return entrevista_template(ficha, semente), "template"
    try:
        texto = entrevista_ia(cfg, ficha)
        if texto:
            return texto, cfg["modo"]
    except Exception as exc:
        print(f"  IA indisponivel ({exc}), caindo pro template")
    return entrevista_template(ficha, semente), "template"


def gerar_cronica(cfg, ficha, semente=0):
    if cfg.get("modo") == "template":
        return cronica_template(ficha, semente), "template"
    try:
        texto = cronica_ia(cfg, ficha)
        if texto:
            return texto, cfg["modo"]
    except Exception as exc:
        print(f"  IA indisponivel ({exc}), caindo pro template")
    return cronica_template(ficha, semente), "template"
