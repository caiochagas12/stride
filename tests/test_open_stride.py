from pathlib import Path
import unittest


class OpenStrideScriptTests(unittest.TestCase):
    def test_opens_the_training_app_route(self) -> None:
        project_root = Path(__file__).resolve().parents[1]
        script = (project_root / "scripts" / "open_stride.ps1").read_text(
            encoding="utf-8"
        )

        self.assertIn("$site = 'http://127.0.0.1:8766/app'", script)
        self.assertNotIn("$site = 'http://127.0.0.1:8766/'", script)


if __name__ == "__main__":
    unittest.main()
