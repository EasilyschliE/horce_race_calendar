"""Rotation plans contain snapshots so saved plans survive dataset updates."""
import copy
import json
import re
from datetime import date, timedelta
try:
    from .race_data import race_id
except ImportError:
    from race_data import race_id

def week_distance(previous: str, following: str) -> int:
    a,b=date.fromisoformat(previous),date.fromisoformat(following)
    if b<=a: raise ValueError('次走は前のレースより後の日付を選んでください。')
    return ((b-timedelta(days=b.weekday()))-(a-timedelta(days=a.weekday()))).days//7

def interval_label(previous: str, following: str) -> str:
    weeks=week_distance(previous,following)
    return '同週' if weeks==0 else '連闘' if weeks==1 else f'中{weeks-1}週'

def new_plan(base: dict) -> dict:
    return validate_plan(dict(version=1,name='ローテーション',base=copy.deepcopy(base),branches=[dict(name=f'プラン{x}',races=[]) for x in 'ABC']))

def _text(value, label, limit=200, empty=False):
    if not isinstance(value,str) or len(value)>limit or (not empty and not value.strip()):
        raise ValueError(f'{label}が不正です。')

def _race(r):
    if not isinstance(r,dict): raise ValueError('レースの形式が不正です。')
    for key in ['race_id','date','race_name','location','surface','class']:
        _text(r.get(key),key)
    if not re.fullmatch(r'\d{4}-\d{2}-\d{2}',r['date']): raise ValueError('日付はYYYY-MM-DD形式にしてください。')
    try: date.fromisoformat(r['date'])
    except ValueError as exc: raise ValueError('日付が不正です。') from exc
    for key,limit in [('race_num',12),('distance',10000)]:
        value=r.get(key)
        if type(value) is not int or not 1<=value<=limit: raise ValueError(f'{key}が不正です。')
    if r['race_id']!=race_id(r['date'],r['location'],r['race_num']): raise ValueError('レースIDと開催日・競馬場・番号が一致しません。')
    for key in ['gender','age_condition','weight_type','weight_detail','track_detail','is_obstacle','race_kind','source_file','data_type','month']:
        if key in r: _text(r[key],key,limit=500,empty=True)
    if 'source_notes' in r: _text(r['source_notes'],'番組表の注記',limit=10000,empty=True)
    if 'source_page' in r and not isinstance(r['source_page'],(str,int)): raise ValueError('出典ページが不正です。')
    for key in [f'prize_{i}_yen' for i in range(1,6)]:
        if key in r and r[key]!='' and (type(r[key]) is not int or not 0<=r[key]<=10**10):
            raise ValueError('本賞金が不正です。')

def validate_plan(plan: dict) -> dict:
    if not isinstance(plan,dict) or type(plan.get('version')) is not int or plan['version']!=1:
        raise ValueError('対応していない計画ファイルです。')
    _text(plan.get('name'),'計画名',100)
    _race(plan.get('base'))
    branches=plan.get('branches')
    if not isinstance(branches,list) or not branches:
        raise ValueError('案を1件以上指定してください。')
    for index,branch in enumerate(branches):
        if not isinstance(branch,dict): raise ValueError('案の形式が不正です。')
        if 'parent' in branch:
            if type(branch['parent']) is not int or not 0<=branch['parent']<index or type(branch.get('shared')) is not int or not 1<=branch['shared']<=50:
                raise ValueError('分岐元の指定が不正です。')
        _text(branch.get('name'),'案の名前',60)
        races=branch.get('races')
        if not isinstance(races,list) or len(races)>50: raise ValueError('1案に保存できるレースは50件までです。')
        prev=plan['base']; ids={prev['race_id']}
        for r in races:
            _race(r); interval_label(prev['date'],r['date'])
            if r['race_id'] in ids: raise ValueError('同じレースが重複しています。')
            ids.add(r['race_id']); prev=r
    edges=plan.get('dashed_edges',[])
    if not isinstance(edges,list) or any(not isinstance(e,str) or len(e)>401 for e in edges):
        raise ValueError('矢印の設定が不正です。')
    notes=plan.get('board_notes',[])
    if not isinstance(notes,list) or len(notes)>200:
        raise ValueError('メモは200件までです。')
    for note in notes:
        if isinstance(note,str):
            _text(note,'メモ',2000,empty=True)
            continue
        if not isinstance(note,dict) or any(type(note.get(k)) is not int or not 0<=note[k]<=30000 for k in ('x','y')):
            raise ValueError('メモの位置が不正です。')
        if 'anchor' in note:
            _text(note['anchor'],'メモの対象レース')
            if any(type(note.get(k)) is not int or abs(note[k])>30000 for k in ('dx','dy')):
                raise ValueError('メモの相対位置が不正です。')
        if 'width' in note and (type(note['width']) is not int or not 48<=note['width']<=4000):
            raise ValueError('メモ幅が不正です。')
        _text(note.get('text'),'メモ',2000)
    return copy.deepcopy(plan)

