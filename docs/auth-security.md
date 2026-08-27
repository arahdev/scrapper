# Auth dan Security Login

Dokumen ini menjelaskan flow login dashboard dan kontrol security utama yang aktif saat ini di `apps/api` dan `apps/web`.

## Boundary

- `apps/web` hanya memanggil `apps/api`
- `apps/api` menangani login, refresh token, logout, validasi bearer token, dan user management
- frontend tidak menyimpan refresh token lagi
- refresh token dikirim sebagai cookie `HttpOnly`
- 2FA/TOTP saat ini hanya berlaku untuk dashboard operasional admin di `apps/web`
- portal/public dashboard belum memakai flow 2FA/TOTP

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

Untuk admin dashboard operasional, response login bisa menjadi challenge 2FA, bukan full session.

Jika credential valid dan `totp_enabled=false`, backend mengembalikan:

- `two_factor_required=true`
- `challenge=setup`
- `two_factor_token`
- `expires_at`
- `user`

Jika credential valid dan `totp_enabled=true`, backend mengembalikan:

- `two_factor_required=true`
- `challenge=verify`
- `two_factor_token`
- `expires_at`
- `user`

Pada response challenge 2FA:

- access token penuh tidak diterbitkan
- refresh token tidak dibuat
- cookie access/refresh dibersihkan
- `two_factor_token` hanya boleh dipakai untuk endpoint TOTP
- dashboard operasional belum boleh dirender sampai OTP valid

Setelah OTP valid, backend baru mengembalikan JSON auth session:

- `access_token`
- `refresh_token`
- `expires_at`
- `refresh_expires_at`
- `user`

Backend juga mengirim cookie refresh token yang lebih aman:

- `HttpOnly`
- `SameSite` dikontrol env
- `Secure` dikontrol env

Frontend memakai:

- `access_token` di `localStorage` untuk header `Authorization: Bearer ...`
- refresh token dari cookie browser untuk proses refresh session
- `two_factor_token` sementara di `sessionStorage` selama setup/verifikasi 2FA

### 2. Setup Authenticator

Endpoint:

- `POST /auth/totp/setup`

Auth:

- wajib memakai `Authorization: Bearer <two_factor_token>`
- token harus memiliki challenge `setup`

Behavior:

- backend membuat pending TOTP secret baru untuk setiap request setup
- secret disimpan terenkripsi AES-256-GCM di database
- response mengembalikan `qr_code_data_url` untuk QR enrollment
- response tidak mengembalikan manual setup key, provisioning URI text, atau ciphertext database
- QR enrollment tetap membawa seed TOTP untuk aplikasi Authenticator dan hanya tersedia selama setup

Response data:

```json
{
  "qr_code_data_url": "data:image/png;base64,...",
  "issuer": "Analytics Console",
  "account_name": "admin@example.com"
}
```

Frontend menampilkan:

- QR Code
- form kode OTP 6 digit

### 3. Verifikasi Setup Authenticator

Endpoint:

- `POST /auth/totp/setup/verify`

Request:

```json
{
  "code": "123456"
}
```

Auth:

- wajib memakai `Authorization: Bearer <two_factor_token>`
- token harus memiliki challenge `setup`

Behavior:

- backend memvalidasi kode TOTP RFC 6238
- jika valid, `totp_enabled=true`
- `totp_verified_at` diisi timestamp saat verifikasi sukses
- refresh token lama milik user direvoke
- backend menerbitkan full session baru

Jika kode salah atau expired:

- response `401 Unauthorized`
- full session tidak diterbitkan
- percobaan gagal dicatat ke throttle OTP

### 4. Verifikasi Login 2FA

Endpoint:

- `POST /auth/totp/verify`

Request:

```json
{
  "code": "123456"
}
```

Auth:

- wajib memakai `Authorization: Bearer <two_factor_token>`
- token harus memiliki challenge `verify`

Behavior:

