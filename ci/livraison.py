#!/usr/bin/env python3
"""Chantier 6 : délai et fréquence de livraison, comparaison avant/après.

  python ci/livraison.py indicateurs EVENEMENTS.csv --debut ISO --fin ISO [--json SORTIE]
  python ci/livraison.py comparer RUNS.csv [--json SORTIE]

Délai = instant READY - instant COMMIT, uniquement pour les versions READY.
Fréquence = versions READY dans [début, fin[ divisées par la durée de la période en jours.
"""
import argparse
import csv
import json
import re
import statistics
import sys
from datetime import datetime

EVENEMENTS = ("COMMIT", "BUILD_DEBUT", "BUILD_OK", "BUILD_KO", "DEPLOIEMENT", "READY", "DEPLOY_FAILED")
# Événements exigés avant chaque étape.
PREALABLES = {"BUILD_DEBUT": "COMMIT", "BUILD_OK": "BUILD_DEBUT", "BUILD_KO": "BUILD_DEBUT",
              "DEPLOIEMENT": "BUILD_OK", "READY": "DEPLOIEMENT", "DEPLOY_FAILED": "DEPLOIEMENT"}
STATUTS = (("READY", "READY"), ("DEPLOY_FAILED", "DEPLOY_FAILED"), ("DEPLOIEMENT", "DEPLOYING"),
           ("BUILD_KO", "TO_FIX"), ("BUILD_OK", "VERIFIED"), ("COMMIT", "VERIFYING"))


def instant(texte):
    valeur = datetime.fromisoformat(texte)
    if valeur.tzinfo is None:
        raise ValueError(f"Fuseau horaire manquant : {texte}")
    return valeur


def lire(chemin):
    with open(chemin, newline="", encoding="utf-8-sig") as fichier:
        return list(csv.DictReader(fichier))


def reconstituer(lignes):
    """Regroupe les événements par projet et révision, et refuse toute rupture de traçabilité."""
    versions = {}
    for ligne in lignes:
        cle, nom = (ligne["projet"], ligne["revision"]), ligne["evenement"]
        ou = f"{cle[1]} {nom}"
        if nom not in EVENEMENTS:
            raise ValueError(f"{ou} : événement inconnu")
        if not re.fullmatch(r"[0-9a-f]{40}", ligne["commit_sha"]):
            raise ValueError(f"{ou} : SHA complet attendu")
        version = versions.setdefault(cle, {"projet": cle[0], "revision": cle[1], "commit": ligne["commit_sha"],
                                            "build": None, "digest": None, "dates": {}})
        if ligne["commit_sha"] != version["commit"]:
            raise ValueError(f"{ou} : SHA différent de celui de la révision")
        if nom in version["dates"]:
            raise ValueError(f"{ou} : événement en double")
        for champ, requis in (("build", nom != "COMMIT"), ("digest", nom in ("DEPLOIEMENT", "READY", "DEPLOY_FAILED"))):
            valeur = ligne[champ] or None
            if requis and valeur is None:
                raise ValueError(f"{ou} : {champ} manquant")
            if valeur and version[champ] and valeur != version[champ]:
                raise ValueError(f"{ou} : {champ} différent de celui de la révision")
            version[champ] = version[champ] or valeur
        version["dates"][nom] = instant(ligne["horodatage"])
    for version in versions.values():
        dates = version["dates"]
        if "COMMIT" not in dates:
            raise ValueError(f"{version['revision']} : COMMIT manquant")
        for nom, avant in PREALABLES.items():
            if nom in dates and (avant not in dates or dates[nom] < dates[avant]):
                raise ValueError(f"{version['revision']} : {nom} sans {avant} antérieur")
        for a, b in (("BUILD_OK", "BUILD_KO"), ("READY", "DEPLOY_FAILED")):
            if a in dates and b in dates:
                raise ValueError(f"{version['revision']} : {a} et {b} incompatibles")
        version["statut"] = next(statut for nom, statut in STATUTS if nom in dates)
    return list(versions.values())


def indicateurs(lignes, debut, fin):
    if fin <= debut:
        raise ValueError("La fin de la période doit suivre son début")
    detail, delais = [], []
    for version in reconstituer(lignes):
        dates = version["dates"]
        livree = "READY" in dates and debut <= dates["READY"] < fin
        delai = (dates["READY"] - dates["COMMIT"]).total_seconds() if livree else None
        if livree:
            delais.append(delai)
        detail.append({**{c: version[c] for c in ("projet", "revision", "commit", "build", "digest", "statut")},
                       "compte": livree, "delai_s": delai})
    jours = (fin - debut).total_seconds() / 86400
    return {"periode": {"debut": debut.isoformat(), "fin": fin.isoformat(), "jours": round(jours, 4)},
            "versions": detail, "livraisons": len(delais),
            "delai_median_s": statistics.median(delais) if delais else None,
            "frequence_par_jour": round(len(delais) / jours, 4)}


