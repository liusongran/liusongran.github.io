#!/usr/bin/env python3
"""Generate a public RSS 2.0 feed from the Paper Radar catalogue."""
import datetime, email.utils, json, pathlib, xml.etree.ElementTree as ET
from urllib.parse import urlparse
ROOT=pathlib.Path(__file__).resolve().parent
BASE='https://liusongran.github.io/paper-radar/'

def rfc2822(value):
    try: dt=datetime.datetime.fromisoformat(value.replace('Z','+00:00'))
    except (ValueError,AttributeError):dt=datetime.datetime.now(datetime.timezone.utc)
    return email.utils.format_datetime(dt.astimezone(datetime.timezone.utc),usegmt=True)

def write(catalog_path=ROOT/'catalog.json',out=ROOT/'feed.xml'):
    catalog=json.loads(pathlib.Path(catalog_path).read_text())
    rss=ET.Element('rss',{'version':'2.0','xmlns:atom':'http://www.w3.org/2005/Atom'})
    channel=ET.SubElement(rss,'channel')
    for k,v in [('title','Songran Liu · Paper Radar'),('link',BASE),('description','Conference paper tracking from official sources; metadata and source links only.'),('language','zh-cn'),('lastBuildDate',rfc2822(catalog.get('last_run')))]:ET.SubElement(channel,k).text=v
    ET.SubElement(channel,'{http://www.w3.org/2005/Atom}link',{'href':BASE+'feed.xml','rel':'self','type':'application/rss+xml'})
    for row in sorted(catalog.get('papers',[]),key=lambda x:x.get('first_seen',''),reverse=True):
        item=ET.SubElement(channel,'item');title=row.get('title','').strip();url=row.get('source_url') or row.get('list_url') or BASE
        if urlparse(url).scheme not in ('https','http'):url=BASE
        for k,v in [('title',title),('link',url),('guid',BASE+'?paper='+row['id']),('pubDate',rfc2822(row.get('first_seen'))),('category',row.get('venue','')),('description',f"{row.get('venue','')} {row.get('year','')} · {row.get('publication_status','')} · 全文状态：{row.get('download_status','pending')}。来源：{url}")]:ET.SubElement(item,k).text=str(v)
    ET.indent(rss,space='  ')
    out=pathlib.Path(out);out.write_bytes(b'<?xml version="1.0" encoding="UTF-8"?>\n'+ET.tostring(rss,encoding='utf-8'))
    ET.parse(out)
    return len(catalog.get('papers',[]))
if __name__=='__main__':print('RSS items:',write())
