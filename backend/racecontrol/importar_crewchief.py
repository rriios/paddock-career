"""Importa os sons do CrewChief V4 para o Race Control.

O CrewChief guarda cada frase como uma PASTA com varias variacoes .wav dentro
(1.wav, 2.wav, ...). Este script copia as variacoes das frases que o
engenheiro usa, mais os numeros pros encaixes de gap e posicao, e gera um
indice JSON que o site le pra tocar e sortear.

Uso (no Windows, dentro da pasta do Race Control):

    py -m racecontrol.importar_crewchief

Ele acha o CrewChief sozinho no caminho padrao. Se estiver em outro lugar:

    py -m racecontrol.importar_crewchief --origem "C:\\caminho\\Sounds"

IMPORTANTE: os sons do CrewChief tem licenca de uso dentro do CrewChief. Rode
isto na sua propria maquina, para seu uso. Nao redistribua os audios copiados
junto com o Race Control se for compartilhar o projeto — cada pessoa roda o
script e copia os proprios.
"""

import argparse
import json
import os
import random
import shutil
from pathlib import Path

from . import appendix as ap

# caminhos onde o CrewChief costuma instalar os sons no Windows
CAMINHOS_PADRAO = [
    Path(os.path.expandvars(r"%LOCALAPPDATA%\CrewChiefV4\Sounds")),
    Path(os.path.expandvars(r"%APPDATA%\CrewChiefV4\Sounds")),
    Path(r"C:\Program Files (x86)\Britton IT Ltd\CrewChiefV4\sounds"),
]

from .paths import AUDIO_DIR as DEST

