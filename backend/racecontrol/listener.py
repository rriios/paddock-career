"""Escuta a telemetria UDP do F1 25 (formatos 2025 e 2026) e grava no banco.

Rode isso enquanto o jogo estiver aberto:

    python -m racecontrol.listener

O jogo precisa estar com UDP Telemetry ligado apontando pra esta maquina.
Veja o README pra configuracao.
"""

import argparse
import socket
import sys
import threading
import time

from . import appendix as ap
from . import buttons, db, engineer, narrator, packets
from . import grid as game_grid

DEFAULT_PORT = 20777
LIVE_INTERVAL = 1.0   # segundos entre gravacoes do estado ao vivo
LIVE_TIMEOUT = 15.0   # sem pacote por tanto tempo = corrida nao esta ao vivo



class Session:
    """Estado da sessao atual em memoria."""

    def __init__(self, uid: str):
        self.uid = uid
        self.drivers: dict[int, str] = {}
        self.teams: dict[int, str] = {}
        self.numbers: dict[int, int] = {}
        self.tyres: dict[int, tuple[int, int]] = {}  # idx -> (composto, idade)
        self.status: dict[int, dict] = {}     # idx -> combustivel/ers/drs
        self.best_lap: dict[int, int] = {}    # idx -> melhor volta em ms
        self.lap_data: list[packets.LapData] = []
        self.current_lap: int | None = None
        self.player_idx: int = 0
        self.saved_player_idx: int | None = None
        self.total_laps: int = 0
        self.track: str = ""
        self.track_id_visto: int | None = None
        self.grid_assinatura: tuple = ()
        self.label: str = ""
        self.session_type: int = 0
        self.weekend: list = []               # tipos de sessao do fim de semana
        self.categoria: str = "outro"         # corrida | sprint | quali | ...
        self.safety_car: int = 0
        self.weather: int = -1
        self.temps: tuple = (None, None)      # pista e ar, em graus
        self.condicoes_ate = 0                # ultima volta com condicoes gravadas
        self.evento_voz: dict | None = None   # ultimo evento pro engenheiro falar
        self.evento_voz_seq: int = 0
        self.track_id: int = -1
        self.track_length: int = 0
        self.forecasts: list = []
        self.damage: dict[int, dict] = {}     # idx -> ultimo estado de dano
        self.damage_seen: set = set()         # (idx, campo, limiar) ja noticiados
        self.positions_xz: list = []          # posicao atual de cada carro
        self.map_samples: list = []           # traçado sendo aprendido
        self.map_lap: int | None = None       # volta em que a coleta comecou
        self.map_done = False
        self.header_written = False
        self.results_written = False
        self.last_live_write = 0.0
        # engenheiro do jogador
        self.engineer = engineer.Engineer()
        self.fuel_kg: dict[int, float] = {}   # idx -> kg no tanque
        self.lap_distance: float = 0.0        # metros andados na volta (jogador)
        self.pit_ideal_lap = 0
        self.pit_latest_lap = 0
        self.ai_difficulty = 0
        self.saved_ai_difficulty: int | None = None
        self.buttons = 0                      # ultimo bitmask do evento BUTN


def _driver_display_name(p: packets.Participant) -> str:
    """Nome do piloto: humano usa o nome da rede, IA usa a tabela oficial
    (ou o nome do jogo, quando um mod trocou o piloto daquele id)."""
    return game_grid.nome_piloto(p.driver_id, p.name, p.ai_controlled)


class PortaOcupada(OSError):
    """Outro programa ja escuta a porta UDP pedida."""


# Estado da captura pra API mostrar na tela de configuracoes.
estado: dict = {
    "escutando": False, "host": None, "porta": None, "erro": None,
    "formato": None, "formato_ok": None, "pacotes": 0, "ultimo_pacote": None,
    "repasse": [], "repasse_erros": 0, "compartilhada": False, "dono": None,
}
_reiniciar = threading.Event()


def reiniciar():
    """Pede pro run() atual soltar a porta e voltar (mudou porta/repasse)."""
    _reiniciar.set()


