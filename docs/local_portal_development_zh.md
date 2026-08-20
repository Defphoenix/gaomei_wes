# 高美 WES 本地分析工作台

## 代码边界

- `gaomei_web` 的对外官网、产品、资讯等页面保持冻结，未经确认不得修改。
- `web/frontend-react` 是本地内部管理端，视觉沿用高美 Web 的登录页和 Dashboard。
- `web` 是本地 Django 数据库和 API；本地账号与未来云端账号相互独立。
- `agent` 负责 Linux WES 运行、完整日志同步和标准交付文件上传。
- WES 流水线以 node9 已完成 `wes_run2` 的版本为基线。

## 本地启动

```bash
cd /path/to/test_run_workspace
npm install --prefix web/frontend-react
bash scripts/local_portal.sh start
```

访问 `http://127.0.0.1:28080`。前端默认将 `/api` 转发到
`http://127.0.0.1:28081`，因此直接执行 `npm run dev` 时也会连接正确的本地数据库。
本地演示账号：

| 账号 | 密码 | 角色 |
|---|---|---|
| `admin` | `Demo123456!` | 管理员 |
| `analyst` | `Demo123456!` | 生信分析员 |
| `reviewer` | `Demo123456!` | 审核员 |
| `client` | `Demo123456!` | 客户（只能查看已授权项目） |

启动命令只初始化账号与角色，不会自动创建虚构患者或演示项目。

查看状态或停止：

```bash
bash scripts/local_portal.sh status
bash scripts/local_portal.sh stop
```

## 配置安全

网页允许修改结构化参数和白名单 config 覆盖项。任务开始后保存不可变的配置快照和
SHA256。Agent 会再次验证 config 键和值，不能通过配置执行任意 Shell 命令。

新增软件或数据库时：

1. 在 Agent `reference_profiles` 中登记参考文件路径。
2. 在节点 `capabilities` 中登记模块和软件版本。
3. 将允许网页修改的参数加入 `allowed_config_keys`。
4. 将新增结果登记为新的 Artifact kind 或 `manifest.json` 扩展项。

## 交付和同步

当前只做本地闭环，不启用 FRP。标准交付包包括报告JSON、最终TSV、PDF、
tumor/normal小BAM及索引、完整日志、配置快照、manifest和SHA256校验表。
未来云端接入采用 Agent 主动 HTTPS 同步，并保持本地、云端两套独立用户数据库。
登录页左上角品牌标识默认跳转到本地官网 `http://127.0.0.1:18080/`。官网是独立服务，
未启动 `gaomei_web` 时该地址不会打开。可在启动门户前通过
`WES_PUBLIC_SITE_URL=https://your-domain.example` 修改跳转地址。
