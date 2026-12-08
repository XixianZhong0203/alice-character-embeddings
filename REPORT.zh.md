# 爱丽丝人物 embedding 技术原型

真实模型：`models/gemini-embedding-001`；片段及人物向量维度：3072。
正文 12 章、772 个段落；选取 24 个不同段落、22 个人物。试跑文本共 9111 字符、约 2287 tokens（字符数/4 的估算，不是实际计费）。

## 方法
逐段生成 SEMANTIC_SIMILARITY embedding；每段向量先 L2 归一化，按人物分组等权平均，再归一化。每个人物最多 6 段；同段多人物只请求一次。段落按 EPUB 正文 p 元素编号。稀有人物优先、兼顾章节的确定性选样会偏向多人段落，不代表全书分布。

## 失真检查
高维按余弦距离取 k=3 个近邻；三维按欧氏距离比较同样数量的近邻，平均交集比例为保留率。随机参照约为 14.3%。另记录 trustworthiness 和全体成对距离的 Spearman 秩相关。
PCA 前三维解释方差合计：46.6%。UMAP 参数：n_neighbors=5、min_dist=0.2、metric=cosine、seed=42。这只是单次参数基线，未作稳定性验证。

### PCA
平均近邻保留率：62.1%；trustworthiness：0.876；距离秩相关：0.777。
- 保留较好：Mouse，保留 100%。高维近邻：Bill (0.951, 共享['c12p064'])、Gryphon (0.946, 共享['c12p064'])、Mock Turtle (0.944, 共享['c12p064'])；三维近邻：Bill、Gryphon、Mock Turtle。
- 失真较明显：Alice，保留 33%。高维近邻：White Rabbit (0.979, 共享['c08p011', 'c10p051', 'c11p001'])、King of Hearts (0.965, 共享['c08p011', 'c11p001'])、Queen of Hearts (0.964, 共享['c11p001'])；三维近邻：Caterpillar、Knave of Hearts、King of Hearts。
### UMAP
平均近邻保留率：65.2%；trustworthiness：0.909；距离秩相关：0.652。
- 保留较好：Mouse，保留 100%。高维近邻：Bill (0.951, 共享['c12p064'])、Gryphon (0.946, 共享['c12p064'])、Mock Turtle (0.944, 共享['c12p064'])；三维近邻：Bill、Gryphon、Mock Turtle。
- 失真较明显：Alice，保留 33%。高维近邻：White Rabbit (0.979, 共享['c08p011', 'c10p051', 'c11p001'])、King of Hearts (0.965, 共享['c08p011', 'c11p001'])、Queen of Hearts (0.964, 共享['c11p001'])；三维近邻：Caterpillar、White Rabbit、Dodo。
### PCA radial sphere
平均近邻保留率：47.0%；trustworthiness：0.815；距离秩相关：0.499。
- 保留较好：Mouse，保留 100%。高维近邻：Bill (0.951, 共享['c12p064'])、Gryphon (0.946, 共享['c12p064'])、Mock Turtle (0.944, 共享['c12p064'])；三维近邻：Bill、Gryphon、Mock Turtle。
- 失真较明显：Alice，保留 0%。高维近邻：White Rabbit (0.979, 共享['c08p011', 'c10p051', 'c11p001'])、King of Hearts (0.965, 共享['c08p011', 'c11p001'])、Queen of Hearts (0.964, 共享['c11p001'])；三维近邻：Lory、Dodo、Eaglet。

## 用量与额度
API 的原始响应与 usageMetadata（如有）保存在 cache，逐请求状态保存在 data/api_usage.jsonl。若响应未给出 token 用量，则实际 token 用量未知。未获得账户剩余额度；成功请求不代表还有多少额度。试跑上限 24 段是本项目约束。

