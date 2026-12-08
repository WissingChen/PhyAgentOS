# PhyAgentOS v1.2.0 框架与重构动因

> 文档性质：S02 / M02 基线框架说明
>
> 源码基线：PhyAgentOS `v1.2.0`（`35d9c6d`，2026-11-22）。文中的路径和行为均指该版本。
>
> 用途：记录 PhyAgentOS v1.2.0 的现状框架、结构性不足和重构动因。本文只分析 OS 本身，不讨论后续 Agent 底座的选择或整合方案。

## 1. 文档目标与范围

本文件回答三个问题：

1. v1.2.0 的 PhyAgentOS 由哪些层组成；
2. 一条用户消息如何经过 Agent、Forge 和 Skill Runtime；
3. v1.2.0 存在哪些结构性不足，以及这些不足为什么需要通过重构解决。

本文覆盖 Core 内的 CLI、配置、Provider、Agent、Session、Forge、Skill Runtime、Verification、Experience/Evolution 和消息渠道。具体机器人、Dora Node、Skill Bundle 和模型服务不属于 Core 源码基线本身。

本文不定义新的 Agent 实现，不比较候选 Agent 框架，也不讨论后续整合方案。相关内容属于后续工作，不是本 M02 的结论。

## 2. 项目定位

PhyAgentOS v1.2.0 是面向具身任务的递归自进化 Agent 框架。它把以下几件事放在同一个运行时中：

- **认知规划**：理解用户目标，组织上下文，选择工具，决定是否继续或恢复；
- **物理执行**：通过 Forge Gateway 的统一 Tool API 访问机器人或仿真器；
- **任务验证**：根据目标、标准、约束、执行事实和证据判断任务结果；
- **经验积累**：从已验证的任务中形成可复用的工作流和 Lesson，并在受控条件下演化 Skill。

核心设计不是让 Agent 直接控制机器人，而是让 Agent 通过受治理的 Forge 接口请求执行。这样，模型输出、物理执行事实和任务最终判定保持不同的责任边界。

## 3. 总体架构

```text
用户 / CLI / 消息渠道 / 定时事件
                  │
                  ▼
        Channel 或 CLI 适配层
                  │
                  ▼
        AgentLoop + ContextBuilder
          │       │       │
          │       │       ├── SessionManager：会话历史
          │       │       ├── Provider：模型请求
          │       │       └── ToolRegistry：工具发现与执行
          │       │
          │       ├── 通用 Agent Tools
          │       ├── Forge Task Tools
          │       ├── Forge Tool API Tools
          │       └── Skill / MCP / Experience Tools
          │
          ▼
    AgentTask / Binding / Interaction
          │
          ▼
    ForgeToolClient ──HTTP──► Forge Gateway
                                  │
                                  ▼
                    ToolEndpoint / Dora / 机器人或仿真器

AgentTask ──► Verification ──► verdict / recovery
     │                              │
     └────────► Experience / Evolution ◄──┘

Skill Registry ──► Skill Runtime ──► Gateway availability
```

这张图中的两条关系是 v1.2.0 的基础边界：

- Agent 只能通过 PAOS 的工具和 Forge 适配层访问物理能力，不能自行拼接 Gateway 请求或绕过任务治理；
- Forge 的“请求已受理”不等于物理动作已经完成，最终状态必须以 Gateway 的执行事实和 PAOS 的验证结果为准。

## 4. 运行入口与生命周期

### 4.1 CLI 入口

安装包通过 `pyproject.toml` 注册：

```text
paos = PhyAgentOS.cli.commands:app
```

`PhyAgentOS/__main__.py` 只负责把模块运行转发到 CLI。`PhyAgentOS/cli/commands.py` 负责：

- `onboard`：创建或刷新配置、准备工作区和模板；
- Provider 配置与选择；
- Skill、Runtime、Forge 状态相关命令；
- `agent` 交互入口；
- 状态、会话和恢复类命令。

CLI 是用户入口，但 v1.2.0 的命令文件同时承担了大量运行时装配和生命周期管理，这使入口层与内部服务边界变得不清楚。这个问题属于本版本的结构性不足，见第 16 节。

### 4.2 消息渠道入口

消息渠道通过 `PhyAgentOS/bus/` 和 `PhyAgentOS/channels/` 接入 Agent：

```text
Channel adapter
    └── InboundMessage
            └── MessageBus
                    └── AgentLoop
                            └── OutboundMessage
                                    └── Channel adapter
```

