# 高美 WES 本地分析与报告门户

该目录是独立的 Django Web 服务。它通过 JSON API 与前端和 Linux WES Agent 通信，
不会直接读取 FASTQ 或完整 BAM。

## 本地启动

```bash
cd web
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
python manage.py migrate
python manage.py seed_demo
python manage.py runserver 127.0.0.1:8000
```

打开 `http://127.0.0.1:8000`。演示账号为 `admin`、`analyst`、`reviewer`、`client`，
密码均为 `Demo123456!`。演示密码只能用于本地。

## 权限和状态

- `analyst`：创建项目、配置参数、提交任务、执行分析员审核。
- `reviewer`：批准分析任务。
- `admin`：系统管理、管理员审核和正式发布。
- `client`：仅查看被授权且未过期的项目和PDF报告。
- 项目和结果没有删除 API；重跑生成新的内部 revision，页面默认展示最新版本。
- 客户项目授权默认30天；PDF/BAM实际读取地址默认10分钟失效。

## Linux Agent

```bash
python3 -m venv /opt/wes-agent-env
/opt/wes-agent-env/bin/pip install -r agent/requirements.txt
sudo install -d -m 0750 /etc/gaomei-wes
sudo cp agent/config.example.json /etc/gaomei-wes/agent.json
```

服务端先设置一次性注册密钥 `WES_AGENT_BOOTSTRAP_TOKEN`，随后在 Linux 节点注册：

```bash
/opt/wes-agent-env/bin/python agent/wes_agent.py \
  --config /etc/gaomei-wes/agent.json \
  --register --bootstrap-token 'replace-with-a-long-random-value'
```

注册后令牌写入 `agent_token_file` 并设置为 `0600`。随后可以安装
`agent/gaomei-wes-agent.service`，由 systemd 自动启动。

Agent 只执行仓库内固定动作：读取审核后的配对样本、选择本地参考profile、创建项目、
运行 `run_pipeline.sh all`、生成交付物并上传。云端不能下发任意 Shell 命令，
本地路径也必须位于 `allowed_data_roots`。

## 当前存储实现

开发环境使用 Django `MEDIA_ROOT` 保存报告文件，并由短效签名 URL 提供带 Range 的读取。
腾讯云部署时将文件存储替换为私有 COS，API契约和前端保持不变。

## 生产环境要求

- 设置随机 `WES_WEB_SECRET_KEY`，关闭 `WES_WEB_DEBUG`。
- 配置 `WES_WEB_ALLOWED_HOSTS` 和 `WES_WEB_CSRF_TRUSTED_ORIGINS`。
- 使用 Nginx + Gunicorn，不使用 `runserver`。
- 数据库切换到 MySQL 后安装匹配的 Django MySQL driver。
- HTTPS只开放443；数据库不对公网开放。
- 前端 CDN 依赖在正式内网部署前下载并固定到本地静态目录。
- 运行 `python manage.py check --deploy`。

