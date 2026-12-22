"""Poe acento nos comunicados na hora de mostrar.

O narrador do Race Control grava os textos sem acento desde a epoca do terminal
do Windows, e o banco do usuario esta cheio deles. Corrigir na leitura vale
tambem pras corridas antigas. So entram palavras que o narrador usa.
"""

import re

_PALAVRAS = """advertência advertências aerodinâmico alteração câmbio céu colisão comissários
classificação contramão crítico cronômetro desclassificação destruída direção está única único formação infração
intermediário inválido mecânica médio méxico mínima mônaco mudança não obrigatório português posição posições provável próxima
punição punições rápida saída sessão vários vitória você média""".split()
_SEM = str.maketrans("áâãàéêíóôõúçÁÂÃÉÊÍÓÔÕÚÇ", "aaaaeeioooucAAAEEIOOOUC")
_MAPA = {p.translate(_SEM): p for p in _PALAVRAS}
_RE = re.compile(r"\b(" + "|".join(_MAPA) + r")\b", re.IGNORECASE)


def _troca(m: re.Match) -> str:
    certa = _MAPA[m.group().lower()]
    return certa.capitalize() if m.group()[0].isupper() else certa


def acentuar(texto: str | None) -> str | None:
    return _RE.sub(_troca, texto) if texto else texto


def eventos(lista: list[dict]) -> list[dict]:
    for e in lista:
        e["headline"] = acentuar(e["headline"])
        e["body"] = acentuar(e["body"])
    return lista
