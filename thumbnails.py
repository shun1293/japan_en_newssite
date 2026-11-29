"""Collect publisher-provided preview image URLs; never download or republish image files."""
import concurrent.futures, json, re, time
from html.parser import HTMLParser
from urllib.parse import urljoin, urlsplit
from urllib.request import Request, urlopen
from pathlib import Path
class Preview(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.images=[]
    def handle_starttag(self, tag, attrs):
        a=dict(attrs)
        if tag=='meta' and (a.get('property') or a.get('name') or '').lower() in ('og:image','og:image:url','og:image:secure_url','twitter:image','twitter:image:src'):
            self.images.append(a.get('content',''))
        if tag=='link' and a.get('rel','').lower()=='image_src':
            self.images.append(a.get('href',''))
def usable(url):
    try:
        u=urlsplit(url)
        return u.scheme=='https' and bool(u.hostname) and not re.search(r'(?:logo|favicon|placeholder|noimage|no_image|default_og|ogp_default|ogp_common|default\.png|ogp\.png|sprite)',u.path,re.I)
    except ValueError:
        return False
def rss_image(entry, base):
    for obj in entry.get('media_thumbnail',[])+entry.get('media_content',[])+entry.get('enclosures',[]):
        if obj.get('type','').startswith('audio') or obj.get('type','').startswith('video'): continue
        if obj.get('medium','') in ('audio','video'): continue
        u=urljoin(base,obj.get('url') or obj.get('href') or '')
        if (obj.get('url') or obj.get('href')) and usable(u): return u
    return ''
def lookup(article):
    if article.get('source_listing') or article.get('thumbnail'): return ''
    url=article.get('url','')
    if not url.startswith('https://'): return ''
    try:
        req=Request(url,headers={'User-Agent':'JapanDaily/1.0 (news preview reader)','Accept':'text/html,application/xhtml+xml'})
        with urlopen(req,timeout=8) as response:
            if 'text/html' not in response.headers.get('Content-Type','').lower(): return ''
            page=response.read(1200000).decode(response.headers.get_content_charset() or 'utf-8',errors='replace')
            parser=Preview(); parser.feed(page)
            for img in parser.images:
                if img:
                    u=urljoin(response.geturl(),img)
                    if usable(u): return u
    except Exception as e:
        print('Preview unavailable:',article.get('id'),str(e),flush=True)
    return ''
def main():
    path=Path('news.json')
    articles=json.loads(path.read_text())
    pending=[a for a in articles if not a.get('thumbnail') and not a.get('source_listing')]
    with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool:
        for a,url in zip(pending,pool.map(lookup,pending)):
            if url: a['thumbnail']=url
    path.write_text(json.dumps(articles,ensure_ascii=False,indent=2))
    print('Publisher image URLs:',sum(bool(a.get('thumbnail')) for a in articles),'/',len(articles),flush=True)
if __name__=='__main__': main()
