"""Shared race identity and static, responsive rotation diagrams."""
from datetime import date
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
    if grade=='G1':
        name=canonical_name(race.get('race_name',''))
        if name in ['東京優駿','日本ダービー','東京優駿(日本ダービー)']:
            bg,text,border='#FFFFFF','#182C3A','#B78A29'
        elif name in ['桜花賞','皐月賞','優駿牝馬','オークス','菊花賞']:
            text='#FFE28A'
    light=bg in ['#FFFFFF','#EDF1F5']
    name_color=('#AC225C' if light else '#FFBAD6') if race.get('gender')=='牝馬限定' else text
    return dict(bg=bg,text=text,name=name_color,border=border)

def display_name(race):
    name=race.get('race_name','')
    return f'{name}（{RACE_ALIASES[name]}）' if name in RACE_ALIASES else name

def render_race_card(race: dict, base=False, missing=False) -> str:
    s=race_style(race); surface=race.get('surface','未確認')
    surf_class='turf' if surface=='芝' else 'dirt' if surface=='ダート' else 'mixed'
    dt=date.fromisoformat(race['date']); dow='月火水木金土日'[dt.weekday()]
    place=f"{race['location']} {race['race_num']}R"
    tags=[race.get('age_condition',''),race.get('gender',''),race.get('is_obstacle','')]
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
        f'<div class="race-conditions">{escape(sub) or "&nbsp;"}</div>{notice}</article>')

def _connector(a,b):
    interval=interval_label(a['date'],b['date'])
    days=(date.fromisoformat(b['date'])-date.fromisoformat(a['date'])).days
    return f'<div class="race-connector"><span>{interval}<small>{days}日</small></span><i aria-hidden="true"></i></div>'

def render_rotation(plan: dict, active=0, known_ids=None) -> str:
    def card(r,base=False):
        return render_race_card(r,base,known_ids is not None and r['race_id'] not in known_ids)
    def chain(branch):
        previous=plan['base']; html=''
        for race in branch['races']:
            html+=_connector(previous,race)+card(race); previous=race
        if not branch['races']: html+='<div class="empty-branch">次走を追加してください</div>'
        return html
    rows=''.join(f'<section class="branch-row"><div class="branch-title">{escape(b["name"])}</div><div class="race-chain">{chain(b)}</div></section>' for b in plan['branches'])
    desktop=f'<div class="rotation-desktop"><div class="rotation-root">{card(plan["base"],True)}</div><div class="branch-list">{rows}</div></div>'
    branch=plan['branches'][active]
    mobile=f'<div class="rotation-mobile"><div class="branch-title">{escape(branch["name"])}</div>{card(plan["base"],True)}<div class="race-chain">{chain(branch)}</div></div>'
    return f'<div class="rotation-scroll" role="region" aria-label="ローテーション図" tabindex="0">{desktop}{mobile}</div>'

def legend_html():
    labels=[('G1','G1'),('G2','G2'),('G3','G3'),('L','L'),('特別','特別'),('一般','一般')]
    swatches=''.join(f'<span class="legend-chip" style="background:{PALETTE[k][0]};color:{PALETTE[k][1]}">{v}</span>' for k,v in labels)
    return '<div class="legend">'+swatches+'<span class="surface-label turf">芝</span><span class="surface-label dirt">ダート</span><span class="female-legend">牝馬限定</span></div>'
