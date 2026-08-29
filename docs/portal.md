# Portal Analytics

Dokumen ini menjelaskan public portal dan authenticated analytics portal di service `apps/portal`.

## Boundary

- `apps/portal` adalah React/Vite app yang di-build menjadi static assets dan disajikan oleh Nginx.
- `apps/portal` tidak menjalankan backend auth sendiri.
- `apps/portal` memanggil `apps/api` melalui proxy Nginx `/api/*`.
- `apps/web` tetap menjadi operational console dan tidak diubah menjadi portal.
- Flow crawling, worker, content enrichment, dan issue detection tetap berada di boundary existing.

## Route

Public:

- `/`
- `/login`

Protected:

- `/analytics`
- `/analytics/topics`
- `/analytics/entities`
- `/analytics/locations`
- `/analytics/sources`
- `/analytics/reports`

Route protected melakukan bootstrap session dengan:

- `GET /api/auth/me`
- fallback refresh dengan `POST /api/auth/refresh`

Jika user belum authenticated, portal redirect ke public landing/login.

## Service Docker

Service Compose:

- `portal`

Source:

- `apps/portal/index.html`
- `apps/portal/src/main.tsx`
- `apps/portal/src/App.tsx`
- `apps/portal/src/features/landing`
- `apps/portal/src/features/auth`
- `apps/portal/src/features/analytics`
- `apps/portal/src/lib/api`
- `apps/portal/nginx/default.conf`

Frontend stack:

- React 18
- TypeScript
- Vite
- Ant Design 5
- `@ant-design/icons`
- ECharts + `echarts-for-react`

Struktur dibuat mengikuti pola `apps/web`, tetapi boundary menu dan fitur tetap khusus portal.

Base compose memakai:

```yaml
portal:
  image: scrapper-portal:latest
  build:
    context: ../..
    dockerfile: apps/portal/Dockerfile
  container_name: scrapper_portal
  env_file:
    - ../env/portal.env
```

Nginx portal memiliki proxy:

```nginx
location /api/ {
  proxy_pass http://api:8000/;
}
```

Karena itu browser memanggil `/api/auth/google`, tetapi request yang diterima backend adalah `/auth/google`.

## Runtime Config

Portal membaca config browser dari:

```text
/env-config.js
```

File ini dibuat saat container start oleh:

```text
apps/portal/nginx/40-env-config.sh
```

Template:

```text
apps/portal/nginx/env-config.js.template
```

Env portal:

```env
PORTAL_API_BASE_URL=/api
GOOGLE_OAUTH_CLIENT_ID=569615189196-xxxx.apps.googleusercontent.com
```

Contoh file:

```text
deploy/env/portal.env.example
```

File actual production:

```text
deploy/env/portal.env
```

`GOOGLE_OAUTH_CLIENT_ID` aman terlihat di browser karena ini public client identifier, bukan secret. Jangan pernah menaruh Google Client Secret di portal.

## Local Development

Saat menjalankan portal dengan `npm run dev`, app dilayani oleh Vite dev server, bukan Nginx production.
Karena itu config di `apps/portal/nginx/default.conf` tidak dipakai.

Vite development memakai:

```text
apps/portal/vite.config.ts
```

Runtime config lokal dibaca dari:

```text
apps/portal/env-config.js
```

Untuk development lokal, gunakan:

```js
window.__PORTAL_CONFIG__ = {
  API_BASE_URL: "/api",
  GOOGLE_CLIENT_ID: "569615189196-xxxx.apps.googleusercontent.com"
};
```

Dengan `API_BASE_URL: "/api"`, request browser memang terlihat menuju URL dev server, misalnya:

```text
http://127.0.0.1:3000/api/auth/login
```

Itu normal. Vite akan meneruskan request `/api/*` ke target backend melalui `server.proxy`.
Default target proxy portal adalah:

```text
https://api.socialintelligence.my.id
```

Vite proxy menghapus prefix `/api`, jadi `/api/auth/login` diteruskan ke `/auth/login` di target backend.

Jika ingin memakai backend lokal, jalankan dev server dengan target eksplisit:

```bash
PORTAL_DEV_API_PROXY_TARGET=http://127.0.0.1:8000 npm run dev
```

Setiap perubahan `vite.config.ts` membutuhkan restart dev server. Jika nilai `env-config.js` tampak belum berubah di browser, lakukan hard refresh.

Production Docker tidak memakai `server.proxy` Vite. Production tetap memakai Nginx dan `deploy/env/portal.env`; `apps/portal/env-config.js` hanya fallback image dan akan dioverwrite oleh `apps/portal/nginx/40-env-config.sh` saat container start.

## Backend Env

Backend API juga harus memiliki Google Client ID yang sama:

```env
GOOGLE_OAUTH_CLIENT_ID=569615189196-xxxx.apps.googleusercontent.com
GOOGLE_TOKENINFO_TIMEOUT_SECONDS=5
```

