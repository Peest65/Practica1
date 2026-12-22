import os
import tempfile
import unittest
import app as flask_app


class PollsTestCase(unittest.TestCase):
    def setUp(self):
        self.db_fd, self.db_path = tempfile.mkstemp(suffix=".db")
        flask_app.DATABASE = self.db_path
        flask_app.app.config["TESTING"] = True
        self.client = flask_app.app.test_client()
        with flask_app.app.app_context():
            flask_app.init_db()

    def tearDown(self):
        os.close(self.db_fd)
        if os.path.exists(self.db_path):
            os.remove(self.db_path)

    def test_validate_options(self):
        cleaned, err = flask_app.validate_options(["Один", "Два"])
        self.assertIsNone(err)
        self.assertEqual(len(cleaned), 2)

        _, err = flask_app.validate_options(["Только один"])
        self.assertIsNotNone(err)

        _, err = flask_app.validate_options(["1", "2", "3", "4", "5"])
        self.assertIsNotNone(err)

        _, err = flask_app.validate_options(["Да", "да"])
        self.assertIsNotNone(err)


if __name__ == "__main__":
    unittest.main()
