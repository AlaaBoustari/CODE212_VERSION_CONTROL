import unittest

from canary import centile, decider, resumer


def resume(p95=5.0, requetes=120, erreurs=0.0):
    return {"requetes": requetes, "p50_ms": 3.0, "p95_ms": p95, "taux_erreur": erreurs}


class RegleCanaryTest(unittest.TestCase):
    def decision(self, temoin, candidate, duree=60):
        return decider(temoin, candidate, duree)[0]

    def test_seuil_inclus(self):
        self.assertEqual("PROMOUVOIR", self.decision(resume(), resume(300.0)))
        self.assertEqual("INTERROMPRE", self.decision(resume(), resume(300.1)))

    def test_erreurs(self):
        self.assertEqual("INTERROMPRE", self.decision(resume(), resume(erreurs=0.02)))

    def test_pas_de_decision_sans_assez_de_donnees(self):
        self.assertEqual("NON_CONCLUANT", self.decision(resume(), resume(900.0, requetes=99)))
        self.assertEqual("NON_CONCLUANT", self.decision(resume(), resume(), duree=59))

    def test_stable_hors_seuil(self):
        self.assertEqual("NON_CONCLUANT", self.decision(resume(400.0), resume(400.0)))

    def test_centile_et_resume(self):
        self.assertEqual(95, centile(range(1, 101), 95))
        mesures = [{"latence_ms": 1.0, "statut": 200}] * 3 + [{"latence_ms": 9.0, "statut": 0}]
        self.assertEqual({"requetes": 4, "p50_ms": 1.0, "p95_ms": 9.0, "taux_erreur": 0.25}, resumer(mesures))


if __name__ == "__main__":
    unittest.main()
