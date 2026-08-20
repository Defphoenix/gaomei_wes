# node9一体化WES门户

## 架构

node9运行Django、React静态页面、WES计算节点执行器和既有WES流水线。
本机只使用浏览器访问：

```text
http://192.168.3.109:29080
```

原始FASTQ和完整BAM保留在node9。FASTQ在网页中只显示文件名、大小、
服务器路径和校验值，不提供查看或下载。

## 权限

| 角色 | 在线查看 | 下载非FASTQ交付文件 | FASTQ |
|---|---|---|---|
| 管理员/分析员/审核员 | 允许 | 允许 | 仅元数据 |
| 外部客户 | 允许授权项目 | 禁止 | 仅元数据 |

## 部署或升级

在Mac执行：

```bash
cd /Users/mac/Documents/wes/test_run_workspace
bash scripts/deploy_node9_portal.sh
```

脚本在本机构建React，在node9创建独立门户环境，并同步门户代码。它不会覆盖：

```text
/PUBLIC/gomics/guofenghua/project/wes_pipeline
/PUBLIC/gomics/guofenghua/project/project_01_wespipline/pipline/reference_data
/PUBLIC/gomics/guofenghua/envs/wes
```

## 部署后自检

在Mac执行一次完整的网页/API/执行器连通测试：

```bash
cd /Users/mac/Documents/wes/test_run_workspace
python3 scripts/smoke_test_node9_portal.py \
  --url http://192.168.3.109:29080
```

测试会在node9生成100对模拟reads，并验证：

1. `node9-wes-executor`在线且只领取指定给它的任务。
2. FASTQ在node9任务目录存在，但门户只登记元数据。
3. JSON、TSV和日志可以由内部账号查看与下载。
4. 外部客户可在线查看授权项目结果，但下载请求返回HTTP 403。

FASTQ smoke输出保存在：

```text
/PUBLIC/gomics/guofenghua/project/wes_web_jobs/<project-code>/r1/fastq_smoke
```

## node9启停

```bash
cd /PUBLIC/gomics/guofenghua/project/wes_portal

bash scripts/node9_portal_service.sh status
bash scripts/node9_portal_service.sh start
bash scripts/node9_portal_service.sh stop
bash scripts/node9_portal_service.sh restart
```

## 当前测试账号

```text
admin / Demo123456!
analyst / Demo123456!
reviewer / Demo123456!
client / Demo123456!
```

这些是内网测试账号，正式上线前必须更换密码并关闭DEBUG。

## 当前部署目录

```text
门户代码  /PUBLIC/gomics/guofenghua/project/wes_portal
门户环境  /PUBLIC/gomics/guofenghua/envs/wes/wes_portal_env
门户文件  /PUBLIC/gomics/guofenghua/project/wes_portal/data/media
任务结果  /PUBLIC/gomics/guofenghua/project/wes_web_jobs
稳定流程  /PUBLIC/gomics/guofenghua/project/wes_pipeline
参考数据  /PUBLIC/gomics/guofenghua/project/project_01_wespipline/pipline/reference_data
```