def abrir_socket(host: str, port: int, compartilhar: bool = False) -> socket.socket:
    """Abre a porta UDP.

    Padrao (compartilhar=False): porta exclusiva. Nada de SO_REUSEADDR: no
    Windows ele deixa dois programas "dividirem" a mesma porta, e com o jogo
    mandando pra um IP (unicast) cada pacote vai so pra um deles, sem regra.
    E isso que faz SimHub, CrewChief e o Paddock roubarem pacote um do outro.
    Com SO_EXCLUSIVEADDRUSE ou a porta e nossa ou o bind falha na hora.

    compartilhar=True: SO_REUSEADDR, pra dividir a porta com outros programas.
    So e confiavel com o jogo em Broadcast: pacote de broadcast chega inteiro
    em todo socket da porta; unicast continua sendo sorteado entre eles.
    """
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    if compartilhar:
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    elif hasattr(socket, "SO_EXCLUSIVEADDRUSE"):        # so existe no Windows
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
    # buffer grande: a 60Hz o jogo manda uns 200KB/s e o padrao do sistema
    # e pequeno demais, o que faz perder pacote justamente nas rajadas
    try:
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_RCVBUF, 4 * 1024 * 1024)
    except OSError:
        pass
    try:
        sock.bind((host, port))
    except OSError as e:
        sock.close()
        # 10048 = WSAEADDRINUSE, 10013 = WSAEACCES (porta presa em modo
        # exclusivo por outro programa); 98/48 = EADDRINUSE no Linux/macOS
        if getattr(e, "winerror", None) in (10048, 10013) or e.errno in (98, 48):
            raise PortaOcupada(e.errno, f"porta UDP {port} ja esta em uso") from e
        raise
    sock.settimeout(1.0)
    return sock


def mensagem_porta_ocupada(porta: int, dono: str | None, compartilhar: bool) -> str:
    """Texto pro usuario: quem segura a porta e as duas saidas possiveis."""
    quem = dono or "outro programa de telemetria (SimHub, CrewChief, F1Laps...)"
    if compartilhar:
        return (f"A porta {porta} esta presa por {quem} em modo exclusivo, entao "
                f"nem compartilhando da pra entrar. Feche esse programa ou mude a "
                f"porta dele, ou use o repasse: Paddock sozinho na {porta} e o "
                f"outro programa numa porta diferente.")
    return (f"A porta {porta} esta ocupada por {quem}. Duas saidas: (1) repasse: "
            f"deixe o Paddock sozinho na {porta}, mude o outro programa pra outra "
            f"porta (ex.: {porta + 1}) e coloque essa porta em \"Repassar para\"; "
            f"ou (2) ligue \"Compartilhar porta\" aqui e o UDP Broadcast no jogo.")


def parse_destinos(texto: str, propria: int | None = None) -> list[tuple[str, int]]:
    """'20778, 192.168.0.5:20779' -> [('127.0.0.1', 20778), ('192.168.0.5', 20779)].

    Porta sozinha = este PC. Descarta o proprio Paddock (loop infinito)."""
    out = []
    for item in (texto or "").replace(";", ",").split(","):
        item = item.strip()
        if not item:
            continue
        host, _, porta = item.rpartition(":")
        host = host.strip() or "127.0.0.1"
        if not porta.strip().isdigit() or not 1 <= int(porta) <= 65535:
            raise ValueError(f"destino invalido: {item!r} (use porta ou ip:porta)")
        destino = (host, int(porta))
        if propria is not None and destino[1] == propria and \
                host in ("127.0.0.1", "localhost", "0.0.0.0"):
            raise ValueError(f"o repasse nao pode apontar pra porta do proprio "
                             f"Paddock ({propria})")
        if destino not in out:
            out.append(destino)
    return out


