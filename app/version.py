"""Single source of truth for product version and release notes.

Every user-visible surface (Web UI, API, docs, deployment scripts) should read
from this module instead of hard-coding a version string.
"""

from __future__ import annotations

VERSION = "0.8.5"
RELEASE_DATE = "2026-11-29"
CODENAME = "Keystone"

THEMES = [
    {"key": "aurora", "name": "极光 · Aurora", "description": "深蓝玻璃质感，默认风格"},
    {"key": "paper", "name": "纸张 · Paper", "description": "浅色阅读友好风格"},
    {"key": "slate", "name": "石墨 · Slate", "description": "中性专业的控制台风格"},
    {"key": "terminal", "name": "终端 · Terminal", "description": "高对比等宽终端风格"},
    {"key": "ocean", "name": "海洋 · Ocean", "description": "深海青蓝，沉静通透"},
    {"key": "forest", "name": "森林 · Forest", "description": "自然墨绿，护眼舒缓"},
    {"key": "sunset", "name": "日落 · Sunset", "description": "暖橙玫红，温暖柔和"},
    {"key": "violet", "name": "紫罗兰 · Violet", "description": "深紫优雅，专注沉浸"},
    {"key": "mono", "name": "素黑白 · Mono", "description": "黑白衬线，纸质阅读"},
]

