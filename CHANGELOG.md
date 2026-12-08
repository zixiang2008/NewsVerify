# Changelog

All notable changes to NewsVerify are documented here. The current version is **0.8.6 (Anchor, 2026-11-30)**.

The single source of truth for the version is [`app/version.py`](app/version.py). Web UI, API, `pyproject.toml`, `compose.yaml` and documentation all follow it.

## 0.8.6 — Anchor (2026-11-30)

修复上游网关删除模型 ID 导致核查功能整体停摆约 12 小时的故障（`sn-glm-5-3-flash` → 404 `model_not_found`，主备端点均失败）。

- **模型失效自愈**：遇到 `model_not_found` / `模型不存在` 时，实时查询各端点 `/v1/models`，按 `LLM_MODEL_FALLBACKS` 优先级选取可用模型，**在同一请求内重试**；不再因为一个过期 ID 让所有任务在「收到任务」阶段整单报废。解析结果在进程内缓存，后续调用直接用已验证的 ID。
- **配置对齐**：`LLM_MODEL` 与 `LLM_JUDGE_MODEL` 均为 `glm-5.3-flash`；默认回退顺序 `glm-5.3-flash,glm-5.4,deepseek-v4.1-flash,deepseek-v4-flash`。该模型在主备端点均实测 JSON 模式 HTTP 200（公网备用对 `glm-5.4` 持续 502，故判定统一用 flash）。
- **hotfix 2026-12-09**：agent2api 网关容器进程僵死（状态 Up 但 3065 端口 Connection reset、Docker restart/kill/inspect 全部卡住），通过清理僵尸容器元数据、重启 dockerd、按 compose 重建 agent2api 恢复；恢复后 42 个模型可见，公网 `/v1/models` 与 flash 模型对话均 200。
- **验证**：新增 3 项回归测试（404 分类、回退列表解析、失效模型同请求内切换）；NAS 端到端「澳大利亚的首都是堪培拉。」→ `supported` 0.9、新华社证据、Top30 命中 BBC，全流程约 37 秒。

## 0.8.5 — Keystone (2026-11-29)

修复两处残留故障：判定阶段间歇 502/400 导致整单报废与僵尸事件回归；「水的化学式是H2O」等常识/定义题稳定零证据。

- **判定可靠性**：`LLM_MAX_RETRIES=3` 现真正生效（此前写死 `max_retries=0`），端点内指数退避重试；502/503 与网关「400 Inappropriate input/output rejected for security」内容审核误拒纳入重试，真正参数错误仍不重试。修复俄乌题在证据持久化后判定环节整单报废。
- **判定请求瘦身**：不再把 600 字片段 / content_hash / 独立性链 ID 等内部字段塞进 prompt，片段压到 220 字、只保留 title/url/snippet/domain，降低大证据量命题触发上游 502 的概率。
- **僵尸事件修复**：job 失败时同步把对应 event 置为 `failed`，不再永久停在 `queued`。
- **常识题兜底**：新增 Wikidata 结构化知识图谱通道（可信 `authority` 类，区别于被禁的维基百科正文），覆盖新闻 RSS 永远无法命中的定义/常识命题。「水的化学式是H2O。」实测 discovered 7 / relevant 2 / accepted 2（此前 0/0/0）；维基百科正文/百度/知乎仍禁入。
- **测试**：新增 4 项回归测试，共 17 项通过。

## 0.8.4 — Beacon (2026-11-25)

修复「接口全部 200，但检索取证层返回无关内容、全部判证据不足」的 P0–P5 故障：