各渠道负责协议、身份、收发和权限策略；`AgentLoop` 负责统一处理消息。渠道不应实现一套自己的模型循环或 Forge 调用路径。

### 4.3 定时和后台入口

`cron/` 和 `heartbeat/` 可产生后台任务或周期性事件。它们仍应进入统一的 Agent、Tool 和 Session 边界，而不是复制一份对话、模型和工具执行逻辑。

## 5. Agent 层

v1.2.0 的 Agent 相关代码位于 `PhyAgentOS/agent/`，主要职责如下。

### 5.1 AgentLoop

`agent/loop.py` 是当前 Agent 的核心处理引擎，负责：

1. 接收消息并确定会话；
2. 通过 `ContextBuilder` 组合系统指令、工作区文件、Skill 内容、记忆和会话历史；
3. 根据 Provider 和上下文窗口整理模型请求；
4. 调用模型并处理重试、错误和上下文裁剪；
5. 执行模型返回的工具调用；
6. 把工具结果追加到上下文后继续请求模型；
7. 发送进度、工具提示和最终回复；
8. 在适用时记录 Skill activation、AgentTask 和 experience。

一次用户请求可能包含多次模型请求：模型先输出工具调用，Agent 执行工具，把结果放回上下文，再请求模型生成下一步或最终答复。因此“用户消息完成”不能简单等同于第一次模型请求返回。

### 5.2 ContextBuilder

`agent/context.py` 负责构造模型可见上下文。它连接：

- 工作区中的用户、系统、任务和 Skill 文档；
- 会话历史；
- 记忆文件和经验信息；
- Forge 当前能力摘要；
- 工具执行后追加到对话中的结果。工具定义由 `AgentLoop` 另从 `ToolRegistry` 取得，与消息一起传给模型。

上下文内容决定模型知道什么，但不改变 Forge 的执行事实。当前的问题是不同来源的工作区文件、Skill、记忆、任务和消息元数据都由同一个构造器拼接，来源和优先级不够清楚，见第 16.3 节。

### 5.3 ToolRegistry

`agent/tools/registry.py` 统一注册工具定义并按名称执行工具。v1.2.0 的工具大致分为：

| 类别 | 例子 | 责任 |
|---|---|---|
| 文件与环境 | `read_file`、`write_file`、`edit_file`、`list_dir`、`exec` | 工作区和主机环境操作 |
| 网络与消息 | `web_search`、`web_fetch`、`message` | 外部信息和消息发送 |
| Agent 管理 | `spawn`、`agent_mode`、`activate_skill` | 子 Agent、模型模式和 Skill 激活 |
| 任务管理 | `forge_task_*` | 创建、读取、取消、修订和结束 AgentTask |
| Forge Tool API | `forge_tool_*` | Query、Action、Session 的发现、调用、查询和停止 |
| 扩展能力 | MCP、图像、场景图、Cron | 按配置或运行环境加载的能力 |

工具注册不等于工具永远可用。交互治理、Skill availability、绑定状态、任务 ownership 和 Runtime 状态会在执行时继续限制工具。

### 5.4 AgentTask 与普通对话

v1.2.0 同时支持普通对话能力和有治理的物理任务：

- 普通对话可以使用通用工具并返回模型结果；
- AgentTask 用 `task_id` 聚合目标、约束、PlanRevision、Tool execution record、证据、验证尝试和取消状态；
- 一个 Query 可以只返回诊断信息，不必创建物理任务；
- Action 和 Session 归属任务时，必须使用任务冻结的 Skill/Runtime/Tool binding。

这意味着“会话”与“任务”不是同一个对象。会话保存人和 Agent 的对话上下文；任务保存一次物理目标的治理、执行和验证记录。

## 6. Provider 层

`PhyAgentOS/providers/` 为 Agent 提供统一的模型访问接口。

主要职责包括：

- Provider 注册、发现和配置；
- API Key、OAuth、本地端点和自定义兼容端点管理；
- 模型选择、路由和能力检查；
- 生成参数与 reasoning effort；
- 请求重试、错误转换和超时边界；
- 为主 Agent 和后台 evolution 提供独立的运行时选择。

`ProviderService` 根据配置解析模型和凭据；`AgentLoop` 在一轮用户请求开始时选定 Provider 和模型，在后续工具迭代中沿用。会话命令改变的是下一轮的选择。不同调用方如何取得这一选择，见第 16.11 节。

## 7. Session 层

`PhyAgentOS/session/manager.py` 提供 v1.2.0 的对话历史管理。

### 7.1 会话身份

会话通常以 `channel:chat_id` 作为 key，并保存到工作区的 `sessions/` 目录。会话包含：

