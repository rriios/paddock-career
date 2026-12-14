"""Engenheiro de pista do jogador: desgaste de pneu e combustivel por volta.

Tudo sai da telemetria do proprio jogo, medido volta a volta:

- desgaste: o maior desgaste entre os quatro pneus (CarDamage), anotado a
  cada volta completa. A taxa e a media das ultimas voltas do stint atual;
  troca de pneu (idade zerou ou composto mudou) comeca um stint novo.
- combustivel: a massa no tanque (CarStatus, kg) anotada a cada volta. O
  consumo e a mediana das ultimas voltas, o que ignora volta de safety car
  ou de box isolada.

Nada aqui e chute: sem pelo menos uma volta completa medida, a previsao fica
vazia (None) e a interface diz que esta medindo.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from statistics import median

JANELA = 5               # quantas voltas recentes entram na media
LIMITE_PNEU_PADRAO = 70  # % de desgaste em que o pneu e considerado no fim
MARGEM_APERTADA = 0.5    # voltas de sobra abaixo disso = combustivel apertado


def prever_pneu(pneu: dict, limite: float) -> dict:
    """Completa o retrato do pneu com a previsao pro `limite` (% de desgaste).

    Separado do snapshot porque o limite e escolha do usuario: a API refaz a
    conta com o valor das configuracoes sem precisar da captura.
    """
    out = {**pneu, "limite": limite, "voltas_ate_limite": None,
           "volta_limite": None, "estado": "medindo"}
    desgaste, taxa = pneu.get("desgaste"), pneu.get("por_volta")
    if desgaste is None or not taxa:
        return out
    restam = (limite - desgaste) / taxa
    out["voltas_ate_limite"] = round(max(0.0, restam), 1)
    if pneu.get("volta"):
        # volta em que o pneu cruza o limite, contando a fracao ja andada
        out["volta_limite"] = int(pneu["volta"] + (pneu.get("progresso") or 0)
                                  + max(0.0, restam))
    out["estado"] = "fim" if restam <= 0 else "atencao" if restam < 3 else "ok"
    return out


@dataclass
class _Amostra:
    volta: int       # volta que acabou de ser completada
    valor: float


@dataclass
class Engineer:
    pneu: list[_Amostra] = field(default_factory=list)
    combustivel: list[_Amostra] = field(default_factory=list)
    composto: int | None = None
    idade_pneu: int | None = None

    def fim_de_volta(self, volta: int, desgaste: float | None,
                     combustivel_kg: float | None, composto: int | None,
                     idade_pneu: int | None):
        """Chamado quando o jogador completa `volta` (cruzou a linha)."""
        # flashback: o jogo voltou no tempo, descarta o que ficou no futuro.
        # A idade do pneu volta junto, entao isso nao e troca de pneu.
        flashback = any(a.volta >= volta for a in self.pneu + self.combustivel)
        self.pneu = [a for a in self.pneu if a.volta < volta]
        self.combustivel = [a for a in self.combustivel if a.volta < volta]

        trocou = (composto is not None and self.composto is not None
                  and composto != self.composto)
        zerou = (not flashback and idade_pneu is not None
                 and self.idade_pneu is not None and idade_pneu < self.idade_pneu)
        if trocou or zerou:
            self.pneu = []
        self.composto = composto
        self.idade_pneu = idade_pneu

        if desgaste is not None:
            self.pneu.append(_Amostra(volta, float(desgaste)))
        if combustivel_kg is not None and combustivel_kg > 0:
            self.combustivel.append(_Amostra(volta, float(combustivel_kg)))

    # ------------------------------------------------------------ calculos

    @staticmethod
    def _taxas(amostras: list[_Amostra], sinal: int) -> list[float]:
        """Variacao por volta entre amostras consecutivas (so voltas seguidas)."""
        out = []
        for a, b in zip(amostras, amostras[1:]):
            if b.volta - a.volta != 1:
                continue
            d = (b.valor - a.valor) * sinal
            if d > 0:
                out.append(d)
        return out[-JANELA:]

    def desgaste_por_volta(self) -> float | None:
        taxas = self._taxas(self.pneu, +1)
        return sum(taxas) / len(taxas) if taxas else None

    def consumo_por_volta(self) -> float | None:
        taxas = self._taxas(self.combustivel, -1)
        return median(taxas) if taxas else None

    def snapshot(self, *, volta_atual: int | None, total_voltas: int,
                 progresso_volta: float, desgaste_agora: float | None,
                 combustivel_agora: float | None, mfd_voltas: float | None,
                 pit_ideal: int, pit_limite: int, corrida: bool,
                 limite_pneu: float = LIMITE_PNEU_PADRAO) -> dict:
        """Retrato pro overlay. `progresso_volta` vai de 0 a 1."""
        progresso_volta = max(0.0, min(1.0, progresso_volta))

        # ---------------------------------------------- pneu
        taxa = self.desgaste_por_volta()
        pneu = prever_pneu({
            "desgaste": None if desgaste_agora is None else round(desgaste_agora, 1),
            "por_volta": None if taxa is None else round(taxa, 2),
            "volta": volta_atual, "progresso": round(progresso_volta, 3),
        }, limite_pneu)

        # ---------------------------------------------- combustivel
        combustivel = None
        if corrida and total_voltas and volta_atual:
            consumo = self.consumo_por_volta()
            faltam = max(0.0, total_voltas - volta_atual + 1 - progresso_volta)
            combustivel = {"kg": None if combustivel_agora is None
                           else round(combustivel_agora, 2),
                           "por_volta": None if consumo is None else round(consumo, 3),
                           "voltas_faltando": round(faltam, 1),
                           "voltas_no_tanque": None, "sobra_voltas": None,
                           "alvo_por_volta": None, "mfd": mfd_voltas,
                           "estado": "medindo"}
            if consumo and combustivel_agora is not None:
                no_tanque = combustivel_agora / consumo
                sobra = no_tanque - faltam
                combustivel["voltas_no_tanque"] = round(no_tanque, 1)
                combustivel["sobra_voltas"] = round(sobra, 2)
                if faltam > 0:
                    combustivel["alvo_por_volta"] = round(combustivel_agora / faltam, 3)
                combustivel["estado"] = ("falta" if sobra < 0 else
                                         "apertado" if sobra < MARGEM_APERTADA else "ok")

        # ---------------------------------------------- janela de pit do jogo
        janela = None
        if corrida and (pit_ideal or pit_limite):
            janela = {"ideal": pit_ideal or None, "ultima": pit_limite or None}

        return {"pneu": pneu, "combustivel": combustivel, "janela_pit": janela}