def run(port: int = DEFAULT_PORT, host: str = "0.0.0.0", verbose: bool = True,
        repasse: list[tuple[str, int]] | None = None, compartilhar: bool = False):
    """Escuta a telemetria ate reiniciar() ser chamado (ai retorna).

    `repasse`: destinos que recebem uma copia exata de cada pacote, pra outros
    programas (SimHub, CrewChief...) continuarem funcionando com o Paddock na
    porta do jogo.
    """
    repasse = list(repasse or [])
    estado.update(escutando=False, host=host, porta=port, erro=None, dono=None,
                  compartilhada=compartilhar,
                  repasse=[f"{h}:{p}" for h, p in repasse])
    try:
        sock = abrir_socket(host, port, compartilhar)
    except PortaOcupada:
        estado["erro"] = mensagem_porta_ocupada(port, None, compartilhar)
        raise
    _reiniciar.clear()
    out = socket.socket(socket.AF_INET, socket.SOCK_DGRAM) if repasse else None
    estado["escutando"] = True

    conn = db.connect()
    season_id = db.active_season_id(conn)
    print(f"Race Control escutando em {host}:{port}"
          f"{' (porta compartilhada)' if compartilhar else ''}. Ctrl+C para parar.")
    if repasse:
        print("  Repassando cada pacote para: "
              + ", ".join(f"{h}:{p}" for h, p in repasse))
    session: Session | None = None
    last_packet = time.time()

    try:
        while not _reiniciar.is_set():
            try:
                data, _addr = sock.recvfrom(4096)
                last_packet = time.time()
            except socket.timeout:
                # jogo fechou ou voltou pro menu: derruba o placar ao vivo
                if session and time.time() - last_packet > LIVE_TIMEOUT:
                    db.clear_live(conn)
                    session = None
                continue
            except ConnectionResetError:
                continue   # Windows: ICMP "porta inacessivel" de um envio antigo

            # repassa antes de qualquer parse: os outros programas recebem
            # exatamente o que o jogo mandou, ate pacote que a gente nao entende
            for destino in repasse:
                try:
                    out.sendto(data, destino)
                except OSError:
                    estado["repasse_erros"] += 1

            estado["pacotes"] += 1
            estado["ultimo_pacote"] = last_packet

            if len(data) < packets.HEADER_SIZE:
                continue

            try:
                h = packets.parse_header(data)
            except Exception:
                continue

            if estado["formato"] != h.packet_format:
                estado["formato"] = h.packet_format
                estado["formato_ok"] = h.packet_format in packets.LAYOUTS
                if estado["formato_ok"]:
                    print(f"  Telemetria no formato UDP {h.packet_format}.")
                else:
                    print(f"\n  ATENCAO: o jogo esta enviando no formato UDP "
                          f"{h.packet_format}. O Paddock le "
                          + " e ".join(map(str, packets.FORMATOS_SUPORTADOS)) + ".")
                    print("  Os pacotes vao ser ignorados pra nao gravar dado "
                          "errado. No jogo: Configuracoes > Telemetria > "
                          "UDP Format > 2026 (ou 2025).\n")
            if not estado["formato_ok"]:
                continue

            uid = str(h.session_uid)
            if session is None or session.uid != uid:
                session = Session(uid)
                season_id = db.active_season_id(conn)
                print(f"\nNova sessao detectada: {uid}")

            try:
                _handle(conn, session, season_id, h, data, verbose)
            except Exception as exc:  # um pacote torto nao pode derrubar a captura
                print(f"  erro no pacote {h.packet_id}: {exc}", file=sys.stderr)
    finally:
        estado["escutando"] = False
        sock.close()
        if out:
            out.close()
        conn.close()