RELEASES = [
    {
        "version": "0.8.5",
        "date": "2026-11-29",
        "codename": "Keystone",
        "summary": "修复判定阶段间歇 502/400 导致整单报废与僵尸事件回归；新增 Wikidata 结构化知识兜底，解决「水的化学式是 H2O」等常识/定义题稳定零证据",
        "changes": [
            "判定重试：LLM_MAX_RETRIES=3 现真正生效（此前写死 max_retries=0），端点内指数退避重试；502/503 与网关「400 Inappropriate input/output rejected for security」内容审核误拒纳入重试，真正的参数错误仍不重试",
            "判定请求瘦身证据：不再把 600 字片段 / content_hash / 独立性链 ID 等内部字段塞进 prompt，片段压到 220 字、只留 title/url/snippet/domain，显著降低大证据量命题触发上游 502 的概率",
            "僵尸事件回归：job 失败时同步把对应 event 置为 failed，避免 event 永久停在 queued 造成前端/订阅僵尸；worker 重启回收全部残留 running 任务",
            "常识题检索兜底：新增 Wikidata 结构化知识图谱通道（权威 authority 类，非维基百科正文），新闻 RSS 覆盖不到的定义/常识命题如「水的化学式是 H2O」现可拿到 H₂O 等结构化事实证据；维基百科正文/百度/知乎仍禁入",
            "实测：水化学式题 discovered 7 / relevant 2 / accepted 2（此前 0/0/0），静夜思 2 条证据；新增 4 项回归测试，共 17 项通过",
        ],
    },
    {
        "version": "0.8.4",
        "date": "2026-11-25",
        "codename": "Beacon",
        "summary": "修复接口全绿但取证全空的检索层故障：恢复 Google News RSS 通道、拦截页换源重试、队列并发与判定守卫",
        "changes": [
            "P0 检索层恢复：Google News RSS 曾被 news.google.com 全站 robots.txt 误杀（0 条候选）；现仅对公开 RSS 端点做窄豁免，并修正 hl/gl/ceid 参数",
            "P0 原文溯源：新增 Google News 文章链接解码，把 <source url> 的媒体首页替换为真实文章 URL；实测「太平洋是地球上最大的海洋」拿到新华社/人民日报/联合国/BBC 等 4 条可打开证据",
            "P0 事件循环：ddgs 是同步库，超时会阻塞整个 asyncio 事件循环并饿死健康的 RSS 通道；改为 to_thread 执行，三通道完成即并入候选池",
            "P1 拦截页治理：403/Cloudflare 挑战页标记 fetch_failed、不计入证据、不喂给模型，自动换下一个来源；可选 JINA_READER_FALLBACK 读取代理恢复 AP 等被 CF 拦截的正文",
            "P2 队列提速：Worker 按 WORKER_CONCURRENCY 并发处理任务，轮询间隔 5s → 2s，消除队尾 5–15 分钟等待",
            "P3 失败路径：发现通道单通道超时 8/12s、总体 13s，site: 查询改走 Google News RSS 的 site: 语法（新华社/央视网），单条核查从 80+ 秒降到 10–20 秒",
            "P3 判定守卫：supported/refuted/mixed/outdated 必须带 ≥1 条可打开来源 URL，否则自动降级 insufficient_evidence；cited_urls 只能引用本次证据池中的 URL",
            "P4 历史记录：v0.8.0 之前「已核实但零证据」的旧事件在 API 与详情页标注 legacy_warning，不改写历史判定",
            "P5 监控判据：/api/v1/search/health 探测 RSS+搜索双通道的查询多样性；任务结果新增 retrieval_ok 与 warnings，证据全空时不再显示「健康」",
            "hotfix：订阅重查后台化、Worker 重启回收全部残留 running 任务（消除卡单）、Top30 改用 RSS 命中并加 20s 硬超时；实测端到端 27 秒完成",
            "新增 7 项回归测试（RSS locale、robots 窄豁免、Google News ID 解析、拦截页、相关性闸门、判定守卫、引用白名单），共 13 项测试通过",
        ],
    },
    {
        "version": "0.8.3",
        "date": "2026-11-23",
        "codename": "Sieve",
        "summary": "按 v0.8.0 缺陷报告逐条修复 D1-D8：中文命题取证、反爬拦截页、媒体命中对齐、发布时间与流程状态",
        "changes": [
            "D1 中文取证：取证白名单新增新华社/人民网/央视/中新社等 10 家中文权威媒体（独立 cn_authorities 类别，绝不引入百度等内容农场）；中文命题追加中文权威域 site: 检索，Google News RSS 按语言选 zh-CN/en-US 双通道，相关性闸门仍对所有候选生效",
            "D2 拦截页过滤：抓取后识别 Access Denied / Just a moment / enable JS / Forbidden 等反爬挑战页并丢弃，不再把空页面文本当成有效证据",
            "D5 发布时间：从页面 article:published_time 等 meta 标签补全 published_at；修复详情页误用不存在的 reported_at 字段导致永远显示「时间未标注」",
            "D3 广告链治理：top_media 命中剔除 bing.com/aclick、doubleclick、google.com/url?q= 等广告/跳转链与搜索引擎入口，不再错配给 AFP",
            "D4 媒体命中对齐证据：check_top_media 先把实际证据中命中的 Top30 媒体按 host 归并（CNN 有证据即点亮），再叠加独立搜索发现，media_hits/total_reports 与证据一致",
            "D6 排队提速：证据发现三通道（原查询/反驳查询/RSS）并行执行并设 25s 总上限，site: 查询超时收紧，减少单条主张等待时间",
            "D7 流程状态：核对结果完整但 last-mile（订阅/推送）异常时任务仍标 done 并记 warning，不再误报 failed；订阅落实改为 best-effort",
            "D8 文本完整：脑图主张节点超长显式加省略号并保留 full_text，完整主张见 detail.claims[].text",
        ],
    },
    {
        "version": "0.8.2",
        "date": "2026-11-22",
        "codename": "Probe",
        "summary": "修复检索层返回固定无关内容导致所有核查判证据不足的故障，新增检索健康自检与降级可见",
        "changes": [
            "检索层加固：所有搜索结果（含 DuckDuckGo/Yahoo、Brave、SearXNG、Google Fact Check）必须通过查询词相关性校验，与查询零重叠的固定/缓存结果一律丢弃，不再进入证据池",
            "上游异常可见：搜索后端无相关结果、跨后端返回相同结果集均记录日志；同批查询出现完全相同的固定结果集时判为上游异常，宁可判证据不足也不把无关内容当证据",
            "直连兜底：ddgs 库在本机卡在固定响应时，自动绕开它直接请求 Yahoo / DuckDuckGo 公共 HTML 端点解析结果，经隔离与相关性校验后恢复检索，失败不影响主流程",
            "新增 /api/v1/search/health 检索健康自检端点，用两个语义不同的查询验证上游是否随查询变化；系统状态页的搜索探测从 ping 首页升级为真实查询多样性检测，能发现返回固定结果的半故障",
            "Google News RSS 通道恢复：从 <source url> 提取真实发布方域名作为候选来源，不再因 news.google.com 跳转链接被判为搜索引擎而全部丢弃；同时修复畸形 pubDate 导致整条 feed 解析失败的问题",
            "修复媒体归属 bug：top_media 与详情页/过程页的 lstrip(\"www.\") 与 md in url 子串匹配改为精确 host 匹配，杜绝 support.google.com 等页面被算成 AP 报道",
            "修复置信度矛盾：insufficient_evidence / not_checkable 的置信度上限分别为 0.35 / 0.5，不再出现「证据不足但置信度 1.0」的自相矛盾判定",
        ],
    },
    {
        "version": "0.8.1",
        "date": "2026-11-20",
        "codename": "Pocket",
        "summary": "全站手机浏览器适配，并修复 Webhook 鉴权、API 限流、模式语义与邀请码并发等逻辑问题",
        "changes": [
            "手机端适配：控制台、登录/注册、后台、API 管理、IM 向导、理论页与公开脑图分享页统一加入窄屏布局；顶栏按钮两列排布、导航与标签栏横向滚动、卡片单列堆叠、表格与长图可横向滑动",
            "修复移动端视口被 grid 子项默认 min-width 撑宽的问题（控制台在 390px 下被撑到 620px），加入输入控件 16px 字号避免 iOS 自动缩放、安全区内边距与 44px 触控目标",
            "填补 IM 向导页未注入设计系统主题变量的缺口，深色/浅色九套主题在 IM 页一致生效",
            "安全修复：IM 入站 Webhook 不再免鉴权，必须提供启动时持久化生成的 webhook secret 或已启用的 API Key；向导展示的回调地址自动附带 secret",
            "API 限流配置（rate_limit_per_min）落地为按 Key 的 60 秒滑动窗口，超限返回 429",
            "统一 mode 语义：full 为完整流水线 + Top30，method 仅跑方法论流水线，top30 为仅媒体覆盖快查；API 文档与前端选项一致",
            "邀请码并发注册改为条件 UPDATE 原子扣减，避免超额使用；追踪推送/IM 渠道异常改为可见日志，不再静默吞掉",
            "清理重复 saveTitle 定义、统一通知接口 created_at/sent_at 字段，修复未定义颜色变量 --danger",
        ],
    },
    {
        "version": "0.8.0",
        "date": "2026-11-19",
        "codename": "Vault",
        "summary": "全站设计框架 NVDS、账号 + PIN 登录与邀请码注册、超级管理员 API 管理与 Agent 调试控制台",
        "changes": [
            "新增 NewsVerify Design System（NVDS）：统一设计令牌、玻璃质感顶栏、分层mesh背景、卡片/按钮/输入框/表格/代码框组件库与动效，九套主题在控制台、登录、注册、后台与 API 控制台全部一致生效",
            "登录从单一 PIN 改为「用户名 + 4 位 PIN」；新增独立注册页（用户名 + 4 位 PIN + 6 位邀请码）与退出登录，会话改为带 HMAC 签名的账号令牌",
            "内置超级管理员 caishen/1314 与 kayla/0720，启动时幂等播种；后台登录同样使用账号 + PIN，普通用户无法进入后台",
            "超级管理员可批量生成 1–200 个六位邀请码，设置类别、可用次数与有效期；每个码附带注册地址与使用说明，支持单独或批量一键复制分享，可随时撤销",
            "新增后端 API Key 体系：超级管理员创建/启停/删除 Key，细分为 read/write/admin 权限，调用自动计数与记录最近使用时间；兼容原 API_KEY 环境变量",
            "新增运行时 API 设置接口：总开关、写操作开关、查询上限、对外基础地址与 Agent 提示，数据库保存、即时生效、无需重启",
            "新增查询接口：/api/v1/query/news、/api/v1/events/{id}/process（全过程资料）、/api/v1/events/{id}/mindmap、/api/v1/jobs/{id}、/api/v1/keys/me",
            "新增 /admin/api 控制台：完整接口目录与参数说明、在线调试请求、自动生成 cURL/Python/JavaScript 代码与可直接复制的 Agent 系统提示词",
        ],
    },
    {
        "version": "0.7.3",
        "date": "2026-11-19",
        "codename": "Canvas",
        "summary": "脑图重做：SVG 连线、三种布局、每条新闻自带脑图、可分享快照与导出；完成全链路功能复核",
        "changes": [
            "脑图从无连线的卡片堆叠升级为真正的思维导图：中心新闻经彩色贝塞尔曲线连到六大维度，再连到每条主张、来源与记录，末端带箭头",
            "新增三种可切换布局：🌳 树形（左→右）、💧 瀑布（上→下）、✳ 放射（环形扩散）；选择本地持久化，全景/详情/分享页一致",
            "每条新闻卡片后面直接展示该新闻的专属迷你脑图，点击即可打开六维度完整脑图；事件详情内也内嵌可交互脑图",
            "新增脑图分享：为任意脑图生成匿名只读链接与二维码，接收方无需登录即可查看，并可切换布局/主题、下载 SVG 与 PNG",
            "脑图工具栏支持分支展开/收起、缩放、布局切换、分享、SVG/PNG 导出；六色图例与简短读图提示提升可读性",
            "修复旧脑图分支连线高度为 0、实际看不到任何连接线的问题；修复展开/收起状态逻辑反向的问题",
            "完成全链路复核：Python 编译、渲染后 JS 语法、三种布局几何与连线、分享页脚本、API 与公开访问路径逐项验证",
        ],
    },
    {
        "version": "0.7.2",
        "date": "2026-11-18",
        "codename": "Lens",
        "summary": "全面代码审查与 bug 修复；新增交互式追踪脑图视图，让每条新闻的完整核查链路一目了然",
        "changes": [
            "新增「🧠 追踪脑图」：全景视图一屏展示所有新闻；点进任一新闻以该新闻为中心展开主张/判定、证据溯源、媒体覆盖、持续追踪、处理进度、任务历史六大可折叠分支",
            "脑图提供全部展开/收起、节点点击下钻、根节点直达详情；追踪状态与事件详情均新增脑图入口",
            "追踪状态更新记录改为可读摘要（证据变化/来源家数/追踪已启动），不再只显示哈希指纹",
            "修复：提交时选择的更新频率（freq）从未创建订阅的严重缺陷——核查完成后现按频率幂等建立追踪",
            "修复：worker 最终写回 job.result 时覆盖了累积的 progress，导致任务完成后进度时间线消失",
            "修复：列表卡片『持续追踪』节点 subs 写死为 0、永远不亮的问题（API 现返回 active_subs）",
            "修复：切换视图后详情轮询未停止、会把追踪状态/设置/脑图强制覆盖回详情的问题",
            "修复：追踪通知只发给 chat_id=0（对 web 订阅必然失败）且未走已配置 IM 渠道的问题，现多渠道广播",
            "修复：Top30 媒体补充查询用未计算的 hit_count 判空导致重复查询/覆盖结果；recheck 用截断标题丢失原文；v1 track 重复插入订阅",
            "修复：详情弹窗多处字段未转义可能破版/注入的问题；按主张查看报道新增可点开的来源原文链接",
        ],
    },
    {
        "version": "0.7.1",
        "date": "2026-11-18",
        "codename": "Source",
        "summary": "理论页 /theory 全面重做：新增新闻真实性理论全景与系统映射，所有引用附原文地址、最早发表机构与理论依据，并修正错误的论文出处",
        "changes": [
            "新增「如何判断一条新闻的真实性」理论全景：哲学层（真理理论）、认知层（信源可信度、确认偏误）、方法层（FEVER/AVeriTeC/Veracity/trafilatura）、机构层（MBFC/Ad Fontes/NewsGuard/AllSides/路透研究院）",
            "新增「理论与实现映射」表：逐项说明每条理论用在本系统哪一部分、如何组合成完整链路",
            "正文全部改为 [1]–[17] 编号引用，可点击跳转到末尾的引用源注释",
            "引用源注释逐条给出原文地址（arXiv/ACL/DOI/官方页，多来源全部列出）、最早发表机构、年份与理论依据",
            "修正旧版错误出处：FEVER 由错误的光学论文号改为 arXiv:1803.05355（NAACL 2018），AVeriTeC 改为 arXiv:2305.13117（NeurIPS 2023），trafilatura 改为 ACL 2021.acl-demo.15",
            "体系图重绘为五层结构（理论→方法→评级→流水线→输出），节点标注对应引用编号",
        ],
    },
    {
        "version": "0.7.0",
        "date": "2026-11-17",
        "codename": "Bridge",
        "summary": "主流即时通讯接入改为交互式向导：扫码/Token 辅助、填表即生效、一键真实测试，无需改代码或重启",
        "changes": [
            "新增独立接入向导页 /admin/im：11 个主流平台卡片式引导，四步完成接入（官方凭证 → 填表 → 扫码/回调 → 测试）",
            "新增数据库凭证存储 im_channel_configs：网页保存后立即生效并跨重启保留，页面回显自动脱敏，彻底告别改 .env 代码与重启容器",
            "每个平台提供官方配置台直达链接、逐步操作说明与所需字段说明，全部来自平台官方文档",
            "扫码绑定：Telegram 生成 t.me 深链二维码并轮询 /start 完成绑定；飞书/钉钉/企业微信/LINE/QQ OneBot 提供官方扫码入口与接收 URL 复制",
            "统一接收地址一键复制，按平台给出填入位置提示；支持飞书/钉钉加签、Slack 签名密钥等安全校验",
            "一键真实测试：按各平台官方消息格式构造测试消息（飞书/钉钉/企微/Discord/Slack/LINE/Matrix/Telegram），结果回写状态",
            "新增 segno 二维码依赖与渠道凭证脱敏/合并逻辑，附 15 项接入逻辑自动测试",
        ],
    },
    {
        "version": "0.6.1",
        "date": "2026-11-17",
        "codename": "Echo",
        "summary": "背景音乐扩展为 20 种声景，点击即播放、再点即停止，面板 5 秒无操作自动淡出",
        "changes": [
            "背景音乐从 4 首扩展到 20 种 Web Audio 生成式声景：白噪音、颂钵、佛教庭院、室外鸟叫、雷雨、溪流、风铃、夏夜虫鸣、篝火、寺院钟声、竹林、雪落等",
            "点击任一声音即直接播放；同一声音再点即停止；播放中点击其他声音自动切换，无需先点播放按钮",
            "音乐面板 5 秒无操作自动淡出，也可点右上角关闭；任何操作重新计时，淡出只收起面板不中断播放",
            "音量改为拖动时实时调节并显示百分比，曲目与音量偏好继续保存在本地",
            "音源引擎重构为 noise / pad / chirp / strike 分层架构，20 种声音全部实时合成，无外部音频依赖",
            "新增渲染后脚本语法校验与交互行为模拟测试，确保发布版本的播放逻辑可用",
        ],
    },
    {
        "version": "0.6.0",
        "date": "2026-11-17",
        "codename": "Prism",
        "summary": "9 套风格 + 背景音乐、合规信息采集增强、后台管理与多 IM 接入、理论来源专题页",
        "changes": [
            "页面风格从 4 套扩展到 9 套：新增海洋/森林/日落/紫罗兰/素黑白",
            "新增可开关、可切换 4 首氛围曲、可调音量的背景音乐（Web Audio 生成式，无需外部音频）",
            "30 家媒体面板加入常驻滚动条，可完整查看全部媒体",
            "证据标题右侧方括号标注媒体名、全球可信榜名次、事实等级与报道时间",
            "新增合规公开信息采集增强：RSS/Google News RSS + robots 尊重 + 限速重试，仍经可信白名单",
            "新增 /admin 后台（PIN 1314）：查看 API 配置、管理/测试主流即时通讯接入入口",
            "系统拓扑图改为统一的即时通讯工具接入（含 Telegram 在内）",
            "新增公开专题页 /theory「理性查看新闻理论来源」：方法论、频段体系由来、图示、逐条出处与学术评价",
            "证据采集跳过搜索引擎跳转/广告链接，改用对头部公信力媒体的 site: 查询补充真实报道",
        ],
    },
    {
        "version": "0.5.2",
        "date": "2026-11-17",
        "codename": "Verity",
        "summary": "严格可信来源白名单：移除百度等聚合站，证据池只收录公信力靠前的来源",
        "changes": [
            "新增 source_policy.py：白名单只含 Top30 媒体、专业事实核查机构、全球搜索引擎入口与权威一手资料机构",
            "证据检索层拦截百度百科/文库、QQ、搜狐、虎嗅、维基百科等非白名单域名，不再进入证据池",
            "Top30 媒体交叉核查的来源链接同样经过白名单过滤",
            "事件详情标注每条证据的来源类型，新增「可信来源白名单」面板与 /api/source-policy 接口",
            "新增历史数据清理脚本 scripts/clean_untrusted_sources.py（默认 dry-run）",
        ],
    },
    {
        "version": "0.5.1",
        "date": "2026-11-17",
        "codename": "Atlas",
        "summary": "修复追踪设置按钮的运行时脚本语法错误，确保页面按钮全部可用",
        "changes": [
            "修复 showTrackSettings() 中因 Python 字符串转义被吞掉而导致的整段 JS 解析失败",
            "把内嵌 onclick 改为 HTML 实体写法，避免引号嵌套歧义",
            "新增按运行时渲染结果校验前端脚本的方法，防止源码通过但页面失效",
        ],
    },
    {
        "version": "0.5.0",
        "date": "2026-11-17",
        "codename": "Atlas",
        "summary": "多风格界面模板、统一版本号、完整三语软件说明与 GitHub 同步机制",
        "changes": [
            "新增 4 套可切换页面风格：极光/纸张/石墨/终端，选择结果本地持久化",
            "新增顶部导航栏、版本徽标与「版本与更新」弹窗，界面信息层级更清晰",
            "新增统一版本模块 app/version.py，Web/API/pyproject/文档共用同一版本号",
            "新增中/英/日三语软件说明与 GitHub 同步脚本",
            "修复 NAS 运行版本落后于本地源码的问题，重新构建并验证",
        ],
    },
    {
        "version": "0.4.0",
        "date": "2026-11-17",
        "codename": "Signal",
        "summary": "Top30 媒体交叉核查、追踪设置、系统运行状况与主备 API 切换",
        "changes": [
            "Top 媒体从 10 家扩展到 30 家，按报道情况点亮/置灰并展示来源链接",
            "任务卡片新增追踪状态汇总与独立追踪设置入口",
            "新增系统运行状况面板，实时探测主备 LLM 与搜索服务",
            "LLM 客户端支持主备端点自动切换与端点级熔断",
            "修复任务列表空白、僵尸任务卡死与事件详情字段错误",
        ],
    },
]


def version_payload() -> dict:
    return {
        "version": VERSION,
        "release_date": RELEASE_DATE,
        "codename": CODENAME,
        "themes": THEMES,
        "releases": RELEASES,
    }
