"""Endpoints do modo carreira e do sistema (montados no app do Race Control)."""

from __future__ import annotations

import json
import threading
import time

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from . import (buttons, career, career_data, cerimonia, coletiva, halldafama,
               listener, news, season, social, system, transmissao)
from . import grid as game_grid
from . import importar_crewchief
from . import radio as engenheiro_voz

router = APIRouter(prefix="/api")

_conn = None
_lock = threading.Lock()   # sqlite compartilhado entre o loop de sync e a API


def bind(conn):
    global _conn
    _conn = conn
    career.init(conn)


def _c():
    if _conn is None:
        raise RuntimeError("career_api.bind() não foi chamado")
    return _conn


def _erro(fn, *a, **kw):
    try:
        with _lock:
            return fn(*a, **kw)
    except KeyError as e:
        raise HTTPException(404, str(e).strip("'"))
    except ValueError as e:
        raise HTTPException(400, str(e))


def sync_once() -> list[dict]:
    with _lock:
        return career.sync(_c())


# ------------------------------------------------------------ dados fixos

@router.get("/career/seasons")
def seasons():
    return career_data.public_seasons()


# ------------------------------------------------------------ grid do jogo

@router.get("/game/grid")
def game_grid_info():
    """O que o jogo mostrou pela telemetria: equipes, pistas e o grid da
    ultima sessao completa."""
    def ler(conn):
        return {"equipes": game_grid.equipes(conn), "pistas": game_grid.pistas(conn),
                "grid_detectado": game_grid.grid_detectado(conn)}
    return _erro(ler, _c())


class NomeIn(BaseModel):
    nome: str | None = None
    tier: int | None = None


@router.put("/game/teams/{team_id}")
def rename_team(team_id: int, body: NomeIn):
    return _erro(game_grid.renomear_equipe, _c(), team_id, body.nome, body.tier)


@router.put("/game/tracks/{track_id}")
def rename_track(track_id: int, body: NomeIn):
    return _erro(game_grid.renomear_pista, _c(), track_id, body.nome)


# ------------------------------------------------------------ carreiras

class EtapaIn(BaseModel):
    gp: str | None = None
    track_id: int
    sprint: bool = False


class CareerIn(BaseModel):
    driver_name: str
    driver_number: int
    team_id: int
    season_year: int
    grid_do_jogo: bool = False           # grid detectado pela telemetria
    calendario: list[EtapaIn] | None = None   # None = calendario fixo do ano
    livre: bool = False                  # etapas nascem conforme corre


def _criar(conn, body: CareerIn) -> int:
    grid = None
    if body.grid_do_jogo:
        grid = game_grid.grid_detectado(conn)
        if not grid:
            raise ValueError("o Paddock ainda não viu nenhuma sessão completa do "
                             "jogo; corra um treino com o grid e tente de novo")
    cal = [e.model_dump() for e in body.calendario] if body.calendario is not None \
        else None
    return career.create(conn, body.driver_name, body.driver_number, body.team_id,
                         body.season_year, grid=grid, calendario=cal, livre=body.livre)


@router.get("/careers")
def list_careers():
    return _erro(career.list_all, _c())


@router.post("/careers")
def create_career(body: CareerIn):
    cid = _erro(_criar, _c(), body)
    return _erro(career.get, _c(), cid)


@router.get("/careers/active")
def active_career():
    cid = career.active_id(_c())
    return _erro(career.get, _c(), cid) if cid else None


@router.get("/careers/{cid}")
def get_career(cid: int):
    c = _erro(career.get, _c(), cid)
    if not c:
        raise HTTPException(404, "carreira não existe")
    return c


@router.post("/careers/{cid}/activate")
def activate_career(cid: int):
    _erro(career.activate, _c(), cid)
    return {"ok": True}


@router.delete("/careers/{cid}")
def delete_career(cid: int):
    _erro(career.delete, _c(), cid)
    return {"ok": True}


