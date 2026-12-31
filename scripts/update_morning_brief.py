#!/usr/bin/env python3
"""Emergency daily link briefing. No credentials, body scraping, or invented data."""
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo
import concurrent.futures as cf
import email.utils, html, json, pathlib, re, sys, urllib.parse, urllib.request, urllib.error, difflib, time
import xml.etree.ElementTree as ET

BASE="https://euphonious-yeot-3625f0.netlify.app/"
KST=ZoneInfo("Asia/Seoul")
NOW=datetime.now(KST)
CATS=[
("물류·국제운송","(해운 OR 항공화물 OR 국제물류 OR 항만 OR 컨테이너)","운송 예약 및 실제 선사·항공사 공지를 확인합니다.",6),
("경제·산업","(수출 OR 산업생산 OR 제조업 OR 경제성장 OR 기업투자)","발주·출고 계획을 점검합니다.",4),
("부동산","(부동산 OR 주택공급 OR 아파트 OR 전세)","공식 발표와 지역별 여건을 확인합니다.",4),
("주식·금융","(코스피 OR 환율 OR 금융 OR 금리)","실제 마감값과 외화 결제일을 확인합니다.",4),
("생활·소비","(소비자물가 OR 소비 OR 생활지원 OR 공공요금)","소비재 수요와 재고 계획을 확인합니다.",4),
("국내 이슈","(기상청 OR 국내교통 OR 안전관리 OR 교통정책)","업무 일정과 현장 공지를 확인합니다.",4),
("정치·정책","(정부정책 OR 국회 OR 정책발표 OR 지원사업)","확정 공식 발표와 시행일을 확인합니다.",4),
("해외 경제·산업","(세계경제 OR 미국경제 OR 중국경제 OR 유럽경제 OR 국제무역)","해외 거래처의 수요와 거래 조건을 확인합니다.",4),
("국제 이슈","(국제외교 OR 국제정세 OR 글로벌통상 OR 무역협상)","목적지의 최신 공식 공지를 확인합니다.",4)]
# Headlines and links only; no RSS descriptions or full article text.
SOURCES=("한국경제","매일경제","서울경제","이데일리","뉴스핌","뉴시스","KBS","MBC","SBS","YTN","한겨레","경향신문","한국일보","동아일보","중앙일보","조선일보","국민일보","코리아쉬핑가제트","해운의소리","물류신문","해사신문","전자신문","더팩트","이투데이","아주경제","산업일보","대한민국 정책브리핑","한국해양진흥공사","해양수산부","국토교통부","Reuters","로이터","파이낸셜뉴스","헤럴드경제","아시아경제")
SOURCES=SOURCES+("한국경제TV","KBS 뉴스","KBS News","MBC 뉴스","SBS 뉴스","YTN 뉴스","뉴스1","연합뉴스TV","한경","매경이코노미","서울신문","연합인포맥스","한국무역신문","대한민국 정책브리핑","The Korea Herald","Korea JoongAng Daily")
SOURCE_NAMES={re.sub(r"\s+","",x).casefold() for x in SOURCES}
ALT_QUERIES=("해운 운임","수출 경제","주택 부동산","환율 금리","생활 소비","기상 교통","정부 정책","해외경제","국제 통상")
BAD=re.compile(r"단독|광고|협찬|운세|주가 전망|추천주|급등주|종목 추천|사망|살해|총기|테러|폭탄|피살|성폭력|자살|극단적 선택|연예|스포츠|영상|포토")
def esc(s): return html.escape(str(s),quote=True)
def clean(s): return re.sub(r"\s+"," ",html.unescape(s or "")).strip()
def read_feed(cat,q):
    name,_,tip,limit=cat
    url="https://news.google.com/rss/search?"+urllib.parse.urlencode({"q":q+" when:2d","hl":"ko","gl":"KR","ceid":"KR:ko"})
    req=urllib.request.Request(url,headers={"User-Agent":"ALLTA-Morning-Brief/1.0 (public news links)"})
    with urllib.request.urlopen(req,timeout=18) as resp:
        raw=resp.read(2_000_000)
    items=[]
    for x in ET.fromstring(raw).findall("./channel/item"):
        try: dt=email.utils.parsedate_to_datetime(x.findtext("pubDate")).astimezone(KST)
        except (ValueError,TypeError,AttributeError): continue
        if dt>NOW+timedelta(minutes=5) or dt<NOW-timedelta(hours=48): continue
        src=clean(x.findtext("source"))
        t=clean(x.findtext("title"))
        if t.endswith(" - "+src): t=t[:-(len(src)+3)].strip()
        link=clean(x.findtext("link"))
        if not link.startswith("https://news.google.com/") or re.sub(r"\s+","",src).casefold() not in SOURCE_NAMES: continue
        if len(t)<10 or len(t)>100 or BAD.search(t) or any(c in t for c in ("<",">","\x00")) or not src: continue
        items.append((t,src,dt,link))
    return sorted(items,key=lambda x:x[2],reverse=True)
