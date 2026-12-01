# 生产镜像检查与离线容量实验

本报告供维护者和 Leader 核对剩余工程工作、复跑检查及安排远端 CI。日期为 2026-11-27，分支为 `refactor/herdr-workbench-runtime`，起点为 `f911a72a8ff67db966a63408fb5f54122b9c0310`。材料来自当前源码、真实回环 HTTP、临时 SQLite 与原始命令日志。

生产镜像 CI job 和可复用 smoke 脚本已添加。独立评审指出的重定向、慢速响应及截断正文缺口已修复，最新本地 19 项 smoke 回归通过；此前 Docker/Moby 的 35 项路径检查通过。离线容量实验的 64 次提交中，16 次被接受、48 次返回 429；16 项任务全部完成，保存为 16 个唯一战役，重启后读取结果一致。

据 Leader 提供的结果，修复前的远端首轮 CI `45965116078` 已成功：后端 528 passed、前端 118 passed，真实生产镜像的生成和重启读取两个阶段通过。本机没有 Docker，没有自行执行或读取该远端 run。以下补修基于本地起点 `991c68eb22cfbc4fa2ca0f356cdd8a8fe47c0eab`，Worker 交还时未执行新的远端 CI。随后 Leader 已核对补修 PR 与合并后的 main CI，结果见文末“GitHub 最终交付”。

2026-12-01 的 EOF 补修位于 `fix/production-smoke-boundaries`，HEAD 为已合并 main 的 `d15d54fd8c5cac179cb813fc02e67e6aba54d4d6`。工作区已带有前一轮边界修复及 Leader 文档更新；本执行者保留这些内容，只追加本节所述的 EOF 检查、回归与工程记录。本次没有执行远端 CI、容量实验或前端测试／构建。

## 生产镜像 CI 检查

原 `deploy/Dockerfile` 已采用 Node.js 24 构建前端，以 Python 3.12 和 uv 0.13.9 按 `uv.lock` 安装后端，再复制前端产物。当前没有需要修改 Dockerfile 或业务源码的已确认问题。原 CI 检查后端、前端及 CLI，新增 `production-image` job 使用同一份生产 Dockerfile，沿用 `pull_request` 和推送 `main` 的触发条件。

CI 先构建本地镜像，再调用 Shell 脚本创建命名容器。容器使用 `--network none`，没有宿主端口映射、卷挂载或继承宿主环境，模型开关显式设为 `0`。合成运行数据写到容器的 `/tmp/tindalos-smoke-data`，HTTP 探针通过 `docker exec` 在容器内访问回环地址。

探针只依赖 Python 标准库，先检查健康响应中的单进程、SQLite WAL、2 个 worker 和容量 16，再检查首页、实际引用的 JS/CSS 内容及 MIME 类型、SPA 回退。空目录确认后，它提交合成灯塔材料，显式指定 `llm=false`，等待真实离线任务完成，并读取战役、修订和目录。检查同时要求生成模式为 `deterministic`，幕、场景及 NPC 非空，原始材料与修订号一致，同键重试复用同一任务。

首阶段将完整任务与战役响应保存为 receipt；脚本重启同一容器，第二阶段读取相同身份并逐项比较完整响应。这个检查验证进程重启后的持久读取。运行数据保存在该容器的可写层，没有测试容器删除后通过卷重建，也没有把它当成备份恢复检查。

每阶段默认预算为 60 秒，POSIX `signal.setitimer(signal.ITIMER_REAL, …)` 按绝对截止时间打断阻塞的响应头或正文读取；每次请求的 socket 等待超时最多 3 秒。阶段结束或异常退出时，在 `finally` 中取消定时器并恢复原信号处理器，不创建后台线程或子进程。此入口要求 POSIX、主线程和未占用的 interval timer；本机 macOS 和 CI Linux 适用，Windows 入口未验证。

两次 `docker exec` 仍各由 `timeout 90s` 兜底，容器重启的停止等待为 10 秒，CI job 总预算为 20 分钟。Shell 的 EXIT／INT／TERM trap 输出日志并移除本轮创建的容器；CI 另有 `if: always()` 清理步骤，覆盖 smoke 失败或中途退出。清理结构没有在本次补修中变化；实际容器结果以 Leader 的远端执行记录为准。

## 独立评审后的 HTTP 修复

