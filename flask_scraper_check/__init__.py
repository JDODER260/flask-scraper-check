"""An "Are you human?" page for the visitors of a Flask site who look like scrapers, and only for them.

    from flask_scraper_check import ScraperCheck
    ScraperCheck(app)       # with app.config["SCRAPER_CHECK"] = {"site_key": ..., "secret_key": ..., "lists_file": ...}

All rules are in the package scraper-check. This is only what Flask needs on top.
"""
from __future__ import annotations

from typing import Any, Callable, Optional

import click
from flask import Flask, Response, current_app, request
from flask.cli import AppGroup, with_appcontext
from scraper_check_core import ScraperCheck as Core
from scraper_check_core import cli
from scraper_check_core.wsgi import request_from

__version__ = "0.1.0"
__all__ = ["ScraperCheck", "current_check"]

ASKING = "flask_scraper_check.asking"
_POLICIES = ("content-security-policy", "content-security-policy-report-only")


def current_check() -> Core:
    """The check of the app that is running: for robots_lines(), explain() and so on."""
    return current_app.extensions["scraper_check"]  # type: ignore[no-any-return]


def _flask_login(_: Any) -> bool:
    """The usual answer to "is this somebody signed in?", for a site with Flask-Login."""
    if not hasattr(current_app, "login_manager"):
        return False
    from flask_login import current_user

    return bool(current_user.is_authenticated)


class ScraperCheck:
    """ScraperCheck(app, site_key="...", ...), or init_app(app). Settings given here go before the ones in app.config."""

    def __init__(self, app: Optional[Flask] = None, **settings: Any) -> None:
        self._settings = settings
        if app is not None:
            self.init_app(app)

    def init_app(self, app: Flask) -> None:
        if "scraper_check" in app.extensions:
            raise RuntimeError("This app has a ScraperCheck already.")
        given = {**app.config.get("SCRAPER_CHECK", {}), **self._settings}
        given.setdefault("signed_in", _flask_login)
        if app.static_url_path:
            given["static_paths"] = [*given.get("static_paths", ()), app.static_url_path.rstrip("/") + "/"]
        app.extensions["scraper_check"] = check = Core(**given)

        def look() -> Optional[Response]:
            if request.endpoint and request.endpoint.endswith(".static"):       # a blueprint's own files
                return None
            asked = request_from(request.environ, native=request)
            asked.route = request.url_rule.rule if request.url_rule else None
            answer = check.check(asked)
            if answer is None:
                return None
            if answer.asking:
                request.environ[ASKING] = True
            return Response(answer.body, answer.status, answer.headers)

        # First of all, so that a CSRF check of the whole site doesn't stop the form of a page that isn't Flask's.
        app.before_request_funcs.setdefault(None, []).insert(0, look)
        app.wsgi_app = _Policies(app.wsgi_app, check)   # type: ignore[method-assign]
        app.cli.add_command(_commands())


class _Policies:
    """Lets the check's box through a Content-Security-Policy, whichever extension (Talisman, or your own code) wrote it."""

    def __init__(self, app: Callable[..., Any], check: Core) -> None:
        self._app, self._check = app, check

    def __call__(self, environ: Any, start_response: Any) -> Any:
        def start(status: str, headers: Any, *more: Any) -> Any:
            if environ.get(ASKING):
                headers = [(name, self._check.csp(value) if name.lower() in _POLICIES else value) for name, value in headers]
            return start_response(status, headers, *more)

        return self._app(environ, start)


def _commands() -> AppGroup:
    group = AppGroup("scraper-check", help="The scraper check: its address lists, and what it knows.")

    def done(code: int) -> None:
        if code:
            raise SystemExit(code)

    @group.command("update-lists")
    @with_appcontext
    def update_lists() -> None:
        """Download the newest address lists."""
        done(cli.update_lists(current_check(), say=click.echo))

    @group.command("explain")
    @click.argument("address")
    @click.option("--name", default="", help="The browser's name (User-Agent) it used.")
    @with_appcontext
    def explain(address: str, name: str) -> None:
        """Would this address be asked, and why?"""
        done(cli.explain(current_check(), address, name, say=click.echo))

    @group.command("kept-about")
    @click.argument("address")
    @click.option("--delete", is_flag=True, help="Delete it all. This can't be undone.")
    @with_appcontext
    def kept_about(address: str, delete: bool) -> None:
        """Everything kept about an address."""
        done(cli.kept_about(current_check(), address, delete, say=click.echo))

    @group.command("report")
    @click.option("--days", default=7)
    @with_appcontext
    def report(days: int) -> None:
        """Who was asked, day by day."""
        done(cli.report(current_check(), days, say=click.echo))

    return group