Ini wajib karena backend memverifikasi Google ID token. Frontend tidak dipercaya untuk email/profile tanpa verifikasi backend.

Auth cookie tambahan:

```env
AUTH_ACCESS_COOKIE_NAME=analytics_access_token
AUTH_ACCESS_COOKIE_SECURE=true
AUTH_ACCESS_COOKIE_SAMESITE=lax
AUTH_REFRESH_COOKIE_SECURE=true
AUTH_REFRESH_COOKIE_SAMESITE=lax
```

Untuk production HTTPS, `AUTH_*_COOKIE_SECURE=true` harus dipertahankan.

## Google Login Flow

1. User membuka `/login`.
2. Portal memuat Google Identity Services.
3. Google mengembalikan credential ID token ke browser callback.
4. Portal mengirim:

```http
POST /api/auth/google
```

5. Nginx portal meneruskan request ke API sebagai:

```http
POST /auth/google
```

6. Backend memverifikasi token ke Google tokeninfo endpoint.
7. Backend mencari atau membuat user lokal di `app_users`.
8. Backend membuat session aplikasi.
9. Backend mengirim cookie `HttpOnly` untuk access token dan refresh token.
10. Portal membuka `/analytics`.

User Google baru dibuat dengan role:

```text
user
```

Jika email Google sama dengan user existing, backend menautkan `google_sub` ke user tersebut.

## Migration

Google auth membutuhkan migration:

```text
20260809_0066_add_google_auth_fields.py
```

Migration menambahkan:

- `app_users.google_sub`
- `app_users.picture_url`
- unique index partial untuk `google_sub`
- `password_hash` menjadi nullable untuk user Google-only

Jalankan setelah image API berisi migration terbaru:

```bash
docker compose \
  -f deploy/compose/docker-compose.yml \
  -f deploy/compose/docker-compose.prod.yml \
  exec api alembic upgrade head
```

Jika Alembic tidak menampilkan `Running upgrade ... -> 20260809_0066`, rebuild API dulu:

```bash
docker compose \
  -f deploy/compose/docker-compose.yml \
  -f deploy/compose/docker-compose.prod.yml \
  build api
```

Lalu recreate API:

```bash
docker compose \
  -f deploy/compose/docker-compose.yml \
  -f deploy/compose/docker-compose.prod.yml \
  up -d --force-recreate --no-deps api
```

## Analytics API

Portal analytics memakai endpoint:

- `GET /api/analytics/overview`
- `GET /api/analytics/topics?page=1&page_size=20`
- `GET /api/analytics/entities?page=1&page_size=20`
- `GET /api/analytics/locations?page=1&page_size=20`
- `GET /api/analytics/sources?page=1&page_size=20`
- `GET /api/analytics/engagement`

Endpoint backend asli:

- `GET /analytics/overview`
- `GET /analytics/topics?page=1&page_size=20`
- `GET /analytics/entities?page=1&page_size=20`
- `GET /analytics/locations?page=1&page_size=20`
- `GET /analytics/sources?page=1&page_size=20`
- `GET /analytics/engagement`

Semua endpoint analytics dipasang dengan dependency `get_current_user`, sehingga tidak bisa diakses anonymous.

Halaman `Topics`, `Entities`, `Locations`, dan `Sources` memakai endpoint detail paginated, bukan potongan top 5 dari overview. Response detail berisi:

- `items`
- `total`
- `page`
- `page_size`

`page_size` maksimum 100. Overview tetap membatasi daftar ringkas untuk menjaga dashboard cepat terbaca.

Menu `Reports` dibuat dari data overview filter aktif dan menyediakan tombol export CSV/JSON di browser.

Landing public memakai endpoint agregat khusus:

- `GET /api/public/landing-summary`

Endpoint backend asli:

- `GET /public/landing-summary`

Endpoint ini tidak memakai auth karena tampil di halaman public, tetapi response dibatasi ke data agregat aman:

- KPI ringkas
- trend volume konten
- distribusi topik
- top entities
- cakupan AI/relevansi
- jumlah source unik
- jumlah kategori topik

Endpoint public tidak mengembalikan caption, user detail, token, konfigurasi internal, atau data sensitif lain.

Filter yang didukung:

- `date_from`
- `date_to`
- `platform`
- `topic`
- `entity`
- `location`
- `search`

Default date range di portal adalah 7 hari terakhir.

Date utama:

- `social_contents.published_at`

Mapping data:

- topic: `social_content_enrichments.primary_topic`
- entity: `social_content_enrichments.main_entity`
- location: `social_content_enrichments.location`
- relevant: `social_content_enrichments.should_enrich`
- engagement: `like_count + comment_count + share_count + view_count + repost_count`

Aggregation dihitung di backend/database, bukan di React/browser.

