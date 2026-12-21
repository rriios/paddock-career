"""Tabelas de referencia da spec UDP do F1 25.

Traduz os IDs numericos que vem nos pacotes para nomes legiveis.
"""

TEAMS = {
    0: "Mercedes", 1: "Ferrari", 2: "Red Bull Racing", 3: "Williams",
    4: "Aston Martin", 5: "Alpine", 6: "RB", 7: "Haas", 8: "McLaren",
    9: "Sauber", 41: "F1 Generic", 104: "Equipe Custom", 129: "Konnersport",
    142: "APXGP '24", 154: "APXGP '25", 155: "Konnersport '24",
    185: "Mercedes '24", 186: "Ferrari '24", 187: "Red Bull Racing '24",
    188: "Williams '24", 189: "Aston Martin '24", 190: "Alpine '24",
    191: "RB '24", 192: "Haas '24", 193: "McLaren '24", 194: "Sauber '24",
    158: "Art GP '24", 159: "Campos '24", 160: "Rodin Motorsport '24",
    161: "AIX Racing '24", 162: "DAMS '24", 163: "Hitech '24",
    164: "MP Motorsport '24", 165: "Prema '24", 166: "Trident '24",
    167: "Van Amersfoort Racing '24", 168: "Invicta '24",
    # 2026 Season Pack no formato UDP 2026 (teamId em uint16)
    476: "Mercedes", 477: "Ferrari", 478: "Red Bull Racing", 479: "Williams",
    480: "Aston Martin", 481: "Alpine", 482: "RB", 483: "Haas",
    484: "McLaren", 485: "Audi", 486: "Cadillac",
    465: "Art GP '25", 466: "Campos '25", 467: "Rodin Motorsport '25",
    468: "AIX Racing '25", 469: "DAMS '25", 470: "Hitech '25",
    471: "MP Motorsport '25", 472: "Prema '25", 473: "Trident '25",
    474: "Van Amersfoort Racing '25", 475: "Invicta '25",
    489: "Art GP '26", 490: "Campos '26", 491: "Rodin Motorsport '26",
    492: "AIX Racing '26", 493: "DAMS '26", 494: "Hitech '26",
    495: "MP Motorsport '26", 496: "Prema '26", 497: "Trident '26",
    498: "Van Amersfoort Racing '26", 499: "Invicta '26",
    # 2026 Season Pack no formato UDP 2025: o teamId e uint8 la, entao chega
    # so o byte baixo do id oficial (476 -> 220 ... 486 -> 230).
    220: "Mercedes", 221: "Ferrari", 222: "Red Bull Racing", 223: "Williams",
    224: "Aston Martin", 225: "Alpine", 226: "RB", 227: "Haas",
    228: "McLaren", 229: "Audi", 230: "Cadillac",
}

DRIVERS = {
    0: "Carlos Sainz", 2: "Daniel Ricciardo", 3: "Fernando Alonso",
    4: "Felipe Massa", 7: "Lewis Hamilton", 9: "Max Verstappen",
    10: "Nico Hulkenberg", 11: "Kevin Magnussen", 14: "Sergio Perez",
    15: "Valtteri Bottas", 17: "Esteban Ocon", 19: "Lance Stroll",
    50: "George Russell", 54: "Lando Norris", 58: "Charles Leclerc",
    59: "Pierre Gasly", 62: "Alexander Albon", 77: "Ayrton Senna",
    80: "Guanyu Zhou", 90: "Michael Schumacher", 94: "Yuki Tsunoda",
    109: "Jenson Button", 110: "David Coulthard", 112: "Oscar Piastri",
    113: "Liam Lawson", 123: "Enzo Fittipaldi", 125: "Mark Webber",
    126: "Jacques Villeneuve", 132: "Logan Sargeant", 136: "Jack Doohan",
    138: "Dennis Hauger", 147: "Oliver Bearman", 149: "Isack Hadjar",
    160: "Paul Aron", 161: "Gabriel Bortoleto", 162: "Franco Colapinto",
    165: "Andrea Kimi Antonelli", 170: "Sonny Hayes",
    # pilotos ficticios do jogo e da F2 (tabela do PDF do 2026 Season Pack)
    20: "Arron Barnes", 21: "Martin Giles", 22: "Alex Murray",
    23: "Lucas Roth", 24: "Igor Correia", 25: "Sophie Levasseur",
    26: "Jonas Schiffer", 27: "Alain Forest", 28: "Jay Letourneau",
    29: "Esto Saari", 30: "Yasar Atiyeh", 31: "Callisto Calabresi",
    32: "Naota Izumi", 33: "Howard Clarke", 34: "Lars Kaufmann",
    35: "Marie Laursen", 36: "Flavio Nieves", 38: "Klimek Michalski",
    39: "Santiago Moreno", 40: "Benjamin Coppens", 41: "Noah Visser",
    70: "Rashid Nair", 71: "Jack Tremblay", 83: "Juan Manuel Correa",
    102: "Aidan Jackson", 116: "Richard Verschoor", 127: "Callie Mayer",
    137: "Amaury Cordeel", 145: "Zane Maloney", 146: "Victor Martins",
    148: "Jak Crawford", 152: "Roman Stanek", 153: "Kush Maini",
    156: "Brendon Leigh", 157: "David Tonizza", 158: "Jarno Opmeer",
    159: "Lucas Blakeley", 163: "Taylor Barnard", 164: "Joshua Durksen",
    166: "Ritomo Miyata", 167: "Rafael Villagomez", 168: "Zak O'Sullivan",
    169: "Pepe Marti", 171: "Joshua Pearce", 172: "Callum Voisin",
    173: "Matias Zagazeta", 174: "Nikola Tsolov", 175: "Tim Tramnitz",
    185: "Luca Cortez", 186: "Luke Browning", 187: "Cian Shields",
    188: "Arvid Lindblad", 189: "Dino Beganovic", 190: "Leonardo Fornaroli",
    191: "Oliver Goethe", 192: "Gabriele Mini", 193: "Sebastian Montoya",
    194: "Alexander Dunne", 195: "Max Esterson", 196: "Sami Meguetounif",
    197: "John Bennett", 198: "Emerson Fittipaldi",
    199: "Tasanopol Inthraphuvasak", 200: "Noel Leon", 201: "Roman Bilinski",
    202: "Colton Herta", 203: "Rafael Camara", 204: "Mari Boya",
    205: "Martinius Stenshorne", 206: "Laurens van Hoepen", 207: "Nico Varrone",
}

