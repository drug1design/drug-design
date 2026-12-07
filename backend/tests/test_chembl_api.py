import json
import unittest
from urllib.error import HTTPError, URLError

from scripts.chembl_api import ChEMBLApiClient, ChEMBLRequestError


class MockResponse:
    def __init__(self, content):
        self.content = content

    def __enter__(self):
        return self

    def __exit__(self, *_args):
        return False

    def read(self):
        return self.content


class ChemblApiClientTests(unittest.TestCase):
    def test_retries_rate_limit_with_backoff(self):
        attempts = []

        def opener(_request, timeout):
            attempts.append(timeout)
            if len(attempts) == 1:
                raise HTTPError(
                    "https://example.test",
                    429,
                    "rate limited",
                    {},
                    None,
                )
            return MockResponse(json.dumps({"ok": True}).encode("utf-8"))

        delays = []
        client = ChEMBLApiClient(
            delay_seconds=0,
            retries=2,
            opener=opener,
            sleeper=delays.append,
            clock=lambda: 0,
        )

        self.assertEqual(client.get_json("status.json"), {"ok": True})
        self.assertEqual(len(attempts), 2)
        self.assertEqual(delays, [0.5])

    def test_network_failure_is_reported_after_bounded_retries(self):
        attempts = []

        def opener(_request, timeout):
            attempts.append(timeout)
            raise URLError("offline")

        client = ChEMBLApiClient(
            delay_seconds=0,
            retries=2,
            opener=opener,
            sleeper=lambda _delay: None,
            clock=lambda: 0,
        )

        with self.assertRaises(ChEMBLRequestError):
            client.get_json("status.json")
        self.assertEqual(len(attempts), 2)


if __name__ == "__main__":
    unittest.main()
