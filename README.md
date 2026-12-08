# NewsVerify

**Self-hosted, auditable fact-checking workspace.** Version **0.8.6 (Anchor)** · 2026-11-30.

NewsVerify turns a news item into verifiable claims, searches open-web evidence, checks source independence, produces a constrained six-label verdict, cross-checks against 30 high-credibility media outlets, and keeps tracking the event for substantive changes.

- Public console: https://new.caishen.today
- LAN console: `http://192.168.8.253:8095`
- Source: https://github.com/zixiang2008/NewsVerify

## Start here

| Document | Language | Purpose |
| --- | --- | --- |
| [README.md](README.md) | English (default) | Quick start and documentation map |
| [README.zh-CN.md](README.zh-CN.md) | 简体中文 | 快速开始与文档导航 |
| [README.ja.md](README.ja.md) | 日本語 | クイックスタートと文書案内 |
| [docs/SOFTWARE.en.md](docs/SOFTWARE.en.md) | English | Full software specification |
| [docs/SOFTWARE.zh-CN.md](docs/SOFTWARE.zh-CN.md) | 中文 | 完整软件说明书 |
| [docs/SOFTWARE.ja.md](docs/SOFTWARE.ja.md) | 日本語 | ソフトウェア仕様書 |
| [docs/PROJECT.md](docs/PROJECT.md) | 中文 | Architecture, data model, deployment details |
| [docs/METHODOLOGY.md](docs/METHODOLOGY.md) | English | Six systems and verdict rules |
| [docs/API.md](docs/API.md) | English | Public API v1 reference |
| [CHANGELOG.md](CHANGELOG.md) | English | Version history |

## What is new in 0.8.6

- **Self-healing model IDs**: if the upstream gateway deletes the configured model (`sn-glm-5-3-flash` → 404 `model_not_found`), NewsVerify queries `/v1/models` and retries with an available model in the same request. One stale ID can no longer break every check.
- **Current models**: both `LLM_MODEL` and `LLM_JUDGE_MODEL` use `glm-5.3-flash` (verified on primary and backup endpoints), with an ordered `LLM_MODEL_FALLBACKS` list.

## What is new in 0.8.5

- **Reliable verdicts**: `LLM_MAX_RETRIES` now actually applies, with bounded retries covering transient 502s and the gateway's intermittent security-related 400 rejections — a judge-stage hiccup no longer voids an entire check.
- **Common-knowledge fallback**: a Wikidata structured-knowledge channel (trusted authority, not Wikipedia prose) supplies evidence for definitional claims like "水的化学式是H2O。" that news RSS cannot cover.
- **No zombie events**: failed jobs now mark their event `failed` instead of leaving it stuck in `queued`.

## What is new in 0.8.4

- **Retrieval layer restored**: Google News RSS had been silently blocked by a broad `robots.txt` check and wrong `ceid` parameters; the public RSS endpoint is now used with correct locales, and opaque Google News links are decoded into real publisher article URLs.
- **No more fake evidence**: 403 / Cloudflare challenge pages are recorded as `fetch_failed`, excluded from the evidence pool, and the next source is tried. Optional `JINA_READER_FALLBACK=true` recovers public article text through a reader proxy.
- **Faster queue**: the worker processes jobs concurrently (`WORKER_CONCURRENCY`) and polls every 2s; failed retrieval paths dropped from 80+ seconds to 10–20 seconds.
- **Verdict guard**: `supported/refuted/mixed/outdated` require at least one openable source URL; otherwise the verdict is downgraded to `insufficient_evidence`. Legacy zero-evidence records are visibly flagged.
- **Honest monitoring**: `/api/v1/search/health` probes both RSS and search, and job results carry `retrieval_ok` / `warnings` so all-empty retrieval is never reported as healthy.

## What is new in 0.8.3

