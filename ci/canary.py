#!/usr/bin/env python3
"""Chantier 5 : simulation locale d'un déploiement progressif (sans cluster).

Un routeur simulé répartit la charge entre deux conteneurs. Sur 5 requêtes, 1 va à la
candidate (20 %) et 4 à la stable. Une de ces 4 sert de témoin : elle part en même temps
que celle de la candidate, sur la même route. La comparaison porte donc sur deux
échantillons de même taille. La règle est appliquée à la fin de la fenêtre d'observation.

Codes de sortie : 0 PROMOUVOIR, 1 INTERROMPRE, 2 NON_CONCLUANT ou erreur.
"""
import argparse
import csv
import http.client
import json
import math
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime

# Règle fixée avant les mesures.
SEUIL_P95_MS = 300.0
ERREURS_MAX = 0.01
DUREE_S = 60
MIN_REQUETES = 100

CYCLE_S = 0.5
PAR_CYCLE = 5
ROUTES = ("/materiels", "/reservations")
COLONNES = ("instant_s", "cible", "groupe", "route", "statut", "latence_ms")


def centile(valeurs, p):
    """Centile par rang : plus petite mesure couvrant au moins p % de l'échantillon."""
    triees = sorted(valeurs)
    return triees[max(0, math.ceil(p / 100 * len(triees)) - 1)]


def resumer(mesures):
    if not mesures:
        return {"requetes": 0, "p50_ms": None, "p95_ms": None, "taux_erreur": None}
    latences = [m["latence_ms"] for m in mesures]
    erreurs = sum(m["statut"] != 200 for m in mesures)
    return {"requetes": len(mesures), "p50_ms": round(centile(latences, 50), 1),
            "p95_ms": round(centile(latences, 95), 1), "taux_erreur": round(erreurs / len(mesures), 4)}


def decider(temoin, candidate, duree_s):
    """Renvoie (décision, motif). Le témoin doit lui aussi respecter le seuil."""
    if duree_s < DUREE_S:
        return "NON_CONCLUANT", f"observation de {duree_s:.0f} s, minimum {DUREE_S} s"
    for nom, resume in (("stable", temoin), ("candidate", candidate)):
        if resume["requetes"] < MIN_REQUETES:
            return "NON_CONCLUANT", f"{resume['requetes']} requêtes sur {nom}, minimum {MIN_REQUETES}"
    if temoin["p95_ms"] > SEUIL_P95_MS or temoin["taux_erreur"] > ERREURS_MAX:
        return "NON_CONCLUANT", "la version stable ne respecte pas elle-même la règle"
    if candidate["taux_erreur"] > ERREURS_MAX:
        return "INTERROMPRE", f"taux d'erreur {candidate['taux_erreur']:.1%} > {ERREURS_MAX:.0%}"
    if candidate["p95_ms"] > SEUIL_P95_MS:
        return "INTERROMPRE", f"p95 {candidate['p95_ms']} ms > seuil {SEUIL_P95_MS:.0f} ms"
    return "PROMOUVOIR", f"p95 {candidate['p95_ms']} ms <= seuil {SEUIL_P95_MS:.0f} ms"


def appeler(port, route, delai_max=10):
    """Une requête GET, connexion comprise. Statut 0 si le service ne répond pas."""
    debut = time.perf_counter()
    connexion = http.client.HTTPConnection("127.0.0.1", port, timeout=delai_max)
    try:
        connexion.request("GET", route)
        reponse = connexion.getresponse()
        reponse.read()
        statut = reponse.status
    except (OSError, http.client.HTTPException):
        statut = 0
    finally:
        connexion.close()
    return statut, (time.perf_counter() - debut) * 1000


def observer(ports, duree_s):
    depart = time.perf_counter()

    def mesurer(instant, cible, groupe, route):
        time.sleep(max(0, depart + instant - time.perf_counter()))
        statut, latence = appeler(ports[cible], route)
        return dict(zip(COLONNES, (round(instant, 2), cible, groupe, route, statut, round(latence, 2))))

    taches = []
    with ThreadPoolExecutor(max_workers=32) as executeur:
        for cycle in range(math.ceil(duree_s / CYCLE_S)):
            instant, route = cycle * CYCLE_S, ROUTES[cycle % len(ROUTES)]
            time.sleep(max(0, depart + instant - time.perf_counter()))
            taches.append(executeur.submit(mesurer, instant, "candidate", "candidate", route))
            taches.append(executeur.submit(mesurer, instant, "stable", "temoin", route))
            for rang in range(2, PAR_CYCLE):
                decale = instant + (rang - 1) * CYCLE_S / (PAR_CYCLE - 1)
                taches.append(executeur.submit(mesurer, decale, "stable", "reste", route))
        time.sleep(max(0, depart + duree_s - time.perf_counter()))
        mesures = [tache.result() for tache in taches]
    return mesures, time.perf_counter() - depart


def docker(*arguments):
    return subprocess.run(["docker", *arguments], check=True, capture_output=True, text=True).stdout.strip()


