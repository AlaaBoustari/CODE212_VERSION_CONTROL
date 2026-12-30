#!/usr/bin/env python3
"""Chantier 6 : production des données réelles (exécution locale, sans Jenkins ni cluster).

  python ci/demo_chantier6.py livraison     livre V1, V2 et V3 et exporte leurs événements
  python ci/demo_chantier6.py comparaison   chronomètre le build avant et après l'amélioration

Tout se passe dans un clone sous work/chantier-six/. La branche courante n'est pas modifiée.
Le calcul des indicateurs est fait ensuite par ci/livraison.py.
"""
import argparse
import csv
import json
import os
import re
import secrets
import shutil
import subprocess
import sys
import time
import urllib.request
from datetime import datetime
from pathlib import Path

RACINE = Path(__file__).resolve().parent.parent
PROJET = "reservations-chantier6"
VALIDATEUR = "validateur-demo"
REGISTRE, BASE, RECETTE = "code212-chantier6-registry", "code212-chantier6-suivi", "code212-chantier6-recette"
PORT_REGISTRE, PORT_BASE = 5052, 55436
PORTS_RECETTE = {"V2": 18086, "V3": 18087}
# Amélioration comparée, identique à celle du Jenkinsfile : JVM courtes, compilation C1 seule.
OPTIONS_JVM = "-XX:TieredStopAtLevel=1 -XX:+UseSerialGC"
COLONNES = ("projet", "revision", "commit_sha", "evenement", "horodatage", "build", "digest")
COLONNES_RUNS = ("run", "variante", "commit_sha", "debut", "duree_s", "code_retour", "tests",
                 "sbom", "telechargements")


def maintenant():
    return datetime.now().astimezone().isoformat(timespec="seconds")