- backend memvalidasi kode TOTP RFC 6238
- jika valid, backend menerbitkan full session baru
- access token diberi claim internal `totp_verified=true`
- refresh token baru ditandai sebagai session yang sudah melewati 2FA

Jika kode salah atau expired:

- response `401 Unauthorized`
- full session tidak diterbitkan
- percobaan gagal dicatat ke throttle OTP

### 5. Refresh Session

Endpoint:

- `POST /auth/refresh`

Behavior:

- frontend mengirim request dengan `credentials: include`
- backend membaca refresh token dari cookie `HttpOnly`
- backend merotasi refresh token
- backend mengirim access token baru di body response
- backend mengirim refresh cookie baru
- untuk admin yang sudah mengaktifkan TOTP, refresh token harus berasal dari session yang sudah melewati OTP

Compatibility:

- body `refresh_token` masih didukung sebagai fallback compatibility
- flow utama sekarang memakai cookie

### 6. Logout

Endpoint:

- `POST /auth/logout`

Behavior:

- refresh token aktif di-revoke
- cookie refresh token dihapus
- frontend menghapus access token lokal
- frontend menghapus pending challenge 2FA lokal jika ada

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
- berisi `sub`, `email`, `role`, `auth_stage`, `iat`, `exp`
- diverifikasi signature dan expiry-nya di API
- full session memakai `auth_stage=full`
- pending 2FA memakai `auth_stage=totp_pending`
- admin dengan `totp_enabled=true` wajib memiliki claim `totp_verified=true`
- token pending 2FA ditolak oleh dependency dashboard operasional

### Refresh Token

Refresh token:

- dibuat acak secara kriptografis
- yang disimpan di database adalah hash token, bukan token mentah
- di-rotate setiap kali refresh
- token lama ditandai revoked saat token baru diterbitkan
- menyimpan marker internal `totp_verified`
- refresh admin yang sudah mengaktifkan TOTP ditolak jika marker `totp_verified` tidak valid

### TOTP Authenticator

TOTP mengikuti RFC 6238 agar kompatibel dengan aplikasi Authenticator standar:

- LastPass Authenticator
- Google Authenticator
- Microsoft Authenticator
- aplikasi TOTP kompatibel lainnya

Parameter TOTP:

- 6 digit
- interval 30 detik
- algoritma SHA-1
- secret format Base32
- tolerance clock drift dikontrol `AUTH_TOTP_VALID_WINDOW_STEPS`

Data user terkait TOTP:

- `totp_enabled`
- `totp_secret`
- `totp_verified_at`

Catatan penyimpanan secret:

- `totp_secret` disimpan sebagai ciphertext AES-256-GCM format `totp-v2`
- key enkripsi memakai `TOTP_ENCRYPTION_KEY`
- `AUTH_TOTP_SECRET_ENCRYPTION_KEY` hanya didukung sebagai fallback legacy saat transisi
- secret tidak dikembalikan lewat API setelah setup selesai
- encrypted secret tidak dikembalikan lewat API response
- secret dan kode OTP tidak boleh ditulis ke log
- migration `20260825_0075` mengubah plaintext atau ciphertext legacy di `app_users.totp_secret` menjadi format `totp-v2`

Proteksi bypass:

- endpoint dashboard operasional memakai dependency token penuh
- token dengan `auth_stage=totp_pending` ditolak
- admin dengan `totp_enabled=true` harus membawa access token hasil verifikasi OTP
- refresh token lama direvoke saat setup 2FA berhasil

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

## Proteksi OTP Gagal

OTP memiliki throttle terpisah dari password login.

Scope throttle:

- per user
- per IP client

Aturan umum:

- setiap OTP salah menaikkan counter
- counter dihitung dalam window waktu tertentu
- jika melewati ambang batas, verifikasi OTP dikunci sementara
- saat OTP sukses, counter untuk user dan IP dibersihkan

Saat lockout aktif:

- endpoint TOTP mengembalikan `429 Too Many Requests`
- response menyertakan header `Retry-After`

Env terkait:

