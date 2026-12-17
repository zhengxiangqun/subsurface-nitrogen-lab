# Local service entries

Canonical English workspace: http://127.0.0.1:8770/ . The retired English preview at port 8774 now redirects page navigation to 8770, preserving view fragments such as #plants. The Chinese launcher similarly maps 8773 to 8767. Normal launchers start/reuse the local compatibility entry automatically.

Reload an old cached preview page to reach the canonical workspace. Preview API requests and writes are not proxied into the production case. An unrelated listener occupying an old port is preserved. Old preview files remain available locally; this fix does not reset a case or restart the calculation service.

The compatibility entry binds only to 127.0.0.1. Its mapping health endpoint is /_entry/health; calculation health is checked at the canonical /api/health. Entry logs are stored in logs/legacy-entry.log.
