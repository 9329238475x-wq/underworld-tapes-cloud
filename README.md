# The Underworld Tapes — Cloud Runner

Automated GitHub Actions runner for **The Underworld Tapes** (`workflow_dispatch` only — **no cron/schedule configured**, ready for manual runs or Cloudflare Worker triggers).

## Required GitHub Actions Secrets
Set these under **Settings → Secrets and variables → Actions**:
- `FB_PAGE_ID`
- `FB_PAGE_ACCESS_TOKEN`
- `GROQ_API_KEYS` (comma-separated)
- `ALERT_GMAIL`
- `ALERT_GMAIL_PASS`
- `YT_COOKIES_TXT` (Netscape format YouTube cookies)

## Specs
- Standard `ubuntu-latest` (`4 vCPU`, `16 GB RAM`, `14 GB SSD`, `340m` timeout)
- Full video minus last 2 minutes (no Whisper / no hook text)
- Giant `1080x1920` top/bottom thumbnail layout
- Zero secrets committed in repository
