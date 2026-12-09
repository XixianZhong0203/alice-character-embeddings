# Alice Character Embeddings

## 三书合并版

下载仓库后，用浏览器打开 [Fictional Worlds in 3D](fiction_3d.html)。这个独立页面内置三本书的 113 个角色条目、精选视图、跨书搜索、原文示例以及 UMAP / PCA 切换。打开页面和运行本地角色扫描都不需要联网或凭据。单独版本见 [两本爱丽丝](alice_two_books.html) 和 [1984](1984_3d.html)。

[选文对照](data/authority_sampling_comparison.json) 记录了更换红心王后、镜中红后和 Big Brother 的样本前后的余弦相似度和投影排名。

```bash
python3 scan_characters.py --auto "/path/to/book.epub" -o characters.json
```

重算三书坐标时，用 `python build_combined_map.py /path/to/1984.txt`。此命令需要本地的 `data/looking_glass.epub` 和已生成的片段向量缓存。新版没有提交整本书稿、新增原始缓存或 API 调用日志。下文的复现步骤适用于最早的单书原型。

使用 Project Gutenberg 英文版《爱丽丝梦游仙境》，以**故事人物**为单位构建语义向量，并检查从高维空间降到三维时产生的失真。

这是一个图书馆工作的技术原型：先验证“原文证据 → 片段 embedding → 人物向量 → 三维布局 → 失真评估”的流程。未训练新模型，未使用模拟向量，也不是面向读者的完整产品。

## 当前成果 · 2026-12-08

- 解析 Gutenberg #11 的英文 EPUB：12 章、772 个非空正文段落，保留章节、段落号和 EPUB 内部路径。
- 整理 22 个候选人物及别名，以明确名称匹配收集证据。
- 选择 24 个不同原文片段，覆盖第 2–12 章；每个人物使用 1–6 段，多人共享段落只请求一次。
- 使用 Google `gemini-embedding-001` 成功生成 24 个真实的 3,072 维片段向量，聚合为 22 个人物向量。
- 生成 PCA、UMAP 和 PCA 径向球面投影，提供可旋转缩放、可查询原文的离线 HTML。
- 保存逐片段缓存、API 请求日志、完整向量和失真指标，支持断点续跑。

| 三维布局 | 平均近邻保留率，k=3 | Trustworthiness | 成对距离 Spearman 相关 |
|---|---:|---:|---:|
| PCA | 62.1% | 0.876 | 0.777 |
| UMAP | 65.2% | 0.909 | 0.652 |
| PCA 径向球面投影 | 47.0% | 0.815 | 0.499 |

PCA 前三维解释约 46.6% 的方差。UMAP 本次更好地保留局部近邻，但整体距离相关更低，不能仅凭图形外观判断优劣。

例如，爱丽丝在高维的三个最近邻为白兔、红心国王、红心王后，PCA 只保留了红心国王。具体近邻、共享证据和失真实例见 [中文报告](REPORT.zh.md)。

## 查看结果

下载或克隆仓库后，直接用浏览器打开 **[alice_3d.html](alice_3d.html)**。GitHub 文件页面不会直接运行交互图；请下载后打开。页面内嵌 Plotly，无需 API key 或服务器即可查看。

拖动旋转、滚轮缩放，通过下拉菜单切换三种布局；点击人物查看原文。页面底部也有可展开的完整证据列表。当前已完成数据和 HTML 结构检查，尚未完成浏览器视觉和点击实测。

## 方法和解释边界

1. 只提取正文章节的 `p` 元素，排除 Gutenberg 头尾说明；独立诗行等其他结构可能遗漏。
2. 用大小写敏感、带词边界的名称及别名规则匹配人物，对部分模糊简称限制章节。它不是完整人物识别，会漏掉代词指代，也可能误匹配。
3. 以稀有人物覆盖、证据数量和章节覆盖为选样依据，试跑最多 24 段，不代表全书文本分布。
4. 每段单独调用 `embedContent`，任务为 `SEMANTIC_SIMILARITY`；片段向量 L2 归一化后按人物等权平均，再归一化。
5. 高维以余弦距离取 3 个最近邻，三维以欧氏距离评估近邻保留率，同时报告 trustworthiness 和成对距离秩相关。

