"""Gera uma corrida falsa e manda pro listener via UDP.

Serve pra testar o Race Control inteiro sem precisar abrir o F1 25.
Com o listener rodando em outro terminal:

    python -m racecontrol.simulate             # formato UDP 2026 (padrao)
    python -m racecontrol.simulate corrida 2025
"""

import math
import random
import socket
import struct
import time

from . import packets

HOST, PORT = "127.0.0.1", 20777
SESSION_UID = random.getrandbits(63)
FORMATO = 2026   # 2025 ou 2026: muda o layout dos pacotes como o jogo faz


def _lay() -> packets.Layout:
    return packets.LAYOUTS[FORMATO]


def _carros() -> int:
    return _lay().max_cars

GRID = [
    (0, 9, 2), (1, 54, 8), (2, 58, 1), (3, 50, 0), (4, 112, 8),
    (5, 7, 1), (6, 62, 3), (7, 165, 0), (8, 3, 4), (9, 59, 5),
]  # (vehicle_idx, driver_id, team_id)


def header(packet_id: int, session_time: float, frame: int) -> bytes:
    return struct.pack("<HBBBBBQfIIBB", FORMATO, 25, 1, 0, 1, packet_id,
                       SESSION_UID, session_time, frame, frame, 0, 255)


FDS_NORMAL = [1, 2, 3, 5, 6, 7, 15]
# fim de semana com sprint: TL1, shootout, sprint (15), Q1-Q3, corrida (16)
FDS_SPRINT = [1, 10, 11, 12, 15, 5, 6, 7, 16]


def session_packet(t, frame, stype=15, voltas=20, weekend=None):
    # track_id 99 e ficticio de proposito: assim a corrida de teste nunca
    # sobrescreve o mapa de uma pista de verdade
    body = struct.pack("<BbbBHBbB", 1, 38, 26, voltas, 4309, stype, 99, 0)
    body += b"\x00" * (126 - len(body))            # ate numWeatherForecastSamples
    previsoes = [(0, 1, 38, 26, 5), (5, 2, 37, 26, 20), (10, 2, 36, 25, 45),
                 (15, 3, 32, 24, 80), (30, 4, 28, 22, 95)]
    body += struct.pack("<B", len(previsoes))
    for minutos, clima, ptemp, atemp, chuva in previsoes:
        body += struct.pack("<BBBbbbbB", 15, minutos, clima, ptemp, 0, atemp, 0, chuva)
    body += b"\x00" * (64 - len(previsoes)) * packets.FORECAST_SIZE
    # precisao da previsao, dificuldade da IA, 3 ids de save e a janela de
    # pit sugerida (ideal na 8, ultima na 12, volta em P9)
    body += struct.pack("<BB12xBBB", 0, 85, 8, 12, 9)
    # assistencias e regras ate m_numSessionsInWeekend + m_weekendStructure[12]
    fds = list(weekend if weekend is not None else FDS_NORMAL)[:12]
    body = body.ljust(703, b"\x00") + bytes([len(fds)]) + bytes(fds).ljust(12, b"\x00")
    # pacote inteiro: 753 bytes no 2025, 926 no 2026 (zonas de aero ativa etc.)
    tamanho = 926 if FORMATO >= 2026 else 753
    return header(packets.PKT_SESSION, t, frame) + body.ljust(tamanho - 29, b"\x00")


def car_damage_packet(t, frame, lap):
    """Danos que pioram com o tempo. O carro 4 bate na volta 2 e se ferra."""
    body = b""
    for i in range(_carros()):
        asa = 0
        motor = min(lap * 4, 95)
        cambio = min(lap * 3, 90)
        assoalho = 0
        if i == 4 and lap >= 2:
            asa = min(30 + lap * 9, 100)
            assoalho = min(lap * 8, 100)
        estourou = 1 if (i == 8 and lap >= 7) else 0
        # pneu gasta 4% por volta e zera na troca da volta 6 (mesma do status)
        pneu = lap * 4.0 if lap < 6 else (lap - 6) * 4.0 + 1.0
        body += struct.pack(
            "<4f4B4B4B18B",
            pneu, pneu * 0.9, pneu * 0.95, pneu * 0.85,
            *[0] * 4, *[0] * 4, *[0] * 4,
            asa, asa, 0, assoalho, 0, 0,
            0, 0, cambio, motor,
            0, 0, 0, 0, 0, 0,
            estourou, 0,
        )
    return header(packets.PKT_CAR_DAMAGE, t, frame) + body


