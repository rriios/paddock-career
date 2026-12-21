"""Parser dos pacotes UDP do F1 25: formato 2025 e formato 2026.

O F1 25 com o 2026 Season Pack manda o formato 2026 por padrao (o menu
"UDP Format" ainda deixa escolher 2025 ou 2024). As diferencas que importam
pra gente, conferidas no PDF oficial "Data Output from F1 25 2026 Season Pack":

- 24 carros por pacote em vez de 22 (Lap Data, Motion, Status, Damage,
  Classification, Lap Positions);
- Participants: driverId, networkId e teamId viraram uint16 (60 bytes/carro);
- Motion: as tres forcas G viraram int16 (54 bytes/carro);
- Car Status: novo float m_ersHarvestedLimitPerLap (59 bytes/carro);
- Event COLL ganhou um byte de severidade.

Session, Lap Data (por carro), Car Damage, Final Classification e Session
History tem o mesmo layout por carro nos dois formatos. Cada parser descobre o
formato sozinho pelos dois primeiros bytes do pacote.

So parseia o que o Race Control usa: header, Session, Lap Data, Event,
Participants e Final Classification. Os outros pacotes sao ignorados de
proposito - motion e telemetria nao viram noticia.

Todos os valores sao little endian e os structs vem empacotados sem padding,
por isso todo format string comeca com '<'.
"""

import struct
from dataclasses import dataclass, field

MAX_CARS = 22   # formato 2025; use layout(data).max_cars para o pacote real

# --- IDs de pacote ---
PKT_MOTION = 0
PKT_SESSION = 1
PKT_LAP_DATA = 2
PKT_EVENT = 3
PKT_PARTICIPANTS = 4
PKT_CAR_STATUS = 7
PKT_FINAL_CLASSIFICATION = 8
PKT_CAR_DAMAGE = 10
PKT_SESSION_HISTORY = 11
PKT_LAP_POSITIONS = 15

_HEADER_FMT = "<HBBBBBQfIIBB"
HEADER_SIZE = struct.calcsize(_HEADER_FMT)  # 29


@dataclass
class Header:
    packet_format: int
    game_year: int
    game_major: int
    game_minor: int
    packet_version: int
    packet_id: int
    session_uid: int
    session_time: float
    frame_id: int
    overall_frame_id: int
    player_car_index: int
    secondary_player_car_index: int


def parse_header(data: bytes) -> Header:
    return Header(*struct.unpack_from(_HEADER_FMT, data, 0))


# ----------------------------------------------------------------- Layouts

@dataclass(frozen=True)
class Layout:
    formato: int
    max_cars: int
    participant_fmt: str
    motion_fmt: str
    carstatus_fmt: str


LAYOUTS = {
    2025: Layout(2025, 22,
                 "<BBBBBBB32sBBHBB12s",          # 57 bytes
                 "<6f6h6f",                      # 60 bytes
                 "<BBBBBfffHHBBHBBBbfffBfffB"),  # 55 bytes
    2026: Layout(2026, 24,
                 "<BHHHBBB32sBBHBB12s",          # 60: ids em uint16
                 "<6f6h3h3f",                    # 54: forca G em int16
                 "<BBBBBfffHHBBHBBBbfffBffffB"), # 59: + limite de recarga
}
FORMATOS_SUPORTADOS = tuple(sorted(LAYOUTS))


def packet_format(data: bytes) -> int:
    return struct.unpack_from("<H", data, 0)[0]


def layout(data: bytes) -> Layout:
    """Layout do pacote. Formato desconhecido cai no 2025 (o listener ja
    descarta esses pacotes antes; isso so protege quem chama direto)."""
    return LAYOUTS.get(packet_format(data), LAYOUTS[2025])


