import unittest
import httpx
from edge.inventory import inventory


class CloudflareTest(unittest.TestCase):
    def test_only_metadata(self):
        calls = []

        def handler(request):
            self.assertEqual(request.method, "GET")
            self.assertEqual(request.url.host, "api.cloudflare.com")
            self.assertEqual(request.headers["Authorization"], "Bearer test")
            calls.append(request.url.path.split("/")[-1])
            items = {
                "scripts": [{"id": "dns-safety-monitor"}],
                "database": [],
                "queues": [{"queue_name": "unrelated"}],
            }
            return httpx.Response(200, json={"success": True, "result": items[calls[-1]]})

        with httpx.Client(transport=httpx.MockTransport(handler)) as client:
            result = inventory(client, "0" * 32, "test")
        self.assertEqual(calls, ["scripts", "database", "queues"])
        self.assertEqual(result, {"dns-safety-monitor": "found", "dns-monitor": "not listed",
                                  "dns-read-only-checks": "not listed"})

    def test_fail_closed(self):
        for response in (
            httpx.Response(403),
            httpx.Response(302, headers={"Location": "https://example.org"}),
            httpx.Response(200, json={"success": False, "result": []}),
            httpx.Response(200, json={"success": True, "result": [],
                                      "result_info": {"total_pages": 2}}),
        ):
            with httpx.Client(transport=httpx.MockTransport(lambda request: response)) as client:
                with self.assertRaises((httpx.HTTPStatusError, ValueError)):
                    inventory(client, "0" * 32, "test")
