"""Evidence-based character embeddings with resumable, bounded API calls."""
import argparse
import hashlib
import json
import math
import re
import shutil
import subprocess
import time
import zipfile
from datetime import datetime, timezone
from pathlib import Path, PurePosixPath
import xml.etree.ElementTree as ET

ROOT = Path(__file__).resolve().parent
DATA = ROOT / 'data'
CACHE = ROOT / 'cache'
MODEL = 'models/gemini-embedding-001'
ALIASES = {
 'Alice':['Alice'], 'White Rabbit':['White Rabbit','Rabbit'],
 'Mouse':['Mouse'], 'Dodo':['Dodo'], 'Duck':['Duck'], 'Lory':['Lory'],
 'Eaglet':['Eaglet'], 'Bill':['Bill','Lizard'], 'Caterpillar':['Caterpillar'],
 'Duchess':['Duchess'], 'Cheshire Cat':['Cheshire Cat','Cheshire cat','Cheshire Puss','Cat'],
 'Hatter':['Hatter'], 'March Hare':['March Hare'], 'Dormouse':['Dormouse'],
 'Queen of Hearts':['Queen of Hearts','Queen'], 'King of Hearts':['King of Hearts','King'],
 'Knave of Hearts':['Knave of Hearts','Knave'], 'Gryphon':['Gryphon'],
 'Mock Turtle':['Mock Turtle'], 'Cook':['cook','Cook'],
 'Fish-Footman':['Fish-Footman'], 'Frog-Footman':['Frog-Footman'],
}

def save(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + '.tmp')
    tmp.write_text(json.dumps(value, ensure_ascii=False, indent=2))
    tmp.replace(path)

def load(path):
    return json.loads(path.read_text())

def estimate(text):
    # Character-based English token estimate; this is not API usage.
    return math.ceil(len(text) / 4)

def prepare(epub):
    DATA.mkdir(exist_ok=True)
    target = DATA / 'alice.epub'
    if Path(epub).resolve() != target.resolve():
        shutil.copy2(epub, target)
    rows, chapters = [], []
    with zipfile.ZipFile(target) as z:
        container = ET.fromstring(z.read('META-INF/container.xml'))
        opf = next(x.attrib['full-path'] for x in container.iter() if x.tag.endswith('rootfile'))
        root = ET.fromstring(z.read(opf))
        metadata = {}
        for x in root.iter():
            tag = x.tag.split('}')[-1]
            if tag in ['title','creator','language','identifier','date','rights']:
                metadata[tag] = ''.join(x.itertext()).strip()
        manifest = {x.attrib['id']:x.attrib['href'] for x in root.iter() if x.tag.endswith('}item')}
        for item in root.iter():
            if not item.tag.endswith('}itemref'): continue
            source = str(PurePosixPath(opf).parent / manifest[item.attrib['idref']])
            doc = ET.fromstring(z.read(source))
            headings = [' '.join(''.join(x.itertext()).split()) for x in doc.iter() if x.tag.split('}')[-1] in ['h1','h2','h3']]
            heading = next((h for h in headings if re.match(r'^CHAPTER [IVX]+\.',h)), None)
            if not heading: continue
            chapter = len(chapters) + 1
            chapters.append({'chapter':chapter,'title':heading,'source':source})
            paras = [' '.join(''.join(x.itertext()).split()) for x in doc.iter() if x.tag.split('}')[-1]=='p']
            for index, text in enumerate(paras,1):
                if not text: continue
                matched = []
                for name, terms in ALIASES.items():
                    # Restrict ambiguous royal and cat titles to their story contexts.
                    if name in ['King of Hearts','Queen of Hearts'] and chapter < 6: continue
                    if name == 'Cheshire Cat' and chapter not in [6,8]: continue
                    if any(re.search(r'(?<!\w)'+re.escape(term)+r'(?!\w)',text) for term in terms): matched.append(name)
                rows.append({'id':f'c{chapter:02d}p{index:03d}','chapter':chapter,'paragraph':index,'source':source,'text':text,'characters':matched})
    save(DATA/'book.json',{'metadata':metadata,'sha256':hashlib.sha256(target.read_bytes()).hexdigest(),'chapters':chapters})
    save(DATA/'paragraphs.json',rows)
    roster = [{'name':n,'aliases':a,'paragraphs':[r['id'] for r in rows if n in r['characters']]} for n,a in ALIASES.items()]
    save(DATA/'characters.json',roster)
    # Cover rare characters first, then balance evidence counts and chapter coverage.
    selected, memberships = [], {n:[] for n in ALIASES}
    candidates = [r for r in rows if r['characters'] and len(r['text']) <= 4000]
    while len(selected) < 24:
        chosen = None
        for n in sorted(ALIASES,key=lambda n:(len(memberships[n]),len(next(c['paragraphs'] for c in roster if c['name']==n)),n)):
            if len(memberships[n]) >= 6: continue
            options = [r for r in candidates if n in r['characters'] and r['id'] not in {s['id'] for s in selected}]
            if not options: continue
            seen = {r['chapter'] for r in selected if r['id'] in memberships[n]}
            chosen = max(options,key=lambda r:(r['chapter'] not in seen,sum(not memberships[c] for c in r['characters']),sum(1/(1+len(memberships[c])) for c in r['characters']),min(len(r['text']),1000),-r['chapter'],-r['paragraph']))
            break
        if chosen is None: break
        selected.append(chosen)
        for n in chosen['characters']:
            if len(memberships[n]) < 6: memberships[n].append(chosen['id'])
    # Reuse selected paragraphs without exceeding six evidence items per character.
    for n in memberships:
        for r in selected:
            if n in r['characters'] and r['id'] not in memberships[n] and len(memberships[n]) < 6: memberships[n].append(r['id'])
    stats = {'unique_passages':len(selected),'characters':sum(len(r['text']) for r in selected),'words':sum(len(r['text'].split()) for r in selected),'estimated_tokens_chars_div_4':sum(estimate(r['text']) for r in selected),'estimate_is_not_actual_usage':True,'account_remaining_quota':None,'quota_note':'Not available from models/embedContent; successful requests do not reveal remaining quota.','max_unique_passages':24,'max_passages_per_character':6}
    save(DATA/'selection.json',{'passages':selected,'memberships':memberships,'usage_estimate':stats})
    print(json.dumps(stats,ensure_ascii=False))
    for n,ids in memberships.items(): print(n,len(ids),ids)