def _handle(conn, session: Session, season_id: int, h, data: bytes, verbose: bool):
    pid = h.packet_id

    if pid == packets.PKT_SESSION:
        s = packets.parse_session(data)
        session.track_id = s.track_id
        session.track_length = s.track_length
        session.weather = s.weather
        session.temps = (s.track_temp, s.air_temp)
        session.forecasts = [
            {"minutos": f.time_offset, "clima": narrator.descrever_clima(f.weather),
             "chuva": f.rain_chance, "pista_c": f.track_temp, "ar_c": f.air_temp}
            for f in s.forecasts[:6]
        ]
        if session.track_id_visto != s.track_id:
            session.track_id_visto = s.track_id
            game_grid.observar_pista(conn, s.track_id)
        session.track = game_grid.nome_pista(conn, s.track_id)
        if s.weekend:
            session.weekend = s.weekend
        session.label = ap.rotulo_sessao(s.session_type, session.weekend)
        session.categoria = ap.categoria(s.session_type, session.weekend)
        session.total_laps = s.total_laps
        session.session_type = s.session_type
        session.pit_ideal_lap = s.pit_ideal_lap
        session.pit_latest_lap = s.pit_latest_lap
        session.ai_difficulty = s.ai_difficulty
        db.upsert_session(conn, session.uid, season_id, s.track_id,
                          session.track, s.session_type, session.label,
                          s.total_laps, s.weather, session.weekend)
        if session.saved_ai_difficulty != s.ai_difficulty:
            db.set_ai_difficulty(conn, session.uid, s.ai_difficulty)
            session.saved_ai_difficulty = s.ai_difficulty
        if session.saved_player_idx != h.player_car_index:
            db.set_player_idx(conn, session.uid, h.player_car_index)
            session.saved_player_idx = h.player_car_index
        if not session.header_written:
            session.header_written = True
            if verbose:
                print(f"  {session.label} em {session.track} - {s.total_laps} voltas")

    elif pid == packets.PKT_PARTICIPANTS:
        parts = packets.parse_participants(data)
        assinatura = tuple((p.team_id, p.driver_id, p.name) for p in parts)
        if session.grid_assinatura != assinatura:
            session.grid_assinatura = assinatura
            game_grid.observar_participantes(conn, session.uid, parts)
        nomes_equipe: dict[int, str] = {}
        rows = []
        for p in parts:
            name = _driver_display_name(p)
            if p.team_id not in nomes_equipe:
                nomes_equipe[p.team_id] = game_grid.nome_equipe(conn, p.team_id)
            team = nomes_equipe[p.team_id]
            session.drivers[p.vehicle_idx] = name
            session.teams[p.vehicle_idx] = team
            session.numbers[p.vehicle_idx] = p.race_number
            rows.append((session.uid, p.vehicle_idx, name, p.team_id, team,
                         p.race_number, int(p.ai_controlled)))
        db.upsert_drivers(conn, session.uid, rows)

    elif pid == packets.PKT_LAP_DATA:
        session.lap_data = packets.parse_lap_data(data)
        session.player_idx = h.player_car_index
        eu = session.lap_data[h.player_car_index]
        volta_anterior = session.current_lap
        session.current_lap = eu.current_lap
        session.lap_distance = eu.lap_distance
        if volta_anterior and eu.current_lap and eu.current_lap != volta_anterior:
            _fim_de_volta(session, eu.current_lap - 1)
            if eu.current_lap > volta_anterior:     # flashback volta o contador
                _gravar_condicoes(conn, session, eu.current_lap - 1)
        for ld in session.lap_data:
            if ld.last_lap_ms and ld.result_status not in (0, 1):
                atual = session.best_lap.get(ld.vehicle_idx)
                if atual is None or ld.last_lap_ms < atual:
                    session.best_lap[ld.vehicle_idx] = ld.last_lap_ms
        _maybe_write_live(conn, session)

    elif pid == packets.PKT_CAR_STATUS:
        for cs in packets.parse_car_status(data):
            session.tyres[cs.vehicle_idx] = (cs.visual_tyre, cs.tyre_age_laps)
            session.fuel_kg[cs.vehicle_idx] = cs.fuel_in_tank
            session.status[cs.vehicle_idx] = {
                "combustivel_voltas": round(cs.fuel_remaining_laps, 1),
                "bateria_pct": round(cs.ers_pct),
                "drs_liberado": cs.drs_allowed,
                "bandeira": cs.fia_flag,
            }

    elif pid == packets.PKT_SESSION_HISTORY:
        hist = packets.parse_session_history(data)
        if hist.laps:
            db.upsert_laps(conn, session.uid, [
                (session.uid, hist.vehicle_idx, l.lap, l.lap_time_ms,
                 l.sector1_ms, l.sector2_ms, l.sector3_ms, int(l.valid))
                for l in hist.laps
            ])
        if hist.stints:
            db.replace_stints(conn, session.uid, hist.vehicle_idx, [
                (session.uid, hist.vehicle_idx, s.stint_num, s.end_lap,
                 s.visual_tyre) for s in hist.stints
            ])

    elif pid == packets.PKT_LAP_POSITIONS:
        lap_start, grid = packets.parse_lap_positions(data)
        rows = []
        for offset, row in enumerate(grid):
            lap = lap_start + offset + 1
            for idx, pos in enumerate(row):
                if pos:  # 0 = sem registro naquela volta
                    rows.append((session.uid, lap, idx, pos))
        if rows:
            db.upsert_lap_positions(conn, session.uid, rows)

    elif pid == packets.PKT_CAR_DAMAGE:
        _handle_damage(conn, session, h, data, verbose)

    elif pid == packets.PKT_MOTION:
        session.positions_xz = packets.parse_motion_xz(data)
        _learn_track_map(conn, session, h.player_car_index)

    elif pid == packets.PKT_EVENT:
        code, details = packets.parse_event(data)
        if code == "BUTN":
            _botoes(session, details.get("buttons", 0))
            return
        if code == "SCAR":
            session.safety_car = details.get("sc_type", 0) \
                if details.get("event_type") == 0 else 0
        if code in ("COLL", "DTSV", "SGSV", "TMPT"):
            session.evento_voz_seq += 1
            session.evento_voz = {
                "seq": session.evento_voz_seq,
                "tipo": {"COLL": "colisao", "DTSV": "penalidade_cumprida",
                         "SGSV": "penalidade_cumprida",
                         "TMPT": "companheiro_pit"}[code],
                "carro1": details.get("vehicle1_idx", details.get("vehicle_idx")),
                "carro2": details.get("vehicle2_idx"),
            }
        elif code == "PENA" and details.get("vehicle_idx") == session.player_idx:
            # so anuncia punicoes que tem uma fala especifica; o resto (grid,
            # advertencia etc.) continua so no boletim, sem radio.
            tipo_pena = {0: "punicao_drive_through", 1: "punicao_stop_go",
                         4: "punicao_tempo", 6: "desqualificado"}.get(
                details.get("penalty_type"))
            if details.get("penalty_type") in (10, 11, 12, 13, 14, 15):
                tipo_pena = "volta_anulada"
            if tipo_pena:
                session.evento_voz_seq += 1
                session.evento_voz = {
                    "seq": session.evento_voz_seq,
                    "tipo": tipo_pena,
                    "carro1": details.get("vehicle_idx"),
                    "carro2": details.get("other_vehicle_idx"),
                }
        story = narrator.narrate(code, details, session.drivers, session.current_lap)
        if story:
            headline, body, severity = story
            db.insert_event(conn, session.uid, h.session_time,
                            session.current_lap, code, headline, body,
                            severity, details)
            if verbose:
                print(f"  [{code}] {headline}")
        if code == "SEND":
            # SEND sai tambem no restart. Quem conclui a sessao e a
            # classificacao final (bandeirada ou abandono de verdade)
            db.clear_live(conn)

    elif pid == packets.PKT_FINAL_CLASSIFICATION:
        if session.results_written:
            return  # o jogo reenvia a cada 5s na tela de resultados
        entries = packets.parse_final_classification(data)

        # os nomes vem da memoria, mas se ela estiver vazia (a sessao pode ter
        # trocado de uid entre a corrida e a tela de resultado) buscamos no
        # banco, que e a fonte confiavel. So cai no "Carro #N" se nem la houver.
        nomes = dict(session.drivers)
        equipes = dict(session.teams)
        if not nomes:
            for r in conn.execute(
                    "SELECT vehicle_idx, name, team_name FROM drivers "
                    "WHERE session_uid = ?", (session.uid,)):
                nomes[r["vehicle_idx"]] = r["name"]
                equipes[r["vehicle_idx"]] = r["team_name"]

        rows = [
            (session.uid, e.vehicle_idx, e.position,
             nomes.get(e.vehicle_idx, f"Carro #{e.vehicle_idx}"),
             equipes.get(e.vehicle_idx, "-"),
             e.grid_position, e.num_laps, e.points, e.num_pit_stops,
             e.best_lap_ms, e.total_race_time, e.penalties_time,
             e.num_penalties, ap.RESULT_STATUS.get(e.result_status, "-"))
            for e in entries if e.result_status not in (0, 1)
        ]
        if rows:
            db.replace_results(conn, session.uid, rows)
            db.finish_session(conn, session.uid)
            db.clear_live(conn)
            session.results_written = True
            # na ultima volta o contador do jogo nao vira
            eu = next((e for e in entries if e.vehicle_idx == h.player_car_index), None)
            if eu and session.current_lap and eu.num_laps > session.condicoes_ate:
                session.player_idx = h.player_car_index
                _gravar_condicoes(conn, session, eu.num_laps)
            if verbose:
                print(f"  Resultado final gravado ({len(rows)} carros)")


