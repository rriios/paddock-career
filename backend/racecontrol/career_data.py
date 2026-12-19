"""Dados fixos do modo carreira: calendarios, equipes e grids por temporada.

Os track_id sao os da spec UDP do F1 25 (ver appendix.TRACKS). O Madring
(Madrid, 2026) e o id 42 do PDF do 2026 Season Pack. Carreiras criadas antes
disso guardaram None nessa etapa; career._pista_bate continua aceitando.

Nomes de piloto seguem o appendix.DRIVERS, que e como eles chegam pela
telemetria, pra que palpites e comparacoes batam com o resultado gravado.
"""

import json

# (nome do GP, track_id, tem sprint)
CALENDAR_2025 = [
    ("GP da Austrália", 0, False),
    ("GP da China", 2, True),
    ("GP do Japão", 13, False),
    ("GP do Bahrein", 3, False),
    ("GP da Arábia Saudita", 29, False),
    ("GP de Miami", 30, True),
    ("GP da Emilia-Romagna", 27, False),
    ("GP de Mônaco", 5, False),
    ("GP da Espanha", 4, False),
    ("GP do Canadá", 6, False),
    ("GP da Áustria", 17, False),
    ("GP da Grã-Bretanha", 7, False),
    ("GP da Bélgica", 10, True),
    ("GP da Hungria", 9, False),
    ("GP da Holanda", 26, False),
    ("GP da Itália", 11, False),
    ("GP do Azerbaijão", 20, False),
    ("GP de Singapura", 12, False),
    ("GP dos Estados Unidos", 15, True),
    ("GP da Cidade do México", 19, False),
    ("GP de São Paulo", 16, True),
    ("GP de Las Vegas", 31, False),
    ("GP do Catar", 32, True),
    ("GP de Abu Dhabi", 14, False),
]

# Calendario 2026 como foi disputado: Bahrein e Arabia Saudita cancelados
# (22 etapas, 6 sprints).
CALENDAR_2026 = [
    ("GP da Austrália", 0, False),
    ("GP da China", 2, True),
    ("GP do Japão", 13, False),
    ("GP de Miami", 30, True),
    ("GP do Canadá", 6, True),
    ("GP de Mônaco", 5, False),
    ("GP de Barcelona-Catalunha", 4, False),
    ("GP da Áustria", 17, False),
    ("GP da Grã-Bretanha", 7, True),
    ("GP da Bélgica", 10, False),
    ("GP da Hungria", 9, False),
    ("GP da Holanda", 26, True),
    ("GP da Itália", 11, False),
    ("GP da Espanha (Madring)", 42, False),
    ("GP do Azerbaijão", 20, False),
    ("GP de Singapura", 12, True),
    ("GP dos Estados Unidos", 15, False),
    ("GP da Cidade do México", 19, False),
    ("GP de São Paulo", 16, False),
    ("GP de Las Vegas", 31, False),
    ("GP do Catar", 32, False),
    ("GP de Abu Dhabi", 14, False),
]

# tier define a meta inicial dos desafios antes de existir historico
TEAMS_2025 = [
    {"id": 8, "name": "McLaren", "color": "#FF8000", "tier": 1,
     "drivers": ["Lando Norris", "Oscar Piastri"]},
    {"id": 1, "name": "Ferrari", "color": "#E8002D", "tier": 1,
     "drivers": ["Charles Leclerc", "Lewis Hamilton"]},
    {"id": 2, "name": "Red Bull Racing", "color": "#3671C6", "tier": 1,
     "drivers": ["Max Verstappen", "Yuki Tsunoda"]},
    {"id": 0, "name": "Mercedes", "color": "#27F4D2", "tier": 1,
     "drivers": ["George Russell", "Andrea Kimi Antonelli"]},
    {"id": 4, "name": "Aston Martin", "color": "#229971", "tier": 2,
     "drivers": ["Fernando Alonso", "Lance Stroll"]},
    {"id": 3, "name": "Williams", "color": "#64C4FF", "tier": 2,
     "drivers": ["Alexander Albon", "Carlos Sainz"]},
    {"id": 6, "name": "RB", "color": "#6692FF", "tier": 2,
     "drivers": ["Liam Lawson", "Isack Hadjar"]},
    {"id": 7, "name": "Haas", "color": "#B6BABD", "tier": 2,
     "drivers": ["Esteban Ocon", "Oliver Bearman"]},
    {"id": 5, "name": "Alpine", "color": "#FF87BC", "tier": 3,
     "drivers": ["Pierre Gasly", "Franco Colapinto"]},
    {"id": 9, "name": "Sauber", "color": "#52E252", "tier": 3,
     "drivers": ["Nico Hulkenberg", "Gabriel Bortoleto"]},
]

