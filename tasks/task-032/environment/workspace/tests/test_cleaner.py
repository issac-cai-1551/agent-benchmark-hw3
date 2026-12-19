import unittest
import cleaner


class TestCleaner(unittest.TestCase):
    def test_draft_placeholder(self):
        self.assertEqual(cleaner.__version__, "0.0.0-dev")


if __name__ == "__main__":
    unittest.main()
