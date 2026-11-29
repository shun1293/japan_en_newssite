"""Read public publisher front pages in editorial order; do not bypass access controls."""
import re, concurrent.futures, datetime as dt
from urllib.parse import urljoin, urlsplit
from urllib.robotparser import RobotFileParser
import requests
from bs4 import BeautifulSoup
from thumbnails import usable
UA='JapanDaily/1.0'
SOURCES=[
 ('Tospo','https://www.tokyo-sports.co.jp/',r'/articles/-/\d+', 'Entertainment',[]),
 ('Bunshun Online','https://bunshun.jp/',r'/articles/-/\d+', 'Trending',['https://bunshun.jp/list/ranking/realtime']),
 ('Shueisha Online','https://shueisha.online/',r'/articles/-/\d+', 'Trending',['https://shueisha.online/list/ranking/articles-daily']),
 ('ENCOUNT','https://encount.press/',r'/archives/\d+', 'Entertainment',[]),
 ('ORICON NEWS','https://www.oricon.co.jp/',r'/news/\d+', 'Entertainment',['https://www.oricon.co.jp/news/']),
 ('Nikkan Sports','https://www.nikkansports.com/entertainment/',r'/entertainment/(?:[^/]+/)*news/\d+\.html', 'Entertainment',[]),
 ('Sanspo','https://www.sanspo.com/',r'/article/\d{8}-[A-Za-z0-9]+', 'Entertainment',[]),
 ('Diamond Online','https://diamond.jp/',r'/articles/-/\d+', 'Business',[]),
]
def allowed(page, session):
    u=urlsplit(page)
    robots=u.scheme+'://'+u.netloc+'/robots.txt'
    try:
        res=session.get(robots,timeout=8)
        if res.status_code in (404,410): return True
        if res.status_code!=200: return False
        rp=RobotFileParser(); rp.parse(res.text.splitlines())
        return rp.can_fetch(UA,page)
    except requests.RequestException: return False
def norm(s): return re.sub(r'\s+',' ',s or '').strip()
COMEDY_PATTERN=r'お笑い|芸人|漫才|コント|落語|バラエティ|バラエティー|Ｍ[－ー-]?１|M[-‐‑–]?1|キングオブコント|R[-‐‑–]?1|ＴＨＥ\s*Ｗ|THE\s*W|水曜日のダウンタウン|ダウンタウン|千鳥|かまいたち|有吉弘行|明石家さんま|ナインティナイン|オードリー|サンドウィッチマン|霜降り明星|さらば青春の光|見取り図|マヂカルラブリー|ラヴィット|アメトーーク|ロンドンハーツ|しゃべくり007|ゴッドタン|イッテQ|月曜から夜ふかし|さんま御殿|テレビ千鳥|相席食堂|有吉の壁|向上委員会|トーク番組|バラエティー番組'
def comedy(title): return bool(re.search(COMEDY_PATTERN,title or '',re.I))
def classify(title, default):
    if comedy(title): return 'Entertainment'
    if re.search(r'AI|ＡＩ|半導体|テクノロジー|ロボット|生成技術|ChatGPT|データセンター',title,re.I): return 'Technology'
    if re.search(r'工芸|陶芸|漆器|茶道|美術|展覧会|クラシック|伝統文化|民藝|デザイン',title): return 'Culture'
    if re.search(r'企業|経営|社長|起業|投資|買収|業界|賃金|年収|ビジネス',title): return 'Business'
    if re.search(r'俳優|女優|芸能|アイドル|結婚|離婚|熱愛|不倫|ドラマ|映画|タレント|芸人|歌手|番組|テレビ',title): return 'Entertainment'
    return default
