# node9 WES 门户手动测试

## 1. 访问地址

在能够访问 node9 内网地址的电脑上打开：

```text
http://192.168.3.109:29080
```

测试管理员账号默认是：

```text
用户名：admin
密码：Demo123456!
```

如果密码已经修改，以修改后的密码为准。

## 2. 查看已经完成的微型 WES 测试

1. 登录后进入“工作台”。
2. 点击项目 `TINY-WES-TEST-20260728-124407`。
3. 项目状态应为“分析员审核”。
4. 在任务区域打开“查看日志”，检查正常样本、肿瘤样本和配对分析日志。
5. 打开报告页面，检查突变表、报告数据和交付文件。
6. FASTQ 只显示文件名、大小和服务器路径，不能在线打开或下载。
7. 管理员和分析员可以查看或下载报告、TSV、配置和小 BAM。

主页此时显示“总项目数 1、待处理 1”是正常的。“待处理”包括等待分析员审核的项目。

## 3. 在网页创建真实配对项目

进入“项目管理”，点击“新建项目”，填写：

```text
项目编号：必须唯一，例如 CASE-20260728-001
项目名称：用于页面展示
患者姓名：允许中文
患者编号：建议使用院内唯一编号
正常样本编号：例如 SH05678
正常样本路径：node9 上包含 R1/R2 FASTQ 的目录
肿瘤样本编号：例如 SH05677
肿瘤样本路径：node9 上包含 R1/R2 FASTQ 的目录
```

注意：

- 网页只保存 node9 本地路径，不上传 FASTQ。
- 路径必须位于 `/PUBLIC/gomics/guofenghua/` 下。
- 每个 FASTQ 目录应有一对可识别的 `R1` 和 `R2` 文件。
- 一个正常样本可以关联多个肿瘤样本。

## 4. 配置和提交

1. 打开刚创建的项目。
2. 选择在线节点 `node9-wes-executor`。
3. 正式 WES 选择参考配置 `grch38_wes`。
4. 微型三基因测试选择 `grch38_demo_targets`。
5. 设置线程数、最低肿瘤 AF 和最低 TLOD。
6. 按需要勾选 BQSR、HLA 分型、HLA 结合预测、新抗原、CNV、MSI 和 SV。
7. 点击“提交分析”。
8. 使用管理员或审核员账号点击“批准运行”。

只有批准后的任务才会被 node9 执行器领取。

## 5. 查看实时日志

进入“任务中心”，找到对应项目：

1. 点击日志按钮进入实时日志页。
2. 页面会持续读取 Django 中保存的日志片段。
3. 正常流程依次显示正常样本、肿瘤样本和 somatic 配对分析。
4. 不同阶段会重复出现步骤编号，这是三个分析角色各自的步骤，并非重复计算同一个样本。
5. 任务结束后状态应进入“分析员审核”；失败时会显示失败步骤和错误尾部。

## 6. 暂停、继续和重跑

- “暂停”会在当前步骤边界停止，避免破坏正在写入的 BAM 或 VCF。
- “继续”会从保存的 `normal:步骤`、`tumor:步骤` 或 `somatic:步骤` 检查点恢复。
- “重跑”会创建新 revision，保留旧任务审计记录。
- “取消”用于终止不再需要的任务。
- “归档”只隐藏历史任务，不删除原始数据。

## 7. 结果检查

计算完成后至少检查：

```text
任务状态：analyst_review
运行日志：无 ERROR
FASTQ：仅元数据
配置快照：normal、tumor、somatic 各一份
报告数据：report.json
突变表：report_variants.tsv
交付清单：manifest.json
PDF：正式报告启用时生成
小 BAM/BAI：存在最终报告突变时生成
```

微型数据的真值文件位于：

```text
/PUBLIC/gomics/guofenghua/project/wes_portal_testdata/tiny_tn/demo_truth_mutations.tsv
```

测试目标 BED 位于：

```text
/PUBLIC/gomics/guofenghua/project/wes_portal_testdata/tiny_tn/demo_targets.tp53_brca1_her2.bed
```

## 8. 服务维护

```bash
/PUBLIC/gomics/guofenghua/project/wes_portal/scripts/node9_portal_service.sh status
/PUBLIC/gomics/guofenghua/project/wes_portal/scripts/node9_portal_service.sh restart
tail -f /PUBLIC/gomics/guofenghua/project/wes_portal/.runtime/backend.log
tail -f /PUBLIC/gomics/guofenghua/project/wes_portal/.runtime/agent.log
```

服务会自动选择 node9 已安装的 UTF-8 locale。若系统没有指定的 UTF-8 locale，则安全回退到 `C`，不需要 root。

如果手工执行 SSH 时看到：

```text
bash: warning: setlocale: LC_ALL: cannot change locale (C.UTF-8)
```

说明客户端把 node9 不存在的 `C.UTF-8` 传给了服务器。可以这样启动 SSH：

```bash
env LANG=C LC_ALL=C LC_CTYPE=C \
  ssh guofenghua@192.168.3.109
```

这只影响当前 SSH 会话，不修改系统配置，也不需要 root。项目自带的部署和桥接脚本已经自动采用这一设置。