## Deploy Portal

Rebuild portal:

```bash
docker compose \
  -f deploy/compose/docker-compose.yml \
  -f deploy/compose/docker-compose.prod.yml \
  build --no-cache portal
```

Recreate portal:

```bash
docker compose \
  -f deploy/compose/docker-compose.yml \
  -f deploy/compose/docker-compose.prod.yml \
  up -d --force-recreate --no-deps portal
```

Validasi env di container:

```bash
docker compose \
  -f deploy/compose/docker-compose.yml \
  -f deploy/compose/docker-compose.prod.yml \
  exec portal printenv GOOGLE_OAUTH_CLIENT_ID
```

Validasi config yang disajikan Nginx:

```bash
docker compose \
  -f deploy/compose/docker-compose.yml \
  -f deploy/compose/docker-compose.prod.yml \
  exec portal wget -qO- http://127.0.0.1/env-config.js
```

Expected:

```js
window.__PORTAL_CONFIG__ = {
  API_BASE_URL: "/api",
  GOOGLE_CLIENT_ID: "569615189196-xxxx.apps.googleusercontent.com"
};
```

## Google Cloud Console

OAuth Client ID harus memiliki authorized origin sesuai domain portal.

Contoh:

```text
https://socialintelligence.my.id
```

Jika memakai subdomain:

```text
https://portal.socialintelligence.my.id
```

Untuk flow Google Identity Services credential callback, redirect URI biasanya tidak dipakai oleh portal ini.

## Troubleshooting

### `GOOGLE_OAUTH_CLIENT_ID belum tersedia di konfigurasi portal`

Cek resolved Compose config:

```bash
docker compose \
  -f deploy/compose/docker-compose.yml \
  -f deploy/compose/docker-compose.prod.yml \
  config | grep -A20 "portal:"
```

Pastikan service `portal` memiliki:

```yaml
environment:
  GOOGLE_OAUTH_CLIENT_ID: 569615189196-xxxx.apps.googleusercontent.com
  PORTAL_API_BASE_URL: /api
```

Jika resolved config benar tapi browser masih kosong:

1. Rebuild portal dengan `--no-cache`.
2. Recreate service `portal`.
3. Cek `printenv GOOGLE_OAUTH_CLIENT_ID` di container.
4. Cek `/env-config.js` dari dalam container.
5. Hard refresh browser.

### `Unexpected token '<' (at env-config.js:1:1)`

Artinya browser meminta `env-config.js`, tetapi server mengirim HTML.

Penyebab umum:

- image portal lama belum punya `env-config.js`
- Nginx fallback SPA membalas `index.html`
- browser/proxy memakai cache lama

Mitigasi yang sudah ada:

- Dockerfile menyalin fallback `env-config.js`
- Nginx punya location eksplisit `/env-config.js`
- `/env-config.js` diberi `Cache-Control: no-store`
- `index.html` memanggil `env-config.js` dengan query cache-buster

### Login Google berhasil tapi `/analytics` kembali ke landing

Cek:

- cookie Secure hanya bekerja di HTTPS
- domain portal dan API berada dalam origin/proxy yang benar
- `POST /api/auth/google` berhasil
- `GET /api/auth/me` mengembalikan user
- backend `GOOGLE_OAUTH_CLIENT_ID` sama dengan portal

### Dev server memanggil `127.0.0.1:3000/api/*`

Ini normal jika `apps/portal/env-config.js` berisi:

```js
API_BASE_URL: "/api"
```

Browser mengirim request ke Vite dev server, lalu Vite meneruskan ke target `server.proxy` di `apps/portal/vite.config.ts`.
Jangan arahkan `API_BASE_URL` lokal langsung ke domain API jika ingin menghindari CORS preflight saat development.

Jika response data portal berisi `Token autentikasi wajib dikirim`, cek:

- request dashboard dari aplikasi membawa header `Authorization: Bearer ...`
- `portal_access_token` dan `portal_refresh_token` ada di localStorage setelah login
- user sudah logout-login ulang setelah perubahan auth client
- dev server sudah direstart setelah perubahan `vite.config.ts`

### Alembic tidak menjalankan migration baru

Jika output hanya:

```text
Context impl PostgresqlImpl.
Will assume transactional DDL.
```

dan tidak ada `Running upgrade`, biasanya image API belum berisi file migration baru. Rebuild API dulu.

## Security Notes

- Google Client ID public aman terlihat di browser.
- Google Client Secret tidak boleh ada di `portal.env`.
- Backend tetap memverifikasi Google ID token.
- Analytics API tetap protected backend-side.
- Cookie session menggunakan `HttpOnly`.
- Production harus berjalan di HTTPS bila cookie `Secure=true`.
- `apps/web` operational console tetap memakai auth existing dan tidak otomatis berubah menjadi Google Login.
