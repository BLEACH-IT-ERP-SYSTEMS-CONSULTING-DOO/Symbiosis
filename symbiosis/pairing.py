"""One-time pairing for the Android client over a private USB tunnel."""

import hmac
import secrets
import threading
import time


class Pairing:
    def __init__(self):
        self.lock = threading.Lock()
        self.code = self.session = None
        self.deadline = self.expiry = 0
        self.attempts = 0

    def issue(self):
        with self.lock:
            self.code = f"{secrets.randbelow(100_000_000):08d}"
            self.deadline = time.monotonic() + 90
            self.attempts = 5
            return self.code

    def accept(self, code):
        with self.lock:
            if not self.code or not self.attempts or time.monotonic() >= self.deadline:
                return None
            self.attempts -= 1
            if not hmac.compare_digest(code, self.code.encode("ascii")):
                return None
            self.code = None
            self.expiry = time.monotonic() + 3600
            self.session = secrets.token_urlsafe(32)
            return self.session

    def authorized(self, token):
        with self.lock:
            return bool(
                self.session
                and time.monotonic() < self.expiry
                and hmac.compare_digest(token, self.session)
            )

    def revoke(self):
        with self.lock:
            self.code = self.session = None
