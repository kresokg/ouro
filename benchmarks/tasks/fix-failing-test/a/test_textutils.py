import unittest

from textutils import slugify, truncate, word_count


class TextUtilsTest(unittest.TestCase):
    def test_slugify(self):
        self.assertEqual(slugify("Hello, World!"), "hello-world")
        self.assertEqual(slugify("  Many   Spaces "), "many-spaces")

    def test_word_count(self):
        self.assertEqual(word_count("one two  three"), 3)

    def test_truncate(self):
        self.assertEqual(truncate("short", 10), "short")
        self.assertEqual(truncate("a long sentence", 10), "a long ...")


if __name__ == "__main__":
    unittest.main()
