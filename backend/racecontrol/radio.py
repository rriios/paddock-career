"""Radio do engenheiro: fala na corrida com os clipes que o usuario importou do
CrewChief.

Regra do usuario: so CrewChief. Se falta qualquer pedaco da frase (o clipe, o
numero ou o nome do piloto), o radio fica calado; nunca usa voz sintetizada.

Toca aqui no backend, e nao na interface, porque o Windows freia janela
escondida atras do jogo e o aviso chegaria atrasado.
"""

from __future__ import annotations

import json
import logging
import random
import sys
import threading
import time
from pathlib import Path

from .paths import AUDIO_DIR

log = logging.getLogger("paddock.radio")

VALIDADE = 8.0      # segundos: aviso mais velho que isso ja nao serve
FILA_MAX = 5
ESPERA_RESULTADO = 60.0
PONTUAVEIS = ("corrida", "sprint")

EVENTOS = {   # evento do jogo sobre o carro do jogador -> (frase, urgente)
    "colisao": ("colisao", True),
    "penalidade_cumprida": ("penalidade_cumprida", False),
    "punicao_drive_through": ("punicao_drive_through", True),
    "punicao_stop_go": ("punicao_stop_go", True),
    "punicao_tempo": ("punicao_tempo", True),
    "desqualificado": ("desqualificado", True),
    "volta_anulada": ("volta_anulada", True),
}


# ------------------------------------------------------------ o que falar

