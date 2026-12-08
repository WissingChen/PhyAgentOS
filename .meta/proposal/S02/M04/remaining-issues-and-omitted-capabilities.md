# M04 补充：内置 Agent 的遗留问题与最小实现取舍

**截至 2026-12-08，PAOS 可以脱离原 pi 工作区运行对话、恢复历史并调用只读 Forge Query。仍需优先处理的是模型请求沿用 pi 身份；删除来源记录或继续删执行代码都解决不了这个问题。** 本文记录 M05 工作树相对于 [M04 整合方案](integration-proposal.md) 的差距，供后续决定改什么、何时改。文中的恢复条件是建议，不代表已排期。

## 1. 删掉的是什么，现有证据支持什么

`PhyAgentOS/agent/` 原先是整个上游仓库的快照，包括独立应用、编码助手、工具、测试和发行脚本。旧路径下的 4,846 个跟踪文件已移除；这个数字按旧路径统计，**不等于丢失 4,846 个功能**。实际运行的是 [Core 中提取的 Agent 循环](../../../../PhyAgentOS/agent_core/vendor/pi-agent-core/src/agent-loop.ts) 和 [Model 中的 Provider 适配](../../../../PhyAgentOS/agent_model/src/runtime.ts)。Python Host 管历史和可见工具，[Forge 适配器](../../../../PhyAgentOS/forge/agent_tools.py) 通过已有 Gateway 客户端执行查询。

| 验证条件 | 已确认的行为 | 不能由此推出的结论 |
|---|---|---|
| 删除旧目录后，从无 `node_modules`、无 `dist` 的源码副本构建 | 从源码分发包构建 wheel；安装后在仓库外两次启动 `paos agent`，同一会话保留两轮输入和回答。TypeScript 16 项通过；Python 166 项通过、2 项视频测试因缺少 ffmpeg/ffprobe 跳过 | 这两轮使用测试模型；未测外部模型的回答质量、选工具能力或生产负载 |
| 裁剪前的真实仿真验收 | 官方 `robot-control-sim` 的 `sim.get_robot_info` 返回 `piper`、`dof=7`；重开对话后发给本地可控模型的上下文含原结果，无需重新查询 | 删除旧目录后的回归使用[本地 Gateway 测试服务](../../../../tests/test_agent_e2e.py)，未在那次回归重新启动官方仿真；两次验收不能算作同一次真实端到端测试 |

## 2. 哪些 pi 痕迹该保留，哪些会影响使用者