def feed(cat):
    try:
        result=read_feed(cat,cat[1])
    except urllib.error.HTTPError as err:
        if err.code in (403,429):
            print("Provider declined:",cat[0],err.code);return []
        result=[]
    except (TimeoutError,urllib.error.URLError,ET.ParseError):
        result=[]
    if result: return result
    # One alternate query if there was no usable response, not a bypass of access denial.
    return read_feed(cat,ALT_QUERIES[CATS.index(cat)])
def collect():
    seen=set(); result=[]
    with cf.ThreadPoolExecutor(max_workers=4) as pool:
        futures=[pool.submit(feed,c) for c in CATS]
        for cat,f in zip(CATS,futures):
            try: items=f.result()
            except Exception as err:
                print("Feed unavailable:",cat[0],type(err).__name__); items=[]
            picked=[]
            for t,s,d,l in items:
                key=re.sub(r"[^\w가-힣]","",t).lower()
                if key in seen or len(picked)>=cat[3] or any(difflib.SequenceMatcher(None,key,k).ratio()>0.88 for k in seen): continue
                seen.add(key); picked.append((t,s,d,l))
            result.append(picked)
    if sum(map(len,result))<9 or len(result[0])<2 or sum(bool(x) for x in result)<5:
        raise RuntimeError("Insufficient recent reliable-source links; preserve previous page")
    return result
def replace(h,pattern,value):
    h,n=re.subn(pattern,lambda _:value,h,count=1,flags=re.S)
    if n!=1: raise RuntimeError("Template marker missing: "+pattern[:90])
    return h
def rotate_faq(h,now):
    """Render today's four questions from the FAQ bank embedded in the page."""
    m=re.search(r'<script type="application/json" id="faq-bank">(.*?)</script>',h,re.S)
    if not m: raise RuntimeError("FAQ bank missing")
    groups=json.loads(m.group(1))
    if len(groups)<14 or any(len(g)!=4 for g in groups): raise RuntimeError("FAQ bank incomplete")
    if len({q for group in groups for q,a in group})!=sum(map(len,groups)): raise RuntimeError("Repeated FAQ questions")
    day=(now.date()-datetime(2027,1,1).date()).days
    group=groups[day%len(groups)]
    date=now.date().isoformat()
    details="".join(f'<details><summary>{esc(q)}</summary><p>{esc(a)}</p></details>' for q,a in group)
    return replace(h,r'<div id="faq-items" data-faq-date="[^"]*">.*?</div>',f'<div id="faq-items" data-faq-date="{date}">{details}</div>')