Spec 评审确认两项缺陷：opener 默认跟随重定向，仅检查初始地址不足以维持回环限制；`response.read()` 没有大小上限，持续缓慢传输也能超过文档所称的阶段预算。Standards 评审另指出预算说明与实现不一致。两份原报告保存在证据目录的 `review-spec/review.md` 和 `review-standards/review.md`，按评审时状态保留。

修复先添加真实回环的合成响应回归，再改 CLI。旧实现下，301、302、303、307、308 五种响应都跟随 `Location` 请求了目标路径；测试用 `127.0.0.1` 跳转至同一回环服务器的 `localhost`，只改变 origin，不发外部请求。慢速正文和慢速响应头每 20 毫秒持续发送 1 字节，在阶段预算 0.5 秒时仍活到测试进程的 2 秒硬超时。两项超大正文检查也失败。新增 9 项全部出现 red，日志为 `review-fix-red.log`。

当前 opener 拒绝全部上述重定向，先关闭重定向响应再报错；每次请求还校验目标协议和 origin。正文每块最多读取 65536 字节，每次响应上限为 8388608 字节：非 chunked 响应声明的 `Content-Length` 超限时提前拒绝，无长度或 chunked 正文超过上限时读到第一个额外字节就拒绝。读取前后和阶段结束均检查剩余时间，绝对定时器覆盖单次阻塞读取期间的截止。

修复后 12 项回归全部通过。五种重定向均未请求目标路径；慢速正文和慢速响应头均因阶段截止失败，CLI 的观测耗时均小于 1.5 秒，没有触及 2 秒硬超时。超大长度声明与无长度超大正文均被大小限制拒绝。测试通过独立 CLI 子进程执行，`subprocess.run` 在硬超时后杀死并等待该进程；合成服务器由 `finally` 终止，最多等待 2 秒，必要时 kill 后再等待 2 秒。探针自身没有后台 worker，避免超时后遗留任务。

单响应大小限制服务于合成 smoke 输入，超过 8 MiB 的响应会被明确拒绝。该限制只作用于 smoke CLI，产品 HTTP 行为保持原样，大规模战役未在此评估。时间回归验证本机进程退出与截止处理，操作系统调度仍可能使观察到的退出时间略晚于配置时刻，不能声称硬实时保证。

## 截断正文与 chunked 兼容补修

独立 Spec 复核发现 P2：非 chunked 响应提前关闭时，标准库 `HTTPResponse.read1()` 可以返回空字节，而不会自行报正文不足。原循环把空字节当作读取完成；只要 JS／CSS 仍非空且 MIME 类型正确，截断资源就可能被 smoke 接受。

本次沿用已授权的真实 CLI→回环 HTTP 接缝，先添加一项截断 JS 反例。合成回环代理将其他请求转发到使用临时 SQLite 的真实离线应用；仅把 `/assets/app.js` 改为声明 `Content-Length: 128`，实际发送 29 字节 `console.log("synthetic SPA");` 后关闭连接。旧实现返回退出码 0，并继续提交和完成生成任务，反例因此失败：1 failed、12 deselected，4.47 秒。原始输出见 `eof-red.log`，不是人为制造的管线失败。

最小修复在开始读取时保存非 chunked 的声明长度，在 EOF 比较实际正文长度；不足时抛出 `response body truncated`，不把资源当作成功。chunked 判断直接使用标准库的 `response.chunked`，识别为 chunked 后忽略 `Content-Length`，包括与正文长度冲突或超过 8 MiB 的声明值。分块结束和格式完整性由标准库解析；解码后的实际正文仍受 8 MiB 上限约束。POSIX 绝对阶段截止、分块大小、重定向拒绝和进程清理保持原实现。

先复验截断反例，得到 1 passed、12 deselected，0.89 秒；随后补完整正文及必要的 chunked 对照，运行该 smoke 文件全部回归，结果为 19 passed，25.16 秒。新增 7 项覆盖以下行为。

| 对照 | 实际结果 |
|---|---|
| 声明 128 字节、实际 29 字节 JS | 截断被拒绝，没有 POST 任务或 receipt |
| 完整 `Content-Length` JS | smoke 完成真实离线任务 |
| 有效 chunked JS | smoke 完成真实离线任务 |
| chunked 同时声明 `Content-Length: 1` | 忽略冲突长度，完整正文通过 |
| chunked 同时声明 `Content-Length: 8388609` | 忽略冲突长度，小正文通过 |
| chunked 缺少终止块 | 标准库报 `IncompleteRead`，没有 POST 任务或 receipt |
| chunked 解码后正文超过 8 MiB，同时声明长度 1 | 按实际正文大小拒绝 |

