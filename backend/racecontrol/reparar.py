"""Repara resultados gravados sem nome de piloto.

Alguns resultados podem ter sido gravados como "Carro #N" quando os nomes nao
estavam disponiveis no momento da classificacao final. Como os nomes ficam na
tabela de pilotos da mesma sessao, da pra reconstruir sem correr de novo.

    python -m racecontrol.reparar            mostra o que seria corrigido
    python -m racecontrol.reparar --aplicar  corrige de fato
"""

import argparse

from . import db


def diagnosticar(conn):
    """Lista resultados com nome faltando que tem conserto disponivel."""
    quebrados = conn.execute(
        """SELECT r.session_uid, COUNT(*) AS n
             FROM results r
            WHERE r.driver_name LIKE 'Carro #%' OR r.team_name = '-'
            GROUP BY r.session_uid""").fetchall()

    reparaveis = []
    for row in quebrados:
        uid = row["session_uid"]
        tem_nomes = conn.execute(
            """SELECT COUNT(*) FROM drivers
                WHERE session_uid = ? AND name NOT LIKE 'Carro #%'""",
            (uid,)).fetchone()[0]
        info = conn.execute(
            "SELECT track_name, session_label FROM sessions WHERE session_uid = ?",
            (uid,)).fetchone()
        reparaveis.append({
            "uid": uid,
            "faltando": row["n"],
            "tem_nomes": tem_nomes,
            "pista": info["track_name"] if info else "?",
            "sessao": info["session_label"] if info else "?",
        })
    return reparaveis


def reparar(conn, uid) -> int:
    """Copia nome e equipe da tabela de pilotos pro resultado, por indice."""
    return conn.execute(
        """UPDATE results
              SET driver_name = (SELECT d.name FROM drivers d
                                  WHERE d.session_uid = results.session_uid
                                    AND d.vehicle_idx = results.vehicle_idx),
                  team_name   = (SELECT d.team_name FROM drivers d
                                  WHERE d.session_uid = results.session_uid
                                    AND d.vehicle_idx = results.vehicle_idx)
            WHERE session_uid = ?
              AND EXISTS (SELECT 1 FROM drivers d
                           WHERE d.session_uid = results.session_uid
                             AND d.vehicle_idx = results.vehicle_idx
                             AND d.name NOT LIKE 'Carro #%')""",
        (uid,)).rowcount


def reparar_equipes(conn) -> int:
    """Re-resolve nomes de equipe a partir do team_id, usando a tabela atual.

    Serve pra quando o jogo atualiza (ex: grid 2026) e traz IDs de equipe que
    versoes antigas do Race Control ainda nao conheciam, deixando "Equipe 22X".
    Corrige tanto a tabela de pilotos quanto a de resultados.
    """
    from . import appendix as ap
    nomes = {r["team_id"]: r["nome"] for r in conn.execute(
        "SELECT team_id, nome FROM game_teams WHERE nome IS NOT NULL")}
    corrigidos = 0

    # drivers: onde team_name diverge do que a tabela atual diz pro team_id
    for r in conn.execute(
            "SELECT rowid, team_id, team_name FROM drivers").fetchall():
        # nome dado pelo jogador (equipe de mod) vale mais que a tabela
        certo = nomes.get(r["team_id"]) or ap.TEAMS.get(r["team_id"])
        if certo and certo != r["team_name"]:
            conn.execute("UPDATE drivers SET team_name = ? WHERE rowid = ?",
                         (certo, r["rowid"]))
            corrigidos += 1

    # results nao guarda team_id, entao copia da tabela de pilotos por indice
    conn.execute(
        """UPDATE results
              SET team_name = (SELECT d.team_name FROM drivers d
                                WHERE d.session_uid = results.session_uid
                                  AND d.vehicle_idx = results.vehicle_idx)
            WHERE EXISTS (SELECT 1 FROM drivers d
                           WHERE d.session_uid = results.session_uid
                             AND d.vehicle_idx = results.vehicle_idx
                             AND d.team_name NOT LIKE 'Equipe %')""")
    conn.commit()
    return corrigidos


def main():
    p = argparse.ArgumentParser(description="Repara resultados sem nome ou equipe")
    p.add_argument("--aplicar", action="store_true",
                   help="aplica as correcoes (sem isso, so mostra)")
    args = p.parse_args()

    conn = db.connect()
    casos = diagnosticar(conn)

    # 1) equipes desatualizadas (ex: "Equipe 228" apos update do grid 2026)
    from . import appendix as ap
    equipes_ruins = conn.execute(
        "SELECT COUNT(*) FROM drivers WHERE team_name LIKE 'Equipe %'"
    ).fetchone()[0]
    reparaveis_eq = conn.execute(
        "SELECT COUNT(*) FROM drivers WHERE team_name LIKE 'Equipe %' "
        "AND team_id IN ({})".format(",".join(str(k) for k in ap.TEAMS))
    ).fetchone()[0]

    if not casos and not equipes_ruins:
        print("Nada a reparar. Nomes e equipes estao certos.")
        return

    if casos:
        print(f"{len(casos)} corrida(s) com nome de piloto faltando:")
        for c in casos:
            estado = (f"tem {c['tem_nomes']} nomes na sessao"
                      if c["tem_nomes"] else "SEM nomes - nao tem conserto")
            print(f"  {c['pista']} ({c['sessao']}): {c['faltando']} sem nome, {estado}")

    if equipes_ruins:
        print(f"\n{equipes_ruins} registro(s) de piloto com equipe generica "
              f"('Equipe NNN'); {reparaveis_eq} tem conserto na tabela atual.")

    if not args.aplicar:
        print("\nRode de novo com --aplicar para corrigir.")
        return

    print()
    total = 0
    for c in casos:
        if c["tem_nomes"]:
            n = reparar(conn, c["uid"])
            conn.commit()
            print(f"  nomes em {c['pista']}: {n} linhas")
            total += n

    n_eq = reparar_equipes(conn)
    if n_eq:
        print(f"  equipes: {n_eq} registros re-resolvidos")
        total += n_eq

    print(f"\nPronto. {total} correcoes aplicadas. Atualize a pagina do site.")


if __name__ == "__main__":
    main()