def motion_packet(t, frame, progresso):
    """Carros andando num oval falso, so pra alimentar o mapa."""
    body = b""
    for i in range(_carros()):
        ang = (progresso - i * 0.012) * 2 * math.pi
        x = 900 * math.cos(ang)
        z = 520 * math.sin(ang) + 160 * math.sin(2 * ang)
        body += struct.pack(_lay().motion_fmt, x, 0.0, z, 0.0, 0.0, 0.0,
                            0, 0, 0, 0, 0, 0,
                            0, 0, 0, 0.0, 0.0, 0.0)
    return header(packets.PKT_MOTION, t, frame) + body


def participants_packet(t, frame):
    fmt = _lay().participant_fmt
    body = struct.pack("<B", len(GRID))
    for _idx, driver_id, team_id in GRID:
        if FORMATO >= 2026:
            team_id += 476      # equipes '26: 476 Mercedes ... 485 Audi
        body += struct.pack(
            fmt, 1, driver_id, 0, team_id, 0, driver_id % 99, 9,
            b"", 1, 1, 0, 1, 1, b"\x00" * 12,
        )
    body += b"\x00" * (struct.calcsize(fmt) * (_carros() - len(GRID)))
    return header(packets.PKT_PARTICIPANTS, t, frame) + body


def lap_data_packet(t, frame, lap, posicoes):
    body = b""
    for i in range(_carros()):
        pos = posicoes[i] if i < len(posicoes) else 0
        body += struct.pack(
            packets._LAPDATA_FMT,
            91234, 45000,          # ultima volta, volta atual (ms)
            28000, 0, 31000, 0,    # setores 1 e 2
            500, 0, 1200, 0,       # deltas p/ carro a frente e lider
            1500.0, 4000.0, 0.0,   # distancias e delta do safety car
            pos, lap, 0, 1, 0, 0,  # posicao, volta, pit, stops, setor, invalida
            0, 0, 0, 0, 0,         # punicoes, avisos, cortes, DT/SG pendentes
            pos, 4, 2,             # grid, status do piloto, status do resultado
            0, 0, 0, 0,            # cronometros de pit lane
            310.5, 3,              # radar de velocidade
        )
    return header(packets.PKT_LAP_DATA, t, frame) + body + b"\xff\xff"


def event_packet(t, frame, code: str, detail: bytes):
    body = code.encode("ascii") + detail
    return header(packets.PKT_EVENT, t, frame) + body.ljust(16, b"\x00")



def car_status_packet(t, frame, lap):
    """Pneu de cada carro. Composto muda depois do pit da volta 6."""
    body = b""
    for i in range(_carros()):
        visual = 17 if lap < 6 else 18          # medio -> duro
        idade = lap if lap < 6 else lap - 6
        # 1,6 kg por volta saindo de 32,5 kg: da 20,3 voltas pra 20, apertado
        tanque = max(0.0, 32.5 - lap * 1.6)
        campos = [1, 1, 1, 55, 0, tanque, 110.0, 22.0, 13000, 3000, 8, 1, 0,
                  17 if lap < 6 else 18, visual, idade, 0,
                  500000.0, 120000.0, 4000000.0, 1, 0.0, 0.0, 0.0, 0]
        if FORMATO >= 2026:
            campos.insert(-2, 9_000_000.0)   # m_ersHarvestedLimitPerLap
        body += struct.pack(_lay().carstatus_fmt, *campos)
    return header(packets.PKT_CAR_STATUS, t, frame) + body


PIT_LAP = {0: 6, 1: 7, 2: 5, 3: 4, 4: 6, 5: 8, 6: 7, 7: 5, 8: 6, 9: 7}


def session_history_packet(t, frame, car_idx, laps_done):
    """Historico de um carro. O jogo cicla entre os carros; aqui mandamos direto."""
    base = 91000 + car_idx * 320
    body = struct.pack("<BBBBBBB", car_idx, laps_done, 2, 1, 1, 1, 1)
    for lap in range(100):
        if lap < laps_done:
            ruido = random.randint(-400, 900)
            pit = PIT_LAP.get(car_idx, 6)
            deg = lap * 45 if lap < pit else (lap - pit) * 30
            total = base + ruido + deg
            s1 = int(total * 0.31)
            s2 = int(total * 0.36)
            s3 = total - s1 - s2
            body += struct.pack("<IHBHBHBB", total, s1, 0, s2, 0, s3, 0, 0x0F)
        else:
            body += b"\x00" * packets.LAPHISTORY_SIZE
    pit = PIT_LAP.get(car_idx, 6)
    for i in range(8):
        if i == 0:
            body += struct.pack("<BBB", pit, 17, 17)    # medio ate a parada
        elif i == 1:
            body += struct.pack("<BBB", 255, 18, 18)    # duro ate o fim
        else:
            body += b"\x00" * packets.STINT_SIZE
    return header(packets.PKT_SESSION_HISTORY, t, frame) + body