def render(old,results,now):
    date=now.date().isoformat(); dot=date.replace("-","."); dk=f"{now.year}년 {now.month}월 {now.day}일"; day=f"{now.month}월 {now.day}일"; wd="월화수목금토일"[now.weekday()]+"요일"; url=BASE+"?date="+date
    flat=[]; sections=[]
    for j,(cat,items) in enumerate(zip(CATS,results)):
        name,_,tip,_=cat; news=[]
        for t,s,d,l in items:
            i=len(flat); flat.append((i,name,t,tip,s,d,l))
            news.append(f'<article id="article-{i}" class="article"><h3>{esc(t)}</h3><p class="fact">{esc(s)} · {d:%m/%d %H:%M} 보도 제목입니다. 세부 사실은 연결된 원문을 확인하세요.</p><div class="action"><b>실무 확인</b><p>{esc(tip)}</p></div><p class="source">출처 · <a href="{esc(l)}" target="_blank" rel="noopener noreferrer">{esc(s)} 원문 연결</a></p></article>')
        sections.append(f'<section id="category-{j}" class="news-section"><div class="section-head"><h2>{esc(name)}</h2><span>{len(news)}건</span></div><div class="news-grid">'+("".join(news) or "<p>확인 가능한 최신 링크 없음</p>")+"</div></section>")
    if len(flat)<9: raise RuntimeError("Insufficient links")
    # Prefer two logistics and one economy; titles are attributed news links, not a factual endorsement.
    heads=[flat[0],flat[1],next((x for x in flat if x[1]=="경제·산업"),flat[2])]
    top=heads+[x for x in flat if x not in heads][:2]
    tophtml="".join(f'<a class="top-story" href="#article-{i}"><span>{esc(name)}</span><strong>{esc(t)}</strong><small>{esc(tip)}</small></a>' for i,name,t,tip,*_ in top)
    h=replace(old,r'<section id="market">.*?</section>','<section id="market"><div class="title-row"><h2>주요 시장지표</h2><span>공식 최신값 확인 필요</span></div><p class="market-note">실시간 지표를 확인하지 못해 숫자를 기재하지 않습니다. <a href="https://ecos.bok.or.kr/" target="_blank" rel="noopener noreferrer">한국은행 ECOS</a> · <a href="https://www.kobc.or.kr/ebz/shippinginfo/timeseries/gridList.do?mId=0304000000" target="_blank" rel="noopener noreferrer">해양진흥공사 운임지표</a>에서 확인하세요.</p></section>')
    h=replace(h,r'<div id="essentials".*?</section></div>',f'<div id="essentials" class="intro-grid"><section class="focus"><div class="red">오늘의 ALLTA 물류 인사이트 · 편집 의견</div><h2>오늘의 운송 계획과<br>공식 공지를 점검하세요.</h2><p>최신 공개 뉴스 링크를 모았습니다. 상세 사실 및 실제 운임은 원문과 고객별 조건으로 확인하세요.</p></section><section class="top-list"><h2>오늘의 주요 뉴스 링크</h2>{tophtml}</section></div>')
    h=replace(h,r'<section class="checklist">.*?</section>','<section class="checklist"><h2>오늘의 물류 실무 체크리스트</h2><div class="checks">'+''.join('<label><input type="checkbox"><span>'+esc(t)+'</span></label>' for t in ("선복 및 항공화물 예약 확인","수출입 일정 확인","실제 적용 운임 확인","최신 공식 공지 확인","외화 결제 일정 확인","거래처 출고 계획 확인"))+'</div></section>')
    h=replace(h,r'<section id="category-0".*?(?=<section class="qa" id="qa">)',"".join(sections))
    h=rotate_faq(h,now)
    h=replace(h,r'<title>[^<]*</title>',f'<title>ALLTA KOREA 모닝브리핑 | {dot}</title>')
    h=replace(h,r'<meta name="description" content="[^"]*">',f'<meta name="description" content="올타코리아 {dk} 물류 중심 뉴스 링크 모음">')
    for attr,name in (("property","og:title"),("name","twitter:title")):
        h=replace(h,rf'<meta {attr}="{name}" content="[^"]*">',f'<meta {attr}="{name}" content="ALLTA KOREA 모닝브리핑 · {dk}">')
    h=replace(h,r'<meta property="og:description" content="[^"]*">',f'<meta property="og:description" content="{dk} 물류·경제·국내외 주요 뉴스 링크 {len(flat)}건 및 고객 Q&amp;A">')
    h=re.sub(r'date=\d{4}-\d{2}-\d{2}',"date="+date,h)
    h=replace(h,r'<div class="date">.*?</div>',f'<div class="date">{dot} {wd}<small>아침 기준 (KST)</small></div>')
    h=replace(h,r'<h1>.*?</h1>','<h1>물류·경제·국내외<br>오늘의 주요 뉴스 링크</h1>')
    h=replace(h,r'<span class="note">.*?</span>',f'<span class="note">{dk} {wd} · 최근 48시간 뉴스 링크 {len(flat)}건 · 원문 확인용</span>')
    h=replace(h,r'name="briefing-date" value="[^"]*"',f'name="briefing-date" value="{date}"')
    h=re.sub(r'\d{4}\.\d{2}\.\d{2} \| ALLTA KOREA 모닝브리핑',dot+" | ALLTA KOREA 모닝브리핑",h)
    h=replace(h,r'발행 원칙:[^<]*<',f'발행 원칙: {dk} 아침 기준 최근 48시간 공개 뉴스 검색 링크를 수록했습니다. 보도 원문은 개별 확인이 필요하며 미확인 시장수치는 기재하지 않았습니다.<')
    prefix=f"[ALLTA KOREA 모닝브리핑 | {day}]\n\n좋은 아침입니다.\n오늘의 물류·경제 소식을 확인하세요.\n\n"+'\n'.join(f"☑️ {x[2]} ({x[4]})" for x in heads)+"\n\n📰 오늘의 브리핑 한 번에 보기\n"
    h=replace(h,r'const msg="(?:[^"\\]|\\.)*"\+\(isPublishedShare\?officialShareURL',"const msg="+json.dumps(prefix,ensure_ascii=False).replace("<",r"\u003c").replace(">",r"\u003e")+"+(isPublishedShare?officialShareURL")
    assert f'<title>ALLTA KOREA 모닝브리핑 | {dot}</title>' in h
    assert h.count('<article id="article-')==len(flat)
    assert all(f'id="category-{i}"' in h for i in range(9))
    assert all(x in h for x in [url,'name="allta-qa"','data-netlify="true"','id="copyShare"','id="copyShareLink"','allta-share-preview.png','ONE STOP GLOBAL SERVICE','import@alltakorea.co.kr','export@alltakorea.co.kr','02-2038-8599','allta@alltakorea.co.kr'])
    assert all(f'id="{x}"' in h for x in re.findall(r'href="#(article-\d+)"',h))
    assert re.search(r'<html\b',h) and h.rstrip().endswith("</html>")
    return h
def main():
    path=pathlib.Path("index.html"); old=path.read_text(encoding="utf-8")
    if "--self-test" in sys.argv:
        sample=[[(f"TEST {i}-{j} 기사 제목", "TEST", NOW, "https://news.google.com/rss/articles/test") for j in range(2)] for i in range(9)]
        assert "TEST" in render(old,sample,NOW)
        faq_days=[re.search(r'<div id="faq-items"[^>]*>(.*?)</div>',rotate_faq(old,NOW+timedelta(days=i)),re.S).group(1) for i in range(14)]
        assert len(set(faq_days))==14 and all(x.count("<details>")==4 for x in faq_days)
        print("Template self-test passed; no file written"); return
    if "--probe" in sys.argv:
        results=collect(); print("Live source check:",sum(map(len,results)),"recent links"); return
    today=NOW.strftime("%Y.%m.%d")
    if f"<title>ALLTA KOREA 모닝브리핑 | {today}</title>" in old:
        print("Today's edition already exists; preserve it"); return
    results=collect(); new=render(old,results,NOW)
    path.write_text(new,encoding="utf-8"); print("Rendered",sum(map(len,results)),"news links")
if __name__=="__main__": main()