def _botoes(session: Session, estado: int):
    """Registra as UDP Actions que acabaram de ser apertadas (borda de subida)."""
    novas = packets.udp_actions(estado) - packets.udp_actions(session.buttons)
    session.buttons = estado
    for acao in sorted(novas):
        buttons.registrar(acao)


def _fim_de_volta(session: Session, volta: int):
    """Jogador cruzou a linha: anota desgaste e combustivel dessa volta."""
    idx = session.player_idx
    dano = session.damage.get(idx, {})
    composto, idade = session.tyres.get(idx, (None, None))
    session.engineer.fim_de_volta(
        volta, dano.get("pneu_max_real"), session.fuel_kg.get(idx),
        composto, idade)


def _gravar_condicoes(conn, session: Session, volta: int):
    """Clima, pneu, combustivel e dano do jogador no fim da volta. O que o jogo
    ainda nao mandou fica nulo."""
    idx = session.player_idx
    dano = session.damage.get(idx, {})
    composto, idade = session.tyres.get(idx, (None, None))
    db.upsert_condicoes(conn, (
        session.uid, volta, session.weather if session.weather >= 0 else None,
        *session.temps, session.safety_car, composto, idade,
        dano.get("pneu_max_real"), session.fuel_kg.get(idx),
        dano.get("front_wing"), dano.get("rear_wing"), dano.get("floor"),
        dano.get("gearbox"), dano.get("engine")))
    session.condicoes_ate = volta


