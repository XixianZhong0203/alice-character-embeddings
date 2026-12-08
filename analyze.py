"""Build character vectors, measure projection distortion, and export offline HTML."""
import html
import csv
import json
from pathlib import Path
import numpy as np
import plotly.graph_objects as go
import plotly.io as pio
from scipy.spatial.distance import pdist, squareform
from scipy.stats import spearmanr
from sklearn.decomposition import PCA
from sklearn.manifold import trustworthiness
from umap import UMAP
from pipeline import ROOT, DATA, MODEL, load, save, cache_path

def normalize(x):
    norm=np.linalg.norm(x,axis=-1,keepdims=True)
    if np.any(norm < 1e-12): raise ValueError('Cannot normalize zero vector')
    return x/norm

selection=load(DATA/'selection.json')
passages={r['id']:r for r in selection['passages']}
vectors={}
for pid,r in passages.items():
    path=cache_path(r['text'])
    if not path.exists(): raise RuntimeError(f'Missing real embedding: {pid}. Complete embed stage first.')
    vectors[pid]=np.array(load(path)['response']['embedding']['values'],dtype=float)
names=[n for n,ids in selection['memberships'].items() if ids]
X=np.vstack([normalize(normalize(np.vstack([vectors[p] for p in selection['memberships'][n]])).mean(axis=0)) for n in names])
np.savez_compressed(DATA/'vectors.npz',passage_ids=list(vectors),passage_vectors=np.vstack(list(vectors.values())),character_names=names,character_vectors=X)
save(DATA/'character_vectors.json',[{'name':n,'dimension':X.shape[1],'passage_ids':selection['memberships'][n],'chapters':sorted({passages[p]['chapter'] for p in selection['memberships'][n]}),'vector':X[i].tolist()} for i,n in enumerate(names)])
save(DATA/'passage_vectors.json',[{'id':p,'vector':v.tolist()} for p,v in vectors.items()])
similarity=X@X.T
np.savetxt(DATA/'cosine_similarity.csv',similarity,delimiter=',',header=','.join(names),comments='')
with (DATA/'cosine_similarity_labeled.csv').open('w',newline='') as f:
    writer=csv.writer(f)
    writer.writerow(['character']+names)
    for n,row in zip(names,similarity): writer.writerow([n]+row.tolist())
