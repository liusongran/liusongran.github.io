#!/usr/bin/env python3
"""Official-source sample collector. No model or subscription credentials required."""
import argparse, concurrent.futures, datetime, hashlib, json, os, pathlib, re, time
from urllib.parse import urljoin, urlparse
import requests
from bs4 import BeautifulSoup

ROOT = pathlib.Path(__file__).resolve().parent
def stamp(): return datetime.datetime.now(datetime.timezone.utc).isoformat()
def clean(s): return re.sub(r'\s+', ' ', s).strip()
def text(e): return clean(e.get_text(' ', strip=True)) if e else ''
def dump(p, data):
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp=p.with_suffix(p.suffix+'.tmp'); tmp.write_text(json.dumps(data,ensure_ascii=False,indent=2)+'\n'); os.replace(tmp,p)
def get(url):
    error=None
    for attempt in range(2):
        try:
            r=requests.get(url,timeout=(12,40),headers={'User-Agent':'PaperRadar/0.1 (personal academic bibliography)'})
            r.raise_for_status()
            if r.status_code!=200: raise RuntimeError('Unexpected HTTP '+str(r.status_code))
            if any(x in r.text[:3000].lower() for x in ["making sure you're not a bot",'making sure you&#39;re not a bot','just a moment...']): raise RuntimeError('Access challenge, not a paper list')
            return r
        except Exception as e:
            error=e
            if getattr(getattr(e,'response',None),'status_code',None) in (401,403,429): break
            time.sleep(1+attempt)
    raise RuntimeError(str(error))

def parse(source, content):
    soup=BeautifulSoup(content,'html.parser'); kind=source['parser']; rows=[]
    def add(title, authors='', node=None, url=None, track=''):
        title=clean(title).lstrip('★☆⭐🏅 ')
        if len(title)<12: return
        links=[urljoin(source['url'],a['href']) for a in node.select('a[href]')] if node else []
        doi=next((re.search(r'10\.\d{4,9}/[^?#\s]+',u).group(0).replace('epdf/','') for u in links if re.search(r'10\.\d{4,9}/[^?#\s]+',u)),None)
        pdf=next((u for u in links if re.search(r'\.pdf(?:$|\?)|/doi/epdf/',u,re.I) and not re.search('slides|frontmatter|contents',u,re.I)),None)
        rows.append({'title':title,'authors':[authors] if authors else [],'venue':source['venue'],'year':source['year'],'source_url':url or source['url'],'list_url':source['url'],'doi':doi,'pdf_url':pdf,'publication_status':track or source.get('publication_status','官网名单'),'metadata_level':'official_list'})
    if kind=='usenix':
        for node in soup.select('article.node-paper'):
            a=node.select_one('h2 a[href]')
            if not a or re.search('keynote|opening|invited|closing',a['href'],re.I):continue
            authors=node.select_one('.field-name-field-paper-people-text') or node.select_one('.field-name-field-presented-by')
            add(text(a),text(authors),node,urljoin(source['url'],a['href']))
    elif kind=='rtss':
        for node in soup.select('li.mb-2.ps-3'):
            author=node.select_one('small.fw-light'); labels=[text(x) for x in node.select('small') if x!=author]
            copy=BeautifulSoup(str(node),'html.parser')
            for x in copy.select('small,span[aria-hidden]'):x.decompose()
            title=text(copy)
            add(title,text(author),node,track='；'.join(labels) or '正式议程研究论文')
    elif kind=='rtas':
        for node in soup.select('p'):
            title=node.find('strong',recursive=False)
            if not title or len(text(title))<15:continue
            author=text(node)[len(text(title)):].strip()
            if not author or '(' not in author:continue
            add(text(title),author,node,track='短报告/Journal-first' if re.search('Work-in-Progress|Journal-First',text(title),re.I) else '正式议程论文')
    elif kind=='eurosys':
        for tr in soup.select('tr'):
            cells=tr.find_all('td',recursive=False)
            if len(cells)==2:add(text(cells[0]),text(cells[1]),tr)
    elif kind=='sosp':
        for title in soup.select('li > b'):
            add(text(title),text(title.parent.find('em')),title.parent)
    elif kind=='paper_div':
        for node in soup.select('div.paper'):
            add(text(node.select_one('.paper-title')),text(node.select_one('.paper-authors')),node)
    elif kind=='mobicom':
        for node in soup.select('.acceptedpapers li'):
            add(text(node.find('b')),re.sub('^Authors:\\s*','',text(node.select_one('.pauthors'))),node)
    elif kind=='sensys':
        for node in soup.select('ul.list-unstyled.ms-4 > li'):
            add(text(node.select_one('p strong')),text(node.select_one('span.text-black-50')),node)
    elif kind=='date':
        for node in soup.select('tr'):
            cells=node.find_all('td',recursive=False)
            if len(cells)!=3 or not re.match(r'TS\d+\.\d+',text(cells[1])):continue
            title=cells[2].find('b'); raw=text(cells[2]);author=''
            if 'Authors:' in raw:author=raw.split('Authors:',1)[1].split('Abstract',1)[0].strip()
            add(text(title),author,node)
    elif kind=='ndss':
        for node in soup.select('div.pt-cv-content-item'):
            title=node.select_one('h2.pt-cv-title a[href]')
            if title:add(text(title),text(node.select_one('.pt-cv-ctf-display_authors .pt-cv-ctf-value')),node,urljoin(source['url'],title['href']))
    elif kind=='emsoft':
        for marker in soup.select('li.color-EMSOFT'):
            card=marker.find_parent('div',class_='card')
            if not card:continue
            for node in card.select('.card-body ul'):
                cells=node.find_all('li',recursive=False)
                if len(cells)<2:continue
                author=node.find_next_sibling('p')
                add(text(cells[1]),re.sub(r'^Authors:\s*','',text(author)),node,track='LBR' if 'LBR' in text(cells[0]) else 'EMSOFT正式议程论文')
    elif kind=='selector':
        for node in soup.select(source['selector']):
            add(text(node.select_one(source['title_selector'])),text(node.select_one(source['authors_selector'])) if source.get('authors_selector') else '',node)
    else:raise RuntimeError('No validated parser for '+kind)
    unique={}
    for row in rows:
        key=re.sub(r'\W+','',row['title'].casefold())
        if key not in unique:unique[key]=row
    return list(unique.values())

