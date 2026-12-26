import tempfile
import unittest
from pathlib import Path

from memory.semantic_store import SemanticMemoryStore


class SemanticMemoryTests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.store = SemanticMemoryStore(Path(self.temp_dir.name) / "test.sqlite3")

    def tearDown(self):
        self.temp_dir.cleanup()

    def test_save_and_retrieve_memory(self):
        saved, reason, changed = self.store.save(
            "preference",
            "Estilo de resposta",
            "Prefere explicações passo a passo.",
            source_text="Prefiro explicações passo a passo.",
        )
        self.assertIsNone(reason)
        self.assertTrue(changed)
        self.assertIsNotNone(saved)
        results = self.store.search("explicações passo a passo")
        self.assertEqual(len(results), 1)
        self.assertEqual(results[0].category, "preference")

    def test_upsert_updates_instead_of_duplicating(self):
        self.store.save("profile", "Projeto", "Está criando o projeto Niki.")
        updated, reason, changed = self.store.save(
            "profile", "Projeto", "Está criando o projeto Niki para Windows."
        )
        self.assertIsNone(reason)
        self.assertTrue(changed)
        self.assertEqual(len(self.store.list_recent()), 1)
        self.assertIn("Windows", updated.value)

    def test_rejects_credentials(self):
        saved, reason, changed = self.store.save(
            "profile", "Acesso", "Minha senha é exemplo123."
        )
        self.assertIsNone(saved)
        self.assertIsNotNone(reason)
        self.assertFalse(changed)

    def test_rejects_sensitive_health_information(self):
        saved, reason, changed = self.store.save(
            "profile", "Saúde", "Tenho ansiedade e faço tratamento."
        )
        self.assertIsNone(saved)
        self.assertIsNotNone(reason)

    def test_rejects_age_information(self):
        saved, reason, changed = self.store.save(
            "profile", "Idade", "Tenho 16 anos."
        )
        self.assertIsNone(saved)
        self.assertIsNotNone(reason)

    def test_rejects_unverified_model_memory(self):
        saved, reason, changed = self.store.save(
            "project",
            "Aplicativo",
            "Está desenvolvendo um aplicativo para Linux.",
            source_text="Gosto de estudar matemática.",
        )
        self.assertIsNone(saved)
        self.assertIsNotNone(reason)

    def test_delete_memory(self):
        saved, _, _ = self.store.save("profile", "Projeto", "Projeto Niki.")
        self.assertTrue(self.store.delete(saved.id))
        self.assertEqual(self.store.list_recent(), [])

    def test_clear_memories(self):
        self.store.save("profile", "Projeto", "Projeto Niki.")
        self.store.save("preference", "Estilo", "Prefere respostas curtas.")
        self.assertEqual(self.store.clear(), 2)
        self.assertEqual(self.store.list_recent(), [])


if __name__ == "__main__":
    unittest.main()
