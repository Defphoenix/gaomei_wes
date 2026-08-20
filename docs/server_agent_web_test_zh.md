# 从本机网页调度 node9 测试任务

## 数据边界

- 浏览器只访问本机 `127.0.0.1:28080`。
- Django控制端只监听本机 `127.0.0.1:28081`。
- node9通过SSH反向隧道主动连接本机控制端。
- 任务参数和实时日志会经过隧道。
- FASTQ在执行节点本地读取或生成，不经过浏览器上传。
- 当前不启用腾讯云同步。
- node9既有WES流水线、Conda环境、参考基因组和数据库不会被本脚本覆盖。

## node9现有WES基线

服务器执行器引用以下现有资源：

```text
流水线:
/PUBLIC/gomics/guofenghua/project/wes_pipeline

参考数据:
/PUBLIC/gomics/guofenghua/project/project_01_wespipline/pipline/reference_data

GRCh38:
/PUBLIC/gomics/guofenghua/project/project_01_wespipline/pipline/reference_data/hg38/Homo_sapiens_assembly38.fasta

捕获区域:
/PUBLIC/gomics/guofenghua/hg38_WETarget.bed

环境:
/PUBLIC/gomics/guofenghua/envs/wes
```

桥接脚本只更新独立目录
`/PUBLIC/gomics/guofenghua/project/wes_web_agent`，不会将本机流水线覆盖到
`wes_pipeline`。

## 启动

先启动本地门户：

```bash
cd /Users/mac/Documents/wes/test_run_workspace
bash scripts/local_portal.sh start
```

再启动node9桥接和服务器Agent：

```bash
bash scripts/server_agent_bridge.sh start
```

检查状态：

```bash
bash scripts/local_portal.sh status
bash scripts/server_agent_bridge.sh status
```

## 网页测试

1. 打开 `http://127.0.0.1:28080/jobs`。
2. 点击“FASTQ连通测试”。
3. 执行节点选择 `node9-wes-agent`。
4. 保持100对reads和100 bp读长。
5. 点击“创建并运行”。

完成后，任务详情中的“工作目录”应以
`/PUBLIC/gomics/guofenghua/project/wes_web_jobs/` 开头。

## 停止

```bash
bash scripts/server_agent_bridge.sh stop
```

停止桥接不会删除服务器输出、网页记录或已经生成的文件。