@router.get("/careers/{cid}/calendar")
def calendar(cid: int):
    return _erro(career.calendar, _c(), cid)


class CalendarioIn(BaseModel):
    etapas: list[EtapaIn]


@router.get("/careers/{cid}/calendar/editable")
def calendar_editable(cid: int):
    """A partir de qual etapa o calendario ainda pode mudar."""
    return {"primeira": _erro(career.etapas_editaveis, _c(), cid)}


@router.put("/careers/{cid}/calendar")
def edit_calendar(cid: int, body: CalendarioIn):
    return _erro(career.editar_calendario, _c(), cid,
                 [e.model_dump() for e in body.etapas])


@router.post("/careers/{cid}/finish")
def finish_season(cid: int):
    _erro(career.encerrar_temporada, _c(), cid)
    return _erro(career.get, _c(), cid)


@router.get("/careers/{cid}/standings")
def standings(cid: int):
    return _erro(career.standings, _c(), cid)


@router.get("/careers/{cid}/records")
def records(cid: int):
    return _erro(career.records, _c(), cid)


@router.get("/careers/{cid}/achievements")
def achievements(cid: int):
    return _erro(career.achievements, _c(), cid)


@router.get("/careers/{cid}/rounds/{rnd}/challenges")
def challenges(cid: int, rnd: int):
    return _erro(career.challenges, _c(), cid, rnd)


@router.get("/careers/{cid}/challenges")
def all_challenges(cid: int):
    return _erro(lambda: [dict(r) for r in _c().execute(
        "SELECT * FROM career_challenges WHERE career_id = ? ORDER BY round, id",
        (cid,))])


class PredictionIn(BaseModel):
    pole: str | None = None
    p1: str | None = None
    p2: str | None = None
    p3: str | None = None
    fastest_lap: str | None = None


@router.get("/careers/{cid}/predictions")
def predictions(cid: int):
    def go():
        out = []
        for r in _c().execute("SELECT round FROM career_predictions WHERE career_id = ? "
                              "ORDER BY round", (cid,)):
            out.append(career.prediction(_c(), cid, r["round"]))
        return out
    return _erro(go)


@router.get("/careers/{cid}/rounds/{rnd}/prediction")
def get_prediction(cid: int, rnd: int):
    return {"palpite": _erro(career.prediction, _c(), cid, rnd),
            "opcoes": _erro(career.grid_names, _c(), cid)}


@router.put("/careers/{cid}/rounds/{rnd}/prediction")
def put_prediction(cid: int, rnd: int, body: PredictionIn):
    _erro(career.save_prediction, _c(), cid, rnd, body.model_dump())
    return _erro(career.prediction, _c(), cid, rnd)


class ManualIn(BaseModel):
    position: int
    grid: int | None = None
    fastest_lap: bool = False
    dnf: bool = False
    num_penalties: int = 0
    teammate_pos: int | None = None
    kind: str = "corrida"                # corrida | sprint


@router.post("/careers/{cid}/rounds/{rnd}/manual")
def manual(cid: int, rnd: int, body: ManualIn):
    return {"eventos": _erro(career.manual_result, _c(), cid, rnd, body.model_dump())}


class LinhaIn(BaseModel):
    piloto: str
    equipe: str | None = None
    largada: int | None = None
    dnf: bool = False
    jogador: bool = False


class ClassificacaoIn(BaseModel):
    linhas: list[LinhaIn]                # na ordem de chegada
    volta_rapida: bool = False
    punicoes: int = 0


@router.get("/careers/{cid}/rounds/{rnd}/classificacao/{kind}")
def ver_classificacao(cid: int, rnd: int, kind: str):
    return _erro(career.classificacao, _c(), cid, rnd, kind)


@router.put("/careers/{cid}/rounds/{rnd}/classificacao/{kind}")
def salvar_classificacao(cid: int, rnd: int, kind: str, body: ClassificacaoIn):
    return {"eventos": _erro(career.salvar_classificacao, _c(), cid, rnd, kind,
                             body.model_dump())}


