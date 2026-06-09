# Instagram KawalData Playwright

Tool lokal berbasis Playwright untuk membuka halaman target, memindai beberapa kandidat area/list seperti `kawaldatascrapper`, lalu menampilkan preview tabel hasil ekstraksi di web app lokal.

## Struktur Project

```text
instagram_poc/
  .gitignore
  README.md
  config.py
  check_session.py
  login_instagram.py
  requirements.txt
  web_app.py
  storage/
    instagram/
      .gitkeep
      storage_state.json
  output/
    .gitkeep
  webui/
    index.html
    app.js
    styles.css
```

## File Yang Dipakai

- `web_app.py`
  Server lokal dan backend utama untuk flow scan kandidat area, `Coba Tabel Lain`, dan preview tabel.
- `webui/`
  UI lokal untuk mengendalikan web app.
- `login_instagram.py`
  Login manual Instagram dan simpan session Playwright ke `storage/instagram/storage_state.json`.
- `check_session.py`
  Cek apakah session login masih valid.
- `config.py`
  Konfigurasi dasar seperti timeout Playwright dan lokasi storage state.

## Setup

```bash
cd /mnt/d/MY_FILE/DATA_SCRAPING/scraping_data/instagram_poc
python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt
playwright install chromium
```

## Login Session

Jalankan login manual sekali:

```bash
./venv/bin/python login_instagram.py
```

Lalu cek session:

```bash
./venv/bin/python check_session.py
```

## Menjalankan Web App

```bash
./venv/bin/python web_app.py
```

Lalu buka:

```text
http://127.0.0.1:8765
```

## Flow Penggunaan

1. Login manual lewat `login_instagram.py` bila target memerlukan session.
2. Jalankan `web_app.py`.
3. Isi URL target.
4. Klik `Buka Halaman`.
5. Gunakan `Coba Tabel Lain` atau `Tabel Sebelumnya` untuk berpindah kandidat area/list.
6. Gunakan `Temukan Tombol Next` bila halaman punya pagination.
7. Pilih selector next lalu klik `Klik Next` untuk pindah halaman dan scan ulang.

## Catatan

- Server ini menyimpan state browser Playwright di proses Python yang sama.
- Karena itu server dijalankan single-threaded supaya objek Playwright tidak dipakai lintas thread.
- Jika session Instagram expired, jalankan ulang `login_instagram.py`.