def lap_positions_packet(t, frame, historico):
    """historico = lista de listas: posicao de cada carro em cada volta."""
    body = struct.pack("<BB", len(historico), 0)
    for volta in historico:
        linha = list(volta) + [0] * (_carros() - len(volta))
        body += struct.pack(f"<{_carros()}B", *linha)
    body += b"\x00" * (_carros() * (50 - len(historico)))
    return header(packets.PKT_LAP_POSITIONS, t, frame) + body


def classification_packet(t, frame, order):
    body = struct.pack("<B", len(GRID))
    points_table = [25, 18, 15, 12, 10, 8, 6, 4, 2, 1]
    entries = {}
    for pos, idx in enumerate(order, start=1):
        entries[idx] = pos
    for idx in range(len(GRID)):
        pos = entries[idx]
        # o carro 8 estourou o motor no roteiro: precisa constar como abandono
        abandonou = idx == 8
        status = 4 if abandonou else 3        # 4 = nao terminou
        motivo = 8 if abandonou else 2        # 8 = falha mecanica
        body += struct.pack(
            "<BBBBBBBIdBBB8s8s8s",
            pos, 7 if abandonou else 20, idx + 1,
            0 if abandonou else (points_table[pos - 1] if pos <= 10 else 0),
            2, status, motivo, 91000 + random.randint(0, 3000),
            5400.0 + pos * 4.2, random.choice([0, 0, 5]), random.choice([0, 0, 1]),
            2, b"\x10\x11" + b"\x00" * 6, b"\x10\x11" + b"\x00" * 6,
            b"\x0c\x14" + b"\x00" * 6,
        )
    body += b"\x00" * (packets.CLASSIFICATION_SIZE * (_carros() - len(GRID)))
    return header(packets.PKT_FINAL_CLASSIFICATION, t, frame) + body


def simular_quali():
    """Sessao de classificacao: cada carro marca uma melhor volta e nada de
    posicoes de corrida. Serve pra testar o modo quali da torre."""
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    send = lambda p: sock.sendto(p, (HOST, PORT))
    frame = 0
    print(f"Simulando CLASSIFICACAO no Circuito de Teste (sessao {SESSION_UID})...")

    send(session_packet(0.0, frame, stype=9, voltas=0)); frame += 1  # 9 = quali unica
    send(participants_packet(0.0, frame)); frame += 1
    send(event_packet(1.0, frame, "SSTA", b"")); frame += 1
    time.sleep(0.3)

    # cada carro tem um "nivel" de tempo; vao melhorando ao longo da sessao
    base = {i: 90000 + i * 220 for i in range(len(GRID))}
    for volta in range(1, 16):
        for i in range(len(GRID)):
            melhor = base[i] - volta * random.randint(40, 120)
            send(lap_data_packet_quali(volta * 60.0, frame, i, melhor)); frame += 1
        time.sleep(1.0)
        print(f"  volta de quali {volta}")

    send(event_packet(500.0, frame, "SEND", b""))
    print("Classificacao simulada. Veja a aba Ao vivo (durante) ou o site.")


def lap_data_packet_quali(t, frame, marcando_idx, melhor_ms):
    """Lap data onde um carro acabou de cruzar a linha com last_lap = melhor."""
    body = b""
    for i in range(_carros()):
        last = melhor_ms if i == marcando_idx else (90000 + i * 220)
        body += struct.pack(
            packets._LAPDATA_FMT,
            last, 30000,           # ultima volta (a melhor), volta atual
            20000, 0, 22000, 0,    # setores
            0, 0, 0, 0,            # deltas
            0.0, 0.0, 0.0,         # distancias e delta do safety car
            i + 1, 3, 0, 0, 0, 0,  # posicao, volta, pit, stops, setor, invalida
            0, 0, 0, 0, 0,         # punicoes, avisos, cortes, DT/SG
            i + 1, 4, 2,           # grid, status piloto, status resultado
            0, 0, 0, 0,            # cronometros de pit
            305.0, 3,              # radar
        )
    return header(packets.PKT_LAP_DATA, t, frame) + body + b"\xff\xff"