- 消息列表；
- 创建和更新时间；
- metadata；
- 已完成记忆归并的游标。

### 7.2 持久化语义

会话以 JSONL 保存，写入采用原子替换。历史按消息追加，记忆归并不会重写消息列表，而是通过游标决定哪些内容继续传给模型。`/new` 前会先备份完整会话。

### 7.3 会话与运行状态的边界

会话历史可以记录“Agent 曾经请求过某个 Forge 工具”和“工具返回了什么”；它不拥有机器人动作当前是否运行、是否成功或是否停止的权威信息。恢复会话时，PAOS 必须通过 Forge 的 invocation 或 task 状态核对仍未终结的物理执行，不能仅凭聊天记录继续提交动作。

## 8. Forge 层

Forge 是 PhyAgentOS 的物理执行边界，代码位于 `PhyAgentOS/forge/`。

### 8.1 ForgeToolClient

`forge/tool_client.py` 是严格的异步 Gateway Tool API 客户端，负责：

- 发现 Tool 与 Tool context；
- 调用 Query；
- 提交 Action；
- 启动 Session；
- 查询 invocation 状态和结果；
- 请求 Action cancel 或 Session stop；
- 校验 HTTP 状态、JSON envelope、错误信息和 invocation identity。

客户端负责协议和传输，不负责让模型决定哪些工具有资格执行，也不把 HTTP 成功码解释成物理成功。

### 8.2 Binding

`forge/binding.py` 将活动 Skill Runtime 与 AgentTask 绑定为不可变快照，至少包含：

- Skill 名称和版本；
- manifest 与 Skill 文档摘要；
- Runtime profile、Runtime instance 和 Gateway identity；
- Gateway URL；
- 允许的 Tool ID、语义和 ToolSpec 摘要；
- Node artifact identity。

绑定用于防止任务执行期间 Skill、Runtime 或 ToolSpec 被静默替换。每次任务工具调用前还要验证活动 Runtime 与冻结 binding 一致。

### 8.3 AgentTask

`forge/task.py` 负责任务聚合和协调。任务包含：

- 用户目标与验证契约；
- 当前状态和取消请求；
- 主 Skill binding；
- 只追加的 PlanRevision；
- 每个 revision 的执行记录；
- Gateway invocation、attempt 和结果引用；
- evidence 与 verification attempt；
- experience 调度信息。

任务状态大致经历：

```text
executing
   ├── finalize success ──► succeeded
   ├── finalize failure ──► failed
   ├── recovery verdict ──► awaiting_replan ──► executing
   └── cancel request ────► cancelling ──► cancelled / failed
```

`unknown`、超时、取消请求已接受和停止请求已接受都不能自动推导为物理执行已停止。任务必须通过查询和 reconciliation 确认终态。

### 8.4 Interaction

`forge/interaction/` 是可选的受治理交互扩展。它为长时间 Session 提供本地 Runner、快照、决策、提交、轮询、停止和恢复能力，并通过 binding、ownership、schema、预算和独立 verifier 限制交互范围。

该模块与普通 Forge Tool API 不应混淆：普通 Agent 工具可以发起一次 Query/Action/Session 调用；Interaction Runner 则承担一个长时间、可恢复的控制循环。

## 9. Skill Runtime 层

`PhyAgentOS/skill_runtime/` 管理 PAOS 可用的物理能力，不负责模型推理。

### 9.1 Skill 与 Node

Skill 是面向能力的版本化包，包含：

- `SKILL.md` 等说明文档；
- `skill.yaml` manifest；
- profile 与 dataflow；
- Node lock 和运行制品引用；
- Tool 能力声明。

Node 是 Runtime 执行所需的具体制品。PAOS 通过摘要和清单校验 Node，不把具体机器人或仿真制品直接写进 Core。

### 9.2 安装与运行

Skill Runtime 负责：

1. 从 workspace、已安装内容或 Registry 解析 Skill；
2. 安全解包并校验 manifest、路径、大小和 SHA-256；
3. 事务安装或更新 Skill 与 Node；
4. 根据 profile 物化 Runtime 环境；
5. 启动、停止和查询 Runtime；
6. 持久化 Runtime status、instance identity、Gateway URL 和 active sessions；
7. 检查 Dora flow、Gateway health 和 required Tool contexts；
8. 为 Agent、Experience 和 Evolution 提供 active runtime availability。

Runtime 的安装状态和生命周期状态与 AgentTask、session、experience 数据分离。清理 Runtime 不应删除已有任务和经验记录。

