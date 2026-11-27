"""Shared race identity and static, responsive rotation diagrams."""
from datetime import date, timedelta
from html import escape
import re
import unicodedata
try:
    from .rotation import interval_label
    from .race_data import RACE_ALIASES
except ImportError:
    from rotation import interval_label
    from race_data import RACE_ALIASES

PALETTE={'G1':('#233E83','#FFFFFF'),'G2':('#783C49','#FFFFFF'),
         'G3':('#24573D','#FFFFFF'),'L':('#24272B','#FFE28A'),
         '特別':('#24272B','#FFFFFF'),'一般':('#FFFFFF','#182C3A'),'不明':('#EDF1F5','#253746')}

def canonical_name(name):
    name=re.sub(r'\s+','',unicodedata.normalize('NFKC',name))
    name=re.sub(r'^第\d+回','',name)
    return re.split(r'\(G[123I]+\)',name)[0]

def race_style(race: dict) -> dict:
    grade=race.get('class','').replace('J・','')
    key=grade if grade in PALETTE else race.get('race_kind','不明')
    bg,text=PALETTE.get(key,PALETTE['不明'])
    border=bg if key not in ['一般','不明'] else '#C3CDD5'
    if race.get('surface')=='芝':
        bg={'#FFFFFF':'#344B43','#EDF1F5':'#47515A'}.get(bg,bg)
        return dict(bg=bg,text='#FFFFFF',name='#FFFFFF',border=border)
    if grade=='G1':
        name=canonical_name(race.get('race_name',''))
        if name in ['桜花賞','皐月賞','優駿牝馬','オークス','菊花賞','東京優駿','日本ダービー','東京優駿(日本ダービー)']:
            text='#FFE28A'
    light=bg in ['#FFFFFF','#EDF1F5']
    name_color=('#AC225C' if light else '#FFBAD6') if race.get('gender')=='牝馬限定' else text
    return dict(bg=bg,text=text,name=name_color,border=border)

def display_name(race):
    name=race.get('race_name','')
    return RACE_ALIASES.get(name,name)

def prize_label(value):
    if value is None or value=='': return '未収録'
    return f'{value/10000:,.1f}'.removesuffix('.0')+'万円'

def render_race_card(race: dict, base=False, missing=False) -> str:
    s=race_style(race); surface=race.get('surface','未確認')
    surf_class='turf' if surface=='芝' else 'dirt' if surface=='ダート' else 'mixed'
    dt=date.fromisoformat(race['date']); dow='月火水木金土日'[dt.weekday()]
    place=f"{race['location']} {race['race_num']}R"
    tags=[race.get('age_condition',''),race.get('gender',''),race.get('weight_detail') or race.get('weight_type',''),race.get('is_obstacle','')]
    if race.get('race_kind','不明')=='不明': tags.append('区分未確認')
    tags=[t for t in tags if t and t!='平地']
    sub=' / '.join(tags)
    label='<span class="base-tag">基準レース</span>' if base else ''
    notice='<div class="missing-race">収録データにありません</div>' if missing else ''
    detail=race.get('track_detail','')
    return (f'<article class="race-card {surf_class}" style="--race-bg:{s["bg"]};--race-fg:{s["text"]};--race-name:{s["name"]};--race-border:{s["border"]}">'
        f'<div class="race-meta"><span>{dt:%Y/%m/%d}（{dow}）</span><span>{escape(place)}</span></div>'
        f'<div class="race-heading"><span class="grade-label">{escape(race.get("class","その他"))}</span>{label}</div>'
        f'<h3>{escape(display_name(race))}</h3>'
        f'<div class="race-bottom"><span class="surface-label {surf_class}">{escape(surface)} {int(race["distance"]):,}m{(" / "+escape(detail)) if detail else ""}</span></div>'
        f'<div class="race-conditions">{escape(sub) or "&nbsp;"}</div>'
        f'<div class="race-prize">1着本賞金 {prize_label(race.get("prize_1_yen"))}</div>{notice}</article>')

def _connector(a,b):
    interval=interval_label(a['date'],b['date'])
    days=(date.fromisoformat(b['date'])-date.fromisoformat(a['date'])).days
    return f'<div class="race-connector"><span>{interval}<small>{days}日</small></span><i aria-hidden="true"></i></div>'

