# Pro 模式 · DeepSeek Harness Agent 预设

一个偏工程纪律的个人编码 Agent 预设：把「先验证、再小步实现、每轮用真实反馈收尾」写进 persona，并从 DSH 自带的 standard 模板派生。

> 非官方、个人自用。当前基线、自定义项清单与升级规则统一记录在[版本适配手册](docs/UPGRADE.md)。

## 这是什么

`@local/dsh-pro-agent-preset` 是一个本地 DSH bundle，只做一件事：注册一个名为 `pro-agent` 的 Agent 预设，界面显示为「Pro模式」，排序在 standard 之后（`order: 2`）。

- 它自身没有模型、API Key、服务进程或可执行运行时，只是声明式的 Cordis 配置；
- 工具、上下文、压缩、子代理等全部复用 DSH 0.3.0-rc.5 自带的插件包；
- 相比 standard 模板只保留少量登记在册的定制，具体清单不在这里重复维护，见[版本适配手册 · 自定义项清单](docs/UPGRADE.md#自定义项清单)。

如果你在找一个开箱即用的通用插件，它可能不是；如果你想知道「怎样用一份可审计的最小差异，长期维护自己的 DSH Agent 预设」，这里的做法可以直接参考。

## 设计取向

主要定制在 persona，而不是多塞工具：

- **结构三原则**：节点化、职责单一、串行编排——把行为拆成输入输出明确的小节点，编排器只组织节点；
- **小步 + 真实验证**：技术不确定时先做可运行的最小探针；每轮实现后跑测试或执行验证，再继续；
- **极简与 YAGNI**：只解决当前明确需求，抽象随实际反馈增长；
- **队长/队员边界**：默认不做权限分流；队长避免读写文件，队员允许读写；Git 索引和仓库状态由队长管理；
- **工具纪律**：整段代码只允许出现在写入文件时。

一句话介绍：

> 一个从官方 standard 模板派生、带工程纪律 persona 的个人 Pro 编码预设：工具不多加，先把每一步做对。

适合：喜欢先探针验证、按小步交付、每轮用真实测试反馈推进任务的编码工作。
不适合：依赖本预设中已关闭的能力（goal、plan mode、subagent fork、workflow 工具）的场景，详见[自定义项清单](docs/UPGRADE.md#自定义项清单)。

## 能力概览

启用的主要是 DSH 标准能力：

- 文件读写、编辑、搜索、`apply_patch`，Windows 用 PowerShell、其他平台用 Bash，含后台任务；
- Skills、时间上下文、仓库指令、待办、网页搜索/抓取、`ask_user_question`、`present`；其中 5 个自用 skill 随仓库 [skills/](skills) 提供（见下）；
- `subagent` 子代理及其消息、模型发现能力；
- `tool-document`（加载 `office` skill 后提供 `document_*` 工具）、`cordis_inspect`、插件管理工具；
- 上下文自动压缩与工具结果裁剪。

## 仓库自带 skills

[skills/](skills) 下的 5 个 skill 通过 `skill-filesystem.customSkillDirs` 随 Pro 预设加载，并与 DSH 自带 skills、`~/.dsh/skills` 合并到同一个目录。各 skill 的完整规则与触发条件以其 `SKILL.md` 为准：

- [arch](skills/arch/SKILL.md)：`/arch`，架构参谋与项目级侦察；
- [arch-guard](skills/arch-guard/SKILL.md)：`/arch` 流程中的读写与等待边界；
- [exec](skills/exec/SKILL.md)：`/exec`，完整代码编排与快速修改；
- [pm-maint](skills/pm-maint/SKILL.md)：`/pm-maint`，项目维护（微重构）原则；
- [perf-bottleneck](skills/perf-bottleneck/SKILL.md)：`/perf-bottleneck`，瓶颈与耗时优化。

## 安装

前提：DSH 版本为 `0.3.0-rc.5`（`engines.dsh` 为 `^0.3.0-rc.5`）。仓库没有构建步骤，也不需要单独安装依赖。

```powershell
git clone <你的仓库地址> pro-agent-preset
# 在插件管理器里把该目录作为本地 link 添加，等价于：
dsh plugin --profile web add link:<本仓库的绝对路径>
```

`link:` 后应是**你本机的绝对路径**（Windows 可用 `link:C:/.../pro-agent-preset`），不要照抄别人的路径。

注册后重启 `dsh web`，在「设置 → Agent 预设」把 `Pro模式` 设为默认，或在新 Session 的预设选择器里选它。也可以在 `$DSH_HOME/profiles/web/cordis.patch.yml` 里设置：

```yaml
- id: agent-preset-registry
  name: '@deepseek-ai/dsh-agent-preset-registry'
  config:
    default: pro-agent
    selectedDefault: pro-agent
```

安装后的自检与升级维护步骤见[版本适配手册](docs/UPGRADE.md)。

## 文档与文件

| 位置 | 内容 |
| --- | --- |
| [docs/UPGRADE.md](docs/UPGRADE.md) | 当前基线、自定义项清单、升级步骤、验证、回滚与更新记录 |
| [cordis.patch.yml](cordis.patch.yml) | Pro preset 的唯一声明；自定义处带 `# [pro]` 标记 |
| [scripts/verify-preset.mjs](scripts/verify-preset.mjs) | 对照已安装 standard 模板的静态校验 |
| [package.json](package.json) | bundle 清单、`engines.dsh` 与校验脚本入口 |
| [LICENSE](LICENSE) | 本仓库 MIT 许可 |
| [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md) | 上游 DeepSeek Harness（MIT）来源说明 |

## 边界与声明

- 这是个人自用预设，**不是 DeepSeek 官方发布**，也不代表官方路线；名称中的 "Pro" 只沿用了历史叫法；
- 只在 Windows 的 DSH `0.3.0-rc.5` 上验证过；DSH 更新后需要按升级手册适配，`engines.dsh` 会拒绝不匹配的版本；
- 欢迎参考配置与升级方法，但不承诺兼容范围之外的版本，也不承诺响应 issue 或功能请求；
- 本仓库采用 MIT 许可；`cordis.patch.yml` 基于 `@deepseek-ai/dsh-web-app` 的 MIT 模板，其版权声明见第三方说明。