回归通过 CLI 子进程和仅绑定 `127.0.0.1` 的服务器运行。CLI 有 25 秒硬超时，原有慢流反例仍使用 2 秒硬超时；Uvicorn 和合成代理由上下文的 `finally` 终止，必要时 kill 并等待退出。本次没有新增后台线程或生产进程。

这里核验 HTTP 正文 framing 完整性。未声明长度且未使用 chunked 的响应仍按连接 EOF 结束，无法据此判断服务端是否遗漏内容；通过长度检查也不能证明资源与预期构建产物逐字一致。真实模型、生产服务和人类 KP 验收继续保持 `unknown`。

新增实现位于以下文件。

| 文件 | 用途 |
|---|---|
| `.github/workflows/ci.yml` | 构建实际生产镜像、调用 smoke、始终清理容器 |
| `scripts/smoke_production.sh` | 命名容器、隔离数据、停启与清理 |
| `scripts/smoke_production.py` | 健康、SPA／资源、离线任务与重启读取 |
| `tests/test_production_smoke.py` | 真实回环 HTTP 的成功、重启、重定向、截止、大小、截断与 chunked 对照 |

Leader 可在具有 Docker 与 GNU `timeout` 的 Linux 环境从仓库根目录运行：

```bash
docker build --progress=plain -f deploy/Dockerfile -t tindalos-production:ci .
bash scripts/smoke_production.sh tindalos-production:ci tindalos-production-smoke-local
```

两个命令都应以退出码 0 结束；日志应有 `generate` 和 `verify-persisted` 两份 JSON，任务状态均为 `completed`，身份相同，模式为 `deterministic`，修订为 1。脚本结束后，命名容器应不存在。镜像仅在本机构建，不发布到 registry。

## Docker 构建上下文

`.dockerignore` 补充了 `mods`、`.scratch`、内部工作 JSON，以及递归 SQLite 主文件、WAL／SHM、Python 缓存和环境配置规则。`references/*` 只为 `references/style-guide.md` 放行；生产所需源码、锁文件、README 和配置样例继续保留。

采用 Docker/Moby 官方 `github.com/moby/patternmatcher v0.6.0` 的 `ignorefile.ReadAll` 与 `MatchesOrParentMatches` 核对路径。首轮检查发现 `.env` 规则没有排除 `deploy/.env`，退出码为 1；改为 `**/.env` 与 `**/.env.*`，保留 `!**/.env.example` 后通过。检查只传入路径，没有读取任何凭据或本地素材内容。

最终 35 项检查中，25 项应排除的路径全部被排除，10 项生产输入和样例配置全部保留。检查覆盖运行数据、本轮证据、工作目录、模组图片、references 原文、嵌套环境配置、SQLite 文件及前端依赖。匹配器的来源、版本和逐路径结果保存在证据中；这证明已测路径的规则结果，没有替代 Docker 实际打包和镜像构建。

```bash
cd .local-preserved/herdr-remaining-20261127/dockerignore-audit
GOCACHE=/private/tmp/tindalos-go-cache go run . ../../../.dockerignore
```

该辅助 Go module 只在忽略证据目录中使用，没有加入产品依赖。首次下载因沙箱网络限制失败，获准下载后运行成功。

## 当前运行器的短时离线容量实验

实验在独立 Uvicorn 进程上运行未替换的真实离线生成管线，监听 `127.0.0.1`，每轮使用空临时 SQLite。32 个 HTTP 客户端在 barrier 后并发提交，每个客户端顺序发出 2 次请求，共 64 次，全部使用不同幂等键，不重试 429。输入为带序号的合成灯塔材料，每份 174 个字符、174 字节，64 个输入 SHA-256 均不同。没有注入延迟，没有模型调用。

| 设置 | 实际值 |
|---|---|
| 环境 | macOS 26.5.1 arm64，Python 3.12.16，SQLite 3.53.1 |
| JobRuntime | 2 个 worker，运行加排队容量 16，任务预算 600 秒 |
| 生成图 | 每任务并发上限 4，2 幕，3 个 NPC |
| 客户端 | 32 个并发 HTTP 客户端，每个 2 次独立提交 |
| 实验限制 | 请求超时 5 秒，负载阶段预算 45 秒，启动与正常停止各 10 秒 |

实验结果按提交响应、任务终态和持久战役分别计数。