TEAMS_2026 = [
    {"id": 228, "name": "McLaren", "color": "#FF8000", "tier": 1,
     "drivers": ["Lando Norris", "Oscar Piastri"]},
    {"id": 220, "name": "Mercedes", "color": "#27F4D2", "tier": 1,
     "drivers": ["George Russell", "Andrea Kimi Antonelli"]},
    {"id": 221, "name": "Ferrari", "color": "#E8002D", "tier": 1,
     "drivers": ["Charles Leclerc", "Lewis Hamilton"]},
    {"id": 222, "name": "Red Bull Racing", "color": "#3671C6", "tier": 1,
     "drivers": ["Max Verstappen", "Isack Hadjar"]},
    {"id": 224, "name": "Aston Martin", "color": "#229971", "tier": 2,
     "drivers": ["Fernando Alonso", "Lance Stroll"]},
    {"id": 223, "name": "Williams", "color": "#64C4FF", "tier": 2,
     "drivers": ["Alexander Albon", "Carlos Sainz"]},
    {"id": 226, "name": "RB", "color": "#6692FF", "tier": 2,
     "drivers": ["Liam Lawson", "Arvid Lindblad"]},
    {"id": 227, "name": "Haas", "color": "#B6BABD", "tier": 2,
     "drivers": ["Esteban Ocon", "Oliver Bearman"]},
    {"id": 225, "name": "Alpine", "color": "#FF87BC", "tier": 2,
     "drivers": ["Pierre Gasly", "Franco Colapinto"]},
    {"id": 229, "name": "Audi", "color": "#BB0A30", "tier": 3,
     "drivers": ["Nico Hulkenberg", "Gabriel Bortoleto"]},
    {"id": 230, "name": "Cadillac", "color": "#C9B37E", "tier": 3,
     "drivers": ["Sergio Perez", "Valtteri Bottas"]},
]

SEASONS = {
    2025: {"year": 2025, "label": "Temporada 2025", "calendar": CALENDAR_2025,
           "teams": TEAMS_2025},
    2026: {"year": 2026, "label": "Temporada 2026", "calendar": CALENDAR_2026,
           "teams": TEAMS_2026},
}

# meta de posicao inicial por tier da equipe
TIER_TARGET = {1: 3, 2: 8, 3: 12}


def teams_of(c: dict | int) -> list[dict]:
    """Grid de uma carreira: o que foi gravado nela (detectado do jogo, com
    mods) ou, nas carreiras antigas, o grid fixo do ano. Aceita o ano solto."""
    if isinstance(c, dict):
        if c.get("grid_json"):
            return json.loads(c["grid_json"])
        c = c["season_year"]
    return SEASONS.get(c, {}).get("teams", [])


def team_of(c: dict | int, team_id: int) -> dict | None:
    return next((t for t in teams_of(c) if t["id"] == team_id), None)


def tier_of(c: dict | int, nome: str | None) -> int:
    for t in teams_of(c):
        if t["name"] == nome:
            return t["tier"]
    return 2


def season(year: int) -> dict:
    if year not in SEASONS:
        raise KeyError(f"temporada {year} nao suportada")
    return SEASONS[year]


def team(year: int, team_id: int) -> dict | None:
    for t in season(year)["teams"]:
        if t["id"] == team_id:
            return t
    return None


def public_seasons() -> list[dict]:
    """Formato enxuto pra tela de nova carreira."""
    out = []
    for y, s in SEASONS.items():
        out.append({
            "year": y, "label": s["label"],
            "rounds": [{"round": i + 1, "gp": gp, "track_id": tid, "sprint": sp}
                       for i, (gp, tid, sp) in enumerate(s["calendar"])],
            "teams": s["teams"],
        })
    return out