- **P0 检索发现恢复**：Google News RSS 此前被 `news.google.com/robots.txt` 的 `Disallow: /` 误杀，导致所有命题 0 候选；现仅对公开 RSS 端点做窄豁免（HTML 页面仍遵守 robots），并修正 `hl/gl/ceid` 参数（`US:en` / `CN:zh-Hans`）。
- **P0 原文溯源**：新增 Google News 文章链接解码，`<source url>` 的媒体首页不再冒充证据；实测中文常识命题拿到新华社、人民日报、联合国、BBC 等真实文章 URL。
- **P0 事件循环**：`ddgs` 为同步库，10 秒超时会阻塞事件循环并饿死已完成的 RSS 通道；改为 `asyncio.to_thread` 执行，三条发现通道完成即并入候选池。
- **P1 拦截页治理**：403 / Cloudflare 挑战页记为 `fetch_failed`，不计入证据、不喂给模型，自动换下一个来源；可选 `JINA_READER_FALLBACK=true` 通过公共读取代理恢复 AP 等被拦截正文（只发送公开文章 URL，证据链接仍是原站）。
- **P2 队列延迟**：Worker 按 `WORKER_CONCURRENCY` 并发处理，轮询 5s → 2s，消除队尾 5–15 分钟等待。
- **P3 失败路径**：单通道超时收紧到 8/12s、总体 13s；`site:` 查询改走 Google News RSS（实测新华社/央视网可用）。单条核查从 80+ 秒降到 10–20 秒。
- **P3/P4 判定与历史**：`supported/refuted/mixed/outdated` 必须带 ≥1 条可打开 URL，否则自动降级；`cited_urls` 限定本次证据池；旧版「已核实但零证据」记录在 API 与详情页显示 `legacy_warning`。
- **P5 监控判据**：`/api/v1/search/health` 探测 RSS + 搜索双通道的查询多样性；任务结果新增 `retrieval_ok` 与 `warnings`，证据全空时不再显示「健康」。
- **补充 hotfix**：订阅重查改为后台任务，不再阻塞 queued job；Worker 重启时一律回收残留 `running` 任务（此前只回收 10 分钟以上的，会卡单）；Top30 交叉核查改用已解析的 RSS 命中并加 20s 硬超时。实测端到端 27 秒完成（此前 80+ 秒）。
- **测试**：新增 7 项回归测试，共 13 项通过；容器内实测太平洋/埃菲尔铁塔/静夜思/黄河命题均获得可信证据。

## 0.8.3 — Sieve (2026-11-23)

逐条修复 v0.8.0 缺陷报告 D1-D8（取证质量与流程状态）：

- **D1 中文取证**：新增 10 家中文权威媒体（新华社/人民网/央视/中新社等，独立 `cn_authorities` 类别，绝不引入百度等内容农场）；中文命题追加中文权威域 site: 检索；Google News RSS 按语言走 zh-CN/en-US 双通道；相关性闸门仍对所有候选生效。
- **D2 拦截页过滤**：识别并丢弃 Access Denied / Just a moment / enable JS / Forbidden 等反爬挑战页，不再把空页面当成有效证据。
- **D5 发布时间**：从页面 meta 补全 `published_at`；修复详情页误用不存在的 `reported_at` 导致永远显示「时间未标注」。
- **D3 广告链治理**：`top_media` 命中剔除 bing.com/aclick、doubleclick、`google.com/url?q=` 等广告/跳转链与搜索引擎入口，不再错配给 AFP。
- **D4 命中对齐证据**：`check_top_media` 先把实际证据命中的 Top30 媒体按 host 归并（CNN 有证据即点亮），再叠加独立搜索，`media_hits`/`total_reports` 与证据一致。
- **D6 排队提速**：证据发现三通道并行 + 25s 总上限，site: 超时收紧。
- **D7 流程状态**：结果完整但 last-mile 异常时任务仍标 done 并记 warning，不再误报 failed。
- **D8 文本完整**：脑图主张节点超长加省略号并保留 `full_text`，完整主张见 `detail.claims[].text`。

## 0.8.2 — Probe (2026-11-22)

- **Retrieval fault fixed**: the search upstream had been returning one fixed, unrelated BBC travel article for every query, so every claim was judged `insufficient_evidence`. All results from every provider now pass a lexical query-relevance gate; zero-overlap (fixed/cached) results are discarded before they can enter the evidence pool.
- **Visible degradation**: upstream failures and identical fixed result sets across backends are logged. A new `/api/v1/search/health` endpoint probes whether the upstream actually varies with the query; the system-status panel now runs a real query-diversity probe instead of pinging the search homepage.
- **RSS fallback restored**: Google News RSS items now carry the real publisher URL from `<source url>`, so trusted outlets are not dropped as `news.google.com` redirects. Malformed publication dates no longer abort the whole feed.
- **Media attribution fix**: `lstrip("www.")` (a character-set strip that corrupted `washingtonpost.com`) and `md in url` substring matching (which lit up AP for a Chrome support page) were replaced with exact host/subdomain matching.
- **Confidence fix**: `insufficient_evidence` and `not_checkable` verdicts are capped at 0.35 / 0.5 confidence — no more "insufficient evidence, certainty 1.0" contradictions.