### 9.3 资源来源与启动边界

Registry 下载只由显式命令或用户确认触发。当前 Core 不把 Skill、Node、模型权重或仿真环境打包进 Python 安装包。Gateway URL 的唯一可信来源是当前经过校验的 Runtime 状态，而不是用户输入或普通工作区文本。

## 10. Verification 层

`PhyAgentOS/verification/` 定义任务验证契约、请求、服务和 verdict。

验证输入可以包括：

- 用户目标、criteria 和 constraints；
- 冻结的 Skill binding；
- 当前 PlanRevision；
- Forge Tool execution records 和 Gateway 终态结果；
- before/after evidence；
- 任务历史；
- 受作用域限制的 Lesson。

验证模式包括：

- `off`：根据执行事实派生任务结果；
- `audit`：记录 verdict，但不让语义验证改变执行派生终态；
- `enforce`：验证失败、缺证或服务错误时 fail closed；
- `recovery`：在可恢复条件下返回 `replan_required`，并在预算内追加 revision。

Verifier 的职责是判断任务是否达到目标，不是执行 Tool，也不是修改 Forge 的权威事实。

## 11. Experience 与 Evolution 层

`agent/experience/` 负责把任务经历转化为可复用的经验，并与 Skill activation、availability 和 evolution 协作。

### 11.1 Episode 记录

一次 episode 应关联：

- 去敏后的任务描述；
- Tool call 摘要；
- Skill activation 和 binding/version；
- PlanRevision 与 verdict；
- invocation 和 evidence 引用；
- failure、success 或 uncertain 的来源。

### 11.2 演化边界

Experience/Evolution 可以生成 Lesson 或 Skill candidate，但不能改变已经发生的执行结果、验证结果、binding identity 或 Gateway invocation。演化失败不应阻塞任务最终状态，除非当前明确的任务契约要求经验写入成功。

经验的来源应区分：

- 语义成功：可以支持受控 Skill candidate；
- 工作流相关失败：可以形成作用域 Lesson；
- 基础设施失败、证据缺失、验证服务失败或未知执行状态：主要保留为诊断，不应直接当作能力改进样本。

## 12. 关键数据对象与身份

以下身份在 v1.2.0 中承担不同职责，不能互相替代：

| 身份 | 所属 | 作用 |
|---|---|---|
| `session key` | Session | 标识一段对话，通常是 `channel:chat_id` |
| `task_id` | AgentTask | 标识一个用户可见的物理目标聚合 |
| `binding_id` | Forge binding | 标识任务使用的不可变 Skill/Runtime/Tool 快照 |
| `revision_id` | AgentTask | 标识一次规划世代 |
| `record_id` | Execution record | 标识 revision 下的一次 Query/Action/Session 记录 |
| `caller_id` | PAOS/Forge | 标识一次异步提交的调用方意图 |
| `invocation_id` | Gateway | 标识 Gateway 接受的异步执行 |
| `attempt_id` | Gateway/PAOS | 标识一次执行尝试 |
| `runtime_instance_id` | Skill Runtime | 标识一次 Runtime 实例 |
| `gateway_identity` | Gateway | 标识当前 Gateway 身份 |
| `episode_id` | Experience | 标识一次用于经验分析的任务经历 |

恢复对话不等于恢复任务。恢复任务也不等于重新提交任务。所有重新进入执行路径的操作都必须先读取现有身份和状态。

## 13. 一次普通请求的数据流

```text
1. 用户通过 CLI 或 Channel 发送消息
2. 入口生成 InboundMessage，并按 channel/chat_id 找到 Session
3. AgentLoop 加载 workspace、Skill、memory 和历史
4. ProviderService 固定本轮模型运行时选择
5. ContextBuilder 组装消息，AgentLoop 从 ToolRegistry 取得本次模型请求的工具定义
6. 模型返回文本或 Tool call
7. ToolRegistry 校验并执行 Tool
8. 若 Tool 返回结果，AgentLoop 将其加入上下文并继续请求模型
9. 执行期间可以报告进度；取得最终回复后，AgentLoop 整理本轮新增消息，SessionManager 原子保存会话
10. 单次 CLI 直接取得回复；经消息总线处理的请求由 AgentLoop 发送 OutboundMessage
```

普通请求可以在第 6 步直接结束，也可以重复第 6 至 8 步多次。

## 14. 一次 Forge 任务的数据流

