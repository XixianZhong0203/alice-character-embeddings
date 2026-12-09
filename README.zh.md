# 爱丽丝人物语义空间原型

## 三书合并版

下载仓库后，用浏览器打开 [Fictional Worlds in 3D](fiction_3d.html)。这个独立页面内置三本书的 113 个角色条目、精选视图、跨书搜索、原文示例以及 UMAP / PCA 切换。打开页面和运行本地角色扫描都不需要联网或凭据。单独版本见 [两本爱丽丝](alice_two_books.html) 和 [1984](1984_3d.html)。

[选文对照](data/authority_sampling_comparison.json) 记录了更换红心王后、镜中红后和 Big Brother 的样本前后的余弦相似度和投影排名。

```bash
python3 scan_characters.py --auto "/path/to/book.epub" -o characters.json
```

重算三书坐标时，用 `python build_combined_map.py /path/to/1984.txt`。此命令需要本地的 `data/looking_glass.epub` 和已生成的片段向量缓存。新版没有提交整本书稿、新增原始缓存或 API 调用日志。下文的复现步骤适用于最早的单书原型。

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

## 扫描其他书的角色候选

扫描器仅使用 Python 标准库，可以一次读一本或多本 EPUB、UTF-8 TXT 或 Markdown。它以英文大写姓名和说话标签为线索，输出候选、命中的文本块数及最多三处原文。有常见章节标题时会附章节编号，其他 EPUB 会保留源文件位置。

```bash
python3 scan_characters.py "Other Book.epub" "Another Book.txt" -o other-books.json
```

省略 `-o` 时，通用扫描将 JSON 写到终端。省略书籍参数时，执行原有的两本爱丽丝书籍核查。常见词、地名和没有姓名的人物仍需人工确认。候选结果不会自动更新 3D 图。

用 `--auto` 在本机筛选角色候选，附上原文，并合并可从姓氏规则消歧的别名。macOS 上如果有 Swift 编译器，程序会使用系统自带的人名识别。其他环境使用本地规则。两种方式都不需要凭据，也不联网。

```bash
python3 scan_characters.py --auto "../1984.txt" -o data/1984_auto_scan.json
```

输出包含别名、原文依据和建议默认显示的候选。本地方法可能遗漏复杂别名和只以代词出现的人物，也可能误收常用词。