TRACKS = {
    0: "Melbourne", 2: "Xangai", 3: "Sakhir", 4: "Catalunya", 5: "Monaco",
    6: "Montreal", 7: "Silverstone", 9: "Hungaroring", 10: "Spa",
    11: "Monza", 12: "Singapura", 13: "Suzuka", 14: "Abu Dhabi",
    15: "Austin", 16: "Interlagos", 17: "Red Bull Ring", 19: "Cidade do Mexico",
    20: "Baku", 26: "Zandvoort", 27: "Imola", 29: "Jeddah", 30: "Miami",
    31: "Las Vegas", 32: "Losail", 39: "Silverstone (invertido)",
    40: "Red Bull Ring (invertido)", 41: "Zandvoort (invertido)",
    42: "Madrid",
    99: "Circuito de Teste",   # so o simulador usa; trackId e int8, entao cabe
}

SESSION_TYPES = {
    0: "Desconhecida", 1: "Treino Livre 1", 2: "Treino Livre 2",
    3: "Treino Livre 3", 4: "Treino Curto", 5: "Q1", 6: "Q2", 7: "Q3",
    8: "Classificacao Curta", 9: "Classificacao Unica",
    10: "Sprint Shootout 1", 11: "Sprint Shootout 2", 12: "Sprint Shootout 3",
    13: "Sprint Shootout Curto", 14: "Sprint Shootout Unico",
    15: "Corrida", 16: "Corrida 2", 17: "Corrida 3", 18: "Time Trial",
}

# categoria de cada tipo de sessao, usada pelo resto do sistema em vez de
# comparar session_type solto. "corrida" e "sprint" pontuam no campeonato;
# "quali" tem grid mas nao pontos; "treino" nao tem resultado.
#
# O jogo NAO tem um tipo "Sprint": num fim de semana com sprint a sprint vem
# como 15 ("Race") e a corrida principal como 16 ("Race 2"). Conferido no
# banco do usuario (Miami/Montreal/Xangai: 15 com 10-12 voltas, 16 com 29-35).
# Quem separa as duas e a estrutura do fim de semana (m_weekendStructure do
# pacote Session): ver categoria().
SESSION_CATEGORY = {
    0: "outro",
    1: "treino", 2: "treino", 3: "treino", 4: "treino",
    5: "quali", 6: "quali", 7: "quali", 8: "quali", 9: "quali",
    10: "quali", 11: "quali", 12: "quali", 13: "quali", 14: "quali",
    15: "corrida", 16: "corrida", 17: "corrida",
    18: "outro",
}

SPRINT_SHOOTOUT = frozenset(range(10, 15))
QUALI_PRINCIPAL = frozenset(range(5, 10))
CORRIDAS = frozenset((15, 16, 17))


def e_sprint(session_type: int, fim_de_semana) -> bool:
    """A sessao e a sprint do fim de semana? fim_de_semana = lista de tipos de
    sessao que o jogo manda em m_weekendStructure. Sprint e a corrida de um fim
    de semana com sprint shootout que acontece antes da classificacao principal
    (ou, sem classificacao principal na lista, a primeira de duas corridas)."""
    tipos = [t for t in (fim_de_semana or []) if t]
    if session_type not in CORRIDAS or session_type not in tipos:
        return False
    if not any(t in SPRINT_SHOOTOUT for t in tipos):
        return False
    pos = tipos.index(session_type)
    quali = next((i for i, t in enumerate(tipos) if t in QUALI_PRINCIPAL), None)
    if quali is not None:
        return pos < quali
    corridas = [i for i, t in enumerate(tipos) if t in CORRIDAS]
    return len(corridas) >= 2 and pos == corridas[0]