# mapeia cada chave do engenheiro do Race Control para pastas do CrewChief.
# a primeira pasta que existir e tiver .wav vence. varias opcoes = fallback.
# todos os nomes abaixo foram confirmados na arvore real do pack.
MAPA_FRASES = {
    # --- ja existiam ---
    "radio_ativo":     ["voice/radio_check", "voice/acknowledge/radio_check"],
    "safety_car":      ["voice/flags/virtual_safety_car", "voice/flags/yellow_flag"],
    "safety_car_fim":  ["voice/flags/virtual_safety_car_phase_over"],
    "box_entrada":     ["voice/mandatory_pit_stops/pit_now",
                        "voice/mandatory_pit_stops/box_now"],
    "box_saida":       ["voice/mandatory_pit_stops/stop_complete_go"],
    "punicao":         ["voice/penalties/you_have_a_penalty",
                        "voice/penalties/time_penalty"],

    # --- bandeiras ---
    "bandeira_verde":  ["voice/flags/green_flag_sector_1",
                        "voice/flags/green_flag_sector_2"],
    "bandeira_amarela":["voice/flags/yellow_flag", "voice/flags/local_yellow_flag"],
    "bandeira_azul":   ["voice/flags/blue_flag"],
    "bandeira_preta":  ["voice/penalties/new_penalty_black_flag"],
    "bandeira_branca": ["voice/flags/white_flag"],

    # --- posicao / largada / fim ---
    "largada_boa":     ["voice/position/good_start"],
    "largada_ruim":    ["voice/position/bad_start", "voice/position/terrible_start"],
    "ultima_volta":    ["voice/lap_counter/last_lap", "voice/race_time/last_lap"],
    "duas_voltas":     ["voice/lap_counter/two_to_go"],
    "podio":           ["voice/lap_counter/podium_finish"],
    "vitoria":         ["voice/lap_counter/won_race",
                        "voice/lap_counter/has_taken_the_win"],
    "fim_corrida":     ["voice/lap_counter/finished_race"],
    "sendo_ultrapassado": ["voice/position/being_overtaken"],
    "ultrapassando":   ["voice/position/overtaking"],
    "subiu_posicao":   ["voice/pearls_of_wisdom/keep_it_up"],
    "perdeu_posicao":  ["voice/pearls_of_wisdom/must_do_better"],

    # --- oponentes ---
    "rival_pit":       ["voice/opponents/the_car_ahead_is_pitting",
                        "voice/opponents/ahead_is_pitting"],
    "rival_abandonou": ["voice/opponents/has_just_retired"],
    "abandono":        ["voice/opponents/has_just_retired"],
    "novo_lider":      ["voice/opponents/is_now_leading"],
    "volta_rapida_rival": ["voice/opponents/new_fastest_lap_for"],

    # --- meu ritmo ---
    "melhor_volta":    ["voice/lap_times/personal_best",
                        "voice/lap_times/good_lap"],
    "volta_rapida":    ["voice/lap_times/fastest_in_your_class",
                        "voice/lap_times/quickest_overall"],
    "ritmo_bom":       ["voice/lap_times/pace_good"],
    "ritmo_ruim":      ["voice/lap_times/pace_bad"],

    # --- gap ---
    "gap_frente_intro":["voice/timings/gap_in_front_is_now"],
    "gap_tras_intro":  ["voice/timings/gap_behind_is_now"],
    "gap_frente_caindo":["voice/timings/gap_in_front_decreasing"],
    "gap_tras_subindo":["voice/timings/gap_behind_increasing"],
    "sendo_alcancado": ["voice/timings/is_reeling_you_in"],

    # --- danos ---
    "dano_asa":        ["voice/damage_reporting/minor_aero_damage",
                        "voice/damage_reporting/severe_aero_damage"],
    "dano_grave":      ["voice/damage_reporting/severe_aero_damage"],
    "furou_pneu":      ["voice/damage_reporting/left_front_puncture",
                        "voice/damage_reporting/right_front_puncture"],

    # --- push ---
    "empurra":         ["voice/push_now/push_to_improve",
                        "voice/push_now/push_to_hold_position"],

    # --- danos detalhados (novos) ---
    "dano_traseira":   ["voice/damage_reporting/minor_aero_damage",
                        "voice/damage_reporting/severe_aero_damage"],
    "dano_piso":       ["voice/damage_reporting/minor_aero_damage",
                        "voice/damage_reporting/severe_aero_damage"],
    "dano_cambio":     ["voice/damage_reporting/minor_transmission_damage",
                        "voice/damage_reporting/severe_transmission_damage"],
    "drs_falha":       ["voice/overtaking_aids/drs_disabled"],
    "ers_falha":       ["voice/damage_reporting/severe_engine_damage"],

    # --- pneu (novos) ---
    "pneu_desgaste_alto": ["voice/tyre_monitor/worn_all_round"],
    "pneu_critico":    ["voice/tyre_monitor/knackered_all_round"],

    # --- combustivel / bateria (novos) ---
    "combustivel_baixo": ["voice/fuel/fuel_will_be_tight"],
    "bateria_baixa":   ["voice/battery/low_battery"],

    # --- clima (novo) ---
    "chuva_chegando":  ["voice/conditions/seeing_some_rain"],
    "chuva_comecou":   ["voice/conditions/seeing_some_rain"],
    "chuva_parou":     ["voice/conditions/stopped_raining"],

    # --- eventos do mural (novos) ---
    "colisao":         ["voice/damage_reporting/damage"],
    "penalidade_cumprida": ["voice/penalties/penalty_served"],
    "companheiro_pit": ["voice/watched_opponents/team_mate_pitting_from_position"],

    # --- penalidades especificas (novas) ---
    "punicao_drive_through": ["voice/penalties/new_penalty_drivethrough"],
    "punicao_stop_go":  ["voice/penalties/new_penalty_stopgo"],
    "punicao_tempo":    ["voice/penalties/new_penalty_slowdown"],
    "desqualificado":  ["voice/penalties/penalty_disqualified"],
    "volta_anulada":   ["voice/penalties/lap_deleted"],
    "aviso_limite_pista": ["voice/penalties/possible_track_limits_warning"],
    "sem_punicao":     ["voice/penalties/you_dont_have_a_penalty"],
    "punicao_pendente": ["voice/penalties/you_still_have_a_penalty"],

    # --- largada / corrida por tempo (novas) ---
    "prepare_se":      ["voice/lap_counter/get_ready"],
    "luzes_apagando":  ["voice/lap_counter/green_green_green"],
    "bandeira_branca_ultima_volta": ["voice/lap_counter/white_flag_last_lap"],
    "meio_de_prova":   ["voice/race_time/half_way"],
    "dez_minutos_restantes": ["voice/race_time/ten_minutes_left"],
    "cinco_minutos_restantes": ["voice/race_time/five_minutes_left"],
    "vinte_minutos_restantes": ["voice/race_time/twenty_minutes_left"],

    # --- DRS liberado de verdade (novo) ---
    "drs_liberado":    ["voice/overtaking_aids/drs_enabled"],

    # --- danos especificos (novos) ---
    "motor_estourado_cc": ["voice/damage_reporting/busted_engine"],
    "suspensao_quebrada": ["voice/damage_reporting/busted_suspension"],
    "freios_quebrados": ["voice/damage_reporting/busted_brakes"],
    "roda_solta":      ["voice/damage_reporting/missing_wheel"],
    "roda_danificada": ["voice/damage_reporting/wheel_damage"],
    "capotou":         ["voice/damage_reporting/stopped_upside_down"],
    "voce_esta_bem":   ["voice/damage_reporting/are_you_ok_first_try"],

    # --- motor (novos) ---
    "motor_engasgou":  ["voice/engine_monitor/stalled"],
    "agua_quente":     ["voice/engine_monitor/hot_water"],
    "oleo_quente":     ["voice/engine_monitor/hot_oil"],
    "pressao_oleo_baixa": ["voice/engine_monitor/low_oil_pressure"],

    # --- voltando a pista (novos) ---
    "pode_voltar":     ["voice/rejoining/rejoin_clear"],
    "espere_trafego":  ["voice/rejoining/rejoin_wait"],

    # --- ritmo (novo) ---
    "ritmo_neutro":    ["voice/pearls_of_wisdom/neutral"],

    # --- adversarios (novos) ---
    "rival_pitando":   ["voice/opponents/is_pitting"],
    "carro_lento_a_frente": ["voice/opponents/slow_car_ahead"],
    "rival_desqualificado": ["voice/opponents/has_just_been_disqualified"],
    "proximo_carro":   ["voice/opponents/next_car_is"],
}