def simular(stype=15, voltas=20, weekend=None):
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    send = lambda p: sock.sendto(p, (HOST, PORT))
    frame = 0
    tipo_nome = "SPRINT" if weekend == FDS_SPRINT and stype == 15 else "CORRIDA"
    print(f"Simulando {tipo_nome} no Circuito de Teste (sessao {SESSION_UID})...")

    send(session_packet(0.0, frame, stype=stype, voltas=voltas, weekend=weekend))
    frame += 1
    send(participants_packet(0.0, frame)); frame += 1
    time.sleep(0.3)

    send(event_packet(1.0, frame, "SSTA", b"")); frame += 1
    send(event_packet(2.0, frame, "LGOT", b"")); frame += 1
    time.sleep(0.3)

    roteiro = [
        ("OVTK", lambda: struct.pack("<BB", 1, 2)),
        ("COLL", lambda: struct.pack("<BBB", 4, 6, 1)),
        ("PENA", lambda: struct.pack("<BBBBBBB", 4, 4, 4, 6, 5, 3, 0)),
        ("SCAR", lambda: struct.pack("<BB", 1, 0)),
        ("SCAR", lambda: struct.pack("<BB", 1, 2)),
        ("FTLP", lambda: struct.pack("<Bf", 0, 71.234)),
        ("RTMT", lambda: struct.pack("<BB", 8, 3)),
        ("SPTP", lambda: struct.pack("<BfBBBf", 3, 341.2, 1, 1, 3, 341.2)),
        ("PENA", lambda: struct.pack("<BBBBBBB", 4, 17, 7, 255, 5, 12, 0)),
        ("DRSD", lambda: struct.pack("<B", 0)),
        ("OVTK", lambda: struct.pack("<BB", 3, 0)),
    ]

    # ordem inicial = grid; a cada volta dois carros trocam de lugar
    ordem = list(range(len(GRID)))
    historico = []

    def por_na_frente(a, b):
        """Garante que o carro a esteja imediatamente a frente do carro b."""
        ordem.remove(a)
        ordem.insert(ordem.index(b), a)

    if voltas and voltas < len(roteiro):
        roteiro = roteiro[:voltas]
    for lap, (code, make) in enumerate(roteiro, start=1):
        if lap > 1:
            i = random.randrange(len(ordem) - 1)
            ordem[i], ordem[i + 1] = ordem[i + 1], ordem[i]
        # carro 3 para na volta 4, carro 5 na volta 8: undercut classico
        if lap == 3:
            por_na_frente(5, 3)
        elif lap == 9:
            por_na_frente(3, 5)
        posicoes = [0] * len(GRID)
        for pos, carro in enumerate(ordem, start=1):
            posicoes[carro] = pos
        historico.append(posicoes)

        send(lap_data_packet(lap * 90.0, frame, lap, posicoes)); frame += 1
        send(car_status_packet(lap * 90.0, frame, lap)); frame += 1
        send(car_damage_packet(lap * 90.0, frame, lap)); frame += 1
        # amostras densas de posicao pro tracado do mapa ser aprendido
        for passo in range(260):
            send(motion_packet(lap * 90.0, frame, passo / 260.0)); frame += 1
            if passo % 20 == 19:
                time.sleep(0.004)   # respiro pro socket nao estourar
        send(session_packet(lap * 90.0, frame, stype=stype, voltas=voltas,
                            weekend=weekend)); frame += 1
        send(lap_positions_packet(lap * 90.0, frame, historico)); frame += 1
        for carro in range(len(GRID)):
            send(session_history_packet(lap * 90.0, frame, carro, lap)); frame += 1
        time.sleep(0.2)

        send(event_packet(lap * 90.0 + 1, frame, code, make())); frame += 1
        if lap == 3:
            # "UDP Action 2" apertado e solto: troca a pagina do overlay
            send(event_packet(lap * 90.0 + 2, frame, "BUTN",
                              struct.pack("<I", packets.UDP_ACTION_BASE << 1))); frame += 1
            send(event_packet(lap * 90.0 + 2.2, frame, "BUTN",
                              struct.pack("<I", 0))); frame += 1
        print(f"  volta {lap}: {code}")
        time.sleep(0.4)

    send(event_packet(1800.0, frame, "CHQF", b"")); frame += 1
    send(event_packet(1801.0, frame, "RCWN", struct.pack("<B", ordem[0]))); frame += 1
    time.sleep(0.3)
    send(classification_packet(1810.0, frame, ordem)); frame += 1
    send(event_packet(1815.0, frame, "SEND", b""))
    print("Corrida simulada. Abra o site pra ver o boletim.")


def main():
    import sys
    global FORMATO
    modo = sys.argv[1] if len(sys.argv) > 1 else "corrida"
    if len(sys.argv) > 2:
        FORMATO = int(sys.argv[2])
    if modo == "quali":
        simular_quali()
    elif modo == "sprint":
        # o jogo manda a sprint como "Race" (15); quem diz que e sprint e a
        # estrutura do fim de semana
        simular(stype=15, voltas=8, weekend=FDS_SPRINT)
    else:
        simular(stype=15, voltas=20)


if __name__ == "__main__":
    main()