def categoria(session_type: int, fim_de_semana=None) -> str:
    if e_sprint(session_type, fim_de_semana):
        return "sprint"
    return SESSION_CATEGORY.get(session_type, "outro")


def rotulo_sessao(session_type: int, fim_de_semana=None) -> str:
    if e_sprint(session_type, fim_de_semana):
        return "Sprint"
    if session_type == 16 and any(t in SPRINT_SHOOTOUT for t in (fim_de_semana or [])):
        return "Corrida"
    return SESSION_TYPES.get(session_type, "Sessao")


# pontuacao da sprint no F1 atual: so o top 8 pontua
PONTOS_SPRINT = {1: 8, 2: 7, 3: 6, 4: 5, 5: 4, 6: 3, 7: 2, 8: 1}
PONTOS_CORRIDA = {1: 25, 2: 18, 3: 15, 4: 12, 5: 10, 6: 8, 7: 6, 8: 4, 9: 2, 10: 1}

PENALTY_TYPES = {
    0: "drive-through", 1: "stop and go", 2: "punicao de grid",
    3: "lembrete de punicao", 4: "punicao de tempo", 5: "advertencia",
    6: "desclassificacao", 7: "removido da volta de formacao",
    8: "parado por tempo demais", 9: "regulamento de pneus",
    10: "volta anulada", 11: "volta atual e proxima anuladas",
    12: "volta anulada sem motivo", 13: "volta atual e proxima anuladas sem motivo",
    14: "volta atual e anterior anuladas",
    15: "volta atual e anterior anuladas sem motivo",
    16: "abandono", 17: "cronometro de bandeira preta",
}

INFRINGEMENTS = {
    0: "bloqueio andando devagar", 1: "bloqueio na contramao",
    2: "re na linha de largada", 3: "colisao forte", 4: "colisao leve",
    5: "colisao sem devolver posicao", 6: "colisao sem devolver posicoes",
    7: "cortou a pista e ganhou tempo", 8: "cortou a pista e ultrapassou",
    9: "cortou a pista e ultrapassou varios", 10: "cruzou a saida dos boxes",
    11: "ignorou bandeira azul", 12: "ignorou bandeira amarela",
    13: "ignorou drive-through", 14: "drive-throughs demais",
    15: "lembrete: cumprir drive-through", 16: "lembrete: cumprir nesta volta",
    17: "excesso de velocidade nos boxes", 18: "parado por tempo demais",
    19: "ignorou regulamento de pneus", 20: "punicoes demais",
    21: "advertencias demais", 22: "perto da desclassificacao",
    25: "volta anulada por cortar a pista", 26: "volta anulada por sair da pista",
    27: "saiu da pista e ganhou tempo (leve)",
    28: "saiu da pista e ganhou tempo (relevante)",
    29: "saiu da pista e ganhou tempo (extremo)",
    30: "volta anulada por andar no muro", 31: "volta anulada por flashback",
    32: "volta anulada por reset de pista", 33: "bloqueou o pit lane",
    34: "queimou a largada", 35: "colisao sob safety car",
    36: "ultrapassagem ilegal sob safety car",
    37: "ritmo acima do permitido sob safety car",
    38: "ritmo acima do permitido sob VSC",
    39: "abaixo da velocidade na volta de formacao",
    40: "parou na volta de formacao", 41: "abandono por falha mecanica",
    42: "abandono por danos terminais", 43: "ficou longe demais do safety car",
    44: "cronometro de bandeira preta", 45: "stop and go nao cumprido",
    46: "drive-through nao cumprido", 47: "troca de componente do motor",
    48: "troca de cambio", 49: "alteracao em parc ferme",
    50: "punicao de grid da liga", 51: "punicao por retry",
    52: "ganho ilegal de tempo", 53: "pit stop obrigatorio",
}

RETIREMENT_REASONS = {
    0: "invalido", 1: "abandonou", 2: "terminou", 3: "danos terminais",
    4: "inativo", 5: "voltas insuficientes", 6: "bandeira preta",
    7: "bandeira vermelha", 8: "falha mecanica", 9: "sessao pulada",
    10: "sessao simulada",
}

RESULT_STATUS = {
    0: "invalido", 1: "inativo", 2: "ativo", 3: "terminou",
    4: "nao terminou", 5: "desclassificado", 6: "nao classificado",
    7: "abandonou",
}

SAFETY_CAR_TYPES = {0: "sem safety car", 1: "safety car", 2: "VSC", 3: "volta de formacao"}
SAFETY_CAR_EVENTS = {0: "acionado", 1: "recolhendo", 2: "recolhido", 3: "corrida retomada"}
DRS_DISABLED_REASONS = {0: "pista molhada", 1: "safety car na pista", 2: "bandeira vermelha", 3: "volta minima nao atingida"}

TYRE_VISUAL = {16: "macio", 17: "medio", 18: "duro", 7: "intermediario", 8: "chuva"}