high_dist=np.maximum(0,1-similarity)
np.fill_diagonal(high_dist,0)
k=min(3,max(1,(len(names)-1)//4))
def neighbors(dist):
    dist=dist.copy()
    np.fill_diagonal(dist,np.inf)
    return np.argsort(dist,axis=1,kind='stable')[:,:k]
high_nn=neighbors(high_dist)
pca=PCA(n_components=3,svd_solver='full')
Y=pca.fit_transform(X)
umap=UMAP(n_components=3,n_neighbors=min(5,len(names)-1),min_dist=0.2,metric='cosine',random_state=42,n_jobs=1,compatibility_layout=True)
U=umap.fit_transform(X)
# Radial projection of centered PCA coordinates is not a spherical embedding.
S=normalize(Y)
layouts={'PCA':Y,'UMAP':U,'PCA radial sphere':S}
metrics={}
for method,coords in layouts.items():
    dist=squareform(pdist(coords))
    nn=neighbors(dist)
    scores=[len(set(high_nn[i])&set(nn[i]))/k for i in range(len(names))]
    pairs=np.triu_indices(len(names),1)
    per_character=[]
    for i,n in enumerate(names):
        shared={names[j]:sorted(set(selection['memberships'][n])&set(selection['memberships'][names[j]])) for j in high_nn[i]}
        per_character.append({'name':n,'retention':scores[i],'high_dim_neighbors':[{'name':names[j],'cosine':float(similarity[i,j]),'shared_passages':shared[names[j]]} for j in high_nn[i]],'projected_neighbors':[names[j] for j in nn[i]],'lost':[names[j] for j in high_nn[i] if j not in nn[i]],'introduced':[names[j] for j in nn[i] if j not in high_nn[i]]})
    metrics[method]={'k':k,'mean_neighbor_retention':float(np.mean(scores)),'trustworthiness':float(trustworthiness(X,coords,n_neighbors=k,metric='cosine')),'pairwise_distance_spearman':float(spearmanr(high_dist[pairs],dist[pairs]).statistic),'per_character':per_character}
save(DATA/'analysis.json',{'model':MODEL,'dimension':X.shape[1],'n_characters':len(names),'pca_explained_variance_ratio':pca.explained_variance_ratio_.tolist(),'metrics':metrics,'coordinates':{m:c.tolist() for m,c in layouts.items()},'character_order':names,'tie_note':'Exact distance ties use roster order; shared evidence can create identical or nearly identical vectors.'})

evidence={n:[passages[p] for p in selection['memberships'][n]] for n in names}
fig=go.Figure()
for index,(method,c) in enumerate(layouts.items()):
    custom=[[n,len(evidence[n]),','.join(str(v) for v in sorted({p['chapter'] for p in evidence[n]}))] for n in names]
    fig.add_trace(go.Scatter3d(x=c[:,0],y=c[:,1],z=c[:,2],mode='markers+text',text=names,textposition='top center',customdata=custom,marker={'size':6,'color':list(range(len(names))),'colorscale':'Turbo'},name=method,visible=index==0,hovertemplate='%{customdata[0]}<br>Evidence: %{customdata[1]} passages<br>Chapters: %{customdata[2]}<extra></extra>'))
buttons=[{'label':m,'method':'update','args':[{'visible':[i==j for j in range(len(layouts))]},{'title':m+' — click a character to inspect evidence'}]} for i,m in enumerate(layouts)]
fig.update_layout(title='PCA — click a character to inspect evidence',height=720,updatemenus=[{'buttons':buttons,'direction':'down'}],scene={'xaxis_title':'Coordinate 1','yaxis_title':'Coordinate 2','zaxis_title':'Coordinate 3','aspectmode':'data'},margin={'l':0,'r':0,'t':90,'b':0})
javascript='''
const evidence = EVIDENCE;
const plot = document.getElementById('{plot_id}');
plot.on('plotly_click', event => {
 const name = event.points[0].customdata[0];
 const panel = document.getElementById('evidence');
 panel.replaceChildren();
 const heading = document.createElement('h2'); heading.textContent=name; panel.append(heading);
 for (const p of evidence[name]) {
  const h=document.createElement('h3'); h.textContent=`${p.id} — Chapter ${p.chapter}, paragraph ${p.paragraph}`;
  const text=document.createElement('p'); text.textContent=p.text;
  const source=document.createElement('small'); source.textContent=p.source;
  panel.append(h,text,source);
 }
});
'''.replace('EVIDENCE',json.dumps(evidence,ensure_ascii=False).replace('</','<\\/'))
plot=pio.to_html(fig,include_plotlyjs=True,full_html=False,post_script=javascript)
table='<table><tr><th>布局</th><th>近邻保留率 k='+str(k)+'</th><th>Trustworthiness</th><th>距离秩相关</th></tr>'
for m,v in metrics.items(): table+=f'<tr><td>{html.escape(m)}</td><td>{v["mean_neighbor_retention"]:.1%}</td><td>{v["trustworthiness"]:.3f}</td><td>{v["pairwise_distance_spearman"]:.3f}</td></tr>'
table+='</table>'
all_evidence=''.join('<details><summary>'+html.escape(n)+'</summary>'+''.join('<h4>'+p['id']+'</h4><p>'+html.escape(p['text'])+'</p>' for p in evidence[n])+'</details>' for n in names)
page='''<!doctype html><html lang="zh-CN"><meta charset="utf-8"><title>Alice 人物语义空间原型</title><style>body{font:16px/1.7 system-ui;margin:24px auto;max-width:1400px;padding:0 20px;color:#172b4d}table{border-collapse:collapse}td,th{border:1px solid #ccd;padding:8px}#evidence{padding:20px;background:#f1f5fb}small{overflow-wrap:anywhere}summary{cursor:pointer}</style><h1>《爱丽丝梦游仙境》人物相关文本的语义空间</h1><p>真实 Google embedding；拖动旋转、滚轮缩放，点击人物查看原文。坐标轴没有预设的人文含义。相似度不能直接解释为性格、亲密程度或出场频率。</p><p>22 个人物，24 个不同段落；每个人物 1–6 段。名称匹配会遗漏代词。共享段落会拉近人物向量。PCA radial sphere 只是把 PCA 坐标径向归一化，并非真正的球面嵌入。</p>'''+table+plot+'<section id="evidence">点击图中的人物查看证据；也可展开下方完整证据列表。</section><h2>所有人物证据</h2>'+all_evidence+'</html>'
(ROOT/'alice_3d.html').write_text(page)

lines=['# 爱丽丝人物 embedding 技术原型','',f'真实模型：`{MODEL}`；片段及人物向量维度：{X.shape[1]}。',f'正文 12 章、772 个段落；选取 {len(passages)} 个不同段落、{len(names)} 个人物。试跑文本共 {selection["usage_estimate"]["characters"]} 字符、约 {selection["usage_estimate"]["estimated_tokens_chars_div_4"]} tokens（字符数/4 的估算，不是实际计费）。','', '## 方法','逐段生成 SEMANTIC_SIMILARITY embedding；每段向量先 L2 归一化，按人物分组等权平均，再归一化。每个人物最多 6 段；同段多人物只请求一次。段落按 EPUB 正文 p 元素编号。稀有人物优先、兼顾章节的确定性选样会偏向多人段落，不代表全书分布。','', '## 失真检查',f'高维按余弦距离取 k={k} 个近邻；三维按欧氏距离比较同样数量的近邻，平均交集比例为保留率。随机参照约为 {k/(len(names)-1):.1%}。另记录 trustworthiness 和全体成对距离的 Spearman 秩相关。',f'PCA 前三维解释方差合计：{sum(pca.explained_variance_ratio_):.1%}。UMAP 参数：n_neighbors=5、min_dist=0.2、metric=cosine、seed=42。这只是单次参数基线，未作稳定性验证。','']
for method,m in metrics.items():
    lines += [f'### {method}',f'平均近邻保留率：{m["mean_neighbor_retention"]:.1%}；trustworthiness：{m["trustworthiness"]:.3f}；距离秩相关：{m["pairwise_distance_spearman"]:.3f}。']
    ordered=sorted(m['per_character'],key=lambda r:(r['retention'],r['name']))
    for label,r in [('保留较好',ordered[-1]),('失真较明显',ordered[0])]:
        high='、'.join(f'{x["name"]} ({x["cosine"]:.3f}, 共享{x["shared_passages"]})' for x in r['high_dim_neighbors'])
        lines += [f'- {label}：{r["name"]}，保留 {r["retention"]:.0%}。高维近邻：{high}；三维近邻：'+ '、'.join(r['projected_neighbors'])+'。']
lines += ['', '## 用量与额度','API 的原始响应与 usageMetadata（如有）保存在 cache，逐请求状态保存在 data/api_usage.jsonl。若响应未给出 token 用量，则实际 token 用量未知。未获得账户剩余额度；成功请求不代表还有多少额度。试跑上限 24 段是本项目约束。','', '## 当前局限','名称匹配不是完整人物识别，会漏代词、误收同名或泛称及回忆中的提及。Fish/Frog-Footman 的泛称 footman 不自动归属；Lizard 到 Bill 的别名映射有正文依据，但仍可能误收泛称。人物列表不是全书所有有名或无名人物的穷举。只取 p 元素，独立诗行等其他元素可能未收录。','人物 1–6 段的样本量不均，全部使用相同权重，原文段落长度也不一致；共享段落可造成强相似或近似重合，稀有人物表示尤其不稳定。高维近邻仅作为降维检查参照，不是文学真值。距离并列按名单顺序处理。','三个坐标轴没有预设的人文含义。PCA radial sphere 是把中心化 PCA 三维坐标归一化到单位球面，既不是球面 UMAP，也没有优化球面距离；因此单独报告失真。球面图近邻用弦长，排序等同球面角距离。','', '## 来源','Project Gutenberg #11，Lewis Carroll，英文，EPUB 元数据日期 2008-06-27；未确认具体印刷底本。原文件校验和及章节清单见 data/book.json。','Google 官方说明：https://ai.google.dev/gemini-api/docs/embeddings；https://ai.google.dev/api/embeddings。']
(ROOT/'REPORT.zh.md').write_text('\n'.join(lines)+'\n')
roster=load(DATA/'characters.json')
coverage=sorted({r['chapter'] for r in passages.values()})
events=[json.loads(line) for line in (DATA/'api_usage.jsonl').read_text().splitlines()]
summary={'selected_characters':len(names),'selected_passages':len(passages),'covered_chapters':coverage,'model':MODEL,'vector_dimension':X.shape[1],'estimated_tokens':selection['usage_estimate']['estimated_tokens_chars_div_4'],'actual_token_usage':None,'remaining_account_quota':None,'successful_embedding_requests_recorded':sum(e['http_status']==200 and e['endpoint'].endswith(':embedContent') for e in events),'successful_model_list_requests_recorded':sum(e['http_status']==200 and e['endpoint'].startswith('models?') for e in events),'quota_errors_recorded':sum(e['http_status']==429 for e in events),'usage_note':'No token usage metadata returned in this run; remaining account quota was not obtained.'}
save(DATA/'usage_summary.json',summary)
extra=['','## 人物与证据覆盖',f'本轮覆盖第 {"、".join(map(str,coverage))} 章，未抽取第一章片段。','', '| 人物 | 名称与别名 | 全文命中段落数 | 本轮使用段落 | 覆盖章节 |','|---|---|---:|---|---|']
for c in roster:
    n=c['name']; ids=selection['memberships'][n]
    extra.append('| '+n+' | '+', '.join(c['aliases'])+' | '+str(len(c['paragraphs']))+' | '+', '.join(ids)+' | '+', '.join(map(str,sorted({passages[p]['chapter'] for p in ids})))+' |')
extra += ['', '## 本次调用记录',f'当前日志中成功 embedding 请求 {summary["successful_embedding_requests_recorded"]} 次；模型列表请求 {summary["successful_model_list_requests_recorded"]} 次；HTTP 429 为 {summary["quota_errors_recorded"]} 次。实际 token 用量和剩余额度仍未知。', '', '## 验证范围','verify.py 核查原文出处、24 段上限、每人物 6 段上限、缓存、人物向量重建、数值有限性、三维形状及球面单位范数。当前浏览器自动化服务不可用，HTML 已做结构和数据检查，但未完成浏览器中的视觉与点击实测。']
with (ROOT/'REPORT.zh.md').open('a') as f: f.write('\n'.join(extra)+'\n')
print(json.dumps({'dimension':X.shape[1],'pca_variance':float(sum(pca.explained_variance_ratio_)),'metrics':{m:{k:v for k,v in d.items() if k!='per_character'} for m,d in metrics.items()}},indent=2))
