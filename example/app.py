"""flask --app example/app.py run, then open http://localhost:5000/

The address lists are downloaded first, which takes about half a minute. The keys are Turnstile's own for
testing: they always pass. You are on this computer, so you aren't asked. See the check itself at
http://localhost:5000/are-you-human/
"""
from flask import Flask

from flask_scraper_check import ScraperCheck

app = Flask(__name__)
app.config["SCRAPER_CHECK"] = {
    "site_key": "1x00000000000000000000AA", "secret_key": "1x0000000000000000000000000000000AA",
    "lists_file": "addresses.bin", "auto_update": True, "contact": "help@example.com"}
ScraperCheck(app)


@app.get("/")
def home():
    return "The page you came for."