| 位置 | 当前影响 | 建议处理及验证方式 |
|---|---|---|
| `agent_core/vendor/pi-agent-core` 和 `agent_model/vendor/{pi-ai,pi-schema,pi-telemetry}` | 目录、`UPSTREAM.md`、`LICENSE`、第三方声明标明源码来源及本地改动。执行路径复用其中的代码，不需要安装 pi CLI | **保留。** 更新源码时核对[来源与版本](../../../../PhyAgentOS/agent_model/vendor/pi-ai/UPSTREAM.md)；构建 wheel 时检查 worker、上游许可证和 `THIRD_PARTY_NOTICES.txt` 一同分发 |
| 发给模型服务的客户端身份 | [Core 装配](../../../../PhyAgentOS/agent_core/src/loop.ts)创建 `Agent` 时没有指定 PAOS 身份；底层循环合并默认 `PI_ATTRIBUTION`。[身份实现](../../../../PhyAgentOS/agent_model/vendor/pi-ai/src/utils/identity.ts)默认生成 `User-Agent: pi/<版本> …`。对 OpenRouter 目标还会生成 `HTTP-Referer: https://pi.dev` 和 `X-OpenRouter-Title: pi`；NVIDIA、OpenCode 目标也有各自的归属头。这里描述的是代码默认行为，不是线上抓包结果 | **优先修正。** 在 PAOS 装配处显式指定自己的客户端标识；产品 URL 未确定前可关闭可选归属头。用本地请求记录分别覆盖普通兼容端点与匹配 OpenRouter 的分支，断言实际发出的头，同时保留许可证 |
| 缓存环境变量 `PI_CACHE_RETENTION` | [OpenAI-compatible 实现](../../../../PhyAgentOS/agent_model/vendor/pi-ai/src/api/openai-completions.ts)在未显式指定缓存策略时读取此变量；值为 `long` 会选长保留策略。运行同一条 PAOS 命令，继承的环境可能改变请求行为 | 由 `agent_model` 明确指定默认策略。若开放 PAOS 配置，应验证显式值、缺省值和只设置旧变量时的优先级 |
| 观测指标与版本名 | [指标定义](../../../../PhyAgentOS/agent_model/vendor/pi-ai/src/telemetry.ts)仍使用 `pi.ai.request`、`pi.ai.tokens` 等名字；`PI_AI_VERSION` 是上游库版本。定义指标不意味着默认向外发送数据 | 上游版本继续用于溯源；若 PAOS 发布指标接口，在导出时区分产品名和依赖版本。以实际导出的指标及其消费者验证，不为改名破坏旧数据 |
| 历史文档里的 `PhyAgentOS/agent/packages/...` | [M03 源码讲解](../M03/agent-framework.md)指向导入时的文件；其中旧路径在当前工作树已不能直接打开 | 阅读历史实现时使用下方快照命令；阅读当前实现使用 `agent_core/` 和 `agent_model/`。后续修订文档时可将历史链接固定到提交，而不恢复旧工作区 |

## 3. 主动裁剪的上游能力

这里的历史路径均相对于 `a40d862:PhyAgentOS/agent/`。按需取回某项能力时，先找它原来负责哪件事，再决定交给哪个 PAOS 模块。

| 裁剪项与历史入口 | 今天的差别 | 何时值得取回 |
|---|---|---|
| 编码助手 CLI、默认提示词、文件和 Shell 工具（`packages/coding-agent/src/core/tools/`）；原版终端界面（`packages/tui/`） | `paos agent` 使用 PAOS 的终端输入与流式输出，不会默认读写工程文件或运行命令 | 需要具体文件能力时，由 Host 声明权限和工具范围；需要更丰富的终端展示时，只复用渲染组件 |
| 项目资源自动发现、扩展、提示模板、MCP 和脚本执行（`resource-loader.ts`、`extensions/` 位于 `packages/coding-agent/src/core/`；另见 `packages/mcp/`、`packages/codemode/`） | 工作目录里的上游配置不会自动向对话注册扩展或工具。PAOS 的 Skill 安装与启停仍由 `skill_runtime/` 提供 | 确定资源来源、授权主体和工具可见性后，由 Host 选择性加载；Forge 继续只有一个实现 |
| 会话树、分支、压缩、会话级重试（`packages/coding-agent/src/core/{session-manager.ts,agent-session.ts,compaction/}`） | Host 可以保存和恢复线性历史；长对话没有等价的自动摘要、分支切换和会话重试策略 | 先用长对话复现上下文超限或确立分支需求；验收摘要后追问、工具调用与结果配对、重启一致性，再考虑迁入 Host |
| 完整模型目录、其他厂商原生协议、OAuth、多模态及推理内容（`packages/ai/`） | 目前有 OpenAI-compatible 文本与工具调用，以及测试用 `fake`。没有完整模型目录和所有原生 Provider；现有历史协议也不保存 `thinking` 内容 | 按一个具体模型扩展 `agent_model`，验证鉴权、流、错误和工具结果。若目标模型要求回传额外上下文字段，须同步验证会话恢复 |
| 独立应用、持久任务运行时、评测和发行工作区（`apps/`、`packages/{chord,durable,evals}/` 等） | 不再分发上游应用，不再以整个 monorepo 的构建和全量测试作为 PAOS 构建前提。保留的是当前 PAOS 调用路径的测试，并非上游完整覆盖 | 有具体产品需求时单独评估依赖与测试；排查上游回归可从完整快照运行相关用例 |

