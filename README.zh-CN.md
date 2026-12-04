# Save Conversation SKILL

[English](README.md) | **简体中文** | [日本語](README.ja.md) | [한국어](README.ko.md)

> 把你的智能体会话存进仓库：对话原文逐字保留，密钥自动清除，决策落到纸面。

[![License: MIT](https://img.shields.io/badge/license-MIT-6e5aff?style=flat-square)](LICENSE)
[![Live Example](https://img.shields.io/badge/live_example-inspect_output-f59e0b?style=flat-square)](#真实对话导出样例)
[![Agent Skills](https://img.shields.io/badge/Agent_Skills-compatible-16d3b4?style=flat-square)](https://agentskills.io)
[![Python 3.9+](https://img.shields.io/badge/python-3.9%2B-3776ab?style=flat-square)](#开发与测试)
[![Dependencies: stdlib only](https://img.shields.io/badge/dependencies-stdlib_only-0a0a0c?style=flat-square)](#开发与测试)
[![Claude Code](https://img.shields.io/badge/Claude_Code-native-d97757?style=flat-square)](#核心能力)
[![Codex](https://img.shields.io/badge/Codex-native-0a0a0c?style=flat-square)](#核心能力)
[![Antigravity](https://img.shields.io/badge/Antigravity-native-4285f4?style=flat-square)](#核心能力)
[![Follow @intellifor on X](https://img.shields.io/badge/follow-%40intellifor-0a0a0c?style=flat-square&logo=x)](https://x.com/intellifor)

<img src=".github/social-preview.png" alt="save-conversation 生成的两个 Markdown 文件示例：一份由脚本导出、密钥已脱敏的对话记录，以及一份记录决策的摘要笔记。" width="100%" />

<p align="center">
  <a href="docs/notes/conversations/2026-12-03-layer1-zero-config-redaction.md"><img src="https://img.shields.io/badge/%E6%9F%A5%E7%9C%8B%E7%9C%9F%E5%AE%9E%E6%A0%B7%E4%BE%8B_--_%E5%86%B3%E7%AD%96%E6%91%98%E8%A6%81%E7%AC%94%E8%AE%B0-16d3b4?style=for-the-badge" alt="查看真实样例：决策摘要笔记" /></a>
  &nbsp;&nbsp;
  <a href="docs/notes/conversations/2026-12-03-layer1-zero-config-redaction-dialogue.md"><img src="https://img.shields.io/badge/%E6%9F%A5%E7%9C%8B%E7%9C%9F%E5%AE%9E%E6%A0%B7%E4%BE%8B_--_%E8%84%B1%E6%95%8F%E5%AF%B9%E8%AF%9D%E8%AE%B0%E5%BD%95-6e5aff?style=for-the-badge" alt="查看真实样例：脱敏对话记录" /></a>
</p>

Save Conversation SKILL 会采集、脱敏并提炼 AI 编程智能体会话中的可见内容，生成两份互相链接、不具权威性的 Markdown 文件：一份逐字保留、格式确定的对话记录，以及一份整理过的摘要笔记，记录已确认的决策、候选方案和待跟进事项。这样，探索性的聊天历史就能与权威的项目文档清楚地分开。

对话记录由脚本确定性地导出，并经过两层脱敏：先自动清除凭据、密钥和本地路径，再由模型做语义片段审查。整个过程不需要模型重新输入消息正文。它不依赖任何预装的私有钩子，可以直接安装到任何标准的智能体运行环境（包括 Claude Code、Codex、Cursor、Windsurf、Cline、Gemini CLI、OpenCode、Antigravity 等），开箱即用。

这是一个独立的技能仓库，遵循开放的 [Agent Skills (agentskills.io)](https://agentskills.io) 规范。

> 本文档译自 [英文版 README](README.md)。两者不一致时，以英文版为准。

---

## 真实对话导出样例

本仓库在自身的架构讨论中直接使用了 `save-conversation`（保存在 [`docs/notes/conversations/`](docs/notes/conversations/) 下），并已通过 `export_dialogue.py --verify` 逐字节校验：

| 真实生成文件 | 文件定位 | 可查看的核心效果 |
| :--- | :--- | :--- |
| **[2026-12-03-layer1-zero-config-redaction.md](docs/notes/conversations/2026-12-03-layer1-zero-config-redaction.md)** | 决策摘要笔记 | `NON-AUTHORITATIVE` 标识、已确认架构决策、候选方案权衡、暂缓项与待办清单 |
| **[2026-12-03-layer1-zero-config-redaction-dialogue.md](docs/notes/conversations/2026-12-03-layer1-zero-config-redaction-dialogue.md)** | 逐字脱敏对话记录 | `claude-code` 原生提取（`COMPLETE`）、`[REDACTED: local-path]` 与 `[REDACTED: credential]` 自动脱敏、控制指令过滤及 `Commentary` / `Final` 轮次区分 |

导出的对话记录节选（[点击查看完整文件](docs/notes/conversations/2026-12-03-layer1-zero-config-redaction-dialogue.md)）：

```markdown
# Layer 1 Zero-Config Redaction Decision: Visible Dialogue Record

- Status: NON-AUTHORITATIVE
- Completeness: COMPLETE
- Tool: claude-code
- Date: 2026-12-03
- Summary Note: [2026-12-03-layer1-zero-config-redaction](2026-12-03-layer1-zero-config-redaction.md)
- Deterministic Filtering: embedded-control-lines: 1
- Redactions: 3
- Semantic Review: none

### User

... evaluate a design question: should we add a custom regex config flag to Layer 1
(for example loading org rules from [REDACTED: local-path] to catch internal ticket IDs
like ENG-4821 alongside secrets such as api_key=[REDACTED: credential], or keep Layer 1
strictly zero-config and handle context-dependent identifiers in Layer 2 ...
```

---

## 标准目录结构

```text
save-conversation/
├── SKILL.md                      # 根技能定义（agentskills.io YAML frontmatter）
├── scripts/                      # 自包含的确定性 Python 脚本（仅依赖标准库和 git）
│   ├── prepare_dialogue.py       # 多来源准备：自动发现 / 日志 / 暂存的对话轮次
│   ├── export_dialogue.py        # SHA256 审查校验、Markdown 渲染、256 KiB 分卷与 --verify
│   └── hooks/                    # 可选的实时采集辅助脚本（常规使用不需要）
│       ├── conversation_capture.py
│       └── transcript_archive.py
├── references/                   # 按需加载的策略文档、CLI 指南和模板
├── assets/                       # 静态模板（目标仓库的 conversations README）
├── agents/                       # 可选的平台界面元数据（openai.yaml）
├── tests/                        # 规范契约测试与安全回归测试
└── LICENSE                       # MIT 许可证 — Copyright (c) 2026 Intellifor Lab
```

---

## 核心能力

1. **在任何标准运行环境中开箱即用**
   - **原生会话记录提取（`transcript-captured`，无需钩子）**：`prepare_dialogue.py --discover` 会自动定位并解析与当前仓库匹配的最新本地会话日志，覆盖 `~/.claude/projects/`（Claude Code）、`~/.codex/sessions/`（Codex）和 `~/.gemini/antigravity/brain/`（Antigravity，压缩字段被截断时会用经过校验的 `transcript_full.jsonl` 回填）。内部的 `thinking`、工具调用与输出、系统包装内容都通过带版本的允许列表严格排除。
   - **通用的上下文暂存回退（`context-staged`）**：在不把会话记录写到本地磁盘的 IDE 或网页环境（例如 Cursor、Windsurf、Cline）中，可以用 `--messages-file` 传入可见的对话轮次。它们会经过完全相同的确定性过滤、清洗、语义审查和字节级校验流程，并被如实标记为 `context-staged`（`PARTIAL`）。
   - **可选的实时采集钩子**：对沙箱隔离要求严格的仓库可以选择接入 `scripts/hooks/conversation_capture.py`。
2. **不污染目标仓库的配置**
   - 默认使用 `<repo>/.save-conversation/` 作为私有暂存目录，并自动向 `.save-conversation/.gitignore` 写入 `*`（与 `pytest`、`ruff` 相同的自忽略缓存做法）。`git status` 和 `git add .` 完全不受影响，也不需要修改目标项目根目录的 `.gitignore`。仓库根目录下唯一可能新增的文件是可选的 `.save-conversation.json`，在你回答首次使用时的输出目录问题后写入。
3. **两层脱敏与逐字节只读校验**
   - 第一层确定性地清除密钥赋值、Bearer 令牌、私钥块和本地主目录路径；第二层把模型编写的 JSON 审查清单绑定到已准备数据的 SHA256 摘要上，清单里只包含从零开始的字符区间 `[start, end)`，不复制任何消息文本。
   - `--verify` 会重新计算所有分卷的预期输出字节，并运行 `git diff --no-index --check`，不会修改任何文件或 Git 索引。

---

## 记录保存位置

默认情况下，记录写入你当前所在仓库的 `docs/notes/conversations/` 目录：

```text
<your-repo>/
├── .save-conversation.json              # 可选；保存你选择的输出目录
└── docs/notes/conversations/            # 默认输出目录
    ├── README.md                        # 首次保存时创建
    ├── YYYY-MM-DD-<topic>.md            # 整理后的摘要笔记
    └── YYYY-MM-DD-<topic>-dialogue.md   # 对话记录
```

在某个仓库中第一次使用本技能时，你可以改用其他目录：智能体会问一次是保留默认目录，还是使用自定义的仓库内相对目录，之后会记住你的回答。以后想修改，请参阅[可选仓库配置](#可选仓库配置-save-conversationjson)。

---

## 安装与跨项目复用

本仓库遵循“单技能、根目录 `SKILL.md`”标准，因此不需要自定义安装脚本。最快的办法是让你的智能体来安装；你也可以自由组合**模式 A**（本机全局）和**模式 B**（固定到仓库）：

### 快速安装：交给你的智能体

把仓库地址发给你的编程智能体，让它安装这个技能：

```text
帮我安装这个技能：https://github.com/intellifor/save-conversation
```

智能体会阅读英文版 README，并按下面的模式 A 或模式 B 安装。如果你有偏好，可以说明“全局安装”或“安装到这个仓库”；批准之前，请先检查它打算执行的命令。

### 模式 A：全局安装（维护一次，处处可用）

使用标准的 `skills` CLI，为本机的各个智能体环境全局安装：

```bash
# 从 GitHub 全局安装（支持用 @tag 固定版本）
npx skills add intellifor/save-conversation -g

# 或者从自托管的 Forgejo / Git 地址全局安装
npx skills add ssh://git@<your-forgejo-host>/intellifor/save-conversation.git -g
```

也可以把本地检出的仓库软链接到标准的全局技能目录（链接名保持为 `save-conversation`）：

```bash
ln -s /path/to/save-conversation ~/.agents/skills/save-conversation
```

对于读取其他目录的环境，同样的链接也可以放在 `~/.claude/skills/`、`~/.codex/skills/` 或 `~/.gemini/config/skills/` 下。

> 如果某个仓库里同时存在项目级的 `.agents/skills/save-conversation`，标准运行环境会自动让工作区内的技能优先，所以模式 A 和模式 B 可以并存。

### 模式 B：固定到仓库的安装（团队与 CI 仓库）

使用 `skills` CLI 安装到当前仓库：

```bash
npx skills add intellifor/save-conversation
```

或者用原生的 `git subtree` 把它收录进仓库（不依赖 Node.js；`git clone` 之后立即可用）：

```bash
# 首次收录到仓库
git subtree add --prefix .agents/skills/save-conversation https://github.com/intellifor/save-conversation.git main --squash

# 拉取上游更新
git subtree pull --prefix .agents/skills/save-conversation https://github.com/intellifor/save-conversation.git main --squash
```

---

## 可选仓库配置 (`.save-conversation.json`)

如果仓库里既没有 `output_dir` 设置，也没有现成的 `docs/notes/conversations/` 目录，那么本技能第一次在其中运行时，智能体会询问是保留默认目录还是使用自定义目录，并把回答作为 `output_dir` 保存到 `.save-conversation.json`，以后不再询问。这个文件是本技能在仓库根目录添加的唯一内容：提交它可以把这个选择共享给团队，忽略它则只在本地生效。安装技能本身不会运行任何代码（`npx skills add`、软链接和 `git subtree` 都没有安装钩子），所以这个问题是在首次使用时提出的，而不是在安装时。

如果要手动设置或修改配置，请在仓库根目录放置一个非软链接的 `.save-conversation.json` 文件：

```json
{
  "output_dir": "docs/conversations",
  "require_captured_source": false
}
```

- `output_dir`：安全的仓库内相对输出路径（软链接、向上级目录跳转以及内部的点目录都会被拒绝）。
- `require_captured_source`：设为 `true` 时，拒绝 `context-staged` 输入，只允许 `transcript-captured` 日志或 `--missing-source`。

---

## 开发与测试

只需要 Python 3.9+ 标准库和 `git` CLI：

```bash
python3 -m unittest discover -s tests -p "test_*.py" -v
```

---

## 许可证

基于 [MIT 许可证](LICENSE) 发布。
Copyright (c) 2026 Intellifor Lab.