## 0.8.1 — Pocket (2026-11-20)

- **Phone-first layout everywhere**: console, login/registration, admin, API console, IM wizard, theory page and public mind-map share page now share a single mobile layer — two-column header actions, horizontally scrollable nav/tab bars, single-column cards, scrollable tables and long diagrams.
- **Fixed viewport widening**: grid children with default `min-width:auto` used to expand the 390px console viewport to 620px; now constrained. Inputs use 16px to prevent iOS auto-zoom, with safe-area padding and 44px touch targets.
- **IM wizard theme fix**: the standalone wizard page now inherits the NVDS theme variables, so all nine themes apply there too.
- **Security**: inbound IM webhooks are no longer unauthenticated. A persistent `webhook_secret` is generated at startup; the callback URL shown in the wizard carries it automatically. Enabled API keys and the legacy env key are also accepted.
- **Rate limiting**: `rate_limit_per_min` is now enforced as a per-key 60-second sliding window (HTTP 429 when exceeded) instead of being a decorative setting.
- **Mode semantics**: `full` = full pipeline + Top30, `method` = methodology pipeline only, `top30` = media-coverage-only fast check. Frontend, worker and API docs now agree.
- **Concurrency & observability**: invite-code redemption uses an atomic conditional `UPDATE`; IM/tracking push failures are logged instead of silently discarded.
- **Cleanup**: removed a duplicate `saveTitle`, aligned `created_at`/`sent_at` in the process API, and fixed the undefined `--danger` colour variable.

## 0.8.0 — Vault (2026-11-19)

- **NVDS design framework**: shared design tokens, glass topbar, mesh ambience, component library and motion applied to every page while preserving all nine themes and offline operation.
- **Account login**: `username + 4-digit PIN` replaces the bare PIN; separate login and invitation-based registration pages; signed session cookies and logout.
- **Built-in super admins**: `caishen/1314` and `kayla/0720`, seeded idempotently; admin area restricted to super admins.
- **Invitation codes**: admins generate 1–200 six-digit codes with role, usage limit and expiry; each ships with a registration URL and ready-to-copy instructions; codes can be revoked.
- **API keys**: managed keys with `read`/`write`/`admin` scopes, usage counters, enable/disable and revocation; legacy `API_KEY` still accepted.
- **Runtime API settings**: master switch, write switch, result cap, public base URL and Agent note persisted in the database.
- **New query APIs**: `/api/v1/query/news`, `/api/v1/events/{id}/process`, `/api/v1/events/{id}/mindmap`, `/api/v1/jobs/{id}`, `/api/v1/keys/me`.
- **`/admin/api` console**: full endpoint catalogue, live request debugger, generated cURL/Python/JavaScript samples and a copyable Agent system prompt.

## 0.7.3 — Canvas (2026-11-19)

- Rebuilt the mind map as a real graph: a central news node connects via coloured SVG bezier links (with arrowheads) to six dimensions and then to individual claims, sources and records. The old card stack had no visible connectors.
- Added three switchable layouts — **tree** (left→right), **waterfall** (top→down) and **radial** (circular) — with local persistence; the same engine powers the console, the per-news detail map and the public share page.
- Every news card now carries its own mini mind map directly behind it; clicking it opens that news item's full six-dimension map. The event detail modal also embeds an interactive map.
- Added mind-map sharing: an anonymous read-only snapshot link plus QR code; recipients need no login and can switch layout/theme and download SVG or PNG.
- Toolbar: expand/collapse branches, zoom, layout switch, share, SVG/PNG export, plus a six-colour legend and short reading hint.
- Fixed the old expand/collapse state logic (it worked in reverse) and the zero-height pseudo-element that made connections invisible.
- Full-chain re-verification: Python compilation, rendered-JS syntax, three-layout geometry/link generation, share-page script, API routes and public access paths.

## 0.7.2 — Lens (2026-11-18)