## 当前局限
名称匹配不是完整人物识别，会漏代词、误收同名或泛称及回忆中的提及。Fish/Frog-Footman 的泛称 footman 不自动归属；Lizard 到 Bill 的别名映射有正文依据，但仍可能误收泛称。人物列表不是全书所有有名或无名人物的穷举。只取 p 元素，独立诗行等其他元素可能未收录。
人物 1–6 段的样本量不均，全部使用相同权重，原文段落长度也不一致；共享段落可造成强相似或近似重合，稀有人物表示尤其不稳定。高维近邻仅作为降维检查参照，不是文学真值。距离并列按名单顺序处理。
三个坐标轴没有预设的人文含义。PCA radial sphere 是把中心化 PCA 三维坐标归一化到单位球面，既不是球面 UMAP，也没有优化球面距离；因此单独报告失真。球面图近邻用弦长，排序等同球面角距离。

## 来源
Project Gutenberg #11，Lewis Carroll，英文，EPUB 元数据日期 2008-06-27；未确认具体印刷底本。原文件校验和及章节清单见 data/book.json。
Google 官方说明：https://ai.google.dev/gemini-api/docs/embeddings；https://ai.google.dev/api/embeddings。

## 人物与证据覆盖
本轮覆盖第 2、3、4、5、6、7、8、9、10、11、12 章，未抽取第一章片段。

| 人物 | 名称与别名 | 全文命中段落数 | 本轮使用段落 | 覆盖章节 |
|---|---|---:|---|---|
| Alice | Alice | 352 | c02p024, c11p001, c10p051, c06p004, c03p002, c08p011 | 2, 3, 6, 8, 10, 11 |
| White Rabbit | White Rabbit, Rabbit | 36 | c11p001, c12p064, c10p051, c08p011, c04p027 | 4, 8, 10, 11, 12 |
| Mouse | Mouse | 24 | c12p064, c02p022 | 2, 12 |
| Dodo | Dodo | 11 | c02p024, c03p017 | 2, 3 |
| Duck | Duck | 3 | c02p024, c03p011, c03p009 | 2, 3 |
| Lory | Lory | 6 | c02p024, c03p002, c03p042 | 2, 3 |
| Eaglet | Eaglet | 2 | c02p024, c03p015 | 2, 3 |
| Bill | Bill, Lizard | 11 | c12p064, c04p027, c11p009 | 4, 11, 12 |
| Caterpillar | Caterpillar | 25 | c10p051, c05p041 | 5, 10 |
| Duchess | Duchess | 38 | c06p002, c12p064, c06p043, c08p071 | 6, 8, 12 |
| Cheshire Cat | Cheshire Cat, Cheshire cat, Cheshire Puss, Cat | 28 | c06p058, c08p071 | 6, 8 |
| Hatter | Hatter | 54 | c06p058, c07p001 | 6, 7 |
| March Hare | March Hare | 28 | c12p064, c06p058, c07p001 | 6, 7, 12 |
| Dormouse | Dormouse | 33 | c11p072, c07p001 | 7, 11 |
| Queen of Hearts | Queen of Hearts, Queen | 63 | c06p002, c11p001, c12p064, c06p043, c09p043 | 6, 9, 11, 12 |
| King of Hearts | King of Hearts, King | 59 | c11p001, c08p011, c08p071, c12p045 | 8, 11, 12 |
| Knave of Hearts | Knave of Hearts, Knave | 9 | c11p001, c08p011, c12p045 | 8, 11, 12 |
| Gryphon | Gryphon | 50 | c12p064, c09p043 | 9, 12 |
| Mock Turtle | Mock Turtle | 53 | c12p064, c10p051, c09p043 | 9, 10, 12 |
| Cook | cook, Cook | 12 | c11p072, c06p043 | 6, 11 |
| Fish-Footman | Fish-Footman | 2 | c06p002, c06p004 | 6 |
| Frog-Footman | Frog-Footman | 1 | c06p002 | 6 |

## 本次调用记录
当前日志中成功 embedding 请求 24 次；模型列表请求 2 次；HTTP 429 为 0 次。实际 token 用量和剩余额度仍未知。

## 验证范围
verify.py 核查原文出处、24 段上限、每人物 6 段上限、缓存、人物向量重建、数值有限性、三维形状及球面单位范数。当前浏览器自动化服务不可用，HTML 已做结构和数据检查，但未完成浏览器中的视觉与点击实测。
