import unittest
from unittest.mock import Mock
from check import discover, probe

class Checks(unittest.TestCase):
    def test_missing(self):
        self.assertIn("未找到", discover(lambda _: None)["git"])

    def test_alias(self):
        self.assertIn("别名", discover(lambda _: "WindowsApps/python.exe")["python"])

    def test_privacy(self):
        self.assertNotIn("private", str(discover(lambda _: "private/bin")))

    def test_response(self):
        factory = Mock()
        factory.return_value.getresponse.return_value.status = 401
        self.assertIn("HTTP 401", probe("example.invalid", factory))
        factory.return_value.close.assert_called_once()

    def test_timeout(self):
        self.assertIn("超时", probe("example.invalid", Mock(side_effect=TimeoutError)))
