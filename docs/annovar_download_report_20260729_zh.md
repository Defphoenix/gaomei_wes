# ANNOVAR数据库下载与验证报告

报告日期：2026-07-29  
服务器：node9  
参考组装：GRCh38/hg38

## 当前结论

ANNOVAR核心数据库下载已经成功完成，不需要重新下载 `avsnp151`。

2026-07-29 10:10 在node9重新执行`avdblist`查询成功。当前保留的
`annovar_downdb.log`没有下载错误；它显示清单下载、解压和保存均已完成。
先前后续数据库下载失败最可能的原因是使用了当前清单中不存在的协议名
`intervar_20250721`。node9清单中实际存在的是`intervar_20180118`。

| 数据库文件 | 字节数 | 状态 |
|---|---:|---|
| `hg38_refGeneWithVer.txt` | 25,851,596 | 已存在、已验证 |
| `hg38_refGeneWithVerMrna.fa` | 306,443,036 | 已存在、已验证 |
| `hg38_ensGene.txt` | 29,117,385 | 已存在 |
| `hg38_ensGeneMrna.fa` | 283,137,143 | 已存在 |
| `hg38_avsnp151.txt` | 29,610,720,147 | 下载完成、已验证 |
| `hg38_avsnp151.txt.idx` | 1,005,817,579 | 下载完成、索引可加载 |

下载日志已经出现：

```text
NOTICE: Finished downloading annotation files for hg38 build version
```

协议配置已经生成：

```text
ANNOVAR_PROTOCOLS="refGeneWithVer,avsnp151"
ANNOVAR_OPERATIONS="g,f"
```

## 功能验证

使用 TP53 `chr17:7674220 C>T` 测试：

```text
Gene.refGeneWithVer: TP53
AAChange: NM_000546.6:c.G743A:p.R248Q
avsnp151: rs11540652
exit_code: 0
```

`A total of 606 sequences will be ignored due to lack of correct ORF annotation`
是 RefSeq 中部分转录本缺少完整 ORF 的警告，不代表数据库下载失败。

## 路径

```bash
PIPELINE=/PUBLIC/gomics/guofenghua/project/wes_pipeline
ANNOVAR_HOME=/PUBLIC/gomics/guofenghua/software/WES_pipline_software/annovar-current
HUMANDB="${ANNOVAR_HOME}/humandb"
```

## 查询全部可下载数据库

推荐使用已加入流程的管理脚本：

```bash
cd /PUBLIC/gomics/guofenghua/project/wes_pipeline

# 从ANNOVAR服务器刷新可用数据库清单
bash scripts/manage_annovar_databases.sh refresh-list

# 显示全部可下载协议
bash scripts/manage_annovar_databases.sh list | less -S

# 筛选关注的数据库
bash scripts/manage_annovar_databases.sh list \
  'clinvar|dbnsfp|dbscsnv|intervar|gnomad'

# 查看已经安装到humandb的数据库
bash scripts/manage_annovar_databases.sh status
```

等价的ANNOVAR原生命令：

```bash
perl "${ANNOVAR_HOME}/annotate_variation.pl" \
  -buildver hg38 \
  -downdb \
  -webfrom annovar \
  avdblist \
  "${HUMANDB}"
```

查看清单：

```bash
less -S "${HUMANDB}/hg38_avdblist.txt"
```

筛选常用数据库：

```bash
grep -Ei \
'refGene|ensGene|avsnp|clinvar|dbnsfp|gnomad|dbscsnv|intervar|gwas|cytoBand|genomicSuperDups|phastCons' \
"${HUMANDB}/hg38_avdblist.txt" |
less -S
```

## 手动下载单个数据库

使用管理脚本会先校验协议名，并自动保存独立日志：

```bash
cd /PUBLIC/gomics/guofenghua/project/wes_pipeline
bash scripts/manage_annovar_databases.sh download dbscsnv11
```

ANNOVAR原生命令如下：

```bash
DB_NAME="从hg38_avdblist.txt复制的精确数据库名"

perl "${ANNOVAR_HOME}/annotate_variation.pl" \
  -buildver hg38 \
  -downdb \
  -webfrom annovar \
  "${DB_NAME}" \
  "${HUMANDB}"
```

后台下载：

```bash
mkdir -p "${PIPELINE}/logs"
DB_NAME="精确数据库名"

nohup perl "${ANNOVAR_HOME}/annotate_variation.pl" \
  -buildver hg38 \
  -downdb \
  -webfrom annovar \
  "${DB_NAME}" \
  "${HUMANDB}" \
  > "${PIPELINE}/logs/annovar_${DB_NAME}.log" 2>&1 < /dev/null &

echo $!
```

查看进度：

```bash
pgrep -af "annotate_variation.*${DB_NAME}"
tail -f "${PIPELINE}/logs/annovar_${DB_NAME}.log"
ls -lh "${HUMANDB}/hg38_${DB_NAME}"*
```

## 当前候选库状态

| 协议 | 压缩主文件大小 | 当前状态 | 建议 |
|---|---:|---|---|
| `dbscsnv11` | 95,748,552 bytes | 未下载 | 可先手动下载，补充剪接预测 |
| `dbnsfp47c` | 18,493,581,989 bytes | 未下载 | 体积大，商业字段许可确认后再下 |
| `intervar_20180118` | 458,601,085 bytes | 未下载 | 版本旧，仅用于罕见病接口开发 |
| `intervar_20250721` | 不在清单 | 不可用 | 不要使用该协议名 |

建议你现在先执行：

```bash
cd /PUBLIC/gomics/guofenghua/project/wes_pipeline

nohup bash scripts/manage_annovar_databases.sh download dbscsnv11 \
  > logs/annovar_dbscsnv11.manual.log 2>&1 < /dev/null &

echo $!
tail -f logs/annovar_dbscsnv11.manual.log
```

完成后检查：

```bash
ls -lh \
  /PUBLIC/gomics/guofenghua/software/WES_pipline_software/annovar-current/humandb/hg38_dbscsnv11.txt \
  /PUBLIC/gomics/guofenghua/software/WES_pipline_software/annovar-current/humandb/hg38_dbscsnv11.txt.idx

grep -E 'NOTICE: Finished|ERROR|WARNING' \
  logs/annovar_dbscsnv11.manual.log
```

## 注意事项

1. 不要再次下载 `avsnp151`，当前主表和索引均已完整。
2. 不建议批量下载 `avdblist` 中全部数据库；CADD、dbNSFP和部分保守性数据库体积很大。
3. node9已有 gnomAD 4.1.1、dbNSFP 5.3a、ClinVar、TogoVar和1000G资源，优先复用。
4. 新下载数据库的 `table_annovar.pl -operation` 可能是 `g`、`r` 或 `f`，不能只把名称追加到配置。
5. 下载完成后应保存版本、组装、文件大小、来源和许可，再加入生产流程。
