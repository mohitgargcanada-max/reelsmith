import unittest

from reel_studio.moods import describe_moods, resolve_mood


class MoodPresetTest(unittest.TestCase):
    def test_resolve_known_mood(self):
        mood, options = resolve_mood("urgent")
        self.assertEqual(mood, "urgent")
        self.assertGreater(options["speed"], 1.0)

    def test_unknown_mood_falls_back_to_neutral(self):
        mood, options = resolve_mood("missing")
        self.assertEqual(mood, "neutral")
        self.assertEqual(options["speed"], 1.0)

    def test_describe_moods_has_default(self):
        self.assertEqual(describe_moods()["default"], "neutral")


if __name__ == "__main__":
    unittest.main()