def executer(*commande, cwd=None, env=None, code_attendu=0):
    """Exécute une commande et renvoie sa sortie. Un code inattendu arrête la démonstration."""
    programme = shutil.which(commande[0]) or commande[0]
    fini = subprocess.run([programme, *map(str, commande[1:])], cwd=cwd, env=env, text=True,
                          encoding="utf-8", errors="replace", stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    if code_attendu is not None and fini.returncode != code_attendu:
        raise RuntimeError(f"{commande[0]} {commande[1]} : code {fini.returncode}\n{fini.stdout[-3000:]}{fini.stderr[-2000:]}")
    return fini


def cloner(dossier):
    source = dossier / "source"
    executer("git", "clone", "-q", RACINE, source)
    return source


def maven(source, journal, optimise):
    """Lance la même suite que Jenkins. Renvoie (code, durée, tests, téléchargements)."""
    env = {k: v for k, v in os.environ.items() if k != "JAVA_TOOL_OPTIONS"}
    if optimise:
        env["JAVA_TOOL_OPTIONS"] = OPTIONS_JVM
    debut = time.monotonic()
    fini = executer("mvn", "-B", "clean", "verify", cwd=source, env=env, code_attendu=None)
    duree = time.monotonic() - debut
    texte = fini.stdout + fini.stderr
    journal.write_text(texte, encoding="utf-8")
    totaux = re.findall(r"Tests run: (\d+), Failures: \d+, Errors: \d+, Skipped: \d+\s*$", texte, re.M)
    return fini.returncode, duree, int(totaux[-1]) if totaux else 0, texte.count("Downloading from")


def comparaison(dossier, paires):
    source = cloner(dossier)
    sha = executer("git", "rev-parse", "HEAD", cwd=source).stdout.strip()
    # Un run de chauffe non compté, puis des paires dont l'ordre s'inverse pour limiter la dérive.
    plan = ["chauffe"]
    for i in range(paires):
        plan += ["avant", "apres"] if i % 2 == 0 else ["apres", "avant"]
    with open(dossier / "runs.csv", "w", newline="", encoding="utf-8") as fichier:
        sortie = csv.DictWriter(fichier, COLONNES_RUNS, lineterminator="\n")
        sortie.writeheader()
        for numero, variante in enumerate(plan):
            debut = maintenant()
            code, duree, tests, telechargements = maven(source, dossier / f"run-{numero:02}-{variante}.log",
                                                       variante == "apres")
            sortie.writerow(dict(zip(COLONNES_RUNS, (
                numero, variante, sha, debut, f"{duree:.1f}", code, tests,
                "oui" if (source / "target/bom.json").exists() else "non", telechargements))))
            fichier.flush()
            print(f"run {numero:02} {variante:8} {duree:6.1f} s  code {code}  {tests} tests", flush=True)


class Livraison:
    def __init__(self, dossier):
        self.dossier = dossier
        self.source = cloner(dossier)
        self.outil = dossier / "outil"
        self.evenements = dossier / "evenements.csv"
        self.parcours = {}  # commit -> états successifs
        self.versions = {}
        with open(self.evenements, "w", newline="", encoding="utf-8") as fichier:
            csv.writer(fichier, lineterminator="\n").writerow(COLONNES)
        self.env = dict(os.environ, CODE212_DB_URL=f"jdbc:postgresql://127.0.0.1:{PORT_BASE}/postgres",
                        CODE212_DB_USER="postgres", CODE212_DB_PASSWORD=secrets.token_hex(16))

    def noter(self, revision, sha, evenement, horodatage=None, build="", digest=""):
        horodatage = horodatage or maintenant()
        with open(self.evenements, "a", newline="", encoding="utf-8") as fichier:
            csv.writer(fichier, lineterminator="\n").writerow(
                (PROJET, revision, sha, evenement, horodatage, build, digest))
        print(f"{horodatage}  {revision}  {evenement:13} {sha[:7]} {digest[:19]}", flush=True)

    def projets(self, *arguments, refus=False):
        """CLI des chantiers 1 à 4, compilée depuis la révision de départ et non depuis la version testée."""
        chemin = os.pathsep.join((str(self.outil / "reservations-1.0.0.jar"), str(self.outil / "lib" / "*")))
        # Encodage imposé : sous Windows, Java écrirait les accents dans la page de code locale.
        fini = executer("java", "-Dstdout.encoding=UTF-8", "-Dstderr.encoding=UTF-8", "-cp", chemin,
                        "ma.uca.code212.projets.Projets", *arguments, env=self.env, code_attendu=1 if refus else 0)
        if refus:
            erreur = re.search(r"IllegalStateException: (.*)", fini.stderr)
            if not erreur:
                raise RuntimeError(f"Refus attendu, autre erreur obtenue :\n{fini.stderr[-2000:]}")
            return erreur.group(1).strip()
        # Les commandes de suivi affichent la ligne de la table soumission : on en garde les changements d'état.
        for ligne in fini.stdout.splitlines():
            if ligne.startswith("{") and '"statut"' in ligne:
                etat = json.loads(ligne)
                parcours = self.parcours.setdefault(etat["commit"], [])
                if etat["statut"] not in parcours:
                    parcours.append(etat["statut"])
        return fini.stdout

    def attribuer_labels(self, versions):
        """Le validateur (simulé) demande le Product Label pour chaque version. Seule V2 doit l'obtenir."""
        digest_v2 = versions["V2"]["digest"]
        lignes = ["Parcours des états enregistrés dans PostgreSQL"]
        for revision, v in versions.items():
            lignes.append(f"{revision}  {v['sha'][:7]}  build {v['build']}  " + " -> ".join(self.parcours[v["sha"]]))
        lignes += ["", "Demande de Product Label (validateur simulé)"]
        for revision, v in versions.items():
            # V1 n'a pas d'image : la demande est faite avec le digest de V2, qui ne doit pas suffire.
            demande = ("attribuer-label", PROJET, v["sha"], v["build"], v["digest"] or digest_v2, VALIDATEUR)
            if revision == "V2":
                label = json.loads(self.projets(*demande).strip().splitlines()[-1])
                (self.dossier / "V2-product-label.json").write_text(
                    json.dumps(label, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
                lignes += [f"{revision}  ATTRIBUÉ", f"    commit      {label['commit']}",
                           f"    build       {label['buildNumber']}", f"    digest      {label['digest']}",
                           f"    validateur  {label['validateur']}", f"    date        {label['attribueLe']}"]
            else:
                lignes.append(f"{revision}  {self.projets(*demande, refus=True)}")
        texte = "\n".join(lignes) + "\n"
        (self.dossier / "product-label.txt").write_text(texte, encoding="utf-8")
        print("\n" + texte)

    def preparer(self):
        executer("mvn", "-B", "-Dmaven.test.skip=true", "clean", "package", cwd=self.source)
        shutil.copytree(self.source / "target/lib", self.outil / "lib")
        shutil.copy(self.source / "target/reservations-1.0.0.jar", self.outil)
        nettoyer()
        executer("docker", "run", "-d", "--name", REGISTRE, "--label", "code212.chantier=6",
                 "-p", f"127.0.0.1:{PORT_REGISTRE}:5000", "registry:2")
        executer("docker", "run", "-d", "--name", BASE, "--label", "code212.chantier=6",
                 "-e", "POSTGRES_PASSWORD=" + self.env["CODE212_DB_PASSWORD"],
                 "-p", f"127.0.0.1:{PORT_BASE}:5432", "postgres:16-alpine")
        attendre(f"http://127.0.0.1:{PORT_REGISTRE}/v2/", 30)
        for _ in range(30):
            # -h force TCP : le serveur temporaire d'initialisation n'écoute que sur le socket.
            if executer("docker", "exec", BASE, "pg_isready", "-h", "127.0.0.1", code_attendu=None).returncode == 0:
                return
            time.sleep(1)
        raise RuntimeError("PostgreSQL inaccessible")

    def committer(self, message, fichier, contenu):
        chemin = self.source / fichier
        chemin.write_text(contenu, encoding="utf-8", newline="\n")
        executer("git", "add", "--", fichier, cwd=self.source)
        executer("git", "commit", "-q", "-m", message, cwd=self.source)
        return executer("git", "show", "-s", "--format=%H %cI", cwd=self.source).stdout.split()

    def livrer(self, revision, build, sha, date_commit):
        self.noter(revision, sha, "COMMIT", date_commit)
        self.versions[revision] = {"sha": sha, "build": build, "digest": ""}
        self.projets("soumettre", PROJET, sha)
        self.noter(revision, sha, "BUILD_DEBUT", build=build)
        code, _, _, _ = maven(self.source, self.dossier / f"{revision}-maven.log", True)
        resultat = self.dossier / f"{revision}-resultat-build.json"
        resultat.write_text(json.dumps({"commit": sha, "buildNumber": build, "passed": code == 0}), encoding="utf-8")
        self.projets("resultat", PROJET, sha, resultat)
        self.noter(revision, sha, "BUILD_OK" if code == 0 else "BUILD_KO", build=build)
        if code != 0:
            return "TO_FIX"

        # Chantier 3 : image, digest du registre et provenance.
        image, meta = f"localhost:{PORT_REGISTRE}/code212/reservations", self.dossier / f"{revision}-metadata.json"
        provenance = self.dossier / f"{revision}-provenance.json"
        executer("docker", "buildx", "build", "--push", "--provenance=false", "--sbom=false",
                 "--label", f"org.opencontainers.image.revision={sha}", "--tag", f"{image}:{sha}",
                 "--metadata-file", meta, ".", cwd=self.source)
        reference = self.projets("provenance", sha, build, image, meta, provenance).strip()
        digest = self.versions[revision]["digest"] = reference.split("@")[1]
        self.projets("verifier", provenance, sha, build, reference)
        self.projets("digest", PROJET, sha, build, digest)

        # Chantier 4 : autorisation (automatique ici), puis recette locale par digest.
        self.projets("autoriser-recette", PROJET, sha, build, digest)
        self.noter(revision, sha, "DEPLOIEMENT", build=build, digest=digest)
        nom, port = f"{RECETTE}-{revision.lower()}", PORTS_RECETTE[revision]
        executer("docker", "run", "-d", "--name", nom, "--label", "code212.chantier=6",
                 "-p", f"127.0.0.1:{port}:8080", reference)
        lancee = executer("docker", "inspect", "--format", "{{.Config.Image}}", nom).stdout.strip()
        saine = lancee == reference and attendre(f"http://127.0.0.1:{port}/health", 30, erreur=False)
        fin = maintenant()
        self.projets("resultat-recette", PROJET, sha, build, digest, str(saine).lower())
        self.noter(revision, sha, "READY" if saine else "DEPLOY_FAILED", fin, build, digest)
        return "READY" if saine else "DEPLOY_FAILED"

    def derouler(self):
        self.preparer()
        depart = executer("git", "rev-parse", "HEAD", cwd=self.source).stdout.strip()
        executer("git", "switch", "-q", "-c", "demo/chantier-six", cwd=self.source)
        migration = "src/main/resources/db/migration/V4__index_statut.sql"
        dockerfile = (self.source / "Dockerfile").read_text(encoding="utf-8")
        etats = {}
        # V1 : colonne inexistante, Flyway échoue dans DepotSoumissionsTest.
        etats["V1"] = self.livrer("V1", 1, *self.committer(
            "demo(chantier-six): V1, index sur une colonne inexistante", migration,
            "CREATE INDEX soumission_statut_idx ON soumission (statu);\n"))
        etats["V2"] = self.livrer("V2", 2, *self.committer(
            "demo(chantier-six): V2, corriger la colonne de l'index", migration,
            "CREATE INDEX soumission_statut_idx ON soumission (statut);\n"))
        # V3 : tests verts, mais le service n'écoute que dans le conteneur. Seule la recette le voit.
        etats["V3"] = self.livrer("V3", 3, *self.committer(
            "demo(chantier-six): V3, adresse d'écoute incorrecte dans l'image", "Dockerfile",
            dockerfile.replace("CODE212_HTTP_HOST=0.0.0.0", "CODE212_HTTP_HOST=127.0.0.1")))
        v2_accessible = attendre(f"http://127.0.0.1:{PORTS_RECETTE['V2']}/health", 5, erreur=False)
        table = executer("docker", "exec", BASE, "psql", "-U", "postgres", "--csv", "-c",
                         "SELECT * FROM soumission ORDER BY build_number").stdout
        (self.dossier / "soumissions.csv").write_text(table, encoding="utf-8", newline="\n")
        # Les SHA restent vérifiables sans ajouter ces commits de démonstration à l'historique.
        executer("git", "bundle", "create", self.dossier / "versions.bundle",
                 f"{depart}..demo/chantier-six", cwd=self.source)
        print(f"\n{table}\nV2 accessible après l'échec de V3 : {v2_accessible}")
        if etats != {"V1": "TO_FIX", "V2": "READY", "V3": "DEPLOY_FAILED"} or not v2_accessible:
            raise RuntimeError(f"Parcours inattendu : {etats}")
        self.attribuer_labels(self.versions)


def attendre(url, secondes, erreur=True):
    limite = time.monotonic() + secondes
    while time.monotonic() < limite:
        try:
            with urllib.request.urlopen(url, timeout=2) as reponse:
                if reponse.status == 200:
                    return True
        except OSError:
            pass
        time.sleep(0.5)
    if erreur:
        raise RuntimeError(f"Service inaccessible : {url}")
    return False


def nettoyer():
    """Supprime uniquement les conteneurs portant le label de ce chantier."""
    noms = executer("docker", "ps", "-aq", "--filter", "label=code212.chantier=6").stdout.split()
    if noms:
        executer("docker", "rm", "-f", "-v", *noms)


def main():
    parseur = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parseur.add_argument("mode", choices=("livraison", "comparaison"))
    parseur.add_argument("--paires", type=int, default=5, help="runs par variante (comparaison)")
    options = parseur.parse_args()
    dossier = RACINE / "work/chantier-six" / f"{datetime.now():%Y%m%d-%H%M%S}-{options.mode}"
    dossier.mkdir(parents=True)
    if options.mode == "comparaison":
        comparaison(dossier, options.paires)
    else:
        try:
            Livraison(dossier).derouler()
        finally:
            nettoyer()
    print(f"Preuves : {dossier}")


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    main()
