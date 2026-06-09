# Instagram Worker

Worker ini akan mengambil alih concern scraping dari `instagram_poc`.

## Scope

- login/session management Instagram
- Playwright browser lifecycle
- candidate scanning, extraction, pagination, dan scroll automation
- eksekusi job yang dikirim dari API

## Bukan Scope

- render HTML
- serve dashboard
- auth frontend

## Catatan Migrasi

Implementasi pertama sebaiknya mengekstrak logic domain dari `instagram_poc/web_app.py` ke modul service yang bisa dipanggil dari worker runtime.