def render_rotation(plan: dict, active=0, known_ids=None, view='縮小') -> str:
    def card(r,base=False):
        return render_race_card(r,base,known_ids is not None and r['race_id'] not in known_ids)
    def editable(r,branch,index):
        button=(f'<button type="button" class="card-edit" data-branch="{branch}" data-index="{index}" '
                f'aria-label="{escape(display_name(r))}を編集"><span>編集</span></button>')
        return card(r).replace('</article>',button+'</article>')
    def add_button(branch,mobile=False):
        return f'<button type="button" class="branch-add'+(' mobile-add' if mobile else '')+f'" data-branch="{branch}" data-index="-1">＋ 次走</button>'
    def week(r):
        d=date.fromisoformat(r['date'])
        return d-timedelta(days=d.weekday())
    # Every Monday-start week is retained, including weeks with no races.
    # Multiple races in one week stack inside one column instead of widening time.
    start=week(plan['base'])
    finish=max([start]+[week(r) for branch in plan['branches'] for r in branch['races']])
    span=(finish-start).days//7+1
    if span>520:
        return '<div class="empty-state">週別図の表示範囲は10年以内です。「全案を一覧で比較」でレース順を確認できます。</div>'
    slots=[start+timedelta(weeks=i) for i in range(span)]
    occupied={start}|{week(r) for branch in plan['branches'] for r in branch['races']}
    columns=[]
    index=0
    while index<len(slots):
        end=index+1
        if slots[index] not in occupied and view!='全週表示':
            while end<len(slots) and slots[end] not in occupied:
                end+=1
        count=end-index
        if count>=3:
            columns.append((slots[index],count))
        else:
            columns.extend((w,1) for w in slots[index:end])
        index=end
    width={'縮小':154,'標準':220,'拡大':285,'全週表示':220}[view]
    tracks=' '.join('64px' if n>1 else f'{width}px' for w,n in columns)
    minimum=90+sum((64 if n>1 else width)+12 for w,n in columns)
    headers=''.join(f'<div class="week-heading" data-week="{w.isoformat()}">{w:%m/%d}–{w+timedelta(days=6):%m/%d}<small>{w.year}年</small></div>' if n==1 else f'<div class="week-gap">{n}週省略</div>' for w,n in columns)
    rows=''; overview=''
    for index,branch in enumerate(plan['branches']):
        previous=plan['base']; entries={}
        for race_index,r in enumerate(branch['races']):
            w=week(r)
            entries.setdefault(w,[]).append(f'<div class="timeline-race" data-week="{w.isoformat()}">{_connector(previous,r)}{editable(r,index,race_index)}</div>')
            previous=r
        cells=''.join(f'<div class="timeline-week" data-week="{w.isoformat()}">'+''.join(entries[w])+'</div>' if w in entries else f'<div class="timeline-empty" data-week="{w.isoformat()}"><span>—</span></div>' for w,n in columns)
        label=escape(branch['name']); selected=' is-active' if index==active else ''
        title=f'<div class="branch-title">{label}<small>'+('編集中' if index==active else f"{len(branch['races'])}走")+'</small>'+add_button(index)+'</div>'
        rows+=f'<section class="branch-row{selected}" style="--weeks:{max(1,len(slots))}">{title}{cells}</section>'
        mini=''.join(f'<span class="overview-race" style="--grade:{race_style(r)["bg"]}"><b>{date.fromisoformat(r["date"]):%m/%d}</b> {escape(display_name(r))}</span>' for r in branch['races']) or '<span class="overview-empty">次走なし</span>'
        overview+=f'<div class="overview-row{selected}"><strong>{label}</strong>{mini}</div>'
    desktop=(f'<div class="rotation-desktop"><div class="rotation-root"><div class="root-label">基準レース</div>{card(plan["base"],True)}</div>'
        f'<div class="timeline" data-view="{view}" style="--tracks:{tracks};min-width:{minimum}px"><div class="timeline-axis" style="--weeks:{max(1,len(slots))}"><div class="axis-label">開催週</div>{headers}</div>{rows}</div></div>')
    branch=plan['branches'][active]; previous=plan['base']; chain=''
    for race_index,r in enumerate(branch['races']):
        chain+=_connector(previous,r)+editable(r,active,race_index); previous=r
    if not chain: chain='<div class="empty-branch">下の検索欄から次走を追加</div>'
    mobile=(f'<div class="rotation-mobile"><div class="branch-title">{escape(branch["name"])}<small>編集中</small></div>{card(plan["base"],True)}<div class="race-chain">{chain}</div>{add_button(active,True)}'
        f'<details class="mobile-comparison"><summary>各案を比較</summary>{overview}</details></div>')
    return '<div class="chart-caption">開催週は1列＝1週間（月〜日）</div>'+f'<div class="rotation-scroll" role="region" aria-label="ローテーション図" tabindex="0">{desktop}{mobile}</div>'


def legend_html():
    labels=[('G1','G1'),('G2','G2'),('G3','G3'),('L','L'),('特別','特別'),('一般','一般')]
    swatches=''.join(f'<span class="legend-chip" style="background:{PALETTE[k][0]};color:{PALETTE[k][1]}">{v}</span>' for k,v in labels)
    return '<div class="legend">'+swatches+'<span class="surface-label turf">芝</span><span class="surface-label dirt">ダート</span><span class="female-legend">牝馬限定</span></div>'
