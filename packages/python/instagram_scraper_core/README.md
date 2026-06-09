# Instagram Scraper Core

Shared Python module untuk lifecycle browser session, candidate scanning, preview extraction, dan pagination helper.

Module ini dipakai oleh:

- `instagram_poc/web_app.py` sebagai legacy local UI server
- `services/instagram-worker` sebagai service internal baru

Tujuan utamanya adalah memisahkan logic scraping dari server/UI layer.

