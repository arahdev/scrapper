# Shared Schemas

Folder ini menyimpan contract lintas aplikasi. Untuk tahap awal dipakai JSON Schema supaya React, FastAPI, dan worker punya acuan field yang sama.

Saat kebutuhan bertambah, schema di sini bisa dijadikan sumber generation untuk:

- type TypeScript di frontend
- model validasi di backend
- contract test antarlayanan

Konvensi `extraction_mode` yang dipakai saat ini:

- `post`
- `caption`
- `comment`
- `profile`
