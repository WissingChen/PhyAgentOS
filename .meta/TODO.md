# TODO
我们的任务是重构PhyAgentOS的agent侧,我需要基于Pi Agent进行改造.最关键的是不是简单粗暴地将Pi替换agent,那这样和原生pi agent + forge 插件没什么区别.因此需要将pi agent拆开,按照我们的框架进行整合.

> 分为3个阶段

## S01 Pi + 插件 (已在外部repo完成)

## S02 Pi拆分并替换OS的agent

- [x] M01 清理nanobot的内容
- [x] M02 撰写现有1.2.0版本PhyAgentOS的框架方案
- [x] M03 深度撰写Pi agent的框架说明与代码说明
- [x] M04 构建Pi整合的proposal,尤其是保持其开发潜力
- [ ] M05 实现重构,让它可以跑通全流程
- [ ] M06 性能测试

## S03 整合OS自有的创新内容



