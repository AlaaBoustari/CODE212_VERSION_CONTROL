import unittest
from pathlib import Path

from livraison import comparer, indicateurs, instant, lire

EXEMPLE = Path(__file__).parent.parent / "mesures/chantier-six/exemple-reconstitue.csv"
DEBUT, FIN = instant("2026-12-15T00:00:00+01:00"), instant("2026-12-17T00:00:00+01:00")


def run(variante, duree, **champs):
    return {"variante": variante, "duree_s": str(duree), "commit_sha": "a" * 40, "code_retour": "0",
            "tests": "25", "sbom": "oui", "telechargements": "0", **champs}


class IndicateursTest(unittest.TestCase):
    def setUp(self):
        self.lignes = lire(EXEMPLE)

    def refuse(self, motif):
        with self.assertRaisesRegex(ValueError, motif):
            indicateurs(self.lignes, DEBUT, FIN)

    def test_v2_prend_13_minutes_et_v1_est_exclue(self):
        r = indicateurs(self.lignes, DEBUT, FIN)
        v1, v2 = r["versions"]
        self.assertEqual(("TO_FIX", False, None), (v1["statut"], v1["compte"], v1["delai_s"]))
        self.assertEqual(("READY", True, 13 * 60), (v2["statut"], v2["compte"], v2["delai_s"]))
        self.assertEqual((1, 780, 0.5), (r["livraisons"], r["delai_median_s"], r["frequence_par_jour"]))

    def test_echec_de_deploiement_exclu(self):
        self.lignes[-1]["evenement"] = "DEPLOY_FAILED"
        r = indicateurs(self.lignes, DEBUT, FIN)
        self.assertEqual((0, None), (r["livraisons"], r["delai_median_s"]))

    def test_livraison_hors_periode_exclue(self):
        # La borne de fin est exclue.
        fin = instant("2026-12-15T09:33:00+01:00")
        self.assertEqual(0, indicateurs(self.lignes, DEBUT, fin)["livraisons"])

    def test_fuseaux_differents(self):
        self.lignes[-1]["horodatage"] = "2026-12-15T08:33:00+00:00"
        self.assertEqual(780, indicateurs(self.lignes, DEBUT, FIN)["delai_median_s"])

    def test_ruptures_de_tracabilite_refusees(self):
        for champ, valeur, motif in (("commit_sha", "3" * 40, "SHA différent"), ("build", "9", "build différent"),
                                     ("digest", "sha256:autre", "digest différent"), ("digest", "", "digest manquant"),
                                     ("horodatage", "2026-12-15T09:33:00", "Fuseau"),
                                     ("horodatage", "2026-12-15T09:00:00+01:00", "sans DEPLOIEMENT antérieur")):
            with self.subTest(champ=champ, valeur=valeur):
                self.setUp()
                self.lignes[-1][champ] = valeur
                self.refuse(motif)

    def test_ready_sans_build_vert_refuse(self):
        del self.lignes[5]
        self.refuse("sans BUILD_OK")


class ComparaisonTest(unittest.TestCase):
    def test_medianes_sans_la_chauffe(self):
        r = comparer([run("chauffe", 500), run("avant", 100), run("avant", 90), run("avant", 110),
                      run("apres", 80), run("apres", 70), run("apres", 75)])
        self.assertEqual((100, 75, 25.0, True),
                         (r["avant"]["mediane_s"], r["apres"]["mediane_s"], r["gain_pct"], r["plages_disjointes"]))

    def test_runs_non_comparables(self):
        for champs in ({"sbom": "non"}, {"tests": "24"}, {"code_retour": "1"}, {"commit_sha": "b" * 40}):
            with self.subTest(champs=champs), self.assertRaises(ValueError):
                comparer([run("avant", 100), run("apres", 50, **champs)])


if __name__ == "__main__":
    unittest.main()
