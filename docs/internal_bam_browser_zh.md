# node9 内部 BAM 浏览服务

## 安装 nginx（无需 root）

```bash
mamba create -y \
  -p /PUBLIC/gomics/guofenghua/envs/wes/wes_browser_env \
  -c conda-forge nginx
```

## 发布一个项目的 BAM 软链接

```bash
cd /PUBLIC/gomics/guofenghua/project/wes_pipeline

bash scripts/publish_project_bams.sh \
  --project-dir /PUBLIC/gomics/guofenghua/project/project_02_zhuguoqing/wes_run2 \
  --project-code project_02_zhuguoqing \
  --pair-id SH05677_vs_SH05678 \
  --tumor-id SH05677 \
  --normal-id SH05678
```

该命令先执行 `samtools quickcheck` 并确认索引，然后只在
`/PUBLIC/gomics/guofenghua/project/gaomei_wes_project_test/bam_links` 建立软链接。

## 启动与检查

```bash
cd /PUBLIC/gomics/guofenghua/project/wes_pipeline

bash scripts/node9_bam_browser_service.sh start
bash scripts/node9_bam_browser_service.sh status
curl -fsS http://127.0.0.1:29180/healthz
```

示例内部 URL：

```text
http://192.168.3.109:29180/bam/project_02_zhuguoqing/SH05677_vs_SH05678/tumor/SH05677.bam
http://192.168.3.109:29180/bam/project_02_zhuguoqing/SH05677_vs_SH05678/tumor/SH05677.bam.bai
```

nginx 仅允许 localhost、`192.168.0.0/16` 和 `10.0.0.0/8`。不要把 `29180`
直接映射到公网；外部报告应继续使用最终报告位点 mini-BAM。