def collect(source, out, limit):
    start=stamp(); status={'venue':source['venue'],'year':source['year'],'url':source.get('url'),'checked_at':start,'note':source.get('note','')}
    try:
        if source.get('disabled_reason'):raise RuntimeError(source['disabled_reason'])
        r=get(source['url']);raw=out/'source-snapshots'/(source['venue'].replace(' ','_')+'.html');raw.parent.mkdir(parents=True,exist_ok=True);raw.write_bytes(r.content)
        rows=parse(source,r.content)
        if not rows:raise RuntimeError('Parser returned zero papers; source requires review')
        status.update(status='ok',listed_count=len(rows),sample_count=min(limit,len(rows)),snapshot_sha256=hashlib.sha256(r.content).hexdigest())
        rows=rows[:limit]
        for row in rows:
            row['id']=hashlib.sha256((row['venue']+str(row['year'])+row['title'].casefold()).encode()).hexdigest()[:16]
            folder=out/'library'/row['venue'].replace(' ','_')/str(row['year'])/row['id'];folder.mkdir(parents=True,exist_ok=True)
            old=folder/'metadata.json'; previous=json.loads(old.read_text()) if old.exists() else {}
            row.update(first_seen=previous.get('first_seen',start),last_seen=start,download_status=previous.get('download_status','pending'),pdf_sha256=previous.get('pdf_sha256'),pdf_url=row['pdf_url'] or previous.get('pdf_url'))
            dump(old,row)
        return rows,status
    except Exception as e:
        status.update(status='error',error=str(e)[:500],listed_count=None,sample_count=0);return [],status

