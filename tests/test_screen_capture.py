import unittest

from tools.screen_capture import (
    DEFAULT_SCREEN_QUESTION,
    extract_screen_question,
)


class ScreenCaptureCommandTests(unittest.TestCase):
    def test_explicit_request_uses_default_question(self):
        result = extract_screen_question("Analise minha tela.")
        self.assertEqual(result, DEFAULT_SCREEN_QUESTION)

    def test_explicit_request_can_include_question(self):
        result = extract_screen_question(
            "Analise minha tela: o que significa esse erro?"
        )
        self.assertEqual(result, "o que significa esse erro?")

    def test_simple_screen_question_is_recognized(self):
        result = extract_screen_question("O que tem na minha tela?")
        self.assertEqual(result, DEFAULT_SCREEN_QUESTION)

    def test_unrelated_message_does_not_capture(self):
        self.assertIsNone(extract_screen_question("Como faço uma captura de tela?"))

    def test_hypothetical_message_does_not_capture(self):
        self.assertIsNone(
            extract_screen_question("Seria útil se a Niki analisasse minha tela.")
        )


if __name__ == "__main__":
    unittest.main()
