import http.client
import logging
import threading
import unittest
from pathlib import Path

from flask import Blueprint, Flask, Response, redirect
from flask_login import LoginManager, UserMixin, login_user
from flask_talisman import Talisman
from flask_wtf import CSRFProtect
from scraper_check_core import SettingsError
from werkzeug.middleware.proxy_fix import ProxyFix
from werkzeug.serving import make_server

from flask_scraper_check import ScraperCheck, current_check

logging.getLogger("scraper_check_core").setLevel(logging.CRITICAL)
logging.getLogger("werkzeug").setLevel(logging.ERROR)
HOME, CLOUD = "8.20.30.40", "3.10.20.30"        # made-up visitors, in test-lists.bin
HUMAN = "/are-you-human/"
BROWSER = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/143.0.0.0 Safari/537.36",
    "Accept-Language": "en", "Sec-Fetch-Mode": "navigate"}
CONFIG = {"site_key": "site", "secret_key": "secret", "lists_file": str(Path(__file__).parent / "test-lists.bin"),
          "address_header": "X-Real-IP", "exempt_paths": ["/api/"]}


def make(before=lambda app: None, after=lambda app: None, **settings):
    app = Flask(__name__)
    app.config.update(SECRET_KEY="x", SCRAPER_CHECK=CONFIG)
    before(app)
    ScraperCheck(app, **settings)
    after(app)
    app.extensions["scraper_check"]._ask_provider = lambda url, fields: {"success": fields["response"] == "good"}
    files = Blueprint("shop", __name__, static_folder=".", static_url_path="/shop-files")
    app.register_blueprint(files)

    @app.route("/", methods=["GET", "POST"])
    @app.route("/item/<int:n>")
    @app.route("/api/thing")
    def page(n=0):
        return "the page"

    @app.route("/stream")
    def stream():
        return Response(iter(["one ", "two"]))

    return app


def ask(app, path="/", address=HOME, method="GET", client=None, **more):
    headers = {**BROWSER, "X-Real-IP": address, **more.pop("headers", {})}
    client = client or app.test_client()
    return client.open(path, method=method, headers=headers, base_url="https://shop.example", **more)


def passing(app, client=None, **headers):
    form = {"cf-turnstile-response": "good", "next": "/item/1", "why": "cloud"}
    return ask(app, HUMAN, CLOUD, "POST", client, data=form, headers=headers)