@router.post("/careers/{cid}/rounds/{rnd}/skip")
def skip(cid: int, rnd: int):
    _erro(career.skip_round, _c(), cid, rnd)
    return {"ok": True}


@router.post("/careers/{cid}/next-season")
def next_season(cid: int):
    novo = _erro(career.next_season, _c(), cid)
    return _erro(career.get, _c(), novo)


# ------------------------------------------------------------ noticias

@router.get("/careers/{cid}/news")
def list_news(cid: int, categoria: str | None = None):
    return _erro(news.listar, _c(), cid, categoria)


@router.post("/careers/{cid}/news/read")
def read_news(cid: int):
    _erro(news.marcar_lidas, _c(), cid)
    return {"ok": True}


class GameEventIn(BaseModel):
    tipo: str
    equipe: str


@router.post("/careers/{cid}/news/game-event")
def game_event(cid: int, body: GameEventIn):
    return _erro(news.registrar_evento_jogo, _c(), cid, body.tipo, body.equipe)


# ------------------------------------------------------------ coletiva

@router.get("/careers/{cid}/press")
def list_press(cid: int):
    return _erro(coletiva.listar, _c(), cid)


class PressAnswerIn(BaseModel):
    pergunta: int
    opcao: int


@router.post("/careers/{cid}/press/{pid}/answer")
def answer_press(cid: int, pid: int, body: PressAnswerIn):
    return _erro(coletiva.responder, _c(), cid, pid, body.pergunta, body.opcao)


@router.post("/careers/{cid}/press/{pid}/skip")
def skip_press(cid: int, pid: int):
    return _erro(coletiva.pular, _c(), cid, pid)


# ------------------------------------------------------------ redes sociais

@router.get("/careers/{cid}/social")
def list_social(cid: int):
    return _erro(social.listar, _c(), cid)


class SocialPostIn(BaseModel):
    opcao: str


@router.post("/careers/{cid}/social/post")
def social_post(cid: int, body: SocialPostIn):
    return _erro(social.postar, _c(), cid, body.opcao)


# ------------------------------------------------------------ cerimonia de fim de temporada

@router.get("/careers/{cid}/ceremony")
def ceremony(cid: int):
    return _erro(cerimonia.obter, _c(), cid)


@router.post("/careers/{cid}/ceremony/seen")
def ceremony_seen(cid: int):
    return _erro(cerimonia.marcar_vista, _c(), cid)


# ------------------------------------------------------------ hall da fama

@router.get("/careers/{cid}/hall")
def hall_career(cid: int):
    return _erro(halldafama.linhagem, _c(), cid)


@router.get("/hall")
def hall_all():
    return _erro(halldafama.todas, _c())

# ------------------------------------------------------------ temporada (pacote 2)

@router.get("/careers/{cid}/season")
def season_summary(cid: int):
    """Rival, metas da equipe, reputacao, propostas, trocas e dificuldade."""
    return _erro(season.resumo, _c(), cid)


class OfferDecisionIn(BaseModel):
    acao: str   # assinar | recusar | reabrir


@router.post("/careers/{cid}/offers/{oid}")
def decide_offer(cid: int, oid: int, body: OfferDecisionIn):
    return _erro(season.decidir_proposta, _c(), cid, oid, body.acao)


@router.post("/careers/{cid}/team-change/undo")
def undo_team_change(cid: int):
    return _erro(season.desfazer_troca, _c(), cid)


@router.get("/careers/{cid}/export")
def export(cid: int):
    return _erro(career.export, _c(), cid)


@router.post("/careers/import")
def import_(body: dict):
    cid = _erro(career.import_, _c(), body)
    return _erro(career.get, _c(), cid)


@router.post("/career/sync")
def sync():
    return {"eventos": _erro(career.sync, _c())}


# ------------------------------------------------------------ overlay

