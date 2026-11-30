"""Tests de openwebui/fonctions/connexion_scaleway.py (research.md R14) : messages d'erreur en
français, modèles exposés identiques à ceux de openwebui/modele-assistant.toml."""

import importlib.util
import tomllib
import unittest
from pathlib import Path

RACINE = Path(__file__).resolve().parents[1]
_spec = importlib.util.spec_from_file_location(
    "connexion_scaleway", RACINE / "openwebui/fonctions/connexion_scaleway.py"
)
cs = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(cs)


class TestMessageErreur(unittest.TestCase):
    def test_cle_refusee(self):
        corps = b'{"error": {"message": "insufficient permissions to access the resource"}}'
        for code in (401, 403):
            with self.subTest(code=code):
                texte = cs.message_erreur(code, corps)
                self.assertTrue(texte.startswith("Le modèle est inaccessible : la clé"))
                self.assertIn("Prévenez le formateur", texte)
                self.assertIn(f"HTTP {code}, insufficient permissions", texte)

    def test_quota(self):
        texte = cs.message_erreur(429, {"error": {"message": "rate limit"}})
        self.assertIn("quota du modèle est atteint", texte)
        self.assertIn("Patientez une minute", texte)

    def test_panne_ou_reseau(self):
        for code in (None, 500, 502, 503):
            with self.subTest(code=code):
                self.assertIn("ne répond pas", cs.message_erreur(code, "timeout"))
        self.assertIn("Assistant de secours", cs.message_erreur(503))

    def test_trop_volumineux(self):
        self.assertIn("trop volumineuse", cs.message_erreur(413))

    def test_autre_refus(self):
        texte = cs.message_erreur(400, '{"detail": "context length exceeded"}')
        self.assertTrue(texte.startswith("Le modèle a refusé la demande"))
        self.assertIn("context length exceeded", texte)

    def test_sans_detail(self):
        self.assertNotIn("détail pour le formateur", cs.message_erreur(429))

    def test_detail_borne(self):
        self.assertLess(len(cs.message_erreur(500, "x" * 5000)), 600)


class TestModeles(unittest.TestCase):
    def test_modeles_identiques_a_la_configuration(self):
        config = tomllib.loads(
            (RACINE / "openwebui/modele-assistant.toml").read_text(encoding="utf-8")
        )
        self.assertEqual(set(cs.MODELES), {m["base"] for m in config["modele"]})
        self.assertEqual([p["id"] for p in cs.Pipe().pipes()], list(cs.MODELES))

    def test_identifiant_scaleway(self):
        self.assertEqual(
            cs._modele_scaleway("connexion_scaleway.mistral-medium-3.5-128b"),
            "mistral-medium-3.5-128b",
        )
        self.assertEqual(cs._modele_scaleway("mistral-small"), "mistral-small")


if __name__ == "__main__":
    unittest.main()
