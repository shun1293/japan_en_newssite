import json, datetime as dt, hashlib, time, re, html
from pathlib import Path
import feedparser, requests
from deep_translator import GoogleTranslator
now=dt.datetime.now(dt.timezone(dt.timedelta(hours=9)))
path=Path('news.json')
old=[a for a in json.loads(path.read_text()) if dt.datetime.fromisoformat(a['added'])>now-dt.timedelta(days=3)]
slot=now.date().isoformat()+'-'+str(max([h for h in (4,11,16) if h<=now.hour],default=0))
if now.hour<4: slot=(now.date()-dt.timedelta(days=1)).isoformat()+'-16'
feeds={'Entertainment':'https://news.yahoo.co.jp/rss/topics/entertainment.xml','Trending':'https://news.yahoo.co.jp/rss/topics/domestic.xml','Business':'https://news.yahoo.co.jp/rss/topics/business.xml','Technology':'https://news.yahoo.co.jp/rss/topics/it.xml','Culture':'https://news.google.com/rss/search?q=工芸+OR+文化+OR+音楽+when:1d&hl=ja&gl=JP&ceid=JP:ja'}
seen={a['id'] for a in old}; candidates=[]
for cat,url in feeds.items():
 try:
  r=requests.get(url,timeout=20); r.raise_for_status()
  for e in feedparser.parse(r.content).entries[:35]:
   key=hashlib.sha256(e.title.encode()).hexdigest()[:20]
   if key in seen: continue
   raw=html.unescape(re.sub('<[^>]+>',' ',e.get('summary',''))).strip() if 'yahoo' in url else ''
   candidates.append(dict(id=key,japanese=e.title,url=e.link,category=cat,source=e.get('source',{}).get('title','Yahoo! Japan' if 'yahoo' in url else 'Google News'),raw=raw[:500],added=now.isoformat(),slot=slot))
   seen.add(key)
 except Exception as exc: print(cat,exc)
translator=GoogleTranslator(source='ja',target='en'); added=[]
quota={'Entertainment':4,'Trending':2,'Business':1,'Technology':1,'Culture':2}
remaining=max(0,10-sum(a.get('slot')==slot for a in old))
for a in candidates:
 if len(added)>=remaining: break
 if quota[a['category']]<=0: continue
 try:
  a['title']=translator.translate(a['japanese']); a['summary']=translator.translate(a.pop('raw')) if a['raw'] else ''; a.pop('raw',None); added.append(a); quota[a['category']]-=1; time.sleep(1)
 except Exception as exc: print('translation failed',exc)
path.write_text(json.dumps(added+old,ensure_ascii=False,indent=2))
print('Added',len(added))
if not added and remaining and not old: raise RuntimeError('No translated news available')