def main():
    options = argparse.ArgumentParser(description="Simulation locale d'un déploiement progressif")
    options.add_argument("--cas", required=True)
    options.add_argument("--commit", required=True)
    options.add_argument("--port-stable", type=int, default=8081)
    options.add_argument("--port-candidate", type=int, default=8082)
    options.add_argument("--conteneur-stable", required=True)
    options.add_argument("--conteneur-candidate", required=True)
    options.add_argument("--duree", type=float, default=DUREE_S)
    options.add_argument("--sortie", required=True, help="préfixe des fichiers .json et .csv")
    o = options.parse_args()
    ports = {"stable": o.port_stable, "candidate": o.port_candidate}
    images = {c: docker("inspect", "--format", "{{.Config.Image}}", nom)
              for c, nom in (("stable", o.conteneur_stable), ("candidate", o.conteneur_candidate))}
    sante = {c: appeler(p, "/health")[0] for c, p in ports.items()}
    if set(sante.values()) != {200}:
        sys.exit(f"Conteneur non prêt : {sante}")
    for port in ports.values():  # Le démarrage de la JVM ne doit pas compter dans les mesures.
        for i in range(20):
            appeler(port, ROUTES[i % len(ROUTES)])

    debut = datetime.now().astimezone().isoformat(timespec="seconds")
    mesures, duree = observer(ports, o.duree)
    groupe = {g: resumer([m for m in mesures if m["groupe"] == g]) for g in ("temoin", "candidate")}
    part = sum(m["cible"] == "candidate" for m in mesures) / len(mesures)
    decision, motif = decider(groupe["temoin"], groupe["candidate"], duree)

    # Sans promotion, tout le trafic revient à la stable et la candidate est arrêtée.
    if decision != "PROMOUVOIR":
        docker("stop", o.conteneur_candidate)
    etat = docker("inspect", "--format", "{{.State.Status}}", o.conteneur_candidate)
    apres = [appeler(o.port_stable, ROUTES[i % len(ROUTES)])[0] for i in range(20)]
    stable_ok = apres.count(200)

    rapport = {
        "mode": "simulation locale du déploiement progressif, deux conteneurs Docker, sans cluster",
        "cas": o.cas, "commit": o.commit, "debut": debut, "images": images,
        "regle": {"metrique": "latence p95", "seuil_ms": SEUIL_P95_MS, "erreurs_max": ERREURS_MAX,
                  "duree_s": DUREE_S, "min_requetes": MIN_REQUETES, "part_candidate": 1 / PAR_CYCLE},
        "duree_observee_s": round(duree, 1), "requetes_totales": len(mesures),
        "part_candidate_observee": round(part, 3), "stable_temoin": groupe["temoin"],
        "candidate": groupe["candidate"], "sante_candidate_avant": sante["candidate"],
        "decision": decision, "motif": motif, "etat_candidate_apres": etat,
        "stable_apres_decision": f"{stable_ok}/{len(apres)} réponses HTTP 200",
    }
    with open(o.sortie + ".json", "w", encoding="utf-8") as fichier:
        json.dump(rapport, fichier, ensure_ascii=False, indent=2)
        fichier.write("\n")
    with open(o.sortie + ".csv", "w", encoding="utf-8", newline="") as fichier:
        ecrivain = csv.DictWriter(fichier, COLONNES, lineterminator="\n")
        ecrivain.writeheader()
        ecrivain.writerows(sorted(mesures, key=lambda m: (m["instant_s"], m["groupe"])))

    print(f"CHANTIER 5 | {o.cas} | commit {o.commit[:7]} | {debut}")
    print("Mode : simulation locale, deux conteneurs Docker, sans cluster")
    print(f"Image : {images['candidate'].split('@')[-1][:26]}...  (identique : {images['stable'] == images['candidate']})")
    print(f"Règle : p95 <= {SEUIL_P95_MS:.0f} ms, erreurs <= {ERREURS_MAX:.0%}, {DUREE_S} s, {MIN_REQUETES} requêtes minimum")
    print(f"Trafic : {len(mesures)} requêtes en {duree:.1f} s, dont {part:.0%} vers la candidate\n")
    print(f"{'version':<12}{'requêtes':>10}{'p50 (ms)':>12}{'p95 (ms)':>12}{'erreurs':>10}")
    for nom, r in (("stable", groupe["temoin"]), ("candidate", groupe["candidate"])):
        print(f"{nom:<12}{r['requetes']:>10}{r['p50_ms']:>12}{r['p95_ms']:>12}{r['taux_erreur']:>10.1%}")
    print(f"\n/health de la candidate avant la mesure : HTTP {sante['candidate']}")
    print(f"DÉCISION : {decision} ({motif})")
    print(f"Conteneur candidate : {etat}")
    print(f"Stable après la décision : {stable_ok}/{len(apres)} réponses HTTP 200")
    if stable_ok != len(apres):
        sys.exit("La version stable ne répond plus correctement")
    return {"PROMOUVOIR": 0, "INTERROMPRE": 1}.get(decision, 2)


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    try:
        sys.exit(main())
    except subprocess.CalledProcessError as erreur:
        print(erreur.stderr, file=sys.stderr)
        sys.exit(2)
    except SystemExit as fin:
        if isinstance(fin.code, str):
            print(fin.code, file=sys.stderr)
            sys.exit(2)
        raise
