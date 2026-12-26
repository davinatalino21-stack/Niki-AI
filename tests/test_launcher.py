import unittest

from tools.launcher import is_launch_command, parse_launch_request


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


if __name__ == "__main__":
    unittest.main()
