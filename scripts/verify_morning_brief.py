#!/usr/bin/env python3
"""Verify the actual public page against the repository, then write a dated receipt."""
import datetime, hashlib, json, pathlib, re, struct, sys, time, urllib.request
from html.parser import HTMLParser
from zoneinfo import ZoneInfo
BASE="https://euphonious-yeot-3625f0.netlify.app/"
CONTACT=("ONE STOP GLOBAL SERVICE","import@alltakorea.co.kr","export@alltakorea.co.kr","02-2038-8599","㈜올타코리아")
RX=r'const msg=("(?:[^"\\]|\\.)*")\+\(isPublishedShare\?officialShareURL:[^)]*\)\+("(?:[^"\\]|\\.)*")'
class BriefParser(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.ids=set();self.articles=set();self.categories=set();self.anchors=[]
        self.meta={};self.forms=[];self.inputs={};self.images=[];self.title="";self.in_title=False
    def handle_starttag(self,tag,attrs):
        a=dict(attrs); i=a.get("id")
        if i:self.ids.add(i)
        if tag=="article" and i and i.startswith("article-"):self.articles.add(i)
        if tag=="section" and i and i.startswith("category-"):self.categories.add(i)
        if tag=="a" and a.get("href","").startswith("#"):self.anchors.append(a["href"][1:])
        if tag=="meta" and a.get("property"):self.meta[a["property"]]=a.get("content")
        if tag=="form":self.forms.append(a)
        if tag=="input" and a.get("name"):self.inputs[a["name"]]=a.get("value")
        if tag=="img":self.images.append(a)
        if tag=="title":self.in_title=True
    def handle_endtag(self,tag):
        if tag=="title":self.in_title=False
    def handle_data(self,text):
        if self.in_title:self.title+=text
def parse(h):
    p=BriefParser();p.feed(h);return p
def need(cond,description):
    if not cond:raise RuntimeError(description)
def share_message(h,url):
    m=re.search(RX,h)
    need(m is not None,"share message not found")
    u=re.search(r'const officialShareURL\s*=\s*("(?:[^"\\]|\\.)*")',h)
    need(u is not None and json.loads(u.group(1))==url,"share URL differs")
    result=json.loads(m.group(1))+url+json.loads(m.group(2))
    need(all(x in result for x in CONTACT),"company contact missing")
    return result
def validate(local_bytes,public_html,png_head,now):
    day=now.strftime("%Y-%m-%d");dot=now.strftime("%Y.%m.%d"); url=BASE+"?date="+day
    h=public_html; local=local_bytes.decode("utf-8")
    a,b=parse(local),parse(h)
    expected="ALLTA KOREA 모닝브리핑 | "+dot
    need(a.title==b.title==expected,"publication date mismatch")
    need(a.categories==b.categories=={f"category-{i}" for i in range(9)},"categories missing")
    need(a.articles==b.articles and len(b.articles)>=9,"article count differs or insufficient")
    need(all(x in b.ids for x in b.anchors),"broken internal links")
    need(all(x in b.ids for x in ("copyShare","copyShareLink","shareStatus","submitInquiry","qa")),"required controls missing")
    need(any(f.get("name")=="allta-qa" and f.get("method","").lower()=="post" for f in b.forms),"public inquiry form missing")
    need(b.inputs.get("form-name")=="allta-qa" and b.inputs.get("briefing-date")==day,"form data mismatch")
    need(b.meta.get("og:url")==url and f"{now.year}년 {now.month}월 {now.day}일" in (b.meta.get("og:title") or ""),"OG date or URL mismatch")
    need(b.meta.get("og:image")==BASE+"allta-share-preview.png","OG image mismatch")
    need(len([x for x in b.images if "올타코리아" in x.get("alt","") and x.get("src","").startswith("data:image/")])>=2,"company logo missing")
    need(png_head.startswith(b"\x89PNG\r\n\x1a\n") and struct.unpack(">II",png_head[16:24])==(1200,630),"invalid share preview image")
    share=share_message(h,url);need(share==share_message(local,url),"share text differs")
    need(f"{now.month}월 {now.day}일" in share,"share date differs")
    blob=hashlib.sha1(b"blob "+str(len(local_bytes)).encode()+b"\x00"+local_bytes).hexdigest()
    return {"date":day,"verified_at":now.isoformat(),"url":url,"article_count":len(b.articles),"source_blob_sha":blob,"share_text":share,"verification":"Public HTTP, source/date match, article IDs, internal anchors, OG metadata, actual PNG dimensions and inquiry form; actual Kakao UI/clipboard and inquiry submission not tested."}
def fetch(url,size=None):
    req=urllib.request.Request(url,headers={"Cache-Control":"no-cache","User-Agent":"ALLTA-Public-Verification/1.0"})
    with urllib.request.urlopen(req,timeout=12) as r:
        need(r.status==200,"non-200 response")
        return r.read(size) if size else r.read()
def main():
    source=pathlib.Path("index.html").read_bytes()
    attempts=1 if "--once" in sys.argv else 12
    for i in range(attempts):
        try:
            now=datetime.datetime.now(ZoneInfo("Asia/Seoul"))
            url=BASE+"?date="+now.strftime("%Y-%m-%d")+"&verify="+str(int(time.time()))
            h=fetch(url).decode("utf-8")
            png=fetch(BASE+"allta-share-preview.png",24)
            receipt=validate(source,h,png,now)
            pathlib.Path("allta-public-verification.json").write_text(json.dumps(receipt,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
            print("Public verification passed:",receipt["date"],receipt["article_count"],"articles",flush=True);return
        except Exception as e:
            print("Public verification attempt",i+1,"failed:",str(e),flush=True)
            if i+1<attempts:time.sleep(10)
    raise SystemExit("Public edition not verified")
if __name__=="__main__":main()