| 观察项 | 实际结果 |
|---|---:|
| 提交请求 | 64 |
| HTTP 202 接受 | 16 |
| HTTP 429 拒绝 | 48，全部包含 `Retry-After: 1` |
| 其他响应／传输错误 | 0 |
| 完成任务／唯一任务 ID | 16／16 |
| 唯一持久战役／目录战役 | 16／16 |
| SQLite 战役行／唯一 ID／修订行 | 16／16／16 |
| 失败、取消、中断及未完成任务 | 各 0 |
| 重启后任务与完整战役响应一致 | 16 项均一致 |
| 提交阶段耗时 | 0.1526556669268757 秒 |
| 负载阶段耗时，包含提交与等待完成 | 2.1754857499618083 秒 |
| 总耗时，包含启动、两次停止及重启读取 | 4.396740291966125 秒 |

全部完成战役的生成模式为 `deterministic`。SQLite 只读核对的 `journal_mode` 为 `wal`，`integrity_check` 为 `ok`；API 读取与数据库行数相符。服务器停止后以同一临时数据库重启，16 项任务和完整战役响应不变，随后关闭服务器并删除临时数据，原始样本 JSON 与日志保留。

这是一轮短时合成离线突发提交，不是持续负载或真实模型吞吐量测试，也不能认证生产容量。容量 16 限制某一时刻运行加排队的任务数；任务释放槽位后仍可接受新请求，因此不能把本次接受数量当作所有负载下固定的接收上限。负载阶段计时包含客户端准备和终态轮询，不能当成单次纯生成耗时。

从仓库根目录可按以下命令复跑。Harness 保存在忽略目录，作为实验材料，没有加入长期回归测试。

```bash
./.venv/bin/python .local-preserved/herdr-remaining-20261127/capacity_experiment.py \
  --out .local-preserved/herdr-remaining-20261127/capacity-rerun.json
```

## 本地核验与证据

本地测试以已授权的 HTTP seam 为观察入口，不替换生成器或 JobRuntime。先添加真实回环测试，再实现 CLI：首轮因沙箱禁止绑定端口失败，放行回环执行后的 red 为缺少 smoke CLI；实现后成功，再补资源缺失与 HTTP 等待上限回归。两类首次失败的日志分别保留，没有把沙箱失败当成产品缺陷。

证据根目录为 `.local-preserved/herdr-remaining-20261127`。下表列出本轮实际结果，不重新累计此前完整后端或前端测试。

| 检查／命令 | 实际结果 | 原始证据 |
|---|---|---|
| 补修前 smoke 回归 | 3 passed，6.05 秒，退出码 0 | `smoke-regression.log` |
| 新增 HTTP 反例在旧实现运行 | 9 failed，3 deselected，5.68 秒，退出码 1 | `review-fix-red.log` |
| 重定向／截止补修后的 smoke 回归 | 12 passed，10.16 秒，退出码 0 | `review-fix-green.log` |
| 截断资源反例在 EOF 修复前运行 | 1 failed，12 deselected，4.47 秒，退出码 1 | `eof-red.log` |
| EOF 最小修复后截断反例 | 1 passed，12 deselected，0.89 秒，退出码 0 | `eof-green-truncated.log` |
| EOF 补修后 `./.venv/bin/python -m pytest -q tests/test_production_smoke.py` | 19 passed，25.16 秒，退出码 0 | `eof-green-all.log` |
| 重定向／截止补修后、EOF 修复前的实际 Vite 两阶段 smoke | 2 个阶段通过，JS／CSS 各 1 个；离线生成 3.801 秒，重启读取 0.805 秒 | `review-fix-local-assets.log`、`review-fix-local-assets.json` |
| Docker/Moby 范围检查 | 35 项通过：25 排除、10 保留，退出码 0 | `dockerignore-audit.json`、`dockerignore-audit.stderr.log` |
| 容量实验 | 64 次提交，16 完成，48 次 429，退出码 0 | `capacity.json`、`capacity.log`、`capacity.server.log` |
| Python 语法／Shell 语法／CI YAML | 2 个 Python 文件、1 个 Shell 文件、1 份 workflow 通过；触发条件不变 | `static-checks.log` |
| `git diff --check` | 通过，退出码 0 | `static-checks.log` |
| 补修后 Python／Shell 语法及差异检查 | 2 个 Python 文件、1 个 Shell 文件，`git diff --check` 通过 | `review-fix-static.log` |