```text
1. Agent 根据用户目标调用 activate_skill 或已有 Skill 能力
2. PAOS 检查 Runtime availability，并 preview 当前 Skill binding
3. AgentTask 创建 task_id 和初始 verification contract
4. binding resolver 读取 Skill manifest、ToolSpec、Tool context 和 Runtime identity
5. PAOS freeze binding，随后追加 PlanRevision
6. Agent 调用 Forge Task Tool 或 Forge Tool API Tool
7. 对首次绑定的物理执行，PAOS 按配置尝试采集前置证据；异步提交前保存调用意图和 caller_id
8. ForgeToolClient 通过 Gateway 调用 Query、Action 或 Session
9. Gateway 返回 ToolResult、invocation identity 或 error
10. PAOS 记录 execution record，不把 admission 当作完成
11. 对异步执行持续查询、reconcile、cancel/stop 或等待终态
12. AgentTask finalize 前检查所有 task-owned execution 是否已终结
13. 满足结束条件后，PAOS 按配置采集后置证据，汇总执行事实
14. 根据验证模式从执行事实推导结果，或请求 Verification Service 作出判定
15. success / failure / awaiting_replan 写入 task
16. ExperienceCoordinator 记录 episode，并按规则调度 evolution
```

## 15. v1.2.0 的核心不变量

以下不变量是现有 OS 需要保留的行为基础：

1. 所有物理执行都经过 `ForgeToolClient → Gateway Tool API → ToolEndpoint`；
2. AgentTask 聚合目标、规划、证据和判定，但不直接操作机器人；
3. `session key`、`task_id`、`binding_id`、`revision_id`、`record_id`、`caller_id`、`invocation_id` 和 `attempt_id` 保持独立；
4. Forge ToolResult 与 invocation event 是执行事实的权威来源；
5. admission、cancel/stop accepted、timeout 和 `unknown` 都不能证明物理动作已停止或成功；
6. active Runtime 的 identity 和 ToolSpec 必须与任务冻结的 binding 一致；
7. Intent 必须先于可能产生副作用的 Action/Session admission 持久化；
8. 对未知提交结果不得盲目重复 POST；
9. Verification 不得改写 Gateway 事实；
10. Experience/Evolution 不得改变已完成任务的执行和判定；
11. Runtime、Session、AgentTask、Evidence 和 Experience 的持久化边界保持清楚；
12. 普通对话、Forge 任务和长时间 Interaction 不共用含义不清的“完成”状态。

## 16. v1.2.0 的结构性不足

本节只讨论 v1.2.0 的现有问题，不提出后续 Agent 底座或整合方案。

### 16.1 AgentLoop 已经成为总协调器

`PhyAgentOS/agent/loop.py` 约 844 行。`AgentLoop` 同时负责消息接收、上下文构造、Provider 调用、模型—工具循环、Session 保存、MCP 连接、Skill activation、AgentTask、Interaction、Experience/Evolution、停止、重启和资源关闭。

它的构造过程直接接收 Provider、workspace、SessionManager、Cron、MCP 配置、Forge client、AgentTaskCoordinator、Runtime availability、Evolution provider 和完整配置等对象。这样，AgentLoop 不再只是模型循环，而成为整个 OS 的隐含运行时容器。

一个具体例子是 `AgentLoop._connect_mcp()`：它先调用 `reconcile_nonterminal()` 核对未结束的 Forge 任务，再启动经验服务，之后才判断是否配置了 MCP（外部工具协议）。即使没有配置 MCP，前两步仍有作用。对应的 `close_mcp()` 还会关闭 Interaction supervisor 和 Forge 客户端。只看方法名称，很容易在修改外部工具连接时遗漏物理任务的恢复或关闭责任。这比文件行数更能说明职责为何过于集中。

### 16.2 Agent 层和 OS 领域层职责混在一起

当前 Agent 代码同时处理通用能力和 PAOS 专有能力。前者包括模型请求、工具调用、上下文裁剪、多轮循环、流式进度和子 Agent；后者包括 Skill activation、Forge Runtime、AgentTask、Binding、Verification、Interaction、Evidence 和 Experience。

这些能力在 `AgentLoop` 初始化和 `_process_message()` 中直接连接。结果是 OS 领域逻辑需要了解 Agent 的消息循环，Agent 循环又需要了解 Forge、Skill 和 Experience。两边不能独立演进，也难以单独替换或验证其中一部分。

### 16.3 上下文和 Skill 系统来源混杂

`ContextBuilder` 同时加载工作区身份文件、用户文件、工具说明、Skill 文档、记忆、具身扩展、Forge capability summary 和消息元数据。当前默认文件集合还包含：

