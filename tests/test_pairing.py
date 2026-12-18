import unittest
from unittest.mock import patch
from symbiosis.pairing import Pairing


class PairingTests(unittest.TestCase):
    def test_expiry_replay_and_revocation(self):
        pairing = Pairing()
        with patch("symbiosis.pairing.time.monotonic", return_value=10) as clock:
            code = pairing.issue().encode()
            clock.return_value = 100
            self.assertIsNone(pairing.accept(code))
            code = pairing.issue().encode()
            session = pairing.accept(code)
            self.assertTrue(pairing.authorized(session))
            self.assertIsNone(pairing.accept(code))
            clock.return_value += 3600
            self.assertFalse(pairing.authorized(session))
            session = pairing.accept(pairing.issue().encode())
            pairing.revoke()
            self.assertFalse(pairing.authorized(session))

    def test_attempt_limit(self):
        pairing = Pairing()
        code = pairing.issue().encode()
        for _ in range(5):
            self.assertIsNone(pairing.accept(b"wrong"))
        self.assertIsNone(pairing.accept(code))