- **Defect-report fixes D1–D8**: Chinese-language claims now retrieve evidence from 10 Chinese authority outlets (Xinhua, People's Daily, CCTV, China News Service — no Baidu/content farms), with zh-CN RSS and Chinese-domain `site:` queries; the relevance gate still applies.
- Anti-bot challenge pages (Access Denied / Just a moment) are dropped instead of counted as evidence; publication dates are read from page metadata and actually shown in the UI.
- Media coverage now aligns with real evidence: outlets with actual evidence light up, ad/redirect links (`bing.com/aclick`, `doubleclick`) are excluded, so AFP is no longer falsely credited.
- Jobs with complete results are no longer mis-reported as `failed` when a last-mile step errors; evidence discovery runs in parallel with a 25s cap to shorten queueing.

## What is new in 0.8.2

- **Retrieval fault fixed**: the upstream had returned one fixed, unrelated BBC travel article for every query, causing all claims to be judged `insufficient_evidence`. Every search result now passes a query-relevance gate; fixed/zero-overlap results never enter the evidence pool.
- New `/api/v1/search/health` probe and a real query-diversity check in the system-status panel detect a degraded search layer instead of silently mis-judging claims.
- Google News RSS now uses the real publisher URL from `<source url>`; media attribution uses exact host matching; `insufficient_evidence` confidence is capped at 0.35.

## What is new in 0.8.1

- Phone-first layouts across the console, login, admin, API console, IM wizard, theory page and shared mind maps; fixed a 390px viewport being widened to 620px.
- Inbound IM webhooks now require a persistent secret or an enabled API key; the API `rate_limit_per_min` setting is enforced as a real sliding window.
- Mode semantics unified (`full` / `method` / `top30`); invite-code redemption is atomic; IM/tracking push failures are logged.

## What is new in 0.8.0

- Unified **NVDS design framework**: shared tokens, glass topbar, mesh ambience, component library and motion across console, auth, admin and API pages; all nine themes still work.
- **Username + 4-digit PIN login**, separate registration page with a 6-digit invitation code, signed sessions and logout. Built-in super admins: `caishen/1314`, `kayla/0720`.
- Super admins generate batches of invitation codes with role, usage limit and expiry; each ships with a registration URL and copy-ready instructions.
- Managed **API keys** with read/write/admin scopes, usage counters and runtime API settings; new query APIs including full process records and mind-map models.
- New **`/admin/api` console** with endpoint catalogue, live debugger, generated cURL/Python/JS snippets and a copyable Agent system prompt.

## What is new in 0.7.3

- **Real connected mind maps**: SVG bezier links with arrowheads run from each news item to six dimensions and on to claims, sources and records. Three switchable layouts — tree, waterfall and radial — persist locally.
- **A map behind every story**: each news card shows its own mini map; the detail modal embeds the full interactive map. Maps can be shared as anonymous read-only links with a QR code, or exported as SVG / PNG.

## What is new in 0.7.2

- **Interactive Tracking Mind Map** (`🧠`): an overview of all news items, and a per-story expandable mind map (claims & verdicts, evidence, media coverage, tracking, progress, history). Readable tracking-update summaries replace bare hashes.
- **Bug-fix pass**: the submission frequency now actually creates a subscription; the progress timeline survives completion; the "tracking" node lights up correctly; view switching no longer gets overwritten by polling; tracking alerts broadcast to all configured IM channels; fixes to Top-30 queries, recheck, v1 track de-duplication and modal escaping.

## What is new in 0.7.1

- **Rebuilt `/theory` page**: a four-layer overview of how to judge news authenticity (philosophy / cognition / method / institutions), plus a mapping table showing which theory powers which part of the system.
- **Every citation verified and linked**: numbered `[1]`–`[17]` references with original URLs (arXiv / ACL Anthology / DOI / official pages), earliest publishing institution, year and theoretical basis — including foundational work such as Hovland & Weiss 1951 (source credibility) and Nickerson 1998 (confirmation bias).
- **Corrected wrong paper IDs** from the previous page (FEVER, AVeriTeC, trafilatura) and redrew the system diagram into five layers.

## What is new in 0.7.0

- **Interactive IM onboarding wizard** at `/admin/im`: connect 11 mainstream platforms in four guided steps — official credentials, fill a form, scan/copy the callback URL, run a real test. Modelled on the WebUI wizards of AstrBot / NoneBot / Koishi.
- **No more code or restarts**: credentials are saved to the database, masked on display, and take effect immediately. Telegram supports a scan-to-bind QR; Feishu / DingTalk / WeCom / LINE / QQ OneBot provide official scan entries and a one-click copy of the inbound URL.
- Ambient sound library expanded to **20 generative scenes** with click-to-play, click-again-to-stop and a 5-second auto-fade panel.

## What is new in 0.6.1

- **20-scene ambient sound library** (up from 4): white noise, singing bowl, Zen garden, outdoor birds, rain, thunderstorms, streams, wind chimes, crickets, campfire, temple bell, bamboo grove, falling snow and more — all synthesised locally with Web Audio, no external audio files.
- **Click to play**: click a sound to start it, click it again to stop, or click another one to switch. Volume adjusts live while dragging, with a percentage readout.
- The player panel **fades out after 5 seconds of inactivity**, can be closed manually, and fading out never interrupts playback. All 20 sounds are reachable via a scrollable list.

## What is new in 0.6.0

- **9 UI themes** (adds Ocean / Forest / Sunset / Violet / Mono) and an optional **ambient background music** player with 4 generative tracks and volume control.
- **30-media panel** now has a permanent scrollbar; each evidence item shows a bracketed tag with the outlet, its global credibility rank, factual grade and report date.
- **Compliant open-web collection**: public RSS / Google News RSS discovery, robots.txt respect, rate limiting and retries — still gated by the trusted-source whitelist.
- **Admin console** at `/admin` (PIN `1314`): inspect API configuration and manage/test mainstream instant-messaging webhook connectors (Telegram, Discord, Slack, Feishu, DingTalk, WeCom, WeChat OA, QQ/OneBot, LINE, Matrix, generic).
- Simplified topology diagram showing a single "all instant messengers" entry point.
- New public page **[/theory](app/web/theory.py)** "Rational News-Reading Theoretical Sources": methodology, the credibility-band system and its origins, a full diagram, itemised citations and academic/global assessment.

Previous release 0.5.2 added the strict trusted-source whitelist, `/api/source-policy` and historical cleanup tooling.

See [CHANGELOG.md](CHANGELOG.md) for the full history.

## Quick start on Synology NAS

```bash
cd /volume2/docker/newsverify
cp .env.example .env && chmod 600 .env
DOCKER=/volume2/@appstore/ContainerManager/usr/bin/docker
$DOCKER compose up -d --build
curl http://127.0.0.1:8095/health
curl http://127.0.0.1:8095/api/version
```

Inside Docker, a NAS-local LLM service must be addressed through the Docker gateway, for example `http://172.17.0.1:3065/v1`. Use `.env.example` as the configuration reference. Never commit `.env`.

## Interfaces

- **Web:** enter the PIN, paste a claim, choose mode and tracking frequency, then watch the live node timeline and 30-media coverage map.
- **Telegram:** `/check`, `/deep`, `/track`, `/untrack`, `/status`, `/history`, `/privacy`.
- **API v1:** `X-API-Key` authenticated endpoints under `/api/v1/`.

## Tech stack

Python 3.12 · FastAPI · aiogram · SQLAlchemy asyncpg · PostgreSQL 16 · OpenAI-compatible LLM with primary/backup failover · ddgs/Brave/SearXNG search · trafilatura extraction · Docker Compose.

## Safety and scope

PIN plus optional API-key authentication, SSRF checks on external URLs, independent-source deduplication and constrained verdict labels reduce false confidence. NewsVerify is a decision-support workspace, not a legal or professional adjudication authority. Results are snapshots; continuous tracking exists because facts change.

## Release workflow

1. Update `app/version.py`, `pyproject.toml`, `compose.yaml` and `CHANGELOG.md`.
2. Update all three language documents.
3. Run `./scripts/sync_github.sh` to publish sanitised source to GitHub.
4. Deploy to NAS and verify `/health`, `/api/version` and the UI version badge.