class FlaskTests(unittest.TestCase):
    def test_asked_passed_and_on_with_it(self):
        app = make()
        client = app.test_client()
        self.assertEqual(ask(app).text, "the page")
        asked = ask(app, "/item/1?a=1&b=2", CLOUD, client=client)
        self.assertEqual(asked.status_code, 403)
        self.assertIn('value="/item/1?a=1&amp;b=2"', asked.text)
        passed = passing(app, client)
        self.assertEqual((passed.status_code, passed.location), (303, "/item/1"))
        self.assertEqual(ask(app, "/item/1", CLOUD, client=client).text, "the page")
        self.assertEqual(ask(app, "/item/1", CLOUD).status_code, 403)
        self.assertEqual(ask(app, HUMAN + "style.css", CLOUD).mimetype, "text/css")

    def test_left_alone(self):
        app = make()
        self.assertEqual(ask(app, "/api/thing", CLOUD).text, "the page")
        self.assertEqual(ask(app, "/", CLOUD, "POST").text, "the page")
        self.assertEqual(ask(app, "/stream").text, "one two")
        self.assertEqual(ask(app, "/not-there").status_code, 404)
        self.assertEqual(ask(app, "/not-there", CLOUD).status_code, 403)

    def test_a_page_and_a_hundred_files(self):
        app = make()
        client = app.test_client()
        for i in range(100):
            self.assertEqual(ask(app, f"/static/{i}.js", client=client).status_code, 404)
            self.assertEqual(ask(app, f"/shop-files/{i}.js", client=client).status_code, 404)
        self.assertEqual(ask(app, client=client).status_code, 200)
        with ask(app, "/shop-files/test_flask.py", CLOUD) as file:
            self.assertEqual(file.status_code, 200)

    def test_too_many_pages(self):
        app = make(pages_a_minute=3)
        self.assertEqual([ask(app, f"/item/{n}").status_code for n in range(5)], [200, 200, 200, 403, 403])

    def test_who_is_signed_in(self):
        class User(UserMixin):
            id = "1"

        def login(app):
            LoginManager(app).user_loader(lambda uid: User())
            app.add_url_rule("/api/login", view_func=lambda: str(login_user(User())))

        for how in ({"before": login}, {"after": login}):
            app = make(**how)
            client = app.test_client()
            self.assertEqual(ask(app, "/", CLOUD, client=client).status_code, 403)
            ask(app, "/api/login", CLOUD, client=client)
            self.assertEqual(ask(app, "/", CLOUD, client=client).status_code, 200)
        self.assertEqual(ask(make(signed_in=lambda request: request.path == "/item/7"), "/item/7", CLOUD).status_code, 200)

    def test_with_a_csrf_check_of_the_whole_site(self):
        for how in ({"before": CSRFProtect}, {"after": CSRFProtect}):
            app = make(**how)
            self.assertEqual(passing(app).status_code, 303)
            self.assertEqual(ask(app, "/", method="POST").status_code, 400)

    def test_with_a_content_security_policy(self):
        for how in ("before", "after"):
            app = make(**{how: lambda app: Talisman(app, content_security_policy={"default-src": "'self'"})})
            policy = ask(app, "/", CLOUD).headers["Content-Security-Policy"]
            self.assertIn("script-src 'self' https://challenges.cloudflare.com", policy)
            self.assertIn("frame-src 'self' https://challenges.cloudflare.com", policy)
            self.assertNotIn("cloudflare", ask(app).headers["Content-Security-Policy"])

    def test_behind_proxy_fix(self):
        app = make(address_header="")
        app.wsgi_app = ProxyFix(app.wsgi_app)
        self.assertEqual(ask(app, headers={"X-Forwarded-For": CLOUD}).status_code, 403)
        self.assertEqual(ask(app, headers={"X-Forwarded-For": HOME}).status_code, 200)

    def test_its_route_is_kept_and_not_the_address(self):
        app = make(visitor_cookie="v")
        check = app.extensions["scraper_check"]
        now = [1_800_000_000]
        check.watcher._clock = lambda: now[0]
        for n in range(7):
            now[0] += 200
            ask(app, f"/item/{n}")
        kept = str(check.watcher.kept_about(check.visitor(self.visit())))
        self.assertIn("/item/<int:n>", kept)

    @staticmethod
    def visit():
        from scraper_check_core import Request

        return Request("GET", "/", remote=HOME)

    def test_commands(self):
        run = make().test_cli_runner()
        self.assertIn("yes: Rented server", run.invoke(args=["scraper-check", "explain", CLOUD]).output)
        self.assertEqual(run.invoke(args=["scraper-check", "explain", "junk"]).exit_code, 1)
        self.assertEqual(run.invoke(args=["scraper-check", "report"]).exit_code, 0)
        self.assertIn("Nothing", run.invoke(args=["scraper-check", "kept-about", HOME, "--delete"]).output)
        self.assertIn("lists_file isn't set", make(lists_file="").test_cli_runner().invoke(args=["scraper-check", "update-lists"]).output)

    def test_mistakes(self):
        with self.assertRaises(SettingsError):
            make(site_keys="x")
        with self.assertRaises(RuntimeError):
            make(after=ScraperCheck)
        with make().app_context():
            self.assertIn("User-agent: GPTBot", current_check().robots_lines())

    def test_over_a_real_socket(self):
        app = make()
        app.add_url_rule("/go", view_func=lambda: redirect("/"))
        server = make_server("127.0.0.1", 0, app, threaded=True)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)

        def get(method, path, body=None, **headers):
            wire = http.client.HTTPConnection("127.0.0.1", server.server_port, timeout=10)
            wire.request(method, path, body, {**BROWSER, "X-Real-IP": CLOUD, **headers})
            answer = wire.getresponse()
            text = answer.read().decode()
            wire.close()
            return answer, text

        self.assertEqual(get("GET", "/item/1")[0].status, 403)
        passed, _ = get("POST", HUMAN, "cf-turnstile-response=good&next=/item/1", **{"Content-Type": "application/x-www-form-urlencoded"})
        self.assertEqual(passed.status, 303)
        self.assertEqual(get("GET", "/item/1", Cookie=passed.headers["Set-Cookie"].split(";")[0])[1], "the page")