**相似度仅表示所选人物相关文本的语义相似性**，不能直接解释为性格相似、关系亲密或共同出场频率。样本不均和共享段落会影响人物位置，坐标轴没有预设的人文含义。

球面版本只是把中心化 PCA 坐标归一化到单位球面，**不是真正优化得到的球面嵌入**。

## 复现

本次环境为 Python 3.14，依赖版本见 [requirements.txt](requirements.txt)。已有全部缓存，重建图表不需要联网或 API key：

```bash
git clone https://github.com/XixianZhong0203/alice-character-embeddings.git
cd alice-character-embeddings
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python analyze.py
python verify.py
```

从 EPUB 重新提取和选样：

```bash
python pipeline.py prepare --epub data/alice.epub
```

仅在需要补充缺失缓存时调用 API。外部配置文件中设置 `GEMINI_API_KEY`，不要提交配置文件：

```bash
python pipeline.py embed --env /path/to/api.env --limit 1
python pipeline.py embed --env /path/to/api.env --limit 23
```

已有缓存会跳过；每次成功立即保存。遇到网络或限额错误会记录并退出，不无限重试。受限沙箱内可能 DNS 失败，需在获准联网的环境运行，不需要修改系统 DNS。

## 数据与代码

| 路径 | 内容 |
|---|---|
| `pipeline.py` | EPUB 解析、人物匹配、限量选样、API 请求和缓存 |
| `analyze.py` | 人物向量聚合、降维、失真检查及 HTML |
| `verify.py` | 原文出处、数量上限、向量重建及数值检查 |
| `data/paragraphs.json` | 正文段落、人物匹配和出处 |
| `data/characters.json` | 人物与别名、全部命中段落 ID |
| `data/selection.json` | 本轮原文证据、人物分配和估算用量 |
| `cache/` | 真实片段 embedding 的原始响应 |
| `data/*vectors*` | 片段向量、人物向量及 NumPy 压缩数据 |
| `data/cosine_similarity_labeled.csv` | 带行列人物名的高维余弦相似度 |
| `data/analysis.json` | 三维坐标、近邻及全部失真指标 |
| `data/api_usage.jsonl` | 逐请求状态和用量字段 |
| `data/usage_summary.json` | 本轮调用与用量汇总 |

试跑文本约 2,287 tokens，是按字符数/4 的估算。24 次 embedding 请求均成功，但响应没有提供实际 token 用量，账户剩余额度也未查得。24 段是项目试跑上限，不是账户额度。

代码注释使用英文，报告使用中文。密钥不包含在代码、数据、日志或仓库中。

## 下一步

- [ ] 浏览器中实测旋转、布局切换及原文点击。
- [ ] 人工核查 24 段的人物归属，区分参与、提及和回忆。
- [ ] 使用现有缓存进行逐段移除实验，检查人物近邻是否稳定。
- [ ] 量化共享证据对人物相似度的影响。
- [ ] 优先为证据不足的人物补充不同章节的文本，评估后小批调用 API。
- [ ] 检查不同 UMAP 参数和随机种子的结果稳定性。

## 文本来源与版本

[Project Gutenberg #11](https://www.gutenberg.org/ebooks/11)，Lewis Carroll，*Alice's Adventures in Wonderland*，英文。EPUB 元数据日期为 2008-06-27，具体印刷底本未确认；原文件 SHA256 见 `data/book.json`。原 EPUB 包含 Gutenberg 许可说明；其元数据标注在美国属公有领域，其他地区的使用须按适用规则判断。

API 方法参考 [Google Embeddings 文档](https://ai.google.dev/gemini-api/docs/embeddings)。
