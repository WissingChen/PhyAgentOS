# M03 · 上游 Agent 工作原理：模型调用、工具执行与会话恢复

> 文档性质：S02 / M03 框架与代码说明
>
> 源码基线：上游 pi Agent，提交 `d4760131efe0740b9b7f7ad1f126734b96a011c0`，见[来源记录](../../../../PhyAgentOS/agent/UPSTREAM.md)。下文的包名、类型和方法均指这一版本。
>
> 文档用途：说明导入源码中 Agent 的分层、执行路径、会话模型、资源加载、工具协议、事件、中断和上下文压缩。本文统一使用 **Agent** 作为产品和代码概念名称；不讨论它如何与 PhyAgentOS 的 Forge、Skill Runtime 或其他 Core 模块整合。

## 1. 阅读范围

本文面向需要拆解和理解 Agent 源码的开发者。读完后应能回答：

1. Agent 的模型请求、工具调用和会话保存分别由哪个模块负责；
2. 一次用户请求怎样从会话入口进入模型循环，又怎样在工具调用后继续；
3. Agent 的消息、工具、事件和持久化对象是什么关系；
4. 资源、系统提示词、模型、认证、压缩和中断分别位于哪一层；
5. 哪些代码是通用 Agent 能力，哪些代码属于编码助手产品层。

读代码时先分清三个时间尺度：**会话**是可跨进程恢复的一段对话；**运行**（run）是执行器从启动循环到 `agent_end` 的一次工作；**模型回合**（turn）是一次模型响应及其要求执行的工具。一次提问可以触发多个回合。源码里的 `Agent` 类指执行器，不等同于整个产品。[M04](../M04/integration-proposal.md) 单独讨论目标架构。

## 2. 源码包层次

导入源码是一个 TypeScript monorepo。当前与一次 Agent 对话直接相关的包可以按职责分成四层：

```text
coding-agent
    ├── AgentSession
    ├── SessionManager
    ├── ResourceLoader
    ├── ModelRuntime
    ├── 默认文件工具
    ├── 扩展和资源装配
    └── CLI / RPC / Print / Interactive 模式

agent
    ├── Agent
    ├── Agent loop
    ├── AgentTool
    ├── AgentEvent
    ├── steering / follow-up queue
    └── AbortSignal

ai
    ├── Model
    ├── Provider
    ├── streamSimple
    ├── 认证和请求选项
    ├── 流式模型事件
    └── 上下文规范化

schema / telemetry
    ├── JSON Schema 和工具参数验证
    └── 遥测数据结构和统计接口
```

源码目录：

| 层 | 主要目录 | 作用 |
|---|---|---|
| 模型通信 | `PhyAgentOS/agent/packages/ai/src/` | Provider、Model、认证、流式 API 和模型事件 |
| Agent 内核 | `PhyAgentOS/agent/packages/agent/src/` | 有状态 Agent、模型—工具循环、队列、事件和中断 |
| 会话产品层 | `PhyAgentOS/agent/packages/coding-agent/src/core/` | AgentSession、SessionManager、资源、工具、提示词和压缩 |
| Schema | `PhyAgentOS/agent/packages/schema/src/` | JSON Schema 验证和类型辅助 |
| Telemetry | `PhyAgentOS/agent/packages/telemetry/src/` | 运行指标、事件和存储接口 |
| 用户界面 | `PhyAgentOS/agent/packages/coding-agent/src/modes/`、`packages/tui/` | Interactive、Print、RPC 等 I/O 模式 |