class Analista:
    """Compara cada retrato da corrida com o anterior e decide o que falar.

    Uma fala e (partes, urgente); cada parte e ("frase", chave),
    ("nome", piloto) ou ("num", segundos)."""

    def __init__(self):
        self.ant: dict | None = None
        self.ditos: set = set()
        self.seq: int | None = None

    def _uma_vez(self, chave: str) -> bool:
        if chave in self.ditos:
            return False
        self.ditos.add(chave)
        return True

    def analisar(self, d: dict) -> list[tuple[list, bool]]:
        falas: list[tuple[list, bool]] = []

        def falar(chave, urgente=False):
            falas.append(([("frase", chave)], urgente))

        if not d.get("ativo") or not d.get("torre"):
            self.ant = None
            return falas
        ant = self.ant
        if ant and ant["session_uid"] != d["session_uid"]:
            ant = None
            self.ditos.clear()
            self.seq = None
        self.ant = d
        eu = d["player_idx"]
        meu = next((c for c in d["torre"] if c["idx"] == eu), None)

        if d.get("volta") == 1 and meu and meu["grid_pos"] and ant \
                and meu["gap_lider_ms"] and self._uma_vez("largada"):
            if meu["pos"] < meu["grid_pos"]:
                falar("largada_boa")
            elif meu["pos"] > meu["grid_pos"]:
                falar("largada_ruim")
        if any(p["minutos"] > 0 and p["chuva"] >= 60 for p in d.get("previsao") or []) \
                and self._uma_vez("chuva"):
            falar("chuva_chegando")

        ev = d.get("evento_voz") or {}
        seq = ev.get("seq", 0)
        if self.seq is not None and seq != self.seq:
            if ev["tipo"] == "companheiro_pit":
                falar("companheiro_pit")
            elif ev["tipo"] in EVENTOS and eu in (ev.get("carro1"), ev.get("carro2")):
                falar(*EVENTOS[ev["tipo"]])
        self.seq = seq

        if not ant:
            return falas

        chove, chovia = d.get("clima_atual", 0) >= 3, ant.get("clima_atual", 0) >= 3
        if chove != chovia:
            falar("chuva_comecou" if chove else "chuva_parou", chove)
        if d.get("safety_car") and not ant.get("safety_car"):
            # o pack so tem fala de VSC; safety car de verdade sai como amarela
            falar("safety_car" if d["safety_car"] == "VSC" else "bandeira_amarela", True)
        elif ant.get("safety_car") == "VSC" and not d.get("safety_car"):
            falar("safety_car_fim", True)

        corrida = d.get("categoria") in PONTUAVEIS
        virou = d.get("volta") != ant.get("volta")
        if corrida and virou and d.get("total_voltas"):
            if d["volta"] == d["total_voltas"]:
                falar("ultima_volta", True)
            elif d["volta"] == d["total_voltas"] - 1:
                falar("duas_voltas")

        antes = {c["idx"]: c for c in ant["torre"]}
        if corrida:
            self._adversarios(d, ant, antes, eu, falas)
        if meu and eu in antes:
            self._meu_carro(d, ant, meu, antes[eu], corrida, virou, falar, falas)
        return falas

    def _adversarios(self, d, ant, antes, eu, falas):
        lider = d["torre"][0]
        if lider["idx"] != ant["torre"][0]["idx"] and lider["idx"] != eu:
            falas.append(([("nome", lider["piloto"]), ("frase", "novo_lider")], False))
        for c in d["torre"]:
            a = antes.get(c["idx"])
            if a and c["idx"] != eu and a["status"] == "ativo" \
                    and c["status"] in ("nao terminou", "abandonou"):
                falas.append(([("nome", c["piloto"]), ("frase", "abandono")], False))

    def _meu_carro(self, d, ant, meu, era, corrida, virou, falar, falas):
        torre = d["torre"]
        melhores = [c for c in torre if c["melhor_volta_ms"]]
        rapido = min(melhores, key=lambda c: c["melhor_volta_ms"], default=None)
        recorde_ant = min((c["melhor_volta_ms"] for c in ant["torre"]
                           if c["melhor_volta_ms"]), default=None)
        if rapido and recorde_ant and rapido["melhor_volta_ms"] < recorde_ant:
            if rapido["idx"] == meu["idx"]:
                falar("volta_rapida")
            else:
                falas.append(([("frase", "volta_rapida_rival"),
                               ("nome", rapido["piloto"])], False))
        elif era["melhor_volta_ms"] and meu["melhor_volta_ms"] < era["melhor_volta_ms"]:
            falar("melhor_volta")

        if meu["pit"] and not era["pit"]:
            falar("box_entrada")
        elif era["pit"] and not meu["pit"]:
            falar("box_saida")
        if meu["punicao_s"] > era["punicao_s"]:
            falar("punicao", True)
        if meu["drs_liberado"] and not era["drs_liberado"] and self._uma_vez("drs"):
            falar("drs_liberado")
        if meu["bandeira"] != era["bandeira"]:
            if meu["bandeira"] == 3:
                falar("bandeira_amarela", True)
            elif meu["bandeira"] == 2:
                falar("bandeira_azul")
            elif meu["bandeira"] == 1 and era["bandeira"] == 3:
                falar("bandeira_verde")

        # so o carro do jogador: o clipe nao diz de quem e o dano
        for campo, limite, chave in (("dano_asa", 60, "dano_asa"),
                                     ("dano_traseira", 50, "dano_traseira"),
                                     ("dano_piso", 60, "dano_piso"),
                                     ("dano_cambio", 60, "dano_cambio")):
            if meu[campo] >= limite and self._uma_vez(chave):
                falar(chave)
        for campo in ("drs_falha", "ers_falha"):
            if meu[campo] and self._uma_vez(campo):
                falar(campo, True)
        # pneu novo pode gastar de novo
        if meu["pneu_desgaste"] < era["pneu_desgaste"]:
            self.ditos -= {"pneu_alto", "pneu_critico"}
        if meu["pneu_desgaste"] >= 85 and self._uma_vez("pneu_critico"):
            self.ditos.add("pneu_alto")
            falar("pneu_critico", True)
        elif meu["pneu_desgaste"] >= 65 and self._uma_vez("pneu_alto"):
            falar("pneu_desgaste_alto")

        if not corrida:
            return
        comb = (d.get("engenheiro") or {}).get("combustivel") or {}
        if comb.get("estado") == "falta" and self._uma_vez("combustivel"):
            falar("combustivel_baixo", True)
        if meu["bateria_pct"] is not None and meu["bateria_pct"] <= 15 \
                and self._uma_vez("bateria"):
            falar("bateria_baixa")
        ganhou = era["pos"] - meu["pos"]
        if ganhou:
            falar({True: "ultrapassando" if ganhou == 1 else "subiu_posicao",
                   False: "sendo_ultrapassado" if ganhou == -1 else "perdeu_posicao"}
                  [ganhou > 0])
        por_pos = {c["pos"]: c for c in torre}
        frente, atras = por_pos.get(meu["pos"] - 1), por_pos.get(meu["pos"] + 1)
        frente_era = next((c for c in ant["torre"] if frente and c["idx"] == frente["idx"]), None)
        if frente and frente_era and not ganhou and frente["pit"] and not frente_era["pit"]:
            falar("rival_pit")
        if virou:
            perdido = meu["ultima_volta_ms"] - meu["melhor_volta_ms"]
            if 0 < perdido <= 300:
                falar("ritmo_bom")
            elif perdido > 2000 and not d.get("safety_car") and not era["pit"]:
                falar("ritmo_ruim")
            if frente and 0 < meu["gap_frente_ms"] < 3000:
                falas.append(([("frase", "gap_frente_intro"),
                               ("num", meu["gap_frente_ms"] / 1000)], False))
            if atras and 0 < atras["gap_frente_ms"] < 1000:
                falar("empurra")
            elif atras and 0 < atras["gap_frente_ms"] < 3000:
                falas.append(([("frase", "gap_tras_intro"),
                               ("num", atras["gap_frente_ms"] / 1000)], False))