```text
AGENTS.md  SOUL.md  USER.md  TOOLS.md  SKILLS.md
EMBODIED.md  ENVIRONMENT.md  LESSONS.md
TASK.md  ORCHESTRATOR.md  MEMORY_SPATIAL.md  TIMELINE.md
```

`SkillsLoader` 又同时处理 workspace、installed、builtin 三种来源，并保留 `PhyAgentOS` 与 `openclaw` 元数据兼容逻辑。

这不是单个文件存在的问题，而是上下文来源没有形成清楚的 OS 级模型。当前难以从一次模型请求中直接判断：哪些内容是系统规则，哪些是用户状态，哪些是当前 Runtime 能力，哪些是任务约束，哪些是经验提示，哪些只是本轮消息的元数据。来源、优先级和生效范围不清楚，会增加提示冲突、调试和版本迁移的成本。

### 16.4 工具系统过于扁平

v1.2.0 使用统一的 `Tool` 抽象和 `ToolRegistry`。文件、Shell、Web、消息、子 Agent、Skill、Forge Task、Forge Tool API、MCP、图像和场景图工具都按名称注册，再由同一注册表提供定义和执行入口。

这些工具的执行属性并不相同：

| 工具类别 | 具有的特殊属性 |
|---|---|
| 文件、Shell、Web | 普通环境操作，可能改变本地状态或访问外部服务 |
| `activate_skill` | 改变当前 Agent 可用能力和任务前置条件 |
| `forge_task_*` | 改变 AgentTask 生命周期和持久化状态 |
| `forge_tool_*` | 可能产生物理副作用，必须受 binding 和 ownership 约束 |
| MCP | 外部动态扩展，连接和关闭有独立生命周期 |
| `spawn` | 创建并管理其他 Agent 工作 |
| `message` | 向外部渠道发送副作用 |

当前工具注册表没有统一表达只读性、副作用、任务要求、Skill 要求、并发性、取消能力和远端终态要求。相关限制分散在工具实现、InteractionService、AgentTaskCoordinator 和提示词中，工具集合因此容易出现“已经注册但当前不能安全执行”的状态。

### 16.5 工具结果和领域状态之间存在转换损失

基础工具接口的结果主要是字符串。Forge 的结构化响应通常要先序列化成字符串，再作为 `tool` 消息交给模型。

对于普通文件工具，这种方式足以支持模型继续工作；对于 Forge 工具，它会把模型文本、界面提示、程序状态和审计字段放在同一条结果中。`accepted`、`pending`、`running`、`unknown`、`invocation_id`、`attempt_id` 和 `retryable` 等字段虽然存在于 Forge 层，但在 Agent 工具边界上不是统一的结构化对象。

例如 `agent/tools/forge_tool_api.py` 的 `_call()` 会把超时编码为包含 `remote_state: unknown` 和 `stopped: false` 的 JSON 字符串。字段仍在，任务记录也独立保存；不足在于，消费通用工具结果的一方仅凭返回类型无法区分这条记录与普通文本，必须知道该工具的编码约定。不能据此认定 Gateway 丢失了执行事实。

### 16.6 Session、AgentTask 和 Runtime 缺少统一的编排边界

v1.2.0 有三套重要状态：Session 保存对话历史，AgentTask 保存物理目标的计划、执行和验证，Skill Runtime 保存物理能力的运行实例和 Gateway 状态。将它们分别持久化是合理的，但它们之间的关联和转换分散在多个组件中：

```text
AgentLoop
SessionManager
AgentTaskCoordinator
RuntimeManager
InteractionService
ForgeToolClient
```

例如会话可以保存“已经提交了某个 Action”，但 Session 本身不能判断该 Action 是否完成、Runtime 是否更换、invocation 是否属于当前 task 或任务是否可以 finalize。恢复时必须同时读取多处状态，当前 Agent 层没有一个明确的统一编排边界来说明这些读取和转换的顺序。

### 16.7 中断语义分散

`/stop` 可能依次涉及本地 asyncio task、模型请求、子 Agent、AgentTask cancellation、Forge Action cancel、Forge Session stop 和 Gateway reconciliation。它们表示的不是同一种“停止”：

| 状态 | 能说明什么 |
|---|---|
| 本地任务被取消 | OS 不再等待这个本地任务 |
| 模型请求中断 | OS 不再继续当前推理 |
| Gateway 接受 cancel/stop | Gateway 收到了控制请求 |
| Gateway 返回终态 | 远端执行有可确认的终态结果 |
| 物理状态被确认 | 机器人或执行层已确认动作停止或完成 |

