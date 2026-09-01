import unittest

from reel_studio.text_pipeline import chunk_text, split_sentences


class TextPipelineTest(unittest.TestCase):
    def test_split_sentences_normalizes_whitespace(self):
        self.assertEqual(split_sentences("Hello.   Next line?\nDone!"), ["Hello.", "Next line?", "Done!"])

    def test_chunk_text_preserves_sentence_boundaries(self):
        text = "One short sentence. Two short sentence. Three short sentence."
        self.assertEqual(chunk_text(text, max_chars=80), [text])

    def test_chunk_text_splits_long_sentence_by_words(self):
        text = " ".join(["word"] * 50)
        chunks = chunk_text(text, max_chars=100)
        self.assertGreater(len(chunks), 1)
        self.assertTrue(all(len(chunk) <= 100 for chunk in chunks))


if __name__ == "__main__":
    unittest.main()
