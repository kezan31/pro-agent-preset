# Pro 模式 DSH 版本适配手册

本文是 `@local/dsh-pro-agent-preset`（显示名「Pro模式」，preset id `pro-agent`）的版本适配手册。每次 DSH 升级（包括 rc / alpha）按本文执行；日常介绍与安装见 [README](../README.md)。

## 核心原则

1. **standard 模板是唯一底稿。** 升级时先把目标版本 DSH 自带的
   `@deepseek-ai/dsh-web-app/presets/standard.patch.yml` **整份复制**为仓库根的
   [`cordis.patch.yml`](../cordis.patch.yml)，再按下面的[自定义项清单](#自定义项清单)重放。
   **不要基于上一版 Pro 做增量修改。**
2. **Pro = standard 模板 + 清单里的最小自定义差异。** 每个自定义处在文件内带 `# [pro]` 注释；
   没有登记或没有标记的差异视为漏改/误改。
3. **标准模板的新行、新默认值、新工具名直接接收。** 只有确实不需要时，才新增为自定义项，
   并同步更新清单、校验脚本和更新记录。
4. **bundle enabled 不等于 preset 能挂载。** 本 bundle 是本地 link 包，bundle 层只检查包自身
   声明；preset 子行缺包会在挂载预设时失败。必须执行「升级步骤」的验证。
5. **不手改安装目录。** 只修改本仓库和（需要时）`$DSH_HOME/profiles/web` 的配置，
   不修改 `$DSH_INSTALL_DIR` 里的 `node_modules` 安装副本。

## 当前基线

| 项 | 值 |
| --- | --- |
| 目标/运行中的 DSH | `0.3.0-rc.5` |
| standard 模板 | `$DSH_INSTALL_DIR\node_modules\@deepseek-ai\dsh-web-app\presets\standard.patch.yml`（`0.3.0-rc.5`） |
| Pro 配置 | [`cordis.patch.yml`](../cordis.patch.yml)，由上面的 standard 模板复制后定制 |
| 兼容范围 | [`package.json`](../package.json) → `engines.dsh: "^0.3.0-rc.5"` |
| 校验脚本 | [`scripts/verify-preset.mjs`](../scripts/verify-preset.mjs)（`npm run verify`） |
| 最近适配日期 | 2026-12-30 |

## 自定义项清单

每次重放都必须保留下列差异。修改本表时，要同步更新 `cordis.patch.yml` 内对应的
`# [pro]` 标记、[校验脚本](../scripts/verify-preset.mjs) 的自定义检查项，以及文末的[更新记录](#更新记录)。

| # | 位置（entry id 路径） | 自定义差异 | 说明 |
| --- | --- | --- | --- |
| 1 | 外层声明 `preset-pro-agent` → `config` | `id: pro-agent`、`name: Pro模式`、`description`、`order: 2` | standard 模板原值是 `preset-standard` / `id: standard` / `order: 1` |
| 2 | `persona` → `config.prefix` | Pro 自定义中文提示词：以 `你由 {{model}} 模型驱动。` 开头，以 `整段代码仅允许出现在写入文件时。` 结尾 | 全文保存在 [`cordis.patch.yml`](../cordis.patch.yml) 的 `persona` 行；重放时整段拷贝，不要带入旧版其他 YAML 字段 |
| 3 | `command-goal`、`tool-goal` | `disabled: true` | 关闭 goals 的命令与工具 |
| 4 | `planning/plan-mode` | `disabled: true` | `section` 文案保持与 standard 模板一致，不在这里另改 |
| 5 | `compaction/compaction-basic` | `config.headroomTokens: 8192` | standard 默认仍为 65536；小窗口下会把压力阈值压到 `retainTokens` 以下，`resolveCompactSpec` 抛 `TargetPressureConfigError`，自动压缩只 warn 一次后永久静默失效。升级时用当前实现再确认此结论是否仍成立 |
| 6 | `delegation/tool-subagent-fork` | `disabled: true` | 关闭 fork 委派工具 |
| 7 | `delegation/tool-workflow` | `disabled: true` | 关闭 workflow 模型工具；`workflow-ptc` 行本身仍保留 |
| 8 | `skill-filesystem.config.customSkillDirs` | 在 DSH 自带 skill 目录之后追加本仓库的 `skills/` 目录 | 让 [skills/](../skills) 下的自用 skill 随 Pro 读取；原 DSH 自带路径必须保留，`includeDefaultRoots` 保持默认 true 以便同时读取 `~/.dsh/skills` |

以下内容是 **standard 模板自带的**，每次随模板自动跟随，不要登记成自定义项：
`tool-cordis`（`cordis_inspect`）、`tool-document`（旧 `tool-office` / `@deepseek-ai/dsh-tool-office` 已改名）、
`tool-subagent-control.config.interrupt: false`、`tool-fs` 默认提供的 `apply_patch`、
`tool-fs-search.sampleOverCapGlobResults: false`、`tool-result-pruner` 的三个阈值、
`tool-todo.allowParallelInProgress: true`、`tool-web` 配置等。

## 升级步骤

### 1. 确认目标版本和旧基线

  - 运行中版本以 `cordis_inspect` 的 Host `Runtime.getVersion` 为准，也可用 `dsh --version` 对照。
  - 确认 `$DSH_INSTALL_DIR/package.json` 是 `@deepseek-ai/dsh`，且其 `version` 与
    `dsh-web-app/package.json` 的 `version` 相同。
  - 依据本文[当前基线](#当前基线)和[更新记录](#更新记录)确认旧版本。
  - 口头版本可能不精确（例如说 0.3.0，实际运行 0.3.0-rc.5）；版本号、`engines.dsh` 和指南范围都写实际版本。

```powershell
& dsh --version
(Get-Content "$env:DSH_INSTALL_DIR\package.json" -Raw | ConvertFrom-Json).version
(Get-Content "$env:DSH_INSTALL_DIR\node_modules\@deepseek-ai\dsh-web-app\package.json" -Raw | ConvertFrom-Json).version
```

### 2. 阅读升级指南

索引在 `$env:DSH_INSTALL_DIR\docs\upgrade-guide\README.md`。先列章节，再按「旧基线 → 目标版本」
阅读相关条目的 `guide.zh.md`：

```powershell
$guide = Join-Path $env:DSH_INSTALL_DIR 'docs\upgrade-guide\README.md'
Select-String -Path $guide -Pattern '^## '
```

`upgrade-guide/v<T>/` 描述的是「从 vT 升到下一个版本」，不是「升到 vT」；只看最新一节会漏。
只精读触及本 preset 使用面的条目：`@deepseek-ai/dsh-agent-preset`、模板/subagent 中用到的子包名、
配置字段、工具名、提示词变量、事件、数据格式。历史上实际应用过的指南见[更新记录](#更新记录)。

### 3. 整份复制目标版本的 standard 模板

先确保上一版文件已提交或另行备份，再直接覆盖复制：

```powershell
$std = Join-Path $env:DSH_INSTALL_DIR 'node_modules\@deepseek-ai\dsh-web-app\presets\standard.patch.yml'
Copy-Item -LiteralPath $std -Destination .\cordis.patch.yml -Force
```

此后 `cordis.patch.yml` 的主体必须和新版 standard 模板一致，只允许保留文件头注释和
[自定义项清单](#自定义项清单)里的差异。不要把上一版 Pro 的其他内容合并回来。

### 4. 重放自定义差异

按[自定义项清单](#自定义项清单)逐项重放：在对应行恢复自定义值，保留 `# [pro]` 注释，并更新文件头基线。
通用注意事项：

  - `!!js` 表达式必须保持模板原样，不要手动求值成静态值。
  - 清单某行引用的入口或字段被上游改名、删除时，按第 2 步的指南迁移；确实不再需要时，
    从清单删除该行，并同步更新脚本与更新记录。
  - 被上游改名或删除的旧包名、旧 row id、旧工具名不要带回来。

完成后对照模板确认差异只来自文件头注释和清单：

```powershell
git diff --no-index -- $std .\cordis.patch.yml
```

### 5. 更新兼容范围和基线

  - [`package.json`](../package.json) 的 `engines.dsh` 以**实际目标版本**为下界并保留预发布后缀：
    例如 `^0.3.0-rc.5` 接受 rc.5，而 `^0.3.0` 会拒绝它。新的预发布版本需要改到新范围。
  - 更新 `cordis.patch.yml` 文件头、本文[当前基线](#当前基线)和[更新记录](#更新记录)。

### 6. 验证（必须全部通过）

**6.1 静态校验**

```powershell
node scripts\verify-preset.mjs     # 或 npm run verify；必须以 PASS 结束
```

脚本会对照已安装 DSH 的 standard 模板：确认行集合一致、所有插件包能在安装目录解析、
[清单](#自定义项清单)的自定义仍在、`tool-document` 和 `tool-cordis` 由模板带入、旧 `tool-office` 不存在。
脚本还会检查仓库 `skills/` 的目录、frontmatter 与 `SKILL.md` 引用的脚本文件。若脚本因模板合法变化而失败，先判断是模板更新还是自定义丢失，再同步脚本期望。

**6.2 dump-config 校验**

```powershell
& dsh --profile web --dump-config *> $env:TEMP\dsh-dump-config.txt
if ($LASTEXITCODE -ne 0) { throw 'dump-config failed' }
Select-String -Path $env:TEMP\dsh-dump-config.txt -Pattern 'dsh-tool-office|id: tool-office'   # 应为空
Select-String -Path $env:TEMP\dsh-dump-config.txt -Pattern 'id: preset-pro-agent|id: tool-document|id: tool-cordis'
```

确认 Pro 块出现 `tool-document`、`tool-cordis`，且没有旧 `tool-office`。

**6.3 重启后的运行时校验**

preset 定义在启动时装载。修改过 preset 定义或 profile 的 preset 默认值后，要**完全重启 `dsh web` 进程**，再用**新 Session**选择「Pro模式」；不要只刷新浏览器或依赖热更新（见[故障排查](#故障排查)）：

  - 预设列表没有加载失败 / `agent-preset/invalid` 报错；
  - 系统提示词是 Pro 的自定义 persona（`{{model}}` 已替换）；
  - 有 `cordis_inspect`；加载 `office` skill 后，后续请求出现
    `document_render` / `document_convert` / `document_recalculate`（不是 `office_*`）；
  - `subagent` 委派可正常创建，`list_subagent_models` 可用。

**6.4 profile 复核**

升级后确认 bundle 仍已注册、默认 preset 仍指向 `pro-agent`；注册与默认值配置见
[README · 安装](../README.md#安装)。`ui-cua` 等其它 profile 插件的默认变化按各自指南处理。

## 故障排查

### 新建会话报 `dsh-scope: scope key is already bound to a parent`

现象：修改 `cordis.patch.yml` 或 profile 的 preset 默认值后，没有重启 DSH Host，点击新建会话得到：

```text
gateway/internal: failed to create session: Error: dsh-scope: scope key is already bound to a parent; re-linking requires the binding returned by the original bind
```

原因与处理：Web 的新会话会复用工作区内第一个未开始的空白 Session，并为其切换默认 preset（DSH 自带升级指南 `v0.2.1-rc.2/new-session-blank-reuse`）。旧空白 Agent 的 scope 已经绑定过父级；运行中进程的 preset 定义热更新后再次 `bind`，就会触发 `dsh-scope` 的单次绑定保护（`dsh-agent-preset-registry/src/index.ts` 的 `join` → `bindScopeParent`；`dsh-scope/src/index.ts` 的报错）。这不是预设配置或 skill 目录导致的，无需回滚文件。

**完全重启 `dsh web` 进程**（关闭旧进程再启动；刷新浏览器不够），然后新开 Session / 选择「Pro模式」即可。之后凡是修改 preset 定义或默认 preset，都先重启 Host 再做运行时验证。

## 回滚

本仓库的公开历史从单个初始提交开始（此前的本地旧历史不随仓库分发）。之后每次升级的回滚点是升级前的那个 commit。
若新版本验证失败：`git restore` 回上一版 `cordis.patch.yml` / `package.json` / 本文和校验脚本；
如果覆盖了 profile 的默认 preset，也恢复其 `agent-preset-registry` 默认值。然后重启 DSH。
不要用版本豁免（`allow-version`）绕过 `engines.dsh` 不兼容，那只是风险接受，不是适配。

## 更新记录

| 日期 | 从 → 到 | 使用的指南 | 结果 |
| --- | --- | --- | --- |
| 2026-12-30 | 0.2.2 手工 Pro → `0.3.0-rc.5` | `v0.2.3-alpha.2/office-tools-renamed-document`、`v0.2.3-alpha.2/apply-patch-default-on`、`v0.3.0-rc.2/cua-default-enabled`（profile 级） | 从 standard 模板整份重建并重放[自定义项清单](#自定义项清单)；同日移除 subagent 的 `agentOptions` 兜底路由；补 `engines.dsh`、校验脚本与公开文档；将 `arch`、`arch-guard`、`exec`、`pm-maint`、`perf-bottleneck` 移入仓库 `skills/` 并登记为第 8 项自定义；静态校验通过 |