上图表示职责，不是完整的构建依赖图。[会话产品的包清单](../../../../PhyAgentOS/agent/packages/coding-agent/package.json)还直接依赖终端组件 `tui`、外部工具协议客户端 `mcp` 和受限脚本执行包 `codemode`。依赖某个包不等于每次请求都会启用它；例如 CLI 装配了内置扩展，直接使用 SDK 创建会话则不会自动装配同一组扩展，见 [SDK 对两种入口的区分](../../../../PhyAgentOS/agent/packages/coding-agent/docs/sdk.md#codemode-mcp)。`apps/` 中的应用以及 `durable` 的持久化运行时不是本例 CLI 会话的入口或存储实现。

## 3. 一次请求的整体路径

以用户输入“读取配置文件并告诉我端口号”为例，完整路径如下：

```text
调用方
  │
  ▼
AgentSession.prompt()
  │  输入预处理、命令/模板展开、认证检查
  ▼
Agent.prompt()
  │  建立一次 Agent run
  ▼
runAgentLoop()
  │
  ├── 追加 user message
  ├── 调用 streamFn
  │       └── ModelRuntime.streamSimple()
  │               └── Provider.streamSimple()
  │
  ├── 得到 assistant message
  ├── 发现 read tool call
  ├── 校验工具参数
  ├── 执行 read tool
  ├── 追加 toolResult
  ├── 再次调用模型
  └── 得到最终 assistant message
  │
  ▼
AgentSession 接收事件
  ├── 将完成消息追加到 SessionManager
  ├── 向调用方发送流式事件
  ├── 检查重试和上下文压缩
  └── 发出 agent_settled
```

假设 `read` 返回 `{"port": 8080}`，模型随后回答“端口是 8080”。这是一次用户提问、一次正常的底层运行，但有两个 turn：第一个产生工具调用和结果，第二个产生答复。此例用于说明源码路径，不是一次实测记录。

现在退出进程，重新打开**同一会话**，追问“刚才读到的端口是多少？”新进程没有旧的 `Agent` 对象。`SessionManager.buildSessionContext()` 沿当前分支重建消息；若原始工具结果仍在有效上下文内，新模型请求就可以直接用它回答。如果问的是“文件里**现在**的端口是多少”，历史只能证明上次读到了什么，需要再次读取才能确认。这也说明会话恢复保存的是上下文，而不是文件状态的实时副本。

## 4. `createAgentSession()`：服务和会话的装配入口

主入口位于：

```text
PhyAgentOS/agent/packages/coding-agent/src/core/sdk.ts
```

`createAgentSession()` 的默认装配顺序：

```text
1. 解析 cwd
2. 解析 agentDir
3. 创建 ModelRuntime
4. 创建 SettingsManager
5. 创建 SessionManager
6. 创建 DefaultResourceLoader
7. reload 资源
8. 从已有 Session 恢复模型和 thinking level
9. 根据 settings 计算工具选择
10. 创建 agent-core.Agent
11. 将 Agent、SessionManager、SettingsManager、ResourceLoader 等交给 AgentSession
12. 返回 AgentSession
```

关键默认值：

- `cwd` 默认是当前进程目录；
- `agentDir` 默认是用户目录下的 Agent 配置目录；
- `SessionManager` 默认使用文件持久化；
- `ResourceLoader` 默认进行项目资源发现；
- 没有显式工具选择时，默认启用 `read`、`bash`、`edit`、`write`；
- 没有显式模型时，先尝试恢复会话记录的模型，再使用 settings 中的默认模型或可用模型；
- thinking level 会从会话、模型配置和全局默认值中恢复，并按模型能力限制；
- `customTools` 是在已有编码工具基础上增加工具的入口，不会自动替换默认 Agent 行为。

这一入口同时创建底层服务和产品级会话，所以它不是单纯的构造函数。调用方传入的 `resourceLoader`、`sessionManager`、`modelRuntime` 和 `settingsManager` 可以替换默认对象。

## 5. 三个核心运行对象

### 5.1 `Agent`

源码：

```text
PhyAgentOS/agent/packages/agent/src/agent.ts
```

`Agent` 是有状态的通用运行对象，持有：

```text
model
thinkingLevel
tools
messages
isStreaming
streamingMessage
pendingToolCalls
errorMessage
```

它提供：

```text
prompt()
continue()
steer()
followUp()
abort()
waitForIdle()
reset()
subscribe()
```

`Agent` 负责把一组消息交给底层 Agent loop，接收事件并更新内存状态。它不负责把消息写入会话文件，也不负责发现项目资源。

### 5.2 `AgentSession`

源码：

```text
PhyAgentOS/agent/packages/coding-agent/src/core/agent-session.ts
```

`AgentSession` 在 `Agent` 之上增加完整会话能力：

- SessionManager 持久化；
- ResourceLoader 和系统提示词；
- SettingsManager；
- 默认文件工具和扩展工具；
- Skill 和 prompt template；
- 输入队列；
- 自动重试；
- 上下文压缩；
- model 和 thinking level 管理；
- session 分支和切换；
- 事件转发；
- 资源关闭和 dispose。

因此，`Agent` 表示通用循环状态，`AgentSession` 表示一次带资源、配置和会话历史的完整对话。

### 5.3 `SessionManager`

源码：

```text
PhyAgentOS/agent/packages/coding-agent/src/core/session-manager.ts
```

`SessionManager` 是 append-only JSONL session tree 的管理者。它负责：

- 创建和加载 session 文件；
- 维护 entry 的 `id`、`parentId` 和当前 leaf；
- 追加消息和状态 entry；
- 构建当前 branch；
- 应用 compaction 和 context edit；
- 创建分支和 fork；
- 为 Agent 恢复模型可见上下文。

`Agent.state.messages` 是运行中的消息快照；`SessionManager` 才是持久化和恢复上下文的权威对象。

## 6. `agent` 层：模型—工具循环

源码：

```text
PhyAgentOS/agent/packages/agent/src/agent-loop.ts
```

主要入口：

```text
runAgentLoop()
runAgentLoopContinue()
agentLoop()
agentLoopContinue()
```

### 6.1 新请求

`runAgentLoop()` 首先把本轮 prompt 追加到上下文，然后发出：

```text
agent_start
turn_start
message_start / message_end(user)
```

接着进入内部循环。

### 6.2 模型请求

每次模型请求前，Agent loop 会：

1. 读取当前上下文；
2. 执行 `transformContext`（如果存在）；
3. 执行 `convertToLlm`；
4. 使用 `normalizeContext` 生成模型可接受的上下文；
5. 解析动态 API key；
6. 调用 `streamFn`；
7. 将 Provider 流事件转换为 Agent message 事件。

`Agent` 不直接依赖具体 Provider。它只要求一个函数：

```text
streamFn(model, context, options)
    → AssistantMessageEventStream
```

### 6.3 Assistant 流事件

模型流会产生：

```text
start
text_start / text_delta / text_end
thinking_start / thinking_delta / thinking_end
toolcall_start / toolcall_delta / toolcall_end
done / error
```

Agent loop 将这些转换成：

```text
message_start
message_update
message_end
```

`message_update` 中包含当前 assistant message 的部分状态，调用方可以用它显示流式文本或思考过程。

### 6.4 工具调用

模型返回 assistant message 后，Agent loop 提取其中的 tool call：

```text
assistant message
    ↓
找到同名 AgentTool
    ↓
prepareArguments
    ↓
JSON Schema 参数验证
    ↓
beforeToolCall
    ↓
execute
    ↓
afterToolCall
    ↓
tool_execution_end
    ↓
toolResult message
```

以 `read` 为例：[工具定义](../../../../PhyAgentOS/agent/packages/coding-agent/src/core/tools/read.ts#L229)提供参数格式和执行函数；模型流里出现的 `toolCall` 只有调用 ID、名称和参数，没有可执行代码。[prepareToolCall](../../../../PhyAgentOS/agent/packages/agent/src/agent-loop.ts#L708) 按名称找到当前启用的函数，校验参数，再询问执行前钩子是否放行。执行结果以同一 `toolCallId` 写成 `toolResult`，下一次请求才能把文件内容对应到刚才的调用。

一个容易忽略的分支是 `stopReason === "length"`：响应因输出长度受限而截断时，即使流里拼出的参数恰好是合法 JSON，循环也不会执行该消息中的任何调用，而是逐个生成错误结果。原因是结构合法不代表模型把参数写全了。见[截断响应的处理](../../../../PhyAgentOS/agent/packages/agent/src/agent-loop.ts#L267)。普通工具错误可以作为结果回到模型；模型流本身以 `error` 或 `aborted` 结束时，这次底层运行直接结束。

### 6.5 工具调用并行策略

全局默认模式是 `parallel`。同一 assistant message 中的多个工具调用会：

1. 先逐个完成查找、参数准备和 before hook；
2. 对允许并行的工具同时执行；
3. 按实际完成顺序发出 `tool_execution_end`；
4. 按 assistant 原始调用顺序追加 toolResult messages。

如果全局模式是 `sequential`，或任一目标工具声明 `executionMode: "sequential"`，整批调用按顺序执行。

### 6.6 继续和结束

工具结果追加后，Agent loop 根据以下条件决定是否继续：

- 当前 turn 已产生工具结果，默认需要让模型读取结果；
- 有 steering message；
- `finishTurn` 返回 `continue`；
- 有 follow-up message；
- 整批结果均设置 `terminate: true` 时，跳过仅由这批结果触发的下一次请求；队列和 `finishTurn` 另行决定是否继续。

如果没有继续条件，发出：

```text
turn_end
agent_end
```

`agent_end` 只表示底层 loop 暂时没有更多事件。上层会话还可能执行自动重试、压缩或处理队列。

## 7. AgentTool：工具契约

类型位于：

```text
PhyAgentOS/agent/packages/agent/src/types.ts
```

工具定义包含：

```typescript
name
label
description
parameters
outputSchema?
prepareArguments?
execute(toolCallId, params, signal, onUpdate)
replay?: "never" | "safe"
executionMode?: "sequential" | "parallel"
```

工具返回：

```typescript
content
details
structuredContent?
usage?
isError?
terminate?
```

字段分工：

| 字段 | 用途 |
|---|---|
| `content` | 模型可见的文本或图像 |
| `details` | UI、日志或扩展使用的结构化详情 |
| `structuredContent` | 程序调用方使用的机器数据 |
| `isError` | 标记工具执行失败，但仍可把结果交回模型 |
| `usage` | 工具自身的使用量 |
| `terminate` | 请求当前工具批次后不再继续模型请求 |
| `replay` | 持久化意图存在但结果未知时的恢复策略 |
| `executionMode` | 工具是否允许和同批调用并行 |

`execute()` 接收 `AbortSignal`，还可以通过 `onUpdate` 推送部分结果。部分结果只用于运行中事件，不自动成为最终 toolResult。

这个契约把模型内容、程序数据和界面详情分开，工具不必把所有状态压成一个字符串。

## 8. AgentEvent：事件协议

底层事件位于 `agent/src/types.ts`，分为四组。

### Agent 生命周期

```text
agent_start
agent_end
```

### Turn 生命周期

```text
turn_start
turn_end
```

一个 turn 是一次 assistant 响应以及该响应产生的工具调用和结果。

### Message 生命周期

```text
message_start
message_update
message_end
```

### Tool 生命周期

```text
tool_execution_start
tool_execution_update
tool_execution_end
```

重要时序：

```text
agent_start
  └── turn_start
        ├── message_start / update / end
        ├── tool_execution_start / update / end
        ├── toolResult message_start / end
        └── turn_end
  └── agent_end
```

底层 [`Agent.processEvents()`](../../../../PhyAgentOS/agent/packages/agent/src/agent.ts#L575) 先更新内存状态，再依注册顺序等待 `Agent.subscribe()` 的监听器。会话层的 [`_handleAgentEvent()`](../../../../PhyAgentOS/agent/packages/coding-agent/src/core/agent-session.ts#L1168) 就是其中一个监听器：先通知扩展和公开订阅者，再在 `message_end` 分支追加记录。因此界面收到 `message_end` 意味着消息已定稿，不是磁盘写入回执；底层 `waitForIdle()` 则会等到 `agent_end` 的监听器也已返回。

`AgentSession` 在底层事件之上增加：

```text
agent_settled
entry_appended
queue_update
compaction_start
compaction_end
auto_retry_start
auto_retry_end
```

对于调用方来说，`agent_settled` 比 `agent_end` 更接近一次完整会话运行的结束。

## 9. 输入队列

Agent 有两条输入队列：

### Steering

当前 assistant turn 和工具执行结束后，在下一次模型请求前加入：

```text
当前 turn 结束
    ↓
steering message
    ↓
下一次模型请求
```

### Follow-up

底层循环本来可以退出时，先检查 follow-up 队列；取到消息就在同一 run 中进入新的 turn：

```text
当前工作自然收尾，尚未发出 agent_end
    ↓
follow-up message
    ↓
新的 turn
```

两条队列默认都按 `one-at-a-time` 取消息，也可以配置为 `all`。

调用方在会话正在运行时再次调用 `AgentSession.prompt()`，必须指定 `streamingBehavior`。底层 `Agent.prompt()` 不接收这个选项：已有 run 时它会拒绝第二次请求，调用方可改用 `Agent.steer()` 或 `Agent.followUp()`。Steering 在当前工具批次之后生效，不会取消正在执行的工具。

## 10. 模型与 Provider 层

模型代码位于：

```text
PhyAgentOS/agent/packages/ai/src/
```

### 10.1 Model

Model 描述具体模型及其能力：

```text
provider
id
api
contextWindow
maxTokens
reasoning
input modalities
cost
```

### 10.2 Provider

Provider 负责：

- 模型目录；
- API 协议；
- 认证和凭据解析；
- 请求参数转换；
- 流式输出；
- Provider 特有错误；
- Provider 特有 headers 和环境变量。

不同 Provider 可以共享 API 实现，但 Provider 仍然拥有自己的模型和认证规则。

### 10.3 ModelRuntime

`coding-agent/src/core/model-runtime.ts` 在 Provider 之上负责：

```text
Provider 注册
Model 查询
认证解析
virtual model 路由
请求 headers
streamSimple
completeSimple
```

模型请求链：

```text
AgentLoop
  ↓ streamFn
ModelRuntime.streamSimple()
  ↓ prepareRequest
Provider.streamSimple()
  ↓
AssistantMessageEventStream
```

Agent loop 不处理具体 HTTP 协议，只消费统一的流式模型事件。

## 11. ResourceLoader 和资源发现

资源代码位于：

```text
PhyAgentOS/agent/packages/coding-agent/src/core/resource-loader.ts
```

ResourceLoader 管理：

```text
Extensions
Skills
Prompt templates
Themes
Context files
System prompt
Append system prompt
```

默认 context 文件搜索：

```text
AGENTS.override.md
AGENTS.md
AGENTS.MD
CLAUDE.md
CLAUDE.MD
```

搜索范围包括 agentDir、当前 cwd 和祖先目录。资源 reload 会：

1. 重新加载 Settings；
2. 解析扩展及其依赖；
3. 加载 Extensions；
4. 加载 Skills；
5. 加载 Prompt templates；
6. 加载 Themes；
7. 加载 Context files；
8. 解析 System prompt；
9. 记录来源、冲突和诊断信息。

ResourceLoader 可通过选项关闭或覆盖资源：

```text
noExtensions
noSkills
noPromptTemplates
noThemes
noContextFiles
systemPrompt
appendSystemPrompt
extensionsOverride
skillsOverride
promptsOverride
themesOverride
agentsFilesOverride
```

因此，ResourceLoader 既是资源发现器，也是资源来源和诊断的集中管理对象。

## 12. 系统提示词

提示词代码位于：

```text
PhyAgentOS/agent/packages/coding-agent/src/core/system-prompt.ts
```

默认提示词的产品语义是编码助手，包含：

- 编码助手身份；
- 当前工作目录；
- 活动工具列表；
- 工具使用规则；
- Agent 自身的文档路径；
- 项目 context 文件；
- Skills；
- 用户追加提示词。

系统提示词以 sections 组织：

```text
preamble
tools
rules
docs
project_context
skills
cwd
custom sections
```

sections 会作为 system message 的结构化部分保存。后续工具集合或资源发生变化时，AgentSession 可以生成 section diff，而不是无条件重写整条历史提示词。

`AgentSession` 的默认系统提示词和默认工具属于编码助手产品层，不是 `agent` 包的通用模型—工具循环。

## 13. 默认工具和自定义工具

默认编码工具位于：

```text
PhyAgentOS/agent/packages/coding-agent/src/core/tools/
```

包括：

```text
read
bash
powershell
edit
write
grep
find
ls
```

`createAgentSession()` 默认只激活：

```text
read
bash
edit
write
```

完整工具会先注册，再根据 `tools`、`excludeTools`、settings 和 extension loadout 计算当前 active tools。工具注册和工具激活是两个阶段：

```text
注册工具
    ↓
得到可执行工具表
    ↓
选择 active tools
    ↓
向模型声明工具变化
```

自定义工具通过 `customTools` 加入 AgentSession。它们会和默认工具、扩展工具一起进入 coding-agent 的工具装配流程。

## 14. SessionManager：append-only session tree

Session 文件是 JSONL（每行一个 JSON 对象）。首行是会话头，记录版本、会话 ID 和工作目录。后续每个 entry 包含：

```text
id
parentId
timestamp
type
```

主要 entry 类型：

```text
message
thinking_level_change
model_change
usage
compaction
branch_summary
custom
custom_message
context_edit
label
session_info
```

### 14.1 当前 branch

当前 leaf 决定模型看到的路径：

```text
root → entry A → entry B → current leaf
```

分支不会删除旧内容，只会改变当前 leaf。恢复时，SessionManager 从 leaf 沿 parentId 向根回溯，再投影成模型上下文。

### 14.2 普通消息和自定义消息

`message` 会进入模型上下文。

`custom` 只保存扩展状态，不进入模型上下文。

`custom_message` 进入模型上下文，同时可以携带只供扩展使用的 `details`。

这使会话能够保存程序状态，而不必把所有状态都暴露给模型。

### 14.3 恢复

恢复步骤：

```text
读取 JSONL
    ↓
执行 session migration
    ↓
构建 entry index
    ↓
恢复 current leaf
    ↓
沿 parentId 取得 branch
    ↓
应用 compaction
    ↓
应用 context_edit
    ↓
生成 AgentMessage[]
```

新建持久化会话时，只有模型选择、推理等级等设置不会触发文件创建。第一条用户或助手消息出现时，[`_persist()`](../../../../PhyAgentOS/agent/packages/coding-agent/src/core/session-manager.ts#L1182) 才把头和已有条目一并写出，之后按条目追加。这就是为何第一次模型请求尚未回答，用户输入已经可以留下记录。仅修改 `Agent.state.messages` 不会改写分支；下次准备请求时，上层仍可从记录重建上下文。

## 15. 上下文投影和压缩

### 15.1 Context projection

上下文投影过程：

```text
FileEntry[]
    ↓
active branch
    ↓
compaction boundary
    ↓
context edits
    ↓
AgentMessage[]
    ↓
convertToLlm()
    ↓
Provider Message[]
```

只有模型相关 entry 会进入最终上下文；状态和标签 entry 不会被发送给模型。

### 15.2 Compaction

压缩不是直接删除旧消息，而是：

1. 计算当前 branch 的 projected tokens；
2. 按 `keepRecentTokens` 找到保留边界；
3. 尽量不切断一个完整 turn；
4. 提取旧消息；
5. 使用模型生成摘要；
6. 追加 `compaction` entry；
7. 记录 `firstKeptEntryId`、`tokensBefore`、usage 和文件操作摘要；
8. 恢复时用摘要加保留消息重建上下文。

如果压缩点落在一个未结束的 turn 中，系统会单独生成 turn-prefix summary，保证后面的工具调用和结果还能继续解释。

压缩的入口和触发条件包括：

- 接近上下文窗口阈值；
- Provider 返回 context overflow；
- 手动压缩；
- 恢复或继续前的检查。

## 16. AgentSession 的运行边界

`AgentSession` 会在一次 `prompt()` 前后执行很多不属于底层 Agent loop 的工作：

```text
prompt()
  ├── extension command
  ├── input hook
  ├── Skill command 展开
  ├── prompt template 展开
  ├── model/auth 检查
  ├── compaction
  ├── before_agent_start
  ├── system prompt 和 tool loadout
  ├── Agent.prompt()
  ├── retry
  ├── compaction recovery
  ├── queued input
  ├── agent_before_settle
  └── agent_settled
```

因此，底层 Agent loop 和产品级 Session 生命周期不是同一个概念。前者处理一次模型—工具运行，后者处理一次可以恢复、压缩、重试和接受输入队列的会话运行。

## 17. Retry、Abort 和 Idle

### 17.1 Retry

AgentSession 读取模型错误的 stop reason，决定是否自动重试。重试可能发生在：

- 可重试的 Provider 错误；
- 临时网络错误；
- Context overflow 处理；
- 压缩摘要请求失败。

`agent_end` 之后，AgentSession 仍可能开始下一次 retry。因此调用方如果只监听 `agent_end`，可能过早认为整次请求已经结束。

### 17.2 Abort

底层 abort 路径：

```text
AgentSession.abort()
    ↓
停止 retry / compaction / branch summary
    ↓
Agent.abort()
    ↓
AbortController.abort()
    ↓
streamFn 和 AgentTool 收到 AbortSignal
    ↓
等待 AgentSession idle
```

AbortSignal 只能传达到实现它的模型请求和工具。调用方应区分：

```text
本地 Agent loop 已停止
工具 promise 已返回
外部副作用已停止
```

Agent 本身不能替外部系统证明一个已发出的副作用已经完成或停止。

### 17.3 Settled

事件含义如下：

| 状态 | 含义 |
|---|---|
| `agent_end` | 当前底层 loop 没有更多事件 |
| `waitForIdle()` | Agent 及其 awaited listeners 已完成 |
| `agent_settled` | Session 已完成自动继续、重试和 settle boundary 处理 |
| `isIdle` | AgentSession 当前没有运行、压缩或待处理操作 |

## 18. CLI、SDK 和 I/O 模式

AgentSession 是不同 I/O 模式共享的核心：

```text
AgentSession
    ├── Interactive mode
    ├── Print mode
    ├── JSON event mode
    └── RPC mode
```

模式层负责：

- 读取用户输入；
- 将 AgentSession 事件渲染成终端、JSON 或 RPC 消息；
- 提供交互式命令；
- 处理 UI 级中断。

SDK 则直接暴露：

```text
createAgentSession()
session.prompt()
session.subscribe()
session.abort()
session.dispose()
```

`AgentSession` 不要求调用方使用交互式终端。调用方可以使用内存 SessionManager、自定义 ResourceLoader、自定义 ModelRuntime 和自定义工具。

## 19. 通用 Agent 内核与产品层边界

从源码职责看，可以分成两组。

### 19.1 通用 Agent 内核

主要位于 `packages/agent` 和 `packages/ai`：

- Provider 无关的模型流接口；
- AgentMessage；
- AgentTool；
- 工具参数验证；
- 模型—工具循环；
- sequential / parallel 工具执行；
- AgentEvent；
- steering / follow-up queue；
- AbortSignal；
- 模型流事件转换；
- Agent 内存状态。

### 19.2 编码助手产品层

主要位于 `packages/coding-agent`：

- 编码助手默认系统提示词；
- `read`、`bash`、`edit`、`write` 等默认工具；
- 项目 context 文件发现；
- Skill、Prompt template、Theme 和 Extension 发现；
- coding-agent 设置和模型管理；
- JSONL session tree；
- branch、compaction 和 context edit；
- 自动重试；
- Interactive、Print、RPC 模式；
- coding-agent 专用文档和资源路径。

这两组代码在当前源码中通过 `AgentSession` 连接，但职责并不相同。不能把整个 `coding-agent` 目录视为通用 Agent 内核，也不能把底层 `agent` 包误认为完整的对话产品。

## 20. 代码阅读地图

沿示例阅读，可从 [SDK 装配](../../../../PhyAgentOS/agent/packages/coding-agent/src/core/sdk.ts#L191) 进入 [会话输入处理](../../../../PhyAgentOS/agent/packages/coding-agent/src/core/agent-session.ts#L2177)，再看 [模型与工具循环](../../../../PhyAgentOS/agent/packages/agent/src/agent-loop.ts#L172) 如何调用 [模型流接口](../../../../PhyAgentOS/agent/packages/coding-agent/src/core/model-runtime.ts#L749)。跨进程追问则从 [消息追加](../../../../PhyAgentOS/agent/packages/coding-agent/src/core/session-manager.ts#L1224) 和 [分支上下文重建](../../../../PhyAgentOS/agent/packages/coding-agent/src/core/session-manager.ts#L546) 两处对照阅读。

| 要回答的问题 | 阅读入口 |
|---|---|
| Agent 如何保存内存状态 | `PhyAgentOS/agent/packages/agent/src/agent.ts` |
| 模型和工具如何循环 | `PhyAgentOS/agent/packages/agent/src/agent-loop.ts` |
| 工具参数和结果如何定义 | `PhyAgentOS/agent/packages/agent/src/types.ts` |
| Agent 事件有哪些 | `PhyAgentOS/agent/packages/agent/src/types.ts` |
| 会话如何创建 | `PhyAgentOS/agent/packages/coding-agent/src/core/sdk.ts` |
| Session 如何持久化 | `PhyAgentOS/agent/packages/coding-agent/src/core/session-manager.ts` |
| Session 如何处理输入和生命周期 | `PhyAgentOS/agent/packages/coding-agent/src/core/agent-session.ts` |
| 资源如何发现 | `PhyAgentOS/agent/packages/coding-agent/src/core/resource-loader.ts` |
| 系统提示词如何构造 | `PhyAgentOS/agent/packages/coding-agent/src/core/system-prompt.ts` |
| 默认工具如何创建 | `PhyAgentOS/agent/packages/coding-agent/src/core/tools/index.ts` |
| 上下文如何压缩 | `PhyAgentOS/agent/packages/coding-agent/src/core/compaction/compaction.ts` |
| Provider 如何发送请求 | `PhyAgentOS/agent/packages/coding-agent/src/core/model-runtime.ts` |
| SDK 如何使用会话 | `PhyAgentOS/agent/packages/coding-agent/docs/sdk.md` |

## 21. 结论

当前源码中的 Agent 由多个职责层组成：

```text
Model Provider
    ↓
Agent loop
    ↓
Agent state and events
    ↓
AgentSession
    ↓
Session persistence, resources, tools, compression and I/O modes
```

核心执行事实是：

1. `Agent` 负责内存状态和模型—工具循环；
2. `AgentSession` 负责完整对话生命周期；
3. `SessionManager` 负责 append-only branch 和恢复上下文；
4. `ResourceLoader` 负责项目资源、Skill、Extension 和提示词来源；
5. `ModelRuntime` 负责 Provider、认证、模型路由和流式请求；
6. `AgentTool` 负责参数、执行、结构化结果、更新和取消信号；
7. `AgentEvent` 负责模型、工具和会话运行过程的可观察事件；
8. `agent_settled` 才是产品级会话运行完成的更准确边界；
9. Agent 的本地 abort 不等于外部副作用已经停止；
10. 默认的编码工具、编码提示词和编码资源属于产品层，而不是通用 Agent 内核。

因此，阅读和拆解源码时，不能只围绕 `createAgentSession()` 这一入口理解全部系统，也不能把默认编码产品层误认为通用 Agent 能力。必须同时沿着 `Agent`、`AgentSession`、`SessionManager`、`ResourceLoader` 和 `ModelRuntime` 五条路径阅读，才能看清一次请求的控制流、状态流和持久化流。