def _num_carros(data: bytes, lay: Layout, tamanho: int, extra: int = 0) -> int:
    """Quantos carros cabem no pacote: o maximo do formato, limitado pelo
    tamanho real recebido (pacote truncado nao derruba o parser)."""
    return max(0, min(lay.max_cars, (len(data) - HEADER_SIZE - extra) // tamanho))


# ---------------------------------------------------------------- Session

_SESSION_FMT = "<BbbBHBbB"  # weather, trackTemp, airTemp, totalLaps,
                            # trackLength, sessionType, trackId, formula

# offsets dentro do pacote de sessao, contados depois do header
_OFF_NUM_FORECASTS = 126
_OFF_FORECASTS = 127
_FORECAST_FMT = "<BBBbbbbB"
FORECAST_SIZE = struct.calcsize(_FORECAST_FMT)  # 8
# depois das 64 amostras de previsao: forecastAccuracy, aiDifficulty, tres
# uint32 de link de save e entao a janela de pit que o jogo sugere ao jogador
_OFF_AI_DIFFICULTY = _OFF_FORECASTS + 64 * FORECAST_SIZE + 1   # 640
_OFF_PIT_WINDOW = _OFF_AI_DIFFICULTY + 1 + 12                  # 653
# depois da janela de pit vem 47 bytes de assistencias e regras (igual nos
# formatos 2025 e 2026), m_numSessionsInWeekend e m_weekendStructure[12]:
# 703 + 1 + 12 + 2 floats de setor = 724 bytes, o pacote 2025 inteiro (753
# com o header)
_OFF_NUM_SESSIONS_WEEKEND = 703
_OFF_WEEKEND_STRUCTURE = 704


@dataclass
class Forecast:
    time_offset: int      # minutos a frente
    weather: int
    track_temp: int
    air_temp: int
    rain_chance: int      # 0-100


@dataclass
class SessionInfo:
    weather: int
    track_temp: int
    air_temp: int
    total_laps: int
    track_length: int
    session_type: int
    track_id: int
    formula: int
    forecasts: list = field(default_factory=list)
    ai_difficulty: int = 0
    pit_ideal_lap: int = 0       # 0 = o jogo nao informou
    pit_latest_lap: int = 0
    pit_rejoin_pos: int = 0
    # tipos de sessao do fim de semana, em ordem (vazio = o jogo nao mandou)
    weekend: list = field(default_factory=list)


def parse_session(data: bytes) -> SessionInfo:
    info = SessionInfo(*struct.unpack_from(_SESSION_FMT, data, HEADER_SIZE))

    if len(data) >= HEADER_SIZE + _OFF_PIT_WINDOW + 3:
        info.ai_difficulty = data[HEADER_SIZE + _OFF_AI_DIFFICULTY]
        (info.pit_ideal_lap, info.pit_latest_lap,
         info.pit_rejoin_pos) = struct.unpack_from("<BBB", data,
                                                   HEADER_SIZE + _OFF_PIT_WINDOW)

    if len(data) >= HEADER_SIZE + _OFF_WEEKEND_STRUCTURE + 12:
        n = data[HEADER_SIZE + _OFF_NUM_SESSIONS_WEEKEND]
        base_fds = HEADER_SIZE + _OFF_WEEKEND_STRUCTURE
        info.weekend = [t for t in data[base_fds:base_fds + min(n, 12)] if t]

    # a previsao fica bem depois das marshal zones; pacote curto = ignora
    base = HEADER_SIZE + _OFF_NUM_FORECASTS
    if len(data) < base + 1:
        return info
    num = struct.unpack_from("<B", data, base)[0]
    start = HEADER_SIZE + _OFF_FORECASTS
    vistos = set()
    for i in range(min(num, 64)):
        off = start + i * FORECAST_SIZE
        if off + FORECAST_SIZE > len(data):
            break
        (_stype, minutos, clima, ptemp, _pdelta,
         atemp, _adelta, chuva) = struct.unpack_from(_FORECAST_FMT, data, off)
        if minutos in vistos:
            continue  # o jogo repete a amostra pra cada tipo de sessao
        vistos.add(minutos)
        info.forecasts.append(Forecast(minutos, clima, ptemp, atemp, chuva))
    info.forecasts.sort(key=lambda f: f.time_offset)
    return info


# ----------------------------------------------------------- Participants

_PARTICIPANT_FMT = "<BBBBBBB32sBBHBB12s"
PARTICIPANT_SIZE = struct.calcsize(_PARTICIPANT_FMT)  # 57


@dataclass
class Participant:
    vehicle_idx: int
    ai_controlled: bool
    driver_id: int
    team_id: int
    race_number: int
    nationality: int
    name: str
    cores: list = field(default_factory=list)   # pintura: ate 4 (r, g, b)


def parse_participants(data: bytes) -> list[Participant]:
    lay = layout(data)
    fmt = lay.participant_fmt
    tamanho = struct.calcsize(fmt)
    num_active = struct.unpack_from("<B", data, HEADER_SIZE)[0]
    out = []
    offset = HEADER_SIZE + 1
    for idx in range(min(num_active, _num_carros(data, lay, tamanho, 1))):
        (ai, driver_id, _net_id, team_id, _my_team, race_num, nationality,
         raw_name, _telem, _names, _tech, _plat, _ncol, _colours) = \
            struct.unpack_from(fmt, data, offset)
        name = raw_name.split(b"\x00")[0].decode("utf-8", errors="replace")
        cores = [tuple(_colours[i * 3:i * 3 + 3]) for i in range(min(_ncol, 4))]
        out.append(Participant(
            vehicle_idx=idx,
            ai_controlled=bool(ai),
            driver_id=driver_id,
            team_id=team_id,
            race_number=race_num,
            nationality=nationality,
            name=name,
            cores=cores,
        ))
        offset += tamanho
    return out


# --------------------------------------------------------------- Lap Data

_LAPDATA_FMT = "<IIHBHBHBHBfffBBBBBBBBBBBBBBBHHBfB"
LAPDATA_SIZE = struct.calcsize(_LAPDATA_FMT)  # 57


@dataclass
class LapData:
    vehicle_idx: int
    last_lap_ms: int
    current_lap_ms: int
    lap_distance: float          # metros desde a linha (negativo antes dela)
    delta_front_ms: int
    delta_leader_ms: int
    car_position: int
    current_lap: int
    pit_status: int
    num_pit_stops: int
    lap_invalid: int
    penalties_sec: int
    warnings: int
    grid_position: int
    driver_status: int
    result_status: int


def parse_lap_data(data: bytes) -> list[LapData]:
    out = []
    offset = HEADER_SIZE
    for idx in range(_num_carros(data, layout(data), LAPDATA_SIZE)):
        f = struct.unpack_from(_LAPDATA_FMT, data, offset)
        out.append(LapData(
            vehicle_idx=idx,
            last_lap_ms=f[0],
            current_lap_ms=f[1],
            lap_distance=f[10],
            # gap vem partido em minutos + milissegundos, junta os dois
            delta_front_ms=f[6] + f[7] * 60_000,
            delta_leader_ms=f[8] + f[9] * 60_000,
            car_position=f[13],
            current_lap=f[14],
            pit_status=f[15],
            num_pit_stops=f[16],
            lap_invalid=f[18],
            penalties_sec=f[19],
            warnings=f[20],
            grid_position=f[24],
            driver_status=f[25],
            result_status=f[26],
        ))
        offset += LAPDATA_SIZE
    return out


# ----------------------------------------------------------- Car Status

_CARSTATUS_FMT = "<BBBBBfffHHBBHBBBbfffBfffB"
CARSTATUS_SIZE = struct.calcsize(_CARSTATUS_FMT)  # 55


ERS_MAX_JOULES = 4_000_000.0  # capacidade da bateria do F1 25, em joules


@dataclass
class CarStatus:
    vehicle_idx: int
    fuel_in_tank: float           # kg
    fuel_remaining_laps: float    # valor do MFD do jogo
    drs_allowed: bool
    visual_tyre: int
    tyre_age_laps: int
    fia_flag: int
    ers_store_energy: float

    @property
    def ers_pct(self) -> float:
        return max(0.0, min(100.0, self.ers_store_energy / ERS_MAX_JOULES * 100))


def parse_car_status(data: bytes) -> list[CarStatus]:
    lay = layout(data)
    tamanho = struct.calcsize(lay.carstatus_fmt)
    out = []
    offset = HEADER_SIZE
    for idx in range(_num_carros(data, lay, tamanho)):
        # os campos que usamos ficam antes do float novo do 2026: mesmos indices
        f = struct.unpack_from(lay.carstatus_fmt, data, offset)
        out.append(CarStatus(
            vehicle_idx=idx,
            fuel_in_tank=f[5],
            fuel_remaining_laps=f[7],
            drs_allowed=bool(f[11]),
            visual_tyre=f[14],
            tyre_age_laps=f[15],
            fia_flag=f[16],
            ers_store_energy=f[19],
        ))
        offset += tamanho
    return out


# ------------------------------------------------------- Session History

_LAPHISTORY_FMT = "<IHBHBHBB"
LAPHISTORY_SIZE = struct.calcsize(_LAPHISTORY_FMT)  # 14
_STINT_FMT = "<BBB"
STINT_SIZE = struct.calcsize(_STINT_FMT)  # 3


@dataclass
class LapHistory:
    lap: int
    lap_time_ms: int
    sector1_ms: int
    sector2_ms: int
    sector3_ms: int
    valid: bool


@dataclass
class Stint:
    stint_num: int
    end_lap: int
    visual_tyre: int


@dataclass
class SessionHistory:
    vehicle_idx: int
    best_lap_num: int
    laps: list[LapHistory]
    stints: list[Stint]


def parse_session_history(data: bytes) -> SessionHistory:
    """Historico de um carro so - o jogo cicla entre os carros."""
    (car_idx, num_laps, num_stints, best_lap_num,
     _bs1, _bs2, _bs3) = struct.unpack_from("<BBBBBBB", data, HEADER_SIZE)

    offset = HEADER_SIZE + 7
    laps = []
    for i in range(min(num_laps, 100)):
        (lap_ms, s1ms, s1min, s2ms, s2min, s3ms, s3min, flags) = \
            struct.unpack_from(_LAPHISTORY_FMT, data, offset + i * LAPHISTORY_SIZE)
        if lap_ms:  # volta em andamento vem zerada, nao serve
            laps.append(LapHistory(
                lap=i + 1,
                lap_time_ms=lap_ms,
                sector1_ms=s1ms + s1min * 60_000,
                sector2_ms=s2ms + s2min * 60_000,
                sector3_ms=s3ms + s3min * 60_000,
                valid=bool(flags & 0x01),
            ))

    offset += 100 * LAPHISTORY_SIZE
    stints = []
    for i in range(min(num_stints, 8)):
        end_lap, _actual, visual = \
            struct.unpack_from(_STINT_FMT, data, offset + i * STINT_SIZE)
        stints.append(Stint(stint_num=i + 1, end_lap=end_lap, visual_tyre=visual))

    return SessionHistory(car_idx, best_lap_num, laps, stints)


# -------------------------------------------------------- Lap Positions

def parse_lap_positions(data: bytes) -> tuple[int, list[list[int]]]:
    """Retorna (volta_inicial, grade[volta][carro]) com a posicao de cada carro.

    O jogo manda no maximo 50 voltas por pacote; corridas mais longas vem
    em dois pacotes com lap_start diferente.
    """
    carros = layout(data).max_cars
    num_laps, lap_start = struct.unpack_from("<BB", data, HEADER_SIZE)
    offset = HEADER_SIZE + 2
    grid = []
    for lap in range(min(num_laps, 50, (len(data) - offset) // carros)):
        row = list(struct.unpack_from(f"<{carros}B", data,
                                      offset + lap * carros))
        grid.append(row)
    return lap_start, grid


# ------------------------------------------------------ Final Classification

_CLASSIFICATION_FMT = "<BBBBBBBIdBBB8s8s8s"
CLASSIFICATION_SIZE = struct.calcsize(_CLASSIFICATION_FMT)  # 46


@dataclass
class ClassificationEntry:
    vehicle_idx: int
    position: int
    num_laps: int
    grid_position: int
    points: int
    num_pit_stops: int
    result_status: int
    result_reason: int
    best_lap_ms: int
    total_race_time: float
    penalties_time: int
    num_penalties: int
    tyre_stints: list[int] = field(default_factory=list)


def parse_final_classification(data: bytes) -> list[ClassificationEntry]:
    num_cars = struct.unpack_from("<B", data, HEADER_SIZE)[0]
    out = []
    offset = HEADER_SIZE + 1
    for idx in range(min(num_cars, _num_carros(data, layout(data),
                                               CLASSIFICATION_SIZE, 1))):
        (pos, laps, grid, points, pits, status, reason, best_lap,
         total_time, pen_time, num_pen, num_stints,
         _actual, visual, _end_laps) = \
            struct.unpack_from(_CLASSIFICATION_FMT, data, offset)
        out.append(ClassificationEntry(
            vehicle_idx=idx,
            position=pos,
            num_laps=laps,
            grid_position=grid,
            points=points,
            num_pit_stops=pits,
            result_status=status,
            result_reason=reason,
            best_lap_ms=best_lap,
            total_race_time=total_time,
            penalties_time=pen_time,
            num_penalties=num_pen,
            tyre_stints=list(visual[:num_stints]),
        ))
        offset += CLASSIFICATION_SIZE
    return out


# ------------------------------------------------------------------ Event

def parse_event(data: bytes) -> tuple[str, dict]:
    """Retorna (codigo, detalhes). Codigos: FTLP, RTMT, PENA, OVTK, COLL..."""
    code = data[HEADER_SIZE:HEADER_SIZE + 4].decode("ascii", errors="replace")
    off = HEADER_SIZE + 4
    d: dict = {}

    if code == "FTLP":
        d["vehicle_idx"], d["lap_time"] = struct.unpack_from("<Bf", data, off)
    elif code == "RTMT":
        d["vehicle_idx"], d["reason"] = struct.unpack_from("<BB", data, off)
    elif code == "DRSD":
        d["reason"] = struct.unpack_from("<B", data, off)[0]
    elif code == "TMPT":
        d["vehicle_idx"] = struct.unpack_from("<B", data, off)[0]
    elif code == "RCWN":
        d["vehicle_idx"] = struct.unpack_from("<B", data, off)[0]
    elif code == "PENA":
        (d["penalty_type"], d["infringement_type"], d["vehicle_idx"],
         d["other_vehicle_idx"], d["time"], d["lap_num"],
         d["places_gained"]) = struct.unpack_from("<BBBBBBB", data, off)
    elif code == "SPTP":
        (d["vehicle_idx"], d["speed"], d["is_session_fastest"],
         d["is_driver_fastest"], d["fastest_vehicle_idx"],
         d["fastest_speed"]) = struct.unpack_from("<BfBBBf", data, off)
    elif code == "STLG":
        d["num_lights"] = struct.unpack_from("<B", data, off)[0]
    elif code == "DTSV":
        d["vehicle_idx"] = struct.unpack_from("<B", data, off)[0]
    elif code == "SGSV":
        d["vehicle_idx"], d["stop_time"] = struct.unpack_from("<Bf", data, off)
    elif code == "OVTK":
        d["overtaking_idx"], d["overtaken_idx"] = struct.unpack_from("<BB", data, off)
    elif code == "SCAR":
        d["sc_type"], d["event_type"] = struct.unpack_from("<BB", data, off)
    elif code == "COLL":
        d["vehicle1_idx"], d["vehicle2_idx"] = struct.unpack_from("<BB", data, off)
        if packet_format(data) >= 2026 and len(data) > off + 2:
            d["severity"] = data[off + 2]   # 0 leve, 1 media, 2 forte
    elif code == "BUTN":
        d["buttons"] = struct.unpack_from("<I", data, off)[0]

    return code, d


# ------------------------------------------------------------ Botoes

UDP_ACTION_BASE = 0x00100000   # "UDP Action 1"; a 12 e 0x80000000


def udp_actions(buttons: int) -> set[int]:
    """Quais "UDP Action" (1 a 12) estao apertadas no bitmask do evento BUTN."""
    return {n for n in range(1, 13) if buttons & (UDP_ACTION_BASE << (n - 1))}


# ----------------------------------------------------------- Car Damage

_CARDAMAGE_FMT = "<4f4B4B4B18B"
CARDAMAGE_SIZE = struct.calcsize(_CARDAMAGE_FMT)  # 46


@dataclass
class CarDamage:
    vehicle_idx: int
    tyre_wear: list[float]
    front_left_wing: int
    front_right_wing: int
    rear_wing: int
    floor: int
    diffuser: int
    sidepod: int
    drs_fault: int
    ers_fault: int
    gearbox: int
    engine: int
    engine_blown: int
    engine_seized: int


def parse_car_damage(data: bytes) -> list[CarDamage]:
    out = []
    offset = HEADER_SIZE
    for idx in range(_num_carros(data, layout(data), CARDAMAGE_SIZE)):
        f = struct.unpack_from(_CARDAMAGE_FMT, data, offset)
        out.append(CarDamage(
            vehicle_idx=idx,
            tyre_wear=list(f[0:4]),
            front_left_wing=f[16], front_right_wing=f[17], rear_wing=f[18],
            floor=f[19], diffuser=f[20], sidepod=f[21],
            drs_fault=f[22], ers_fault=f[23],
            gearbox=f[24], engine=f[25],
            engine_blown=f[32], engine_seized=f[33],
        ))
        offset += CARDAMAGE_SIZE
    return out


# --------------------------------------------------------------- Motion

_MOTION_FMT = "<6f6h6f"
MOTION_SIZE = struct.calcsize(_MOTION_FMT)  # 60


def parse_motion_xz(data: bytes) -> list[tuple[float, float]]:
    """So a posicao no plano de cada carro - e o que o mapa precisa.

    X e Z sao o plano do chao; Y e altura. Ver o diagrama de coordenadas
    na spec.
    """
    lay = layout(data)
    tamanho = struct.calcsize(lay.motion_fmt)
    out = []
    offset = HEADER_SIZE
    for _ in range(_num_carros(data, lay, tamanho)):
        x, _y, z = struct.unpack_from("<3f", data, offset)
        out.append((x, z))
        offset += tamanho
    return out