def _engenheiro(session: Session) -> dict:
    idx = session.player_idx
    dano = session.damage.get(idx, {})
    progresso = (session.lap_distance / session.track_length
                 if session.track_length and session.lap_distance > 0 else 0.0)
    return session.engineer.snapshot(
        volta_atual=session.current_lap,
        total_voltas=session.total_laps,
        progresso_volta=progresso,
        desgaste_agora=dano.get("pneu_max_real"),
        combustivel_agora=session.fuel_kg.get(idx),
        mfd_voltas=session.status.get(idx, {}).get("combustivel_voltas"),
        pit_ideal=session.pit_ideal_lap,
        pit_limite=session.pit_latest_lap,
        corrida=session.categoria in ("corrida", "sprint"),
    )


def _handle_damage(conn, session: Session, h, data: bytes, verbose: bool):
    """Guarda o dano de cada carro e publica quando cruza um limiar."""
    for d in packets.parse_car_damage(data):
        idx = d.vehicle_idx
        if idx not in session.drivers:
            continue
        asa_dianteira = max(d.front_left_wing, d.front_right_wing)
        estado = {
            "front_wing": asa_dianteira, "rear_wing": d.rear_wing,
            "floor": d.floor, "diffuser": d.diffuser, "sidepod": d.sidepod,
            "gearbox": d.gearbox, "engine": d.engine,
            "pneu_max": round(max(d.tyre_wear)),
            "pneu_max_real": max(d.tyre_wear),
            "drs_fault": d.drs_fault, "ers_fault": d.ers_fault,
        }
        session.damage[idx] = estado
        nome = session.drivers[idx]

        for campo, limiar, _sev, _m, _c in narrator.DANOS:
            if estado.get(campo, 0) >= limiar:
                chave = (idx, campo, limiar)
                if chave not in session.damage_seen:
                    session.damage_seen.add(chave)
                    _publicar_dano(conn, session, h, nome, campo, limiar, verbose)

        for campo, _sev, _m, _c in narrator.FALHAS:
            if getattr(d, campo):
                chave = (idx, campo, 0)
                if chave not in session.damage_seen:
                    session.damage_seen.add(chave)
                    _publicar_dano(conn, session, h, nome, campo, 0, verbose)


