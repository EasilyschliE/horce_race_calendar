"""Rotation plans contain snapshots so saved plans survive dataset updates."""
import copy
import json
import re
from datetime import date, timedelta
try:
    from .race_data import race_id
except ImportError:
    from race_data import race_id

def interval_label(previous: str, following: str) -> str:
    a,b=date.fromisoformat(previous),date.fromisoformat(following)
    if b<=a: raise ValueError('次走は前のレースより後の日付を選んでください。')
    weeks=((b-timedelta(days=b.weekday()))-(a-timedelta(days=a.weekday()))).days//7
    return '同週' if weeks==0 else '連闘' if weeks==1 else f'中{weeks-1}週'

def new_plan(base: dict) -> dict:
    return validate_plan(dict(version=1,name=f"{base['race_name']}からのローテーション",base=copy.deepcopy(base),branches=[dict(name=f'プラン{x}',races=[]) for x in 'ABC']))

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
    if not isinstance(branches,list) or not 1<=len(branches)<=3:
        raise ValueError('案は1〜3件にしてください。')
    for branch in branches:
        if not isinstance(branch,dict): raise ValueError('案の形式が不正です。')
        _text(branch.get('name'),'案の名前',60)
        races=branch.get('races')
        if not isinstance(races,list) or len(races)>50: raise ValueError('1案に保存できるレースは50件までです。')
        prev=plan['base']; ids={prev['race_id']}
        for r in races:
            _race(r); interval_label(prev['date'],r['date'])
            if r['race_id'] in ids: raise ValueError('同じレースが重複しています。')
            ids.add(r['race_id']); prev=r
    return copy.deepcopy(plan)

def update_branch(plan: dict, index: int, races: list[dict]) -> dict:
    changed=copy.deepcopy(plan)
    if not 0<=index<len(changed['branches']): raise ValueError('案がありません。')
    changed['branches'][index]['races']=copy.deepcopy(races)
    return validate_plan(changed)

def import_plan(raw: bytes) -> dict:
    if len(raw)>1000000: raise ValueError('計画ファイルは1MB以下にしてください。')
    try:
        plan=json.loads(raw.decode('utf-8-sig'),parse_constant=lambda _: (_ for _ in ()).throw(ValueError('不正な数値です。')))
        return validate_plan(plan)
    except (UnicodeError,TypeError,KeyError,RecursionError,json.JSONDecodeError) as exc:
        raise ValueError('計画ファイルの形式を確認してください。') from exc

def export_plan(plan: dict) -> bytes:
    return json.dumps(validate_plan(plan),ensure_ascii=False,indent=2,allow_nan=False).encode('utf-8')