# frases que terminam com posicao encaixada (usam a pasta position/pN)
FRASES_COM_POSICAO = {
    "estamos_em": ["voice/position/"],  # so o numero: p3, p4...
}

# pastas de apoio
PASTA_NUMEROS = "voice/numbers"
PASTA_POSICAO = "voice/position"


def achar_origem(arg_origem: str | None) -> Path | None:
    if arg_origem:
        p = Path(arg_origem)
        return p if (p / "voice").exists() else None
    for p in CAMINHOS_PADRAO:
        if (p / "voice").exists():
            return p
    return None


def wavs_da_pasta(pasta: Path) -> list[Path]:
    if not pasta.exists():
        return []
    return sorted(pasta.glob("*.wav"))


def copiar_frase(origem: Path, chave: str, pastas: list[str], indice: dict):
    """Copia as variacoes .wav da primeira pasta valida. Retorna quantas."""
    for rel in pastas:
        wavs = wavs_da_pasta(origem / rel)
        if not wavs:
            continue
        destinos = []
        for i, w in enumerate(wavs, start=1):
            nome = f"{chave}_{i}.wav"
            shutil.copy2(w, DEST / nome)
            destinos.append(nome)
        indice["frases"][chave] = destinos
        return len(destinos)
    return 0


def copiar_numeros(origem: Path, indice: dict) -> int:
    """Copia numeros (gaps), posicoes (p1..p56) e palavras de apoio."""
    copiados = 0
    num_dir = DEST / "num"
    num_dir.mkdir(exist_ok=True)

    # --- numeros pros gaps ---
    base = origem / PASTA_NUMEROS
    if base.exists():
        alvos = [str(n) for n in range(0, 61)]           # inteiros 0..60
        for inteiro in range(0, 10):                      # decimais 0.0..9.9
            for dec in range(0, 10):
                alvos.append(f"{inteiro}point{dec}")
                alvos.append(f"{inteiro}point{dec}seconds")  # ja com "segundos"
        alvos += ["point", "seconds", "second"]
        for alvo in alvos:
            wavs = wavs_da_pasta(base / alvo)
            if wavs:
                destino = f"{alvo}.wav".replace("point", "_p")
                shutil.copy2(wavs[0], num_dir / destino)
                copiados += 1

    # --- posicoes p1..p56 (a pasta position tem cada uma como frase) ---
    pos_base = origem / PASTA_POSICAO
    if pos_base.exists():
        for n in range(1, 57):
            wavs = wavs_da_pasta(pos_base / f"p{n}")
            if wavs:
                shutil.copy2(wavs[0], num_dir / f"pos{n}.wav")
                copiados += 1
        # "pole" tambem
        wavs = wavs_da_pasta(pos_base / "pole")
        if wavs:
            shutil.copy2(wavs[0], num_dir / "pole.wav")
            copiados += 1

    indice["numeros"] = copiados > 0
    return copiados