def download(row, out):
    folder=out/'library'/row['venue'].replace(' ','_')/str(row['year'])/row['id'];target=folder/'paper.pdf'
    if target.exists() and row.get('pdf_sha256')==hashlib.sha256(target.read_bytes()).hexdigest():return row
    try:
        if not row.get('pdf_url') and row['source_url']!=row['list_url']:
            r=get(row['source_url']);s=BeautifulSoup(r.content,'html.parser')
            titles=s.select('meta[name="citation_title"]')
            authors=[m.get('content','') for m in s.select('meta[name="citation_author"]')]
            if authors:row['authors']=authors
            pdf=s.select_one('meta[name="citation_pdf_url"]')
            if pdf:row['pdf_url']=urljoin(r.url,pdf['content'])
            else:
                for a in s.select('a[href]'):
                    u=urljoin(r.url,a['href'])
                    if u.lower().endswith('.pdf') and ('/system/files/' in u or 'ndss-symposium.org' in urlparse(u).netloc) and not re.search('slide|presentation|poster',u,re.I):row['pdf_url']=u;break
        if not row.get('pdf_url'):
            row['download_status']='no_public_pdf_link';return row
        with requests.get(row['pdf_url'],stream=True,timeout=(12,45),headers={'User-Agent':'PaperRadar/0.1'}) as r:
            r.raise_for_status();data=bytearray()
            for chunk in r.iter_content(131072):
                data.extend(chunk)
                if len(data)>30*1024*1024:raise RuntimeError('PDF exceeds sample limit of 30 MiB')
        if not data.startswith(b'%PDF-') or b'%%EOF' not in data[-8192:]:raise RuntimeError('Response is not a complete PDF')
        part=target.with_suffix('.part');part.write_bytes(data);os.replace(part,target)
        row.update(download_status='downloaded',pdf_bytes=len(data),pdf_sha256=hashlib.sha256(data).hexdigest(),downloaded_at=stamp())
    except Exception as e:row.update(download_status='failed',download_error=str(e)[:300])
    finally:dump(folder/'metadata.json',row)
    return row

def main():
    ap=argparse.ArgumentParser();ap.add_argument('--root',type=pathlib.Path,default=ROOT);ap.add_argument('--per-venue',type=int,default=8);ap.add_argument('--download-per-venue',type=int,default=1);args=ap.parse_args();out=args.root
    sources=json.loads((out/'sources.json').read_text());rows=[];statuses=[]
    with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool:
        for result,status in pool.map(lambda s:collect(s,out,args.per_venue),sources):
            rows+=result;statuses.append(status);print(json.dumps(status,ensure_ascii=False),flush=True)
    # Persist metadata before any potentially slow PDF transfer.
    def export():
        public=[{k:v for k,v in r.items() if k not in ('pdf_sha256','download_error','pdf_bytes')} for r in rows]
        catalog={'schema_version':1,'schedule':{'timezone':'Asia/Shanghai','time':'09:00','enabled':False},'last_successful_run':stamp() if all(s['status']=='ok' for s in statuses) else None,'last_run':stamp(),'status':'sample_complete' if all(s['status']=='ok' for s in statuses) else 'partial','sample_per_venue':args.per_venue,'venues':[s['venue'] for s in sources],'sources':statuses,'papers':public}
        dump(out/'catalog.json',catalog)
    export()
    for source in sources:
        candidates=[r for r in rows if r['venue']==source['venue']]
        # Prefer explicit public PDF links for the first download.
        candidates.sort(key=lambda r:not bool(r.get('pdf_url')))
        for row in candidates[:args.download_per_venue]:
            download(row,out);print(row['venue'],row['download_status'],row['title'],flush=True);export();time.sleep(1)
    print('FINISHED',len(rows),'papers;',sum(s['status']=='ok' for s in statuses),'sources;',sum(r['download_status']=='downloaded' for r in rows),'PDFs',flush=True)
if __name__=='__main__':main()