def _publicar_dano(conn, session, h, nome, campo, limiar, verbose):
    manchete, corpo, sev = narrator.narrate_damage(
        nome, campo, limiar, session.current_lap)
    db.insert_event(conn, session.uid, h.session_time, session.current_lap,
                    "DMGE", manchete, corpo, sev,
                    {"campo": campo, "limiar": limiar})
    if verbose:
        print(f"  [DMGE] {manchete}")


def _learn_track_map(conn, session: Session, player_idx: int):
    """Desenha o tracado seguindo o carro do jogador por uma volta inteira.

    Duas travas antes de salvar:

    1. O comprimento do tracado tem que bater com o comprimento oficial da
       pista, que o proprio jogo informa. Isso descarta volta com rodada,
       flashback ou saida de pista, que gerariam um desenho torto.
    2. Se ja existe mapa mas ele tem poucos pontos (mapa velho, de baixa
       resolucao, ou o do simulador), o novo substitui.
    """
    if session.map_done or session.track_id < 0:
        return
    if not session.positions_xz or session.current_lap is None:
        return

    guardado = db.get_track_map(conn, session.track_id)
    if guardado and len(guardado) >= 200:
        session.map_done = True   # ja tem um mapa bom, nao mexe
        return

    if session.map_lap is None:
        session.map_lap = session.current_lap
        session.map_samples = []

    if session.current_lap == session.map_lap:
        x, z = session.positions_xz[player_idx]
        if x or z:
            if not session.map_samples:
                session.map_samples.append((x, z))
            else:
                lx, lz = session.map_samples[-1]
                if (x - lx) ** 2 + (z - lz) ** 2 > 49:  # 7 metros
                    session.map_samples.append((x, z))
        return

    if session.current_lap <= session.map_lap:
        return

    # a volta acabou: valida e decide
    pontos = session.map_samples
    session.map_lap = session.current_lap
    session.map_samples = []

    if len(pontos) < 120:
        return  # volta curta demais ou telemetria falhando, tenta na proxima

    comprimento = sum(
        ((pontos[i][0] - pontos[i-1][0]) ** 2 +
         (pontos[i][1] - pontos[i-1][1]) ** 2) ** 0.5
        for i in range(1, len(pontos)))

    if session.track_length:
        razao = comprimento / session.track_length
        if not 0.85 <= razao <= 1.25:
            print(f"  Tracado descartado: {comprimento:.0f}m contra "
                  f"{session.track_length}m oficiais. Tentando na proxima volta.")
            return

    if guardado and len(guardado) >= len(pontos):
        session.map_done = True
        return

    db.save_track_map(conn, session.track_id, session.track,
                      [[round(x, 1), round(z, 1)] for x, z in pontos])
    session.map_done = True
    acao = "redesenhado" if guardado else "aprendido"
    print(f"  Mapa de {session.track} {acao} ({len(pontos)} pontos, "
          f"{comprimento:.0f}m)")