def comparer(lignes):
    """Compare les runs verts. La chauffe est ignorée ; un run en échec invalide la comparaison."""
    mesures = [ligne for ligne in lignes if ligne["variante"] in ("avant", "apres")]
    for champ in ("commit_sha", "tests", "sbom"):
        if len({ligne[champ] for ligne in mesures}) != 1:
            raise ValueError(f"Runs non comparables : {champ} varie")
    if any(ligne["code_retour"] != "0" for ligne in mesures):
        raise ValueError("Runs non comparables : au moins un build a échoué")
    resume = {"commit": mesures[0]["commit_sha"], "tests": int(mesures[0]["tests"]), "sbom": mesures[0]["sbom"]}
    for variante in ("avant", "apres"):
        runs = [ligne for ligne in mesures if ligne["variante"] == variante]
        if not runs:
            raise ValueError(f"Aucun run « {variante} »")
        durees = [float(ligne["duree_s"]) for ligne in runs]
        resume[variante] = {"n": len(durees), "mediane_s": round(statistics.median(durees), 1), "min_s": min(durees),
                            "max_s": max(durees), "telechargements": sum(int(r["telechargements"]) for r in runs)}
    avant, apres = resume["avant"], resume["apres"]
    resume["gain_s"] = round(avant["mediane_s"] - apres["mediane_s"], 1)
    resume["gain_pct"] = round(100 * resume["gain_s"] / avant["mediane_s"], 1)
    resume["plages_disjointes"] = apres["max_s"] < avant["min_s"]
    return resume


def duree(secondes):
    return "-" if secondes is None else f"{int(secondes // 60)} min {int(secondes % 60):02} s"


def afficher_indicateurs(r):
    print(f"Période : {r['periode']['debut']} -> {r['periode']['fin']} ({r['periode']['jours']:g} jour(s))\n")
    print("| Version | Commit | Build | Digest | Statut | Compté | Délai commit-recette |")
    print("| --- | --- | --- | --- | --- | --- | --- |")
    for v in r["versions"]:
        print(f"| {v['revision']} | {v['commit'][:7]} | {v['build'] or '-'} | {(v['digest'] or '-')[:19]} | "
              f"{v['statut']} | {'oui' if v['compte'] else 'non'} | {duree(v['delai_s'])} |")
    print(f"\nLivraisons : {r['livraisons']}\nDélai médian : {duree(r['delai_median_s'])}"
          f"\nFréquence : {r['frequence_par_jour']:g} livraison(s) par jour")


def afficher_comparaison(r):
    print(f"Commit {r['commit'][:7]}, {r['tests']} tests par run, SBOM produit : {r['sbom']}\n")
    print("| Variante | Runs | Médiane | Min | Max | Téléchargements Maven |\n| --- | --- | --- | --- | --- | --- |")
    for nom in ("avant", "apres"):
        v = r[nom]
        print(f"| {nom} | {v['n']} | {v['mediane_s']} s | {v['min_s']} s | {v['max_s']} s | {v['telechargements']} |")
    print(f"\nGain sur la médiane : {r['gain_s']} s ({r['gain_pct']} %)")
    print("Plages disjointes : " + ("oui" if r["plages_disjointes"] else "non, les mesures se recouvrent"))


def main():
    parseur = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    modes = parseur.add_subparsers(dest="mode", required=True)
    mode = modes.add_parser("indicateurs")
    mode.add_argument("csv")
    mode.add_argument("--debut", type=instant, required=True)
    mode.add_argument("--fin", type=instant, required=True)
    mode.add_argument("--json")
    mode = modes.add_parser("comparer")
    mode.add_argument("csv")
    mode.add_argument("--json")
    options = parseur.parse_args()
    if options.mode == "indicateurs":
        resultat = indicateurs(lire(options.csv), options.debut, options.fin)
        afficher_indicateurs(resultat)
    else:
        resultat = comparer(lire(options.csv))
        afficher_comparaison(resultat)
    if options.json:
        with open(options.json, "w", encoding="utf-8", newline="\n") as fichier:
            json.dump(resultat, fichier, ensure_ascii=False, indent=2)
            fichier.write("\n")


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    try:
        main()
    except (ValueError, KeyError) as erreur:
        sys.exit(f"Données refusées : {erreur}")
