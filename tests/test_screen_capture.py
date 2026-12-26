import unittest

from tools.screen_capture import (
    DEFAULT_SCREEN_QUESTION,
    extract_screen_question,
    extract_screen_video_request,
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

    def test_contextual_video_command_is_recognized(self):
        result = extract_screen_video_request("Abre aquele vídeo ali")
        self.assertIsNotNone(result)
        self.assertIn("found", result)

    def test_contextual_video_without_accent_is_recognized(self):
        self.assertIsNotNone(
            extract_screen_video_request("Abre esse video")
        )

    def test_video_command_without_screen_reference_is_not_contextual(self):
        self.assertIsNone(
            extract_screen_video_request("Abre um vídeo no YouTube")
        )

    def test_unrelated_message_does_not_trigger_video_capture(self):
        self.assertIsNone(
            extract_screen_video_request("Gosto de assistir vídeos")
        )

    def test_unrelated_message_does_not_capture(self):
        self.assertIsNone(extract_screen_question("Como faço uma captura de tela?"))

    def test_hypothetical_message_does_not_capture(self):
        self.assertIsNone(
            extract_screen_question("Seria útil se a Niki analisasse minha tela.")
        )


if __name__ == "__main__":
    unittest.main()