本地生产前端验证使用已有 Vite 产物，没有重建前端。两阶段 receipt 和请求日志也在证据目录中；它验证应用可提供该产物，不能证明 Docker 前端构建已成功。新增 smoke 测试使用合成 HTML／JS／CSS，容量实验则不加载前端，两者范围分别保留。

本执行者未改业务源码、Dockerfile、依赖锁、README 或 Leader 负责的验收／决策／写作记录。原有未提交 `AGENTS.md` 的 SHA-256 仍为 `9fcb2557e8701637296be560aa725ae5db339cad6c68c0ce3da82c520120d8af`，按字节保留。CI 与隔离验证的工程选择及其依据已写入本报告，由 Leader 汇总到最终记录。

## 交付范围与待验证项

原工程新增或修改的可入库文件共 6 个：`.dockerignore`、`.github/workflows/ci.yml`、`scripts/smoke_production.py`、`scripts/smoke_production.sh`、`tests/test_production_smoke.py`、本报告。本次评审补修只修改后面两个 Python 文件和本报告，共 3 个文件。忽略目录中的 harness、receipt、原始样本、Go module 和日志作为本机证据保留。Leader 的 UI 与最终说明另行维护，不计入源码写入者的范围。

Worker 交还时没有执行 Docker 或远端 CI；之后由 Leader 核对补修 PR 与合并后的 main，实际生产镜像构建和冒烟均通过，覆盖该次 runner 的基础镜像拉取、包安装与 Linux 启动。Python 生产主机和真实模型验证尚未执行。

未提供的真实模型质量、生产服务验收和独立人类 KP 使用验收仍为 `unknown`。本轮离线 smoke 与原容量样本没有改变这些状态。

本报告使用 `clear-writing`，事实与命令对照原始日志。原工程扫描为九类合计 0 命中，退出码 0，输出保存在 `clarity.log` 和 `clarity-initial.log`。补修后首次扫描命中 1 处对比句式，已改为直接说明 CLI 限制与产品行为，范围原意保留。最终再次运行以下扫描，九类合计 0 命中，退出码 0，无豁免项；输出另存为 `review-fix-clarity.log`，首次结果与编辑记录分别保存为 `review-fix-clarity-initial.log` 和 `review-fix-editorial-notes.json`。作者自检与脚本扫描没有替代真实读者测试，本轮未做读者测试。

前次交还源码写入权时只复核静态检查、正文扫描与保护文件哈希，记录分别保存为 `handoff-static.log`、`handoff-clarity.log` 和 `handoff-integrity.json`。本次 EOF 补修执行了 smoke 文件全部回归，没有重跑容量实验、前端或完整后端测试；静态、正文扫描和保护文件哈希记录分别保存为 `eof-static.log`、`eof-clarity.log` 和 `eof-final-integrity.json`。

EOF 报告最终扫描九类合计 0 命中，退出码 0，无需按提示修改，无豁免项。静态检查覆盖 2 个 Python 文件、1 个 Shell 文件和 1 份 CI YAML，全部通过，`git diff --check` 通过。65 个保护文件与本次接手时的 SHA-256 一致，包含原 AGENTS.md、业务源码和 Leader 的其他文档；HEAD 保持 `d15d54fd8c5cac179cb813fc02e67e6aba54d4d6`，没有 commit 或 push。本次返修只修改约定的三个文件，收尾后交还其写入权。

```bash
python3 /Users/bytedance/.agents/skills/clear-writing/scripts/clarity_check.py \
  docs/refactor-remaining-engineering.md
```

## GitHub 最终交付

EOF 补修与最终复审说明随 [PR #2](https://github.com/SgtBaixiao/tindalos/pull/2) 合并，提交为 `e0e530120f688e90eac111fd4d61707be82f0d1f`。PR CI [46591185462](https://github.com/SgtBaixiao/tindalos/actions/runs/46591185462) 与 main CI [46602904510](https://github.com/SgtBaixiao/tindalos/actions/runs/46602904510) 的四项 job 均通过；完整后端 544 passed、23 warnings，前端 118 passed。

最终实际生产镜像沿 `deploy/Dockerfile` 构建，两个 smoke 阶段通过，生成和重启读取保持同一任务、战役及修订；容器清理成功。原始结果分别保存在 `pr2-ci.log` 和 `merged-main-ci.log`。Pages 发布同一合并提交，详情见[交付记录](refactor-herdr-delivery.md)。最新正文重新扫描，九类合计 0 命中，无豁免项；未做真实读者测试。
