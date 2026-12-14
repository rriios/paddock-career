"""Gerencia os tracados aprendidos.

    python -m racecontrol.maps              lista o que ja foi aprendido
    python -m racecontrol.maps --apagar 16  apaga o mapa da pista 16
    python -m racecontrol.maps --apagar tudo

Depois de apagar, a proxima corrida naquela pista redesenha o tracado do zero.
"""

import argparse

from . import appendix as ap
from . import db


def listar(conn):
    rows = conn.execute(
        "SELECT track_id, track_name, points, created_at FROM track_maps "
        "ORDER BY track_name").fetchall()
    if not rows:
        print("Nenhum tracado aprendido ainda.")
        return
    print(f"{'ID':>4}  {'PISTA':22} {'PONTOS':>7}  APRENDIDO EM")
    for r in rows:
        import json
        n = len(json.loads(r["points"]))
        aviso = "  <- poucos pontos, vale redesenhar" if n < 150 else ""
        print(f"{r['track_id']:>4}  {r['track_name']:22} {n:>7}  {r['created_at']}{aviso}")


def apagar(conn, alvo: str):
    if alvo.lower() in ("tudo", "todos", "all"):
        n = conn.execute("DELETE FROM track_maps").rowcount
        conn.commit()
        print(f"{n} tracados apagados. Serao redesenhados na proxima corrida.")
        return
    try:
        track_id = int(alvo)
    except ValueError:
        print(f"'{alvo}' nao e um numero de pista. Use o ID que aparece na lista.")
        return
    n = conn.execute("DELETE FROM track_maps WHERE track_id = ?", (track_id,)).rowcount
    conn.commit()
    nome = ap.TRACKS.get(track_id, f"pista {track_id}")
    if n:
        print(f"Tracado de {nome} apagado. Sera redesenhado na proxima corrida la.")
    else:
        print(f"Nao havia tracado salvo de {nome}.")


def main():
    p = argparse.ArgumentParser(description="Tracados aprendidos pelo Race Control")
    p.add_argument("--apagar", metavar="ID_OU_TUDO",
                   help="ID da pista a apagar, ou 'tudo'")
    args = p.parse_args()
    conn = db.connect()
    if args.apagar:
        apagar(conn, args.apagar)
    else:
        listar(conn)


if __name__ == "__main__":
    main()
