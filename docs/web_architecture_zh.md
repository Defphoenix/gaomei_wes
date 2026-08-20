# WES 本地计算与云端报告平台设计 V0.1

## 已确认边界

- Linux节点执行配对肿瘤-正常 WES；支持一个正常样本对应多个肿瘤样本。
- FASTQ、完整 BAM、参考数据和中间结果不离开本地。
- 云端保存结构化报告、中文PDF、最终报告突变表和报告位点小BAM。
- 每个配对上传 tumor 与 normal 两个合并小BAM，默认覆盖报告位点上下游各500 bp。
- 客户不能下载小BAM，但可在登录后的 IGV.js 页面查看。
- 分析任务先由分析员提交，再由审核员或管理员批准，Linux Agent 才能领取。
- 报告经过分析员审核和管理员审核后发布。

## 组件

```mermaid
flowchart LR
    UI[前后端分离网站] --> API[Django API]
    API --> DB[(SQLite开发 / MySQL生产)]
    API --> STORE[本地保护存储 / 私有COS]
    AGENT[Linux WES Agent] -->|主动HTTPS轮询| API
    AGENT --> PIPE[gaomei_wes pipeline]
    PIPE --> LOCAL[本地完整结果]
    AGENT -->|JSON PDF TSV mini-BAM| STORE
    UI -->|短效签名URL + Range| STORE
```

## 关键数据对象

- `Patient`：患者姓名、患者编号和扩展信息。
- `Project`：业务项目、当前revision、审核和发布状态。
- `Sample`：样本编号、normal/tumor角色、本地路径和上样时间。
- `AnalysisJob`：审核参数、运行进度、节点、错误和状态。
- `Variant`：最终报告突变及其配对样本、HGVS、深度、AF和TLOD。
- `Artifact`：PDF、JSON、TSV、小BAM/BAI和日志摘要。
- `ComputeNode`：Linux节点、能力、磁盘、负载和最后心跳。
- `ProjectAccess`：客户与项目授权，默认30天。
- `AuditLog`：登录、创建、提交、批准、查看、下载、审核和发布。

## 分析和发布时序

1. 分析员录入患者、normal和一个或多个tumor样本。
2. 分析员选择固定参考profile并调整允许的参数。
3. 审核员批准任务，状态变为 `queued`。
4. Linux Agent 主动领取任务并建立本地revision目录。
5. 每个tumor与normal分别运行一套paired somatic分析。
6. 流水线输出最终报告突变表、`report.json`、待审核PDF和小BAM。
7. Agent上传交付物，项目进入分析员审核。
8. 分析员通过后进入管理员审核；管理员通过后发布。
9. 客户只能查看被授权项目；所有查看和下载写入审计日志。

## 小BAM和IGV

- 位点来源必须是最终报告表，不包含中间过滤失败记录。
- `scripts/extract_igv_bams.sh` 合并全部报告位点，分别输出每个样本的 BAM/BAI。
- 每条云端Variant记录保存 `pair_id`、`tumor_sample` 和 `normal_sample`。
- 点击突变行时，前端为对应两个BAM获取10分钟签名URL并建立两个 IGV.js 视图。
- 数据接口支持 HTTP Range；生产 COS 需要配置同源或严格的 CORS。

## 第一版已实现

- Django模型、SQLite开发数据库、MySQL配置入口。
- 登录、患者/项目搜索、项目隔离、30天客户授权模型。
- 多肿瘤配对录入、参数提交、批准、取消和两级报告审核。
- Agent注册、心跳、任务领取、白名单路径和白名单参数。
- 运行进度、计算节点和审计API。
- 最终交付JSON、TSV、待审核中文PDF、小BAM/BAI。
- Bootstrap/GSAP工作台、ECharts概览、双IGV.js证据页。
- 短效签名文件地址和HTTP Range响应。

## 下一阶段

- 与外部UI项目合并并确定API版本策略。
- 私有COS存储、分片上传和生命周期规则。
- MySQL生产迁移、备份和恢复演练。
- 企业微信、邮件或短信通知。
- 分析员确认最终突变后触发小BAM/PDF二次签发。
- 最终PDF回写审核人、电子签名和发布编号。
- 本地静态依赖镜像，消除Bootstrap/GSAP/IGV CDN依赖。
- Nginx、Gunicorn、HTTPS、安全组和监控正式部署。