def update_branch(plan: dict, index: int, races: list[dict]) -> dict:
    changed=copy.deepcopy(plan)
    if not 0<=index<len(changed['branches']): raise ValueError('案がありません。')
    changed['branches'][index]['races']=copy.deepcopy(races)
    return validate_plan(changed)

def display_branches(branches):
    """Group routes by their first race, keeping explicit forks ahead of legacy peers."""
    ancestry=[]
    for i,b in enumerate(branches):
        ancestry.append(ancestry[b['parent']]+(i,) if 'parent' in b else (i,))
    families={}
    for i in sorted(range(len(branches)),key=ancestry.__getitem__):
        races=branches[i]['races']
        key=races[0]['race_id'] if races else i
        families.setdefault(key,[]).append(i)
    shown=[dict(b) for b in branches]
    family_order=list(families.values())
    reserved={b['name'] for b in branches}
    for members in family_order:
        first=members[0]
        base=branches[first]['name']
        if branches[first].get('auto_name') is not False and re.fullmatch(r'プラン[A-Z]+[′″][′″0-9]*',base):
            base=re.split('[′″]',base)[0]
        shown[first]['name']=base
        for number,i in enumerate(members[1:],2):
            branch=branches[i]
            automatic=branch.get('auto_name')
            if automatic is None:
                automatic=bool(re.fullmatch(r'プラン[A-Z]+(?:[′″0-9]*|-[0-9]+)',branch['name']))
                if not automatic and 'parent' in branch:
                    parent_name=re.escape(branches[branch['parent']]['name'])
                    automatic=bool(re.fullmatch(parent_name+r'[′″][′″0-9]*',branch['name']))
            if automatic:
                candidate=numbered_name(base,number)
                while candidate in reserved and candidate!=branch['name']:
                    number+=1
                    candidate=numbered_name(base,number)
                shown[i]['name']=candidate
                reserved.add(candidate)
    return shown,[i for members in family_order for i in members]

def numbered_name(base,number):
    suffix=f'-{number}'
    return base[:60-len(suffix)]+suffix

def next_root_name(branches):
    used={b['name'] for b in branches}
    number=1
    while True:
        value=number
        letters=''
        while value:
            value,remainder=divmod(value-1,26)
            letters=chr(65+remainder)+letters
        name='プラン'+letters
        if name not in used: return name
        number+=1

def fork_name(branches,parent):
    shown,order=display_branches(branches)
    first=branches[parent]['races'][0]['race_id']
    family=[shown[i] for i in order if shown[i]['races'] and shown[i]['races'][0]['race_id']==first]
    root=family[0]
    number=len(family)+1
    names={b['name'] for b in shown}
    while numbered_name(root['name'],number) in names: number+=1
    return numbered_name(root['name'],number)

def fork_plan(plan,parent,count,race,rejoin=None):
    changed=copy.deepcopy(plan)
    branches=changed['branches']
    branches.append(dict(name=fork_name(branches,parent),parent=parent,shared=count,auto_name=False,
                         races=branches[parent]['races'][:count]+[race]+(branches[parent]['races'][rejoin:] if rejoin is not None else [])))
    return validate_plan(changed)

def import_plan(raw: bytes) -> dict:
    check_size(raw)
    try:
        plan=json.loads(raw.decode('utf-8-sig'),parse_constant=lambda _: (_ for _ in ()).throw(ValueError('不正な数値です。')))
        if isinstance(plan,dict) and plan.get('version')==2:
            catalog=plan.pop('snapshots')
            if not isinstance(catalog,dict): raise ValueError('レース一覧が不正です。')
            plan['base']=catalog[plan['base']]
            for branch in plan['branches']:
                if not isinstance(branch['races'],list) or len(branch['races'])>50: raise ValueError('案のレース一覧が不正です。')
                branch['races']=[catalog[k] for k in branch['races']]
            plan['version']=1
        plan=validate_plan(plan)
        freeze_names(plan)
        return plan
    except (UnicodeError,TypeError,KeyError,RecursionError,json.JSONDecodeError) as exc:
        raise ValueError('計画ファイルの形式を確認してください。') from exc

def freeze_names(plan):
    shown,_=display_branches(plan['branches'])
    for branch,label in zip(plan['branches'],shown):
        if branch['name']!=label['name'] or branch.get('auto_name'):
            branch.update(name=label['name'],auto_name=False)

def check_size(raw):
    if len(raw)>20_000_000: raise ValueError('計画ファイルは20MB以下にしてください。')

def export_plan(plan: dict) -> bytes:
    packed=validate_plan(plan)
    freeze_names(packed)
    snapshots={}
    references={}
    def reference(race):
        signature=json.dumps(race,sort_keys=True,ensure_ascii=False,allow_nan=False)
        if signature not in references:
            key=str(len(snapshots))
            references[signature]=key
            snapshots[key]=race
        return references[signature]
    packed['base']=reference(packed['base'])
    for branch in packed['branches']:
        branch['races']=[reference(r) for r in branch['races']]
    packed.update(version=2,snapshots=snapshots)
    raw=json.dumps(packed,ensure_ascii=False,separators=(',',':'),allow_nan=False).encode('utf-8')
    check_size(raw)
    return raw