def affinity(title, category):
    score={'Entertainment':8,'Trending':8,'Culture':6,'Business':5,'Technology':5}.get(category,0)
    if re.search(r'不倫|熱愛|離婚|騒動|炎上|告白|暴露|交際|結婚|反響|話題|SNS|バズ',title,re.I): score+=12
    if re.search(r'工芸|民藝|茶道|美術|クラシック|AI|生成|起業|新事業',title,re.I): score+=10
    if re.search(r'競馬|競輪|ボートレース|パチスロ|競艇|試合結果|プロ野球|ＭＬＢ|MLB|相撲|格闘技|ボクシング|サッカー|選挙|国会|政党|首相',title,re.I): score-=22
    if comedy(title): score+=65
    return score
def collect_one(spec):
    name,home,pattern,default,extra=spec
    out={}
    with requests.Session() as s:
        s.headers.update({'User-Agent':UA,'Accept':'text/html,application/xhtml+xml'})
        for page_index,page in enumerate([home]+extra):
            if not allowed(page,s):
                print(name,'robots unavailable/disallowed',page,flush=True); continue
            try:
                response=s.get(page,timeout=15); response.raise_for_status()
                soup=BeautifulSoup(response.content,'html.parser')
                for bad in soup.select('header nav, footer, script, style, noscript'): bad.decompose()
                rank=0
                for a in soup.select('a[href]'):
                    url=urljoin(response.url,a['href'])
                    u=urlsplit(url)
                    if u.hostname and u.hostname.removeprefix('www.')!=urlsplit(home).hostname.removeprefix('www.'): continue
                    if not re.fullmatch(pattern+r'/?',u.path): continue
                    url=u._replace(query='',fragment='').geturl()
                    title=''
                    for selector in ('h1,h2,h3,h4','[class*="title"]','[class*="headline"]'):
                        node=a.select_one(selector)
                        if node: title=norm(node.get_text(' ',strip=True)); break
                    img=a.select_one('img')
                    if len(title)<12: title=norm(a.get('title') or a.get('aria-label') or a.get_text(' ',strip=True))
                    if len(title)<12 and img: title=norm(img.get('alt'))
                    if len(title)<12 or not re.search(r'[ぁ-んァ-ン一-龯]',title): continue
                    if re.match(r'^(PR|ＰＲ|広告|Sponsored)[\s:：】　]',title,re.I): continue
                    if url in out:
                        if 'ranking' in page:
                            out[url]['featured']=True
                            out[url]['prominence']=max(out[url]['prominence'],72)
                            out[url]['rank_score']=max(out[url]['rank_score'],72+affinity(title,out[url]['category']))
                        continue
                    rank+=1
                    context=' '.join(str(p.get('class',''))+' '+str(p.get('id','')) for p in list(a.parents)[:4] if getattr(p,'name',None))
                    if re.search(r'sponsor|advertisement|(?:^|[ _-])pr(?:[ _-]|$)',context,re.I): continue
                    featured=bool(re.search(r'pickup|pick-up|featured|hero|ranking|top-news|mainvisual|slider|carousel',context,re.I)) or (page_index>0 and 'ranking' in page) or (page_index==0 and rank<=5)
                    score=(80 if featured else 48)-min(rank,35)*1.2
                    if page_index>0 and 'ranking' not in page: score-=12
                    thumb=''
                    if img:
                        for attr in ('data-src','data-lazy-src','data-original','src'):
                            v=img.get(attr)
                            if v and usable(urljoin(response.url,v)): thumb=urljoin(response.url,v); break
                    desc=a.select_one('[class*="description"],[class*="summary"],[class*="excerpt"]')
                    raw=norm(desc.get_text(' ',strip=True))[:300] if desc else ''
                    cat=classify(title,default)
                    out[url]=dict(japanese=title[:450],url=url,source=name,category=cat,thumbnail=thumb,raw=raw,prominence=round(score,1),featured=featured,comedy=comedy(title),rank_score=score+affinity(title,cat))
                    if rank>=35: break
                print(name,page,len(out),'candidates',flush=True)
            except Exception as e: print(name,page,str(e),flush=True)
    return list(out.values())
def collect_publishers():
    with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool:
        batches=list(pool.map(collect_one,SOURCES))
    return sorted([a for b in batches for a in b],key=lambda a:a['rank_score'],reverse=True)
