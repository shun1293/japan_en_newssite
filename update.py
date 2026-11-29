import json, datetime as dt, hashlib, time, re, html
from pathlib import Path
from urllib.parse import urlencode
import concurrent.futures
from thumbnails import rss_image
import feedparser, requests
import torch
from transformers import MarianMTModel, MarianTokenizer
class LocalTranslator:
 def __init__(self):
  self.model=None
 def translate(self,text):
  if not text: return ''
  if self.model is None:
   torch.set_num_threads(2)
   name='Helsinki-NLP/opus-mt-ja-en'
   self.tokenizer=MarianTokenizer.from_pretrained(name)
   self.model=MarianMTModel.from_pretrained(name).eval()
  inp=self.tokenizer(text,return_tensors='pt',truncation=True,max_length=384)
  with torch.inference_mode():
   result=self.model.generate(**inp,max_new_tokens=256,num_beams=4)
  return self.tokenizer.decode(result[0],skip_special_tokens=True)
now=dt.datetime.now(dt.timezone(dt.timedelta(hours=9)))
path=Path('news.json')
old=[a for a in json.loads(path.read_text()) if dt.datetime.fromisoformat(a['added'])>now-dt.timedelta(days=3)]
slot=now.date().isoformat()+'-'+str(max([h for h in (4,11,16) if h<=now.hour],default=0))
if now.hour<4: slot=(now.date()-dt.timedelta(days=1)).isoformat()+'-16'
feeds={'Entertainment':'https://news.yahoo.co.jp/rss/topics/entertainment.xml','Trending':'https://news.yahoo.co.jp/rss/topics/domestic.xml','Business':'https://news.yahoo.co.jp/rss/topics/business.xml','Technology':'https://news.yahoo.co.jp/rss/topics/it.xml','Culture':'https://news.google.com/rss/search?q=工芸+OR+文化+OR+音楽+when:1d&hl=ja&gl=JP&ceid=JP:ja'}
queries={'Entertainment':'芸能 OR エンタメ OR 芸能人','Trending':'話題 OR トレンド OR SNS','Business':'企業 OR ビジネス','Technology':'AI OR テクノロジー','Culture':'工芸 OR 文化 OR 音楽'}
sources=list(feeds.items())+[('Culture','https://news.yahoo.co.jp/rss/topics/life.xml'),('Culture','https://news.yahoo.co.jp/rss/topics/science.xml')]+[(cat,'https://news.google.com/rss/search?'+urlencode({'q':q+' when:1d','hl':'ja','gl':'JP','ceid':'JP:ja'})) for cat,q in queries.items()]
def collect(item):
 cat,url=item
 results=[]
 try:
  r=requests.get(url,timeout=12,headers={'User-Agent':'Mozilla/5.0'});r.raise_for_status()
  for e in feedparser.parse(r.content).entries[:25]:
   results.append((cat,url,e))
  print(cat,url,len(results),flush=True)
 except Exception as exc: print(cat,str(exc),flush=True)
 return results
seen={a['id'] for a in old}; candidates=[]
with concurrent.futures.ThreadPoolExecutor(max_workers=5) as pool:
 batches=list(pool.map(collect,sources))
for batch in batches:
 for cat,url,e in batch:
   key=hashlib.sha256(e.title.encode()).hexdigest()[:20]
   if key in seen: continue
   raw=html.unescape(re.sub('<[^>]+>',' ',e.get('summary',''))).strip() if 'yahoo' in url else ''
   candidates.append(dict(id=key,japanese=e.title,url=e.link,category=cat,source=e.get('source',{}).get('title','Yahoo! Japan' if 'yahoo' in url else 'Google News'),raw=raw[:500],thumbnail=rss_image(e,e.link),added=now.isoformat(),slot=slot))
   seen.add(key)
translator=LocalTranslator(); added=[]
quota={'Entertainment':4,'Trending':2,'Business':1,'Technology':1,'Culture':2}
remaining=max(0,10-sum(a.get('slot')==slot for a in old))
for a in candidates:
 if len(added)>=remaining: break
 if quota[a['category']]<=0: continue
 try:
  a['title']=translator.translate(a['japanese'])
  if not a['title'] or a['title']==a['japanese']: continue
  raw=a.pop('raw',''); a['summary']=''
  if raw:
   try: a['summary']=translator.translate(raw) or ''
   except Exception as exc: print('summary translation failed',exc)
  added.append(a); quota[a['category']]-=1; time.sleep(0.5)
 except Exception as exc:
  print('translation failed',exc,flush=True)
  if translator.model is None: break
path.write_text(json.dumps(added+old,ensure_ascii=False,indent=2))
print('Added',len(added))
if not added and remaining: print('WARNING: no new translated news; retaining existing feed')