v1.2.0 已明确“cancel accepted 不等于物理动作停止”，但这个语义分布在 AgentLoop、AgentTaskCoordinator、Interaction、RuntimeManager 和 Gateway client 中。各层的本地取消、远端控制请求和最终 reconciliation 之间缺少统一的生命周期表达，容易导致本地已停止、远端仍运行、会话已恢复等状态同时存在。

### 16.8 AgentTask 复杂度被暴露给模型和工具顺序

`AgentTask` 已经包含 task identity、verification contract、binding、PlanRevision、ToolExecutionRecord、invocation identity、evidence、verification attempts、cancellation 和 replan deadline，是一个完整的任务领域模型。

但 Agent 主要通过以下普通工具操作它：

```text
forge_task_create
forge_task_get
forge_task_begin_revision
forge_task_finalize
forge_task_cancel
```

模型需要在提示词引导下决定何时激活 Skill、创建任务、发起 Action、查询状态、取消、开始 revision 和 finalize。Coordinator 和 Store 会执行底层约束，但 Agent 入口仍把较多任务生命周期暴露成工具调用顺序。这样一旦模型漏掉步骤、误判状态或在恢复后使用旧标识，就需要依靠工具错误和后续提示来纠正，而不是由 OS 的任务边界在更早阶段阻止不一致操作。

### 16.9 单活动 Runtime 模型限制扩展

`ActiveRuntimeRegistry` 和 `SkillRuntimeController` 主要围绕一个全局活动 Runtime 工作。切换 Runtime 时，需要检查非终态 AgentTask、停止旧 Runtime、启动新 Runtime、检查 Gateway 和 Tool context，并在失败时尝试恢复旧 Runtime。

这个模型适合 v1.2.0 的单活动物理执行场景，但会限制多机器人、多会话、多任务和多 Runtime 的扩展。当前 Agent 主要看到的是全局当前 Runtime，而不是一个清楚的会话级或任务级 Runtime 关系。

因此，Runtime 切换、任务 binding、会话恢复和工具可用性之间的关系会随着并发场景增加而变复杂。这里的不足是状态模型和编排范围有限，不是当前 Runtime 的启动校验不充分。

### 16.10 CLI 承担过多应用装配工作

`PhyAgentOS/cli/commands.py` 超过 1700 行，除命令实现外还负责加载配置、应用 Provider 覆盖、创建 Provider、Verifier、Runtime Registry、Forge client、AgentTaskCoordinator、AgentLoop 和 Cron，并处理交互输入、输出、进度、Skill 安装和 Runtime 生命周期。

`agent` 和 `gateway` 入口还分别进行 Agent 运行时装配。这样 CLI 成为事实上的应用容器，但没有一个独立、清楚的 OS 运行时装配边界。组件初始化顺序、后台任务回调和资源关闭顺序都依赖命令文件，导致入口变化会牵动大量内部逻辑。

### 16.11 Provider、模型运行和 Agent 生命周期耦合

ProviderService 同时处理 Provider 注册、凭据、模型路由、能力判断、重试相关配置和运行时选择；AgentLoop 又直接持有 Provider，并参与模型请求、token budget、重试、错误转换和会话级 Provider 命令。

这种组织方式支持当前功能，但会让以下状态的边界变得复杂：

- 启动时的 Provider 和模型；
- 会话级模型切换；
- 一轮请求中固定的模型选择；
- verifier 和 evolution 的独立 Provider；
- Provider 错误后的部分 turn；
- 恢复会话时使用的模型配置。

问题不在于 Provider 功能太多，而在于 Provider 选择和 Agent 运行生命周期由多个层共同决定，缺少单一、清晰的归属。

### 16.12 多存储之间缺少统一的 turn 提交边界

一次 Forge 对话可能同时涉及：

```text
Session JSONL
AgentTask SQLite
Runtime state JSON
Gateway invocation
Experience store
```

例如，Gateway 已受理 Action，协调器也已将调用记录写入任务数据库，但 Agent 尚在等待模型根据工具结果作答。此时若进程退出，本轮对话可能还没执行 `_save_turn()`。因此，对话中没有助手回复，不能作为动作没有提交的依据。这是从两处写入时机得到的恢复情形，不是一次已观测到的数据丢失。

v1.2.0 已通过 caller identity、append-only event 和 reconciliation 缓解未知状态，但 Agent 层没有明确规定一次 turn 与这些领域状态之间的提交顺序。这会增加崩溃恢复和问题诊断的复杂度。

## 17. 为什么需要重构