PASTA_NOMES = "driver_names"  # fica na raiz do Sounds, fora de voice/


def copiar_nomes_pilotos(origem: Path, indice: dict) -> int:
    """Copia o sobrenome falado de cada piloto conhecido (appendix.DRIVERS),
    pra encaixar em frases como 'lider' ou 'volta mais rapida'."""
    pasta = origem / PASTA_NOMES
    if not pasta.exists():
        return 0
    nomes_dir = DEST / "nomes"
    nomes_dir.mkdir(exist_ok=True)
    arquivos = {p.stem.lower(): p for p in pasta.glob("*.wav")}

    disponiveis = {}
    for nome_completo in set(ap.DRIVERS.values()):
        sobrenome = nome_completo.strip().split()[-1].lower()
        arq = arquivos.get(sobrenome)
        if arq:
            destino = f"{sobrenome}.wav"
            shutil.copy2(arq, nomes_dir / destino)
            disponiveis[nome_completo] = destino

    indice["nomes_pilotos"] = disponiveis
    return len(disponiveis)


def main():
    p = argparse.ArgumentParser(description="Importa sons do CrewChief")
    p.add_argument("--origem", help="pasta Sounds do CrewChief (se nao for o padrao)")
    p.add_argument("--limpar", action="store_true",
                   help="apaga os audios importados antes de copiar de novo")
    args = p.parse_args()

    origem = achar_origem(args.origem)
    if not origem:
        print("Nao encontrei os sons do CrewChief.")
        print("Rode com --origem apontando pra pasta 'Sounds', por exemplo:")
        print(r'   py -m racecontrol.importar_crewchief --origem "C:\Users\voce\AppData\Local\CrewChiefV4\Sounds"')
        return

    print(f"CrewChief encontrado em: {origem}")
    DEST.mkdir(parents=True, exist_ok=True)

    if args.limpar:
        for f in DEST.glob("*.wav"):
            f.unlink()
        if (DEST / "num").exists():
            shutil.rmtree(DEST / "num")
        if (DEST / "nomes").exists():
            shutil.rmtree(DEST / "nomes")
        print("Audios anteriores apagados.")

    indice = {"frases": {}, "numeros": False}

    print("\nCopiando frases:")
    total_frases = 0
    for chave, pastas in MAPA_FRASES.items():
        n = copiar_frase(origem, chave, pastas, indice)
        if n:
            print(f"  {chave}: {n} variacoes")
            total_frases += 1
        else:
            print(f"  {chave}: nao achei no pack (vai usar voz sintetizada)")

    print("\nCopiando numeros para os encaixes de gap e posicao...")
    n_num = copiar_numeros(origem, indice)
    print(f"  {n_num} numeros copiados")

    print("\nCopiando nomes de pilotos (pro engenheiro falar o nome)...")
    n_nomes = copiar_nomes_pilotos(origem, indice)
    print(f"  {n_nomes} pilotos com sobrenome encontrado no pack")

    # grava o indice que o site le
    (DEST / "crewchief_index.json").write_text(
        json.dumps(indice, ensure_ascii=False, indent=2), encoding="utf-8")

    print(f"\nPronto. {total_frases} frases e {n_num} numeros importados.")
    print("Recarregue a pagina do Race Control (F5) e ligue o Engenheiro.")
    if total_frases == 0:
        print("\nNenhuma frase casou com as pastas esperadas. Seu pack pode ter")
        print("nomes de pasta diferentes — me diga e eu ajusto o mapeamento.")


if __name__ == "__main__":
    main()
