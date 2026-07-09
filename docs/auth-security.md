# Auth dan Security Login

Dokumen ini menjelaskan flow login dashboard dan kontrol security utama yang aktif saat ini di `apps/api` dan `apps/web`.

## Boundary

- `apps/web` hanya memanggil `apps/api`
- `apps/api` menangani login, refresh token, logout, validasi bearer token, dan user management
- frontend tidak menyimpan refresh token lagi
- refresh token dikirim sebagai cookie `HttpOnly`

## Flow Login

### 1. Login

Endpoint:

- `POST /auth/login`

Request:

```json
{
  "email": "admin@example.com",
  "password": "password-kuat-123"
}
```

Response tetap mengembalikan JSON auth session:

- `access_token`
- `refresh_token`
- `expires_at`
- `refresh_expires_at`
- `user`

Tetapi sekarang backend juga mengirim cookie refresh token yang lebih aman:

- `HttpOnly`
- `SameSite` dikontrol env
- `Secure` dikontrol env

Frontend memakai:

- `access_token` di `localStorage` untuk header `Authorization: Bearer ...`
- refresh token dari cookie browser untuk proses refresh session

### 2. Refresh Session

Endpoint:

- `POST /auth/refresh`

Behavior:

- frontend mengirim request dengan `credentials: include`
- backend membaca refresh token dari cookie `HttpOnly`
- backend merotasi refresh token
- backend mengirim access token baru di body response
- backend mengirim refresh cookie baru

Compatibility:

- body `refresh_token` masih didukung sebagai fallback compatibility
- flow utama sekarang memakai cookie

### 3. Logout

Endpoint:

- `POST /auth/logout`

Behavior:

- refresh token aktif di-revoke
- cookie refresh token dihapus
- frontend menghapus access token lokal

## Kontrol Security yang Aktif

### Password Hashing

Password user disimpan dengan:

- `PBKDF2-HMAC-SHA256`
- salt acak per password
- `390_000` iterasi

Tujuan:

- password tidak disimpan plaintext
- verifikasi password memakai compare yang aman terhadap timing attack

### JWT Access Token

Access token:

- signed dengan `HS256`
- berisi `sub`, `email`, `role`, `iat`, `exp`
- diverifikasi signature dan expiry-nya di API

### Refresh Token

Refresh token:

- dibuat acak secara kriptografis
- yang disimpan di database adalah hash token, bukan token mentah
- di-rotate setiap kali refresh
- token lama ditandai revoked saat token baru diterbitkan

## Proteksi Login Gagal

Login sekarang sudah memiliki rate limit berbasis backend-side throttle.

Tujuan:

- menghambat brute-force password
- memberi cooldown saat login gagal berulang
- tetap bekerja walau container API restart karena state disimpan di database

### Mekanisme

Throttle disimpan di tabel:

- `app_auth_login_throttles`

Scope throttle:

- per email
- per IP client

Aturan umum:

- setiap login gagal menaikkan counter
- counter dihitung dalam window waktu tertentu
- jika melewati ambang batas, login dikunci sementara
- saat login sukses, counter untuk email dan IP tersebut dibersihkan

Saat lockout aktif:

- endpoint login mengembalikan `429 Too Many Requests`
- response menyertakan header `Retry-After`

### Env Terkait

- `AUTH_LOGIN_MAX_FAILURES`
- `AUTH_LOGIN_WINDOW_MINUTES`
- `AUTH_LOGIN_LOCKOUT_MINUTES`

Default saat ini:

- maksimum gagal: `5`
- window hitung: `15 menit`
- lockout: `15 menit`

## CORS

API tidak lagi memakai wildcard `*` untuk origin yang diizinkan.

Env wajib:

- `API_CORS_ALLOWED_ORIGINS`

Format:

```text
http://localhost:5173,http://127.0.0.1:5173,https://socialintelligence.my.id
```

Aturan:

- origin harus eksplisit
- wildcard `*` ditolak
- API akan fail-fast saat startup jika env ini kosong atau invalid

## JWT Secret

Env wajib:

- `AUTH_JWT_SECRET`

Aturan:

- tidak boleh kosong
- tidak boleh memakai placeholder seperti `change-me-in-production`
- API akan fail-fast saat startup jika secret masih placeholder

Tujuan:

- mencegah API production berjalan dengan secret lemah
- mencegah token bearer mudah dipalsukan

## Cookie Refresh Token

Env terkait:

- `AUTH_REFRESH_COOKIE_NAME`
- `AUTH_REFRESH_COOKIE_SECURE`
- `AUTH_REFRESH_COOKIE_SAMESITE`

Rekomendasi:

- production: `AUTH_REFRESH_COOKIE_SECURE=true`
- production cross-site khusus: evaluasi `SameSite=None` hanya jika benar-benar perlu
- development lokal HTTP: `AUTH_REFRESH_COOKIE_SECURE=false` masih bisa dipakai

Catatan:

- jika `SameSite=None`, maka `Secure` wajib `true`

## Catatan Operasional

Sebelum deploy:

1. Jalankan migration terbaru, termasuk tabel `app_auth_login_throttles`
2. Ganti `AUTH_JWT_SECRET` dengan secret acak yang kuat
3. Isi `API_CORS_ALLOWED_ORIGINS` sesuai origin frontend
4. Pastikan setting cookie refresh sesuai environment

Checklist smoke test:

1. login valid mengembalikan access token dan cookie refresh
2. `POST /auth/refresh` berhasil tanpa body refresh token ketika cookie tersedia
3. login gagal berulang memicu `429`
4. logout menghapus cookie refresh
5. request dari origin yang tidak diizinkan ditolak browser oleh policy CORS

## File Implementasi Utama

- `apps/api/app/routers/auth.py`
- `apps/api/app/services/auth/service.py`
- `apps/api/app/services/auth/security.py`
- `apps/api/app/services/auth/login_throttle.py`
- `apps/api/app/repositories/auth_repository.py`
- `apps/api/app/repositories/login_throttle_repository.py`
- `apps/api/app/config.py`
- `apps/web/src/lib/api/client.ts`
- `apps/web/src/hooks/useAuthSession.ts`
