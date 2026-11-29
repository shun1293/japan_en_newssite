import json, datetime as dt, hashlib, time, re, html
from pathlib import Path
from urllib.parse import urlencode
import concurrent.futures
from publishers import collect_publishers, SOURCES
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
preferred={s[0] for s in SOURCES}
seen={a['id'] for a in old}
seen_urls={a.get('url','').split('?')[0] for a in old}
remaining=max(0,10-sum(a.get('slot')==slot and a.get('source') in preferred for a in old))
translator=LocalTranslator(); added=[]
publisher_counts={}; category_counts={}
for a in old:
 if a.get('slot')==slot and a.get('source') in preferred:
  publisher_counts[a['source']]=publisher_counts.get(a['source'],0)+1
  category_counts[a['category']]=category_counts.get(a['category'],0)+1
quota={'Entertainment':7,'Trending':3,'Business':2,'Technology':2,'Culture':2}
candidates=collect_publishers() if remaining else []
for relaxed in (False,True):
 for a in candidates:
  if len(added)>=remaining: break
  key=hashlib.sha256(a['japanese'].encode()).hexdigest()[:20]
  if key in seen or a['url'] in seen_urls: continue
  if publisher_counts.get(a['source'],0)>=(4 if a.get('comedy') else (3 if relaxed else 2)): continue
  if not relaxed and category_counts.get(a['category'],0)>=quota.get(a['category'],2): continue
  try:
   title=translator.translate(a['japanese'])
   if not title or title==a['japanese']: continue
   summary=''
   if a.get('raw'):
    try: summary=translator.translate(a['raw']) or ''
    except Exception as exc: print('summary translation failed',exc,flush=True)
   item=dict(a,id=key,title=title,summary=summary,added=now.isoformat(),slot=slot)
   item.pop('raw',None); item.pop('rank_score',None)
   added.append(item); seen.add(key); seen_urls.add(a['url'])
   publisher_counts[a['source']]=publisher_counts.get(a['source'],0)+1
   category_counts[a['category']]=category_counts.get(a['category'],0)+1
  except Exception as exc:
   print('translation failed',exc,flush=True)
   if translator.model is None: break
 if len(added)>=remaining: break
path.write_text(json.dumps(added+old,ensure_ascii=False,indent=2))
print('Added',len(added),'from preferred publishers',flush=True)
if remaining and not added: print('WARNING: no new translated news; retaining existing feed')
