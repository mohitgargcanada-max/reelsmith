import unittest

from reel_studio.pipeline import GenerationRequest, _safe_wav_name


class PipelineTest(unittest.TestCase):
    def test_payload_defaults_to_pocket(self):
        request = GenerationRequest.from_payload({"text": "Hi.", "referenceAudio": "voice.wav"})
        self.assertEqual(request.engine, "pocket")
        self.assertEqual(request.mood, "neutral")
        self.assertEqual(request.max_chars, 420)

    def test_payload_accepts_mood(self):
        request = GenerationRequest.from_payload({"text": "Hi.", "referenceAudio": "voice.wav", "mood": "energetic"})
        self.assertEqual(request.mood, "energetic")

    def test_safe_wav_name(self):
        self.assertEqual(_safe_wav_name("../my output"), "myoutput.wav")


if __name__ == "__main__":
    unittest.main()