## 4. PAOS 仍待补齐的能力

这些缺口分别来自 [M04 的目标](integration-proposal.md) 和 [v1.2.0 的领域行为](../M02/framework.md)。例如，用户说“取消动作”需要 Forge 知道远端执行状态，恢复一个终端界面不能解决这个问题。

| 能力 | 当前边界及影响 | 前置条件或验收方式 |
|---|---|---|
| Forge 工具选择和上下文 | [Host 工具策略](../../../../PhyAgentOS/agent_host/tool_policy.py)把对话绑定到一个 Runtime 实例，最多开放一个 Query。CLI 默认按发现顺序选择；不能把“第一个 Query”当作多个 Skill 通用的授权策略。当前上下文也不等于已装配完整的 Skill 工作流和任务状态 | 多工具开放前明确允许的工具 ID、参数和可见上下文；验证实例切换时拒绝旧调用，不把历史查询值当作当前状态 |
| Action、Forge Session、AgentTask 及远端恢复 | [Gateway 客户端](../../../../PhyAgentOS/forge/tool_client.py)已有提交、状态、结果和取消接口；M05 未将 Action/Session 暴露给模型。Host 重启会保留已记录的 Query 结果，为缺失结果标记错误；没有凭聊天历史重发物理动作的依据 | 沿 v1.2.0 的 `PhyAgentOS/forge/{task.py,binding.py,reconciliation.py,interaction/}` 恢复归属与持久记录，覆盖已受理未完成、响应丢失、取消请求与远端确实停止四种情况 |
| 运行中的输入、中断和续答 | 上游 Core 的队列和本地中断仍在；当前终端按轮等待回复。恢复历史后能继续追问，不等于 worker 在查询后退出时可自动补完原回答 | 需要交互式打断时，经 Host 提供按 run 定位的操作；对“已存工具结果但未回答”单独测试从该结果续答、不重复查询 |
| Web、消息渠道、后台触发 | 当前交互入口是 CLI/TUI；没有同等的 Web 服务、渠道身份映射、定时任务和心跳。可参考 v1.2.0 的 `PhyAgentOS/{channels,cron,heartbeat}/` | 新入口应复用同一 Host；验收同一身份的会话恢复、不同身份的访问隔离和一致的工具权限 |
| 任务验证、经验积累和演化 | Query 成功仅证明读到了 Gateway 的结果，不构成任务判定，也不会自动产生可复用经验。旧实现见 `PhyAgentOS/verification/`、`PhyAgentOS/agent/experience/`（v1.2.0） | 有可归属的任务、目标与执行证据后，先恢复验证判定，再以已验证任务为输入恢复经验记录 |
| 性能与部署 | wheel 包含 worker 和声明文件，运行 Agent 仍需 Node.js；从源码打包前需[构建 worker](../../../../PhyAgentOS/agent_core/README.md)。当前构建、恢复测试未给出性能基线 | 按 M06 分别测冷启动、复用进程的首段文本延迟、一次 Query 往返、恢复历史的字节数和内存，再决定优化哪一端 |

**处理顺序建议：**对外发布前先验证请求身份并明确缓存配置；对外发布指标时再定指标名。开放物理操作前必须先补任务绑定与远端恢复。其余裁剪项按具体需求选择：整套上游编码助手不是重构的待恢复目标。

## 查阅原实现

以下命令在 `PhyAgentOS-pi` 仓库根目录运行，仅读取历史，不切换工作树。第一条查上游能力，第二条查旧版 PAOS 领域能力；两者不是同一份基线。

```bash
git show a40d862:PhyAgentOS/agent/packages/coding-agent/src/core/session-manager.ts
git show 35d9c6d:PhyAgentOS/forge/reconciliation.py
```
