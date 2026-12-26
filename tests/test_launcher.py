import unittest

from tools.launcher import (
    is_launch_command,
    launch_request_from_id,
    parse_launch_request,
    youtube_search_request,
)


class LauncherParsingTests(unittest.TestCase):
    def test_known_application(self):
        request = parse_launch_request("Abra a calculadora")
        self.assertIsNotNone(request)
        self.assertEqual(request.kind, "application")
        self.assertEqual(request.target, "calc.exe")

    def test_known_website(self):
        request = parse_launch_request("abre o site do YouTube")
        self.assertIsNotNone(request)
        self.assertEqual(request.kind, "website")
        self.assertEqual(request.target, "https://www.youtube.com")

    def test_explicit_url(self):
        request = parse_launch_request("abrir https://github.com")
        self.assertIsNotNone(request)
        self.assertEqual(request.kind, "website")
        self.assertEqual(request.target, "https://github.com")

    def test_unknown_program_is_not_executed(self):
        self.assertIsNone(parse_launch_request("abrir um programa desconhecido"))

    def test_other_messages_are_not_launch_commands(self):
        self.assertFalse(is_launch_command("qual é a previsão do tempo?"))

    def test_model_target_maps_to_fixed_calculator(self):
        request = launch_request_from_id("calculator")
        self.assertIsNotNone(request)
        self.assertEqual(request.target, "calc.exe")

    def test_youtube_search_uses_fixed_host_and_encoded_title(self):
        request = youtube_search_request("Aula de matemática 1")
        self.assertEqual(request.kind, "website")
        self.assertTrue(
            request.target.startswith("https://www.youtube.com/results?search_query=")
        )
        self.assertIn("Aula+de+matem%C3%A1tica+1", request.target)

    def test_youtube_search_rejects_empty_or_overlong_titles(self):
        with self.assertRaises(ValueError):
            youtube_search_request("  ")
        with self.assertRaises(ValueError):
            youtube_search_request("x" * 181)

    def test_unknown_model_target_is_rejected(self):
        self.assertIsNone(launch_request_from_id("powershell"))


if __name__ == "__main__":
    unittest.main()
