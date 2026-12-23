"""Offline regression tests using real loopback HTTP; no Home Assistant required."""
import importlib
from pathlib import Path
import sys
import types
import unittest

from aiohttp import ClientSession, web

# Import the independent client without running HA's integration initializer.
package = types.ModuleType("wego_assist")
package.__path__ = [str(Path(__file__).resolve().parents[1] / "custom_components" / "wego_assist")]
sys.modules[package.__name__] = package
api = importlib.import_module("wego_assist.api_client")
const = importlib.import_module("wego_assist.const")


class SettingsTests(unittest.TestCase):
    def test_optional_auth(self):
        self.assertEqual(api.auth_headers({}), {})
        self.assertEqual(api.auth_headers({"api_key": "example"}), {"Authorization": "Bearer example"})

    def test_old_options_and_clear(self):
        e = types.SimpleNamespace(data={}, options={"lm_studio_url": "http://old:1234/v1"})
        self.assertEqual(api.entry_settings(e), e.options)
        old = {"lm_studio_url": "http://old:1234/v1", "api_key": "secret"}
        self.assertEqual(api.connection_settings(old, {"lm_studio_url": "http://old:1234/v1/"})["api_key"], "secret")
        self.assertEqual(api.connection_settings(old, {"lm_studio_url": "http://new:1235/v1"})["api_key"], "")
        self.assertEqual(api.connection_settings(old, {"lm_studio_url": "http://old:1234/v1", "clear_api_key": True})["api_key"], "")
        self.assertEqual(api.connection_settings(old, {"lm_studio_url": "http://new:1235/v1", "api_key":"new-key"})["api_key"], "new-key")

    def test_url_validation(self):
        self.assertEqual(api.normalize_url(" http://192.168.1.100:1235/v1/ "), "http://192.168.1.100:1235/v1")
        for bad in ("file:///a", "http://user:pass@host/v1", "http://host/v1?q=secret",
                    "http://host/v1#fragment", "http://host:99999/v1", "http://", "http://host/ bad"):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                api.normalize_url(bad)

    def test_key_validation(self):
        for bad in ("x\r\nInjected: abc", "x y", "💡", "x"*4097):
            with self.subTest(bad=bad[:20]), self.assertRaises(ValueError):
                api.auth_headers({"api_key": bad})

    def test_models(self):
        self.assertEqual(api.model_ids({"data": [{"id":"a"},{"id":"b"},{"id":"a"},{},{"id":3}]}), ["a","b"])
        with self.assertRaises(api.APIError):
            api.model_ids({"data": "not a list"})
        self.assertEqual(api.select_model({"model":"wego-local"}, ["wego-local"]), "wego-local")
        self.assertIsNone(api.select_model({"model":"old"}, ["wego-local"]))
        self.assertEqual(api.select_model({}, ["wego-local"]), "wego-local")


class HTTPTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.requests = []
        self.require_key = True
        async def endpoint(request):
            self.requests.append((request.path, request.headers.get("Authorization")))
            if self.require_key and request.headers.get("Authorization") != "Bearer test-token":
                return web.json_response({"error": "invalid"}, status=401)
            if request.method == "POST":
                data = await request.json()
                return web.json_response({"choices":[{"message":{"content":"ok"}, "received":data}]})
            return web.json_response({"data":[{"id":"wego-local","owned_by":"wego"}]})
        async def redirect(request):
            self.requests.append((request.path, request.headers.get("Authorization")))
            raise web.HTTPFound("/v1/models")
        async def too_large(request):
            return web.Response(body=b"x"*(4*1024*1024+1))
        app = web.Application()
        app.router.add_get("/v1/models", endpoint)
        app.router.add_post("/v1/chat/completions", endpoint)
        app.router.add_get("/redirect", redirect)
        app.router.add_get("/large", too_large)
        self.runner = web.AppRunner(app)
        await self.runner.setup()
        site = web.TCPSite(self.runner, "127.0.0.1", 0)
        await site.start()
        self.url = "http://127.0.0.1:" + str(self.runner.addresses[0][1])
        self.session = ClientSession()
        self.settings = {"api_key":"test-token"}

    async def asyncTearDown(self):
        await self.session.close()
        await self.runner.cleanup()

    async def test_authenticated_discovery_and_chat(self):
        models = await api.request_json(self.session, "GET", self.url+"/v1/models", self.settings, 3)
        self.assertEqual(api.model_ids(models), ["wego-local"])
        payload = {"model":"wego-local","stream":False,"messages":[{"role":"user","content":"time?"}],
                   "tools":[{"type":"function","function":{"name":"GetDateTime","parameters":{"type":"object"}}}]}
        reply = await api.request_json(self.session, "POST", self.url+"/v1/chat/completions", self.settings, 3, payload)
        self.assertEqual(reply["choices"][0]["received"], payload)
        self.assertEqual(self.requests, [("/v1/models","Bearer test-token"),("/v1/chat/completions","Bearer test-token")])

    async def test_unauthorized(self):
        with self.assertRaises(api.APIError) as ctx:
            await api.request_json(self.session, "GET", self.url+"/v1/models", {"api_key":"bad-secret"}, 3)
        self.assertEqual(ctx.exception.status, 401)
        self.assertNotIn("bad-secret", str(ctx.exception))

    async def test_keyless_lm_studio(self):
        self.require_key = False
        await api.request_json(self.session, "GET", self.url+"/v1/models", {}, 3)
        self.assertEqual(self.requests, [("/v1/models",None)])

    async def test_no_redirect(self):
        with self.assertRaises(api.APIError) as ctx:
            await api.request_json(self.session, "GET", self.url+"/redirect", self.settings, 3)
        self.assertEqual(ctx.exception.status, 302)
        self.assertEqual(self.requests, [("/redirect","Bearer test-token")])

    async def test_response_limit(self):
        with self.assertRaises(api.APIError):
            await api.request_json(self.session, "GET", self.url+"/large", {}, 3)


if __name__ == "__main__":
    unittest.main()
