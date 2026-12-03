# TLS scan of the live site (2 Dec 2026)

* **Tool.** testssl.sh 3.2 (Docker image `ghcr.io/testssl/testssl.sh:3.2`), run from one PC against
  `rcd-demo.indiasouthcentral.cloudapp.azure.com:443`.
* **Full output.** `tls_scan_testssl.txt`.
* **TLS setup.** Caddy obtains a Let's Encrypt certificate (`Caddyfile`).

| Check | Result |
|---|---|
| Overall grade | **A+** |
| Protocols | TLS 1.2 and TLS 1.3 only. SSLv2, SSLv3, TLS 1.0 and TLS 1.1 are not offered |
| Certificate | Chain of trust OK. ECDSA. Valid 23 Nov 2026 to 21 Feb 2027, renewed automatically |
| Known attacks | Not vulnerable: Heartbleed, CCS, Ticketbleed, renegotiation, CRIME, POODLE, SWEET32, FREAK, DROWN, LOGJAM, BEAST, LUCKY13, Winshock. No protocol downgrade is possible |
| BREACH | Flagged "potentially not OK" because responses use gzip. Only `/` was tested, which is the static app shell with no secrets. BREACH matters only for compressed responses that mix a secret with attacker-controlled input |
| HSTS | **Not sent** (`Strict-Transport-Security` header missing) |

**Follow-ups.**
* Add an HSTS header in the `Caddyfile` (`header Strict-Transport-Security "max-age=31536000"`).
* Consider turning off compression for API responses that carry tokens.
