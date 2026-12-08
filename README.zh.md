# 爱丽丝人物语义空间原型

成果目录：`/Users/xixianzhong/Desktop/alice-character-prototype`。

打开 `alice_3d.html` 可离线旋转、缩放、切换 PCA / UMAP / PCA 径向球面图，点击人物查看章节、段落及原文。无需服务器。详细中文结果见 `REPORT.zh.md`。

## 复现

本机已安装独立 `.venv`，代码注释使用英文。当前运行环境 Python 3.14；其他环境安装固定依赖时需检查对应 wheel 可用性。

```bash
cd /Users/xixianzhong/Desktop/alice-character-prototype
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python pipeline.py prepare --epub data/alice.epub
.venv/bin/python pipeline.py embed --env /path/to/api.env --limit 1
.venv/bin/python pipeline.py embed --env /path/to/api.env --limit 23
.venv/bin/python analyze.py
.venv/bin/python verify.py
```

如果 24 段已有缓存，直接运行 `analyze.py`，完全不需要 API。`prepare` 会重建确定性的选择清单，不删除缓存。`embed --limit` 限制本次新增成功向量数量，全部选择始终不超过 24 个不同段落。已有成功缓存会跳过。网络错误或 HTTP 限额错误会记录并退出，不自动重试；先检查 `data/api_usage.jsonl`，不要循环重跑。极少数请求已到达 Google 但响应丢失的情况无法从本地判断是否计费。

密钥只从外部配置读取；不复制到项目，不打印，不放进命令行参数或提交 Git。`.gitignore` 排除 env 文件。当前默认配置路径为项目上一级的 `api.env`；可用 `--env` 指定。只有 Google 官方 HTTPS 域名收到密钥。

沙箱内已观察到 DNS 失败；需允许相关命令在获准联网的环境执行。不需要修改系统 DNS。代码通过系统 curl 验证 TLS，不关闭证书校验。

## 文件

| 文件 | 内容 |
|---|---|
| `pipeline.py` | EPUB 解析、人物别名匹配、24 段确定性选样、Google API 和缓存 |
| `analyze.py` | 人物向量、余弦相似度、PCA、UMAP、径向球面布局和 HTML |
| `data/book.json` | EPUB 元数据、源文件 SHA256 和章节结构 |
| `data/paragraphs.json` | 全部提取段落、章节、段落号、EPUB 内路径和人物匹配 |
| `data/characters.json` | 候选人物、别名及全部命中段落 ID |
| `data/selection.json` | 实际试跑原文、每个人物的片段分配及估算用量 |
| `data/embedding_models.json` | 测试时账户模型列表中支持 embedContent 的条目 |
| `cache/*.json` | 每段原始 embedding API 响应及请求身份信息 |
| `data/api_usage.jsonl` | 逐请求时间、接口、状态、返回用量字段及错误 |
| `data/passage_vectors.json` | 真实片段向量 |
| `data/character_vectors.json` | 人物向量、对应片段和覆盖章节 |
| `data/vectors.npz` | 同一批向量的压缩 NumPy 格式 |
| `data/cosine_similarity.csv` | 高维人物余弦相似度矩阵，行列均按表头顺序 |
| `data/analysis.json` | 三维坐标、近邻、保留率、距离相关性及参数 |

名称匹配区分大小写，使用词边界；`Cheshire cat` 和 `cook` 单独列入别名。King/Queen 简称限制第六章以后，Cat 限制第六、八章；这些仍是启发式。首轮范围不含全部无名角色，不自动分配代词。原文中的提及不等于实际共同出场。

相似度只表示所选人物相关文本的语义相似性。共享段落、样本不均、选样偏差均会影响向量，不能据此直接断言人物性格或亲密关系。PCA 径向球面图不是训练得到的球面嵌入。