v1.2.0 的问题不是某一个功能缺失，而是系统复杂度与代码边界不匹配：

1. **复杂度集中在 AgentLoop 和 CLI。** 两个入口层组件承担了模型、工具、会话、Forge、Runtime 和后台服务的装配与生命周期。
2. **通用 Agent 能力与 OS 领域能力没有清楚分层。** 模型循环、工具循环、Session、Skill、Forge、任务、验证和经验在同一条调用路径中互相注入。
3. **物理任务已经有完整领域模型，但 Agent 入口仍主要把它表现为工具调用顺序。** 任务状态的一致性不能长期依赖模型是否正确遵循提示词流程。
4. **状态边界多而关联边界弱。** Session、AgentTask、Runtime、Gateway 和 Experience 分别持久化，但 turn 提交、中断和恢复的统一编排边界不够清晰。
5. **扩展方向受到当前全局状态模型限制。** 单活动 Runtime、单一工具注册表和集中式 AgentLoop 不利于多会话、多任务、多机器人和更长时间的运行。

所以，重构的直接目的不是增加更多工具，而是重新整理现有 OS 的职责边界，让以下对象能够各自维护自己的状态和生命周期：

```text
用户入口与消息渠道
模型与 Agent 运行
会话历史
Skill 与 Runtime
Forge 物理执行
AgentTask 与验证
Evidence 与 Experience
```

重构必须保留第 15 节列出的执行事实、身份、binding、未知状态和验证不变量。否则只是移动代码位置，不能解决 v1.2.0 的结构问题。

## 18. 源码地图

| 领域 | v1.2.0 路径 | 主要职责 |
|---|---|---|
| CLI | `PhyAgentOS/cli/` | 命令、交互入口、Provider/Skill/Runtime 操作 |
| 配置 | `PhyAgentOS/config/` | 配置 Schema、加载、路径和状态位置 |
| Agent 核心 | `PhyAgentOS/agent/loop.py`、`context.py` | 模型循环、上下文和工具装配 |
| 通用工具 | `PhyAgentOS/agent/tools/` | 文件、网络、消息、子 Agent、MCP 和工具注册 |
| 会话 | `PhyAgentOS/session/manager.py` | 会话历史、JSONL、备份和记忆游标 |
| Provider | `PhyAgentOS/providers/` | Provider 注册、凭据、模型路由和运行时选择 |
| 消息总线 | `PhyAgentOS/bus/` | Inbound/Outbound message 和队列 |
| 渠道 | `PhyAgentOS/channels/` | Telegram、Discord、Slack 等协议适配 |
| Forge 协议 | `PhyAgentOS/forge/tool_client.py` | Gateway Tool API transport 和响应契约 |
| Forge 绑定 | `PhyAgentOS/forge/binding.py` | Skill/Runtime/Tool binding freeze 与验证 |
| Forge 任务 | `PhyAgentOS/forge/task.py` | AgentTask、revision、执行记录和 finalize |
| Forge 交互 | `PhyAgentOS/forge/interaction/` | 长时间 Session 的治理、Runner 和恢复 |
| Skill Runtime | `PhyAgentOS/skill_runtime/` | Bundle、Node、Runtime 安装、启动、状态和 Registry |
| 验证 | `PhyAgentOS/verification/` | verification contract、request、service 和 verdict |
| 经验演化 | `PhyAgentOS/agent/experience/` | episode、Lesson、activation 和 evolution |
| 内置 Skill | `PhyAgentOS/skills/` | Agent 工作流、Skill activation 和开发辅助 |

## 19. 结论

PhyAgentOS v1.2.0 已经形成了较完整的具身任务系统：Agent 负责规划和工具选择，Forge 负责物理执行，Verification 负责判断结果，Experience/Evolution 负责利用已验证经验，Skill Runtime 负责物理能力的安装、启动和恢复。

当前需要重构的原因，是这些能力已经超过了旧 AgentLoop 和 CLI 所能清楚承载的范围。AgentLoop 成为总协调器，上下文和工具来源混杂，Session、AgentTask、Runtime 和 Gateway 状态缺少统一编排边界，模型和工具调用顺序承担了过多任务生命周期责任，CLI 也承担了过多应用装配工作。

因此，M02 的结论是：**v1.2.0 的主要不足不是功能数量不够，而是通用 Agent、会话、Provider、Skill、Forge、Verification 和 Experience 之间耦合过深，现有代码边界已经不适合继续承载 OS 的扩展。重构的必要性来自职责、状态和生命周期边界需要重新整理。**
