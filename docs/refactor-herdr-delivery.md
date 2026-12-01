# Herdr 重构交付记录

本轮在 `SgtBaixiao/tindalos` 完成生成任务装配和工作台操作提取，并补充实际生产镜像的离线 HTTP／重启冒烟。基线为 `11e2362c969215b7e2fda05269b931d442836446`，原工作分支为 `refactor/herdr-workbench-runtime`，边界补修分支为 `fix/production-smoke-boundaries`。源码和测试范围见[计划](refactor-herdr-plan.md)，方法与本机结果见[验收记录](refactor-herdr-validation.md)及[工程补验](refactor-remaining-engineering.md)。

## 交付对象

| 对象 | 当前状态 | 核对来源 |
|---|---|---|
| 生成装配与工作台操作提取 | 已提交并推送，提交 `f911a72a8ff67db966a63408fb5f54122b9c0310` | Git 本地提交与 GitHub 工作分支 |
| 生产镜像冒烟、构建范围及文档 | 已随 PR #1、PR #2 合并；19 项本地 smoke 回归及补修提交的远端检查通过 | [工程补验](refactor-remaining-engineering.md) |
| PR、合并及 main CI | [PR #1](https://github.com/SgtBaixiao/tindalos/pull/1)、[PR #2](https://github.com/SgtBaixiao/tindalos/pull/2) 均已合并；补修合并提交为 `e0e530120f688e90eac111fd4d61707be82f0d1f`，main CI 四项通过 | [CI 46602904510](https://github.com/SgtBaixiao/tindalos/actions/runs/46602904510) |
| Pages 静态展示 | `e0e5301` 发布通过；首页、JS、CSS 均为 HTTP 200，资源哈希与本地产物一致 | [Pages 46602904499](https://github.com/SgtBaixiao/tindalos/actions/runs/46602904499) |
| Python 生产服务部署 | 缺少目标主机与运行配置 | 当前 README 面向本机单进程；Pages 只托管前端 |
| 真实模型与独立 KP 使用 | 缺少项目模型配置与实际验收输入 | [未定产品问题](refactor-clarification.md) |

2026-12-01 恢复时权威回读确认：PR #1 在 2026-11-27 由仓库账户合并，main 没有其他后续提交。随后在 `fix/production-smoke-boundaries` 完成独立补修，源码提交为 `6edac76`，最终复审说明提交为 `9ebfb15`。PR #2 的四项 CI [46591185462](https://github.com/SgtBaixiao/tindalos/actions/runs/46591185462) 全部通过，已合并为上述 `e0e5301`；此前 CI 与 Pages 保留原提交身份。

## 已保留的内容

工作目录为 `/Users/bytedance/workspace/projects/tindalos-herdr-20261127`。独立克隆保护原 checkout 和数据；两处原有 `AGENTS.md` 写作入口更新保留为未提交改动，不混入本轮源码提交。依赖锁文件、数据库 schema、业务 API、原有文案和布局保持既有语义。

本机验收数据、SQLite 备份、完整命令日志、独立评审报告和模型派发回执保存在忽略目录 `.local-preserved`。公开文档保留方法、可复跑入口、合成观察和结果边界；[浏览器记录](refactor-herdr-ui-observations.md)可直接在 GitHub 阅读。

## 尚缺的验证

浏览器控制在第二轮窄屏详情打开后连续超时，完整键盘焦点、大图帧率和该次窄屏保存尚未完成。运行中刷新、取消、完成发表，以及桌面编辑、实际记录和续团已经分别核对。真实手机、真实模型内容质量、独立 KP 使用与真实生产容量仍没有结果。

生产服务还需要明确主机、数据目录和模型设置。项目没有公开服务的账号、权限和隔离方案；本轮镜像冒烟不会代替生产部署或人类使用验收。

## 最终核验与清理

补修 PR 与合并后的 main 均通过完整后端 544 项、前端 118 项、README 冷启动及实际生产镜像检查。镜像使用隔离数据和关闭的模型开关，生成、同键重试、资源检查及重启后任务／战役一致性通过，容器清理成功。完整后端仍有 23 项 warning，原样保留；既有 GitHub Actions 有 Node.js 20 弃用提示，本次 runner 使用 Node.js 24，检查未失败。

最终双轴复审均未发现新的源码缺陷；两轴同一项 P3 证据阶段歧义已经修正，详见验收记录。最终报告在截止前保存，两个审查终端在执行截止时回收。其他本任务 Worker 和评审者明确确认完成后回收；专用预览 `t1g` 正常退出，数据库完整性为 `ok`。Leader `t14`、shell `t17`、独立 checkout、日志和合成数据保留。

原 `AGENTS.md` 的 SHA-256 为 `9fcb2557e8701637296be560aa725ae5db339cad6c68c0ce3da82c520120d8af`，字节保持原样，未提交。浏览器专用 host 仍不可用，原生 Chrome 前台在其他页面间切换；完整键盘、窄屏保存和大图帧率继续保持未验收状态。当前完成范围为本轮工程重构、自动验证与 GitHub 静态展示交付。