def fala_do_resultado(conn, uid: str) -> str | None:
    """Frase do fim da corrida. So com a classificacao final gravada: restart
    tambem derruba o ao vivo, e nao e fim de corrida."""
    r = conn.execute("""SELECT r.position, r.result_status FROM results r
                        JOIN sessions s ON s.session_uid = r.session_uid
                                       AND s.player_idx = r.vehicle_idx
                        WHERE r.session_uid = ?""", (uid,)).fetchone()
    if not r or r["result_status"] not in ("terminou", "ativo"):
        return None
    return "vitoria" if r["position"] == 1 else "podio" if r["position"] <= 3 \
        else "fim_corrida"


# ------------------------------------------------------------ clipes

def ler_indice(pasta: Path = AUDIO_DIR) -> dict | None:
    try:
        return json.loads((pasta / "crewchief_index.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def resolver(partes: list, indice: dict, pasta: Path = AUDIO_DIR) -> list[Path] | None:
    """Arquivos da fala, em ordem. None se faltar qualquer pedaco."""
    arquivos = []
    for tipo, valor in partes:
        if tipo == "frase":
            opcoes = indice.get("frases", {}).get(valor)
            if not opcoes:
                return None
            arquivos.append(pasta / random.choice(opcoes))
        elif tipo == "nome":
            nome = indice.get("nomes_pilotos", {}).get(valor)
            if not nome:
                return None
            arquivos.append(pasta / "nomes" / nome)
        else:
            inteiro, dec = divmod(round(valor * 10), 10)
            arquivos.append(pasta / "num" / (f"{inteiro}_p{dec}.wav" if dec
                                             else f"{inteiro}.wav"))
            arquivos.append(pasta / "num" / "seconds.wav")
    return arquivos if all(a.exists() for a in arquivos) else None


def disponivel() -> bool:
    return sys.platform == "win32"


def _tocar(arquivo: Path):
    import winsound
    winsound.PlaySound(str(arquivo), winsound.SND_FILENAME | winsound.SND_NODEFAULT)


# ------------------------------------------------------------ execucao

class Radio:
    def __init__(self, tocar=_tocar, pasta: Path = AUDIO_DIR):
        self.tocar = tocar
        self.pasta = pasta
        self.fila: list[tuple[float, list[Path]]] = []
        self.cond = threading.Condition()

    def falar(self, partes: list, urgente: bool = False) -> bool:
        indice = ler_indice(self.pasta)
        arquivos = indice and resolver(partes, indice, self.pasta)
        if not arquivos:
            return False
        with self.cond:
            item = (time.monotonic(), arquivos)
            if urgente:
                self.fila.insert(0, item)
                del self.fila[FILA_MAX:]
            else:
                self.fila.append(item)
                del self.fila[:-FILA_MAX]
            self.cond.notify()
        return True

    def proxima(self) -> list[Path] | None:
        """Proxima fala que ainda vale, ou None com a fila vazia."""
        with self.cond:
            while self.fila:
                quando, arquivos = self.fila.pop(0)
                if time.monotonic() - quando <= VALIDADE:
                    return arquivos
        return None

    def limpar(self):
        with self.cond:
            self.fila.clear()

    def _toca_fila(self):
        while True:
            with self.cond:
                while not self.fila:
                    self.cond.wait()
            for a in self.proxima() or []:
                try:
                    self.tocar(a)
                except Exception as e:
                    log.warning("nao consegui tocar %s: %s", a.name, e)
                    break

    def _acompanha(self, conn, ler_live, ligado):
        analista = Analista()
        fim: tuple[str, float] | None = None     # corrida que saiu do ar
        while True:
            time.sleep(0.5)
            try:
                if not ligado(conn):
                    analista, fim = Analista(), None
                    self.limpar()
                    continue
                d = ler_live(conn)
                ant = analista.ant
                if ant and not d.get("ativo") and ant.get("categoria") in PONTUAVEIS:
                    fim = (ant["session_uid"], time.monotonic() + ESPERA_RESULTADO)
                for partes, urgente in analista.analisar(d):
                    self.falar(partes, urgente)
                if fim:
                    frase = fala_do_resultado(conn, fim[0])
                    if frase:
                        self.falar([("frase", frase)], True)
                    if frase or d.get("ativo") or time.monotonic() > fim[1]:
                        fim = None
            except Exception:
                log.exception("radio falhou; seguindo")
                time.sleep(3)

    def iniciar(self, conn, ler_live, ligado):
        threading.Thread(target=self._toca_fila, name="radio-voz", daemon=True).start()
        threading.Thread(target=self._acompanha, args=(conn, ler_live, ligado),
                         name="radio", daemon=True).start()


radio = Radio()