- Added the interactive **Tracking Mind Map** (`🧠`): an overview screen shows every news item at a glance; opening one renders a mind map centred on that story with six collapsible branches — claims & verdicts, evidence & provenance, media coverage, continuous tracking, processing progress, and job history.
- Mind map supports expand/collapse all, node drill-down, and a root node that jumps straight to full detail; entry points added to both the tracking-status and event-detail views.
- Tracking update records now show readable summaries (evidence change / number of sources / "tracking started") instead of bare hash fingerprints.
- Fixed: the update frequency chosen at submission (`freq`) was never turned into a subscription — the worker now creates/upserts it idempotently once the check completes.
- Fixed: the worker's final `job.result` write overwrote the accumulated `progress`, emptying the progress timeline after completion.
- Fixed: the list card's "continuous tracking" node had `subs` hard-coded to `0` and never lit up (API now returns `active_subs`).
- Fixed: the detail-view polling timer was not stopped on view switch, forcibly overwriting tracking/settings/mind-map views.
- Fixed: tracking notifications were only sent to `chat_id=0` (always failing for web subscriptions) and skipped configured IM channels — now broadcast to all configured channels.
- Fixed: Top-30 supplementary queries used an uncomputed `hit_count` for emptiness checks; `recheck` used the truncated title and lost the original text; v1 track inserted duplicate subscriptions.
- Fixed: several unescaped fields in the detail modal that could break layout or allow injection; per-claim media coverage now includes clickable source links.

## 0.7.1 — Source (2026-11-18)

- Rebuilt the public `/theory` page: added a four-layer "how to judge a news story's truth" overview (philosophy / cognition / method / institutions) and a theory-to-implementation mapping table showing exactly which theory powers which part of the system.
- All in-text citations are now numbered `[1]`–`[17]` and link to a full source-notes section listing the original URLs (arXiv / ACL Anthology / DOI / official pages, all sources where multiple exist), the earliest publishing institution, year, and the theoretical basis of each source.
- Fixed incorrect paper references in the old page: FEVER → arXiv:1803.05355 (NAACL 2018), AVeriTeC → arXiv:2305.13117 (NeurIPS 2023), trafilatura → ACL 2021.acl-demo.15.
- Redrew the system diagram as five layers (theory → method → rating studies → pipeline → output) with citation numbers on each node.

## 0.7.0 — Bridge (2026-11-17)

### Added
- Interactive IM onboarding wizard at `/admin/im` covering 11 mainstream platforms in four guided steps (official credentials → form → QR/callback → test), modelled on the adapter-driven WebUI wizards of AstrBot / NoneBot / Koishi.
- Database-backed credential store (`im_channel_configs`): settings saved from the web wizard take effect immediately and survive restarts; values are masked on read, so no `.env` editing and no container restart are required.
- QR binding: Telegram deep-link QR with `/start` polling; official scan-entry guidance and one-click inbound-URL copy for Feishu / DingTalk / WeCom / LINE / QQ OneBot.
- Per-platform outbound message formats for real test messages (Feishu/DingTalk signing, WeCom, Discord, Slack, LINE, Matrix, Telegram); test results are recorded on each channel.
- `segno` QR dependency and 15 automated onboarding-logic checks.

### Changed
- Admin console now links prominently to the guided wizard; the old channel table remains as a read-only overview.

## 0.6.1 — Echo (2026-11-17)

### Added
- Ambient sound library expanded from 4 to **20 generative scenes**: white noise, singing bowl, Zen garden, morning birds, thunderstorm, mountain stream, wind chimes, summer crickets, campfire, temple bell, bamboo grove, falling snow and more.
- A layered Web Audio engine (`noise` / `pad` / `chirp` / `strike`) synthesises every scene locally — no external audio files or network requests.

### Changed
- Clicking a sound starts it immediately; clicking the playing sound again stops it; clicking another sound switches tracks. The separate play/stop button is still available.
- The music panel fades out after 5 seconds of inactivity and can also be closed manually; any interaction resets the timer, and fading out never stops playback. Sounds are listed in a scrollable area so all 20 are reachable.
- Volume now updates live while dragging, with a percentage readout; track and volume preferences remain in `localStorage`.
- Added rendered-HTML JavaScript syntax validation plus an interaction simulation test covering play / stop / switch / volume.

## 0.6.0 — Prism (2026-11-17)