def _maybe_write_live(conn, session: Session):
    """Grava o retrato da corrida, no maximo uma vez por segundo."""
    now = time.time()
    if now - session.last_live_write < LIVE_INTERVAL:
        return
    session.last_live_write = now

    torre = []
    for ld in session.lap_data:
        if ld.result_status in (0, 1) or not ld.car_position:
            continue
        composto, idade = session.tyres.get(ld.vehicle_idx, (0, 0))
        dano = session.damage.get(ld.vehicle_idx, {})
        status = session.status.get(ld.vehicle_idx, {})
        torre.append({
            "dano_asa": dano.get("front_wing", 0),
            "dano_traseira": dano.get("rear_wing", 0),
            "dano_piso": dano.get("floor", 0),
            "dano_cambio": dano.get("gearbox", 0),
            "dano_motor": dano.get("engine", 0),
            "drs_falha": bool(dano.get("drs_fault", 0)),
            "ers_falha": bool(dano.get("ers_fault", 0)),
            "pneu_desgaste": dano.get("pneu_max", 0),
            "combustivel_voltas": status.get("combustivel_voltas"),
            "bateria_pct": status.get("bateria_pct"),
            "drs_liberado": status.get("drs_liberado", False),
            "bandeira": status.get("bandeira", 0),
            "melhor_volta_ms": session.best_lap.get(ld.vehicle_idx, 0),
            "pos": ld.car_position,
            "grid_pos": ld.grid_position,
            "idx": ld.vehicle_idx,
            "piloto": session.drivers.get(ld.vehicle_idx, f"Carro #{ld.vehicle_idx}"),
            "equipe": session.teams.get(ld.vehicle_idx, "-"),
            "numero": session.numbers.get(ld.vehicle_idx),
            "volta": ld.current_lap,
            "ultima_volta_ms": ld.last_lap_ms,
            "gap_lider_ms": ld.delta_leader_ms,
            "gap_frente_ms": ld.delta_front_ms,
            "pit": ld.pit_status,
            "paradas": ld.num_pit_stops,
            "punicao_s": ld.penalties_sec,
            "pneu": ap.TYRE_VISUAL.get(composto, "-"),
            "pneu_voltas": idade,
            "status": ap.RESULT_STATUS.get(ld.result_status, "-"),
        })
    cat = session.categoria
    if cat == "quali":
        # no quali, quem nao marcou volta vai pro fim
        torre.sort(key=lambda c: c["melhor_volta_ms"] or 10**9)
        for i, c in enumerate(torre, start=1):
            c["pos_quali"] = i
    else:
        torre.sort(key=lambda c: c["pos"])

    mapa = []
    if session.positions_xz:
        for c in torre:
            x, z = session.positions_xz[c["idx"]]
            if x or z:
                mapa.append({"idx": c["idx"], "pos": c["pos"], "x": round(x, 1),
                             "z": round(z, 1), "equipe": c["equipe"],
                             "piloto": c["piloto"]})

    db.write_live(conn, {
        "session_uid": session.uid,
        "track_id": session.track_id,
        "pista": session.track,
        "sessao": session.label,
        "categoria": session.categoria,
        "player_idx": session.player_idx,
        "volta": session.current_lap,
        "total_voltas": session.total_laps,
        "safety_car": (ap.SAFETY_CAR_TYPES.get(session.safety_car, "")
                       if session.safety_car else ""),
        "clima_atual": session.weather,
        "previsao": session.forecasts,
        "evento_voz": session.evento_voz,
        "dificuldade_ia": session.ai_difficulty,
        "engenheiro": _engenheiro(session),
        "torre": torre,
        "mapa": mapa,
    })


def main():
    parser = argparse.ArgumentParser(description="Captura UDP do Race Control")
    parser.add_argument("--port", type=int, default=DEFAULT_PORT)
    parser.add_argument("--host", default="0.0.0.0")
    parser.add_argument("--quiet", action="store_true")
    parser.add_argument("--repassar", default="",
                        help="copia cada pacote pra outras portas, ex.: 20778,20779 "
                             "ou 192.168.0.5:20777")
    parser.add_argument("--compartilhar", action="store_true",
                        help="divide a porta com outros programas (ligue o UDP "
                             "Broadcast no jogo)")
    args = parser.parse_args()
    try:
        run(port=args.port, host=args.host, verbose=not args.quiet,
            repasse=parse_destinos(args.repassar, args.port),
            compartilhar=args.compartilhar)
    except PortaOcupada:
        print("\nERRO: " + mensagem_porta_ocupada(args.port, None, args.compartilhar))
        sys.exit(1)
    except KeyboardInterrupt:
        print("\nCaptura encerrada.")


if __name__ == "__main__":
    main()
