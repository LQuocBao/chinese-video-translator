---
trigger: model_decision
description: "Apply when working on API routes, authentication, CORS, file import or download, uploads, or anything that exposes local files."
---

# Local API security rules
- Bind to 127.0.0.1. Every request and WebSocket needs the per-launch token; validate `Origin` and `Host` against an allow-list.
- Never return absolute local paths; use opaque storage keys. Restrict import to configured roots; sanitize filenames.
- Secrets stay in environment variables; never commit `.env`; never expose keys to the frontend.
- Cloud translation sends text to a third party: require explicit first-use confirmation and show a notice.
- Do not add features that download videos from URLs, remove watermarks automatically, or upload to platforms.
