# node9 与腾讯云安全桥接

WES 分析节点通过出站 HTTPS 主动连接腾讯云。腾讯云不能直接读取 node9 的
FASTQ、完整 BAM、参考数据库或任意本地路径。首版桥接仅传输结构化报告 JSON；
小 BAM、PDF 和任务调度将在独立的受控接口中逐步启用。

## 手工烟测

```bash
python3 scripts/cloud_bridge.py register \
  --server https://gomics.icu \
  --token-file /PUBLIC/gomics/guofenghua/project/wes_bridge/cloud.token

python3 scripts/cloud_bridge.py heartbeat \
  --server https://gomics.icu \
  --token-file /PUBLIC/gomics/guofenghua/project/wes_bridge/cloud.token

python3 scripts/cloud_bridge.py upload-report \
  --server https://gomics.icu \
  --token-file /PUBLIC/gomics/guofenghua/project/wes_bridge/cloud.token \
  --patient-username PATIENT_USERNAME \
  --upload-id PROJECT_CODE-RUN_ID \
  --report-json /path/to/PAIR.report.json
```

云端导入后状态固定为 `review`。分析员和管理员审核发布后，患者才能看到。
相同 `upload-id` 和相同内容可安全重试；相同 ID 配不同内容会被拒绝。

令牌通过 `X-Gaomei-Bridge-Token` 专用请求头发送。令牌文件必须执行
`chmod 600`，不得提交到 Git、写入普通配置或打印到日志。云端只保存去除
行尾后的令牌文本 SHA256，不保留原始令牌。

## 云端任务 worker

第二阶段仅启用 `smoke` 白名单任务，云端不能发送任意Shell命令。node9启动：

```bash
bash scripts/cloud_job_worker_service.sh start
bash scripts/cloud_job_worker_service.sh status
tail -f /PUBLIC/gomics/guofenghua/project/wes_bridge/runtime/cloud_job_worker.log
```

内部账号可访问 `https://gomics.icu/cloud-jobs` 创建任务并查看实时日志。