- `AUTH_TOTP_MAX_FAILURES`
- `AUTH_TOTP_WINDOW_MINUTES`
- `AUTH_TOTP_LOCKOUT_MINUTES`

Default saat ini:

- maksimum gagal: `5`
- window hitung: `5 menit`
- lockout: `10 menit`

## CORS

API tidak lagi memakai wildcard `*` untuk origin yang diizinkan.

Env wajib:

- `API_CORS_ALLOWED_ORIGINS`

Format:

```text
http://localhost:3000,http://127.0.0.1:3000,http://localhost:4173,http://127.0.0.1:4173,https://socialintelligence.my.id,https://app.socialintelligence.my.id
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

## Env 2FA/TOTP

Env terkait:

- `AUTH_TOTP_ISSUER`
- `AUTH_TOTP_PENDING_TOKEN_TTL_MINUTES`
- `AUTH_TOTP_VALID_WINDOW_STEPS`
- `AUTH_TOTP_MAX_FAILURES`
- `AUTH_TOTP_WINDOW_MINUTES`
- `AUTH_TOTP_LOCKOUT_MINUTES`
- `TOTP_ENCRYPTION_KEY`

Rekomendasi:

- production wajib memakai `TOTP_ENCRYPTION_KEY` acak, panjang, dan stabil antar restart
- generate value dengan `openssl rand -base64 32`, lalu simpan value yang sama di runtime env
- `AUTH_TOTP_VALID_WINDOW_STEPS` dijaga kecil, default `1`
- issuer memakai nama aplikasi yang jelas agar mudah dikenali di Authenticator

## Catatan Operasional

Sebelum deploy:

1. Jalankan migration terbaru, termasuk tabel `app_auth_login_throttles` dan kolom TOTP di `app_users`
2. Ganti `AUTH_JWT_SECRET` dengan secret acak yang kuat
3. Isi `TOTP_ENCRYPTION_KEY` dengan secret acak yang berbeda dari JWT secret, misalnya hasil `openssl rand -base64 32`, dan jangan diganti setelah user enroll
4. Jika masih ada data `totp-v1`, biarkan `AUTH_TOTP_SECRET_ENCRYPTION_KEY` lama tersedia sampai migration selesai
5. Isi `API_CORS_ALLOWED_ORIGINS` sesuai origin frontend
6. Pastikan setting cookie refresh sesuai environment

Checklist smoke test:

1. login admin baru mengarah ke setup Authenticator
2. QR Code bisa discan oleh aplikasi Authenticator
3. kode OTP valid mengaktifkan `totp_enabled`
4. kode OTP salah/expired mengembalikan `401`
5. login admin dengan TOTP aktif mengarah ke halaman verifikasi OTP
6. pending 2FA token tidak bisa mengakses endpoint dashboard operasional
7. `POST /auth/refresh` berhasil setelah OTP valid
8. login gagal berulang memicu `429`
9. OTP gagal berulang memicu `429`
10. logout menghapus cookie refresh dan token lokal
11. request dari origin yang tidak diizinkan ditolak browser oleh policy CORS

## File Implementasi Utama

- `apps/api/app/features/auth/router.py`
- `apps/api/app/features/auth/service.py`
- `apps/api/app/features/auth/security.py`
- `apps/api/app/features/auth/dependencies.py`
- `apps/api/app/features/auth/login_throttle.py`
- `apps/api/app/features/auth/totp_throttle.py`
- `apps/api/app/features/auth/repository.py`
- `apps/api/app/repositories/user_repository.py`
- `apps/api/app/repositories/login_throttle_repository.py`
- `apps/api/app/config.py`
- `apps/web/src/lib/api/client.ts`
- `apps/web/src/lib/api/auth.ts`
- `apps/web/src/features/auth/hooks/useAuthSession.ts`
- `apps/web/src/features/auth/pages/SetupAuthenticatorPage.tsx`
- `apps/web/src/features/auth/pages/TwoFactorVerificationPage.tsx`
- `apps/web/src/routes/AppRouter.tsx`
