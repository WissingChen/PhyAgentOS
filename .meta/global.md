---
meta_version: 2
---

# 项目索引

元目录存放设计、实现说明、归档、正式报告和外部资料。

## 项目约定与人工计划
- [项目约定](../AGENTS.md)
- [人工计划](TODO.md)

## 模块
- `PhyAgentOS/agent/`：导入的 pi 源码，来源见 [UPSTREAM.md](../PhyAgentOS/agent/UPSTREAM.md)
- `PhyAgentOS/cli/`：`paos` 命令行入口
- `PhyAgentOS/config/`：Resource Registry 地址，以及 Skill、Node、缓存、运行状态和日志的存放位置
- `PhyAgentOS/forge/`：Forge Gateway Tool API 客户端
- `PhyAgentOS/skill_runtime/`：Skill 与 Node 的下载、校验、安装，以及运行时启停
- `PhyAgentOS/utils/`：Python 通用辅助函数

## 文档目录
- `proposal/`：设计
- `project/`：实现说明
- `archive/`：已结束的方向
- `reports/`：正式报告
- `knowledge/`：外部资料