def key_from(path):
    for line in Path(path).read_text().splitlines():
        match = re.match(r'\s*(?:export\s+)?GEMINI_API_KEY\s*=\s*(.*)',line)
        if match: return match[1].strip().strip('\"\'')
    raise ValueError('GEMINI_API_KEY missing')

def request(key, endpoint, payload=None):
    # Keep credentials out of process arguments, files, and logs.
    config = 'header = '+json.dumps('x-goog-api-key: '+key)+'\n'
    args = ['/usr/bin/curl','--silent','--show-error','--connect-timeout','10','--max-time','45','--config','-','--write-out','\nHTTP_STATUS:%{http_code}','https://generativelanguage.googleapis.com/v1beta/'+endpoint]
    if payload is not None:
        args += ['--header','Content-Type: application/json','--data-binary',json.dumps(payload)]
    p = subprocess.run(args,input=config,text=True,capture_output=True)
    body,_,status = p.stdout.rpartition('\nHTTP_STATUS:')
    try: response=json.loads(body)
    except ValueError: response={'error':{'message':(p.stderr or body).replace(key,'[REDACTED]')[:1500]}}
    status=int(status or 0)
    event={'time':datetime.now(timezone.utc).isoformat(),'endpoint':endpoint,'http_status':status,'usageMetadata':response.get('usageMetadata'),'billable_token_count':response.get('billableTokenCount')}
    if status != 200: event['error']=response.get('error')
    with (DATA/'api_usage.jsonl').open('a') as f: f.write(json.dumps(event,ensure_ascii=False)+'\n')
    if status != 200: raise RuntimeError(json.dumps(event,ensure_ascii=False))
    return response

def cache_path(text):
    signature=json.dumps({'model':MODEL,'task':'SEMANTIC_SIMILARITY','text':text},sort_keys=True)
    return CACHE/(hashlib.sha256(signature.encode()).hexdigest()+'.json')

def embed(env, limit):
    CACHE.mkdir(exist_ok=True)
    key=key_from(env)
    catalog=request(key,'models?pageSize=1000')
    models=[m for m in catalog.get('models',[]) if 'embedContent' in m.get('supportedGenerationMethods',[])]
    save(DATA/'embedding_models.json',models)
    if MODEL not in [m['name'] for m in models]: raise RuntimeError('Configured model is not listed; inspect embedding_models.json before changing models.')
    passages=load(DATA/'selection.json')['passages']
    # The first short test is a real selected passage, so it counts toward the cap.
    passages=sorted(passages,key=lambda r:(len(r['text']),r['id']))
    count=0
    for r in passages:
        path=cache_path(r['text'])
        if path.exists(): continue
        if count >= limit: break
        payload={'model':MODEL,'content':{'parts':[{'text':r['text']}]},'taskType':'SEMANTIC_SIMILARITY'}
        response=request(key,MODEL+':embedContent',payload)
        values=response.get('embedding',{}).get('values',[])
        if not values or not all(isinstance(v,(int,float)) and math.isfinite(v) for v in values): raise RuntimeError('Invalid embedding response')
        save(path,{'model':MODEL,'taskType':'SEMANTIC_SIMILARITY','passage_id':r['id'],'text_sha256':hashlib.sha256(r['text'].encode()).hexdigest(),'response':response})
        print('Cached',r['id'],'dimension',len(values),'usage',response.get('usageMetadata'),flush=True)
        count+=1
        time.sleep(1)
    print('Cached selected passages:',sum(cache_path(r['text']).exists() for r in passages),'of',len(passages))

if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('stage',choices=['prepare','embed'])
    parser.add_argument('--epub',default=str(ROOT.parent/'爱丽丝梦游仙境.epub'))
    parser.add_argument('--env',default=str(ROOT.parent/'api.env'))
    parser.add_argument('--limit',type=int,default=1)
    args=parser.parse_args()
    if args.stage=='prepare': prepare(args.epub)
    else: embed(args.env,max(0,min(args.limit,24)))
