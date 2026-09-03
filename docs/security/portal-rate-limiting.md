# Portal API Rate Limiting

## Tujuan

Rate limiting `/portal/*` membatasi authenticated scraping, pagination burst, abuse endpoint mahal, dan request frequency tinggi dari user valid yang memanggil API langsung lewat curl, Postman, atau script.

## Infrastructure yang Dipakai

API FastAPI memakai dependency `require_portal_user` di semua route `/portal/*`. Limiter berjalan di dependency itu setelah `get_current_user` berhasil dan setelah status user aktif diverifikasi, sehingga request yang gagal auth tetap menghasilkan 401/403 dari mekanisme auth existing.

Counter disimpan di Redis memakai `REDIS_URL` dan `REDIS_KEY_PREFIX` yang sama dengan Celery/lock/cache existing. Implementasi memakai fixed window 60 detik dengan Lua script Redis, sehingga increment counter dan pemasangan TTL terjadi atomically lintas worker/container. Tidak ada state limiter in-memory untuk runtime production.

## Identity dan Key Strategy

Primary limit:

```text
{REDIS_KEY_PREFIX}portal-rate:user:{user_id}:{normalized_endpoint}
```

Secondary IP guard:

```text
{REDIS_KEY_PREFIX}portal-rate:ip:{client_ip}:global
```

Primary quota dipisah per user dan normalized endpoint. IP guard adalah ceiling tinggi untuk satu IP di seluruh `/portal/*`, bukan quota utama, agar banyak user legit dari NAT kantor tidak otomatis saling menghabiskan limit endpoint per menit mereka.

## Normalized Endpoint

Limiter memakai route template FastAPI dari `request.scope["route"].path`.

Contoh:

```text
/portal/issues/101 -> /portal/issues/{issue_id}
/portal/issues/102 -> /portal/issues/{issue_id}
/portal/contents/123/comment-analysis -> /portal/contents/{content_id}/comment-analysis
```

Karena bucket mengikuti template route, enumerasi banyak resource ID tetap masuk bucket endpoint yang sama.

## Rate Limit Tiers

Current default values:

| Tier | Endpoint | Limit |
| --- | --- | --- |
| Default portal read | overview, topics, analytics, issues list/detail, contents list/detail, conversations, high engagement | 120 req/min/user |
| Comments | issue comments, content comments, comment coverage | 60 req/min/user |
| Audience | issue audience, issue conversation | 30 req/min/user |
| Geographic summary | issue geographic, geo summary, regions, region contents/issues, geo growth | 60 req/min/user |
| Geographic points | geo points | 30 req/min/user |
| Wordcloud | issue/content `comment-wordcloud.svg` | 20 req/min/user |
| Comment analysis | content `comment-analysis` | 10 req/min/user |
| Secondary IP guard | all `/portal/*` from one client IP | 1000 req/min/IP |

## HTTP Behavior

Saat limit terlampaui, API mengembalikan:

```http
HTTP/1.1 429 Too Many Requests
Retry-After: 60
X-RateLimit-Limit: 10
X-RateLimit-Remaining: 0
```

Body mengikuti schema error API existing:

```json
{
  "success": false,
  "message": "Terlalu banyak request. Coba lagi nanti.",
  "data": null,
  "meta": null,
  "errors": [
    {
      "field": null,
      "message": "Portal API rate limit terlampaui.",
      "code": "PORTAL_RATE_LIMIT_EXCEEDED"
    }
  ]
}
```

## Redis Failure Behavior

Policy untuk portal read API adalah fail-open. Jika Redis unavailable, request utama tetap lanjut dan API menulis structured log `portal_rate_limiter_unavailable` dengan `user_id`, `client_ip`, dan normalized endpoint. Ini mencegah outage portal total karena gangguan limiter.

Saat request diblokir, API menulis log `portal_rate_limit_exceeded` berisi `scope`, `user_id`, `client_ip`, `endpoint`, `limit`, `current_count`, `window_seconds`, dan `tier`. Log tidak menyertakan Authorization header, cookies, token, atau body response.

Selain generic request audit dengan `response_status=429`, limiter juga membuat dedicated `PORTAL_RATE_LIMIT_EXCEEDED` di `portal_security_events`. Event ini deduplicated di Redis selama window limiter, dengan target satu security event per limiter bucket per window. Metadata membedakan `USER_ENDPOINT` dan `GLOBAL_IP`, serta menyimpan `limit`, `window_seconds`, dan `current_count`.

## Trusted Proxy / Client IP

Limiter memakai `request.client.host` dan tidak mempercayai `X-Forwarded-For` dari request aplikasi. Jika deployment berada di belakang Nginx atau load balancer dan membutuhkan real client IP untuk secondary IP guard, pastikan proxy/ASGI server dikonfigurasi untuk hanya menerima forwarded headers dari trusted proxy. Backend tidak boleh dapat diakses langsung oleh client yang bisa memalsukan forwarded headers.

## Configuration

Environment variables:

```env
PORTAL_RATE_LIMIT_ENABLED=true
PORTAL_RATE_LIMIT_DEFAULT_PER_MINUTE=120
PORTAL_RATE_LIMIT_COMMENTS_PER_MINUTE=60
PORTAL_RATE_LIMIT_AUDIENCE_PER_MINUTE=30
PORTAL_RATE_LIMIT_GEOGRAPHIC_SUMMARY_PER_MINUTE=60
PORTAL_RATE_LIMIT_GEO_POINTS_PER_MINUTE=30
PORTAL_RATE_LIMIT_WORDCLOUD_PER_MINUTE=20
PORTAL_RATE_LIMIT_COMMENT_ANALYSIS_PER_MINUTE=10
PORTAL_RATE_LIMIT_GLOBAL_IP_PER_MINUTE=1000
```