### Added
- Nine switchable UI themes (adds Ocean / Forest / Sunset / Violet / Mono alongside Aurora / Paper / Slate / Terminal).
- Ambient background music player with four generative Web Audio tracks, play/stop, track switching and volume control (no external audio files).
- Unified instant-messaging adapter layer (`app/integrations/`) with a config-driven channel catalogue for Telegram, Discord, Slack, Feishu, DingTalk, WeCom, WeChat OA, QQ/OneBot, LINE, Matrix and generic webhooks.
- Admin console at `/admin` behind PIN `1314`: view (masked) API configuration and test/maintain IM webhook connectors; new endpoints `/api/admin/*`.
- Compliant open-web collector (`app/ingest/open_web.py`): public Google News RSS + custom feeds, robots.txt checks, polite rate limiting, bounded retries — all results still pass the trusted-source whitelist.
- Public theory page `/theory` (`app/web/theory.py`) covering methodology, credibility-band origins, a full SVG system diagram, itemised citations and academic/global assessment.
- Permanent scrollbar on the Top 30 media panel; each evidence item now shows a bracketed tag with outlet, global credibility rank, factual grade and report date.
- Evidence collection now skips search-engine domains as evidence (they are discovery entry points only) and adds `site:` queries against leading credible media to keep the evidence pool populated with real outlet articles.

### Changed
- System topology diagram now depicts one generic "instant messengers (incl. Telegram)" entry point instead of a single IM.
- `CUSTOM_FEED_URLS` and `NV_IM_*_WEBHOOK` configuration documented in `.env.example`.

## 0.5.2 — Verity (2026-11-17)

### Added
- `app/verification/source_policy.py`: strict whitelist covering the Top 30 media, professional fact-checkers, globally recognised search engines and authoritative primary sources.
- `/api/source-policy` and `/api/v1/source-policy` expose the complete allow-list and deny-list; a new dashboard panel makes the policy auditable.
- `scripts/clean_untrusted_sources.py` removes historical non-whitelisted sources and linked evidence (dry-run by default).

### Changed
- Evidence collection now rejects Baidu Baike/Wenku, QQ, Sohu, Huxiu, Wikipedia and other aggregator or encyclopedia domains before fetching and persistence.
- Top 30 cross-check links pass through the same whitelist filter.
- Event details label each evidence item with its source type; the methodology panel documents the policy.

## 0.5.1 — Atlas (2026-11-17)

### Fixed
- Runtime JavaScript failure caused by Python escape sequences being consumed inside the embedded HTML string, which made every dashboard button dead after deployment.
- Rewrote the nested `onclick` in `showTrackSettings()` with HTML entities so quotes are unambiguous.

### Added
- A rendered-HTML JavaScript validation step using `ast.literal_eval` plus `node --check`, so source-level checks can no longer miss runtime-only syntax errors.

## 0.5.0 — Atlas (2026-11-17)

### Added
- Four switchable page templates: **Aurora** (default dark), **Paper** (light), **Slate** (professional dark), **Terminal** (high-contrast monospace). Selection is persisted in `localStorage`.
- Top navigation bar, version chip and a **Version & Updates** modal with release history and theme preview.
- Unified version module `app/version.py`; `/api/version` and `/api/v1/version` expose version, themes and release notes.
- Complete software documentation in English, Chinese and Japanese: `README.md`, `README.zh-CN.md`, `README.ja.md` and `docs/SOFTWARE.{en,zh-CN,ja}.md`.
- `scripts/sync_github.sh` to publish every release to GitHub with one command.
- `.gitignore` to prevent `.env` and local build artifacts from being committed.

### Changed
- Replaced hard-coded dashboard colors with semantic CSS variables, so all templates share one component structure.
- Header now shows the real version and links to tri-language documentation.
- `compose.yaml` image tag and `pyproject.toml` version aligned to `0.5.0`.
- Redacted API key from previously published update notes.

### Fixed
- NAS runtime was still serving an older `app.py` and `top_media.py`; both are now synchronized and the stack rebuilt.

## 0.4.0 — Signal (2026-11-17)

### Added
- Top media expanded from 10 to 30, with lit/gray reporting state, report counts and clickable sources.
- Two independent task-card actions: tracking status summary and tracking settings.
- System status panel with CPU, memory, disk, process RSS, uptime and live external API probes.
- LLM primary/backup endpoint failover with endpoint-level circuit breaking.

### Fixed
- Broken `renderEvents()` template literal that caused an empty task list and dead buttons.
- Zombie `running` jobs recovered on worker startup.
- Telegram token failure no longer crashes the worker.
- Event detail 500 caused by a non-existent `Notification.created_at` field.
