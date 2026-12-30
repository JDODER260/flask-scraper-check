# flask-scraper-check

An **"Are you human?" page for the visitors of your Flask site who look like scrapers and AI crawlers**, and only for them.

Most people never see it. A visitor who does ticks a box once and isn't asked again for 12 hours. **No address is ever blocked**:
everybody gets the check instead, so a real person behind a VPN can go on.

## Set it up

```
pip install flask-scraper-check
```

1. Make two free keys for your site at [Cloudflare Turnstile](https://www.cloudflare.com/products/turnstile/) (or hCaptcha, or reCAPTCHA v2).
   Your site doesn't have to be behind Cloudflare.
2. In your app:

```python
from flask import Flask
from flask_scraper_check import ScraperCheck

app = Flask(__name__)
app.config["SCRAPER_CHECK"] = {
    "site_key": "...",                                  # or SCRAPER_CHECK_SITE_KEY and
    "secret_key": "...",                                # SCRAPER_CHECK_SECRET_KEY in the environment
    "lists_file": "/var/lib/mysite/addresses.bin",      # where the address lists are kept
    "address_header": "X-Real-IP",                      # what your own proxy writes the visitor's address in. "" without one
    "exempt_paths": ["/api/", "/webhooks/"],            # what programs are meant to use
    "contact": "help@example.com",                      # for who can't do the check
}
ScraperCheck(app)                                       # or scraper_check = ScraperCheck(); scraper_check.init_app(app)
```

3. Download the address lists, now and every week (cron), or set `"auto_update": True` and the site does it by itself:

```
flask scraper-check update-lists
```

Until there are keys and lists, nobody is asked anything. To see who would be asked first, set `"only_watch": True`.

**An API isn't a page.** Programs are supposed to use it, so put it in `exempt_paths`, or they get the check.

## Who is asked

Programs that say they are scrapers, addresses of known scrapers, rented servers, VPNs and Tor, browsers that don't send what a real one always
sends, whoever asks for hidden files like `/.env`, and anybody who opens more than 60 different pages in a minute.

**Never asked:** people who are signed in, whoever passed, the real crawlers of Google, Bing, Apple and DuckDuckGo, uptime monitors, your own server,
your static files, and anything but opening a page. When something breaks (the store, the lists, the provider), the visitor gets through.

## What it does by itself in Flask

* **Signed in:** with Flask-Login nothing is needed. Otherwise: `ScraperCheck(app, signed_in=lambda request: "user_id" in session)`.
* **Files:** the app's static folder and its blueprints' are never asked. Other folders go in `static_paths`.
* **Flask-WTF's CSRF check** of the whole site doesn't get in the way.
* **Content-Security-Policy:** the check's box is let in on the check page, and only there, with Flask-Talisman or a header of your own.
* **ProxyFix:** if you use it, leave `address_header` empty. It has put the right address in place already.

## Settings and the rest

[Every setting](https://github.com/JDODER260/scraper-check-python#settings), several worker processes with Redis, and proxies are explained at scraper-check, which holds
all the rules. In `app.config` they are written just like there.

```
flask scraper-check explain 203.0.113.9      would this address be asked, and why?
flask scraper-check report                   who was asked, day by day (needs Redis)
flask scraper-check kept-about 203.0.113.9   what is kept about somebody, --delete takes it away
```

For robots.txt: `"\n".join(current_check().robots_lines())` asks the AI crawlers to stay out.

* Your server sends nothing about your visitors to anybody. Only who is asked meets the provider, who then sees their address and browser.
  [Words for your privacy policy](https://jdoder260.github.io/django-scraper-check/legal/).
* **Not in this version**, but in [the one for Django](https://github.com/JDODER260/django-scraper-check): learning from your own visits, and admin pages.
* A scraper that runs a real browser on a home connection and reads slowly gets in. This makes copying a whole site slow and dear, not impossible.
* Python 3.9 or newer, Flask 2.2 or newer.

## Use at your own risk

This comes as it is, with no warranty. You are responsible for your own site and for keeping to the laws that apply to it. As far as the law allows, the
authors aren't liable for anything that comes from using it. [The whole notice](https://github.com/JDODER260/flask-scraper-check/blob/main/DISCLAIMER.md).

[MIT](https://github.com/JDODER260/flask-scraper-check/blob/main/LICENSE). This project has nothing to do with Cloudflare, hCaptcha, Google or any other company named here.