def _live(conn=None) -> dict:
    row = (conn or _c()).execute("SELECT payload, updated_at FROM live WHERE id = 1").fetchone()
    if not row:
        return {"ativo": False}
    live = json.loads(row["payload"])
    live["ativo"] = True
    return live


@router.get("/career/overlay")
def overlay():
    live = _live()
    d = _erro(career.overlay, _c(), live)
    d["campeonato"] = _erro(transmissao.campeonato_overlay, _c(), live)
    return d


@router.get("/tv")
def tv():
    """Tudo que a janela da TV precisa, numa leitura so."""
    return _erro(transmissao.tv, _c(), _live())


@router.get("/careers/{cid}/briefing")
def briefing(cid: int):
    return _erro(career.briefing, _c(), cid, _live())


# ------------------------------------------------------------ sistema

@router.get("/system/settings")
def get_settings():
    return _erro(career.get_settings, _c())


@router.put("/system/settings")
def put_settings(body: dict):
    antes = _erro(career.get_settings, _c())
    _erro(career.set_settings, _c(), body)
    depois = _erro(career.get_settings, _c())
    if any(antes.get(k) != depois.get(k) for k in ("udp_porta", "udp_repassar", "udp_compartilhar")):
        listener.reiniciar()    # a captura reabre a porta com a config nova
    return depois


@router.get("/system/telemetry")
def telemetry_status():
    cfg = career.get_settings(_c())
    porta = int(cfg["udp_porta"])
    cap = dict(listener.estado)
    ult = cap.pop("ultimo_pacote")
    cap["recebendo"] = bool(ult and time.time() - ult < 5)
    return system.telemetry_status(porta, cfg["udp_compartilhar"] == "1") | \
        {"captura": cap}


@router.post("/system/telemetry/configure")
def telemetry_configure():
    cfg = career.get_settings(_c())
    try:
        return system.configure_telemetry(int(cfg["udp_porta"]),
                                          cfg["udp_compartilhar"] == "1")
    except system.TelemetryConfigError as e:
        raise HTTPException(409, str(e))


@router.get("/system/buttons")
def buttons_since(since: int = 0):
    """Botoes UDP Action apertados depois de `since`, com a funcao de cada um.

    O app nativo consulta isso pra mostrar/esconder o overlay pelo volante.
    """
    seq, eventos = buttons.desde(since)
    with _lock:
        for e in eventos:
            e["funcao"] = career.funcao_do_botao(_c(), e["acao"])
    return {"seq": seq, "eventos": eventos, "ultimo": buttons.ultimo()}


# ------------------------------------------------------------ radio

class ImportarIn(BaseModel):
    origem: str | None = None


@router.get("/radio")
def radio_status():
    """O que ja foi importado do CrewChief e se da pra importar."""
    i = engenheiro_voz.ler_indice()
    achado = importar_crewchief.achar_origem(None)
    return {"disponivel": engenheiro_voz.disponivel(),
            "frases": len(i["frases"]) if i else 0,
            "numeros": bool(i and i.get("numeros")),
            "nomes": len(i.get("nomes_pilotos", {})) if i else 0,
            "crewchief": achado and str(achado)}


@router.post("/radio/importar")
def radio_importar(body: ImportarIn):
    try:
        return importar_crewchief.importar((body.origem or "").strip().strip('"') or None)
    except FileNotFoundError as e:
        raise HTTPException(404, str(e))
    except OSError as e:
        raise HTTPException(500, f"não deu para copiar os áudios: {e}")


@router.post("/radio/testar")
def radio_testar():
    if not engenheiro_voz.radio.falar([("frase", "radio_ativo")], True):
        raise HTTPException(404, "o áudio de teste não foi importado do CrewChief")
    return {"ok": True}


def iniciar_radio(conn):
    engenheiro_voz.radio.iniciar(
        conn, _live, lambda c: career.get_settings(c)["radio_ativo"] == "1")


@router.get("/health")
def health():
    return {"ok": True, "app": "paddock-backend"}
