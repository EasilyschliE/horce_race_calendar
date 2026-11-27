"""Offline JRA program tables -> validated CSV. No network access."""
import argparse
from collections import defaultdict
from datetime import date
import hashlib
import json
from pathlib import Path
import re
import unicodedata
import pandas as pd
import pdfplumber

try:
    from .race_data import race_id, LOCATIONS, load_races
except ImportError:
    from race_data import race_id, LOCATIONS, load_races

def normalize(text):
    # Adobe-Japan1 supplemental CIDs verified against rendered source pages.
    for cid,char in {13633:'鯱',7767:'灘',7661:'卿',7962:'茨',7794:'蓬',7659:'祇',7652:'葛'}.items():
        text=text.replace(f'(cid:{cid})',char)
    return unicodedata.normalize('NFKC',text)

def compact(text):
    return re.sub(r'\s+','',normalize(text))

def cell_text(page, box):
    x0,y0,x1,y1=box
    chars=[c for c in page.chars if x0 <= (c['x0']+c['x1'])/2 < x1 and y0 <= (c['top']+c['bottom'])/2 < y1]
    # Preserve lines without letting full-width numeral spacing split race names.
    lines=[]
    for c in sorted(chars,key=lambda c:(round(c['top']/3),c['x0'])):
        if not lines or abs(c['top']-lines[-1][0])>3:
            lines.append((c['top'],[c]))
        else: lines[-1][1].append(c)
    return '\n'.join(compact(''.join(c['text'] for c in sorted(cs,key=lambda c:c['x0']))) for _,cs in lines)

def parse_cell(text, context, special, default_weight):
    text=normalize(text)
    if 'cid:' in text: raise ValueError(f'未解決の文字があります: {text}')
    flat=compact(text); ctx=compact(context)
    dm=re.search(r'([\d,]{4,6})\(([^)]*(?:芝|ダ)[^)]*)\)',flat)
    if not dm: raise ValueError('距離・馬場を抽出できません。')
    distance=int(dm[1].replace(',','')); course=dm[2]
    surface='芝・ダート' if '芝' in course and 'ダ' in course else '芝' if '芝' in course else 'ダート'
    age=re.search(r'[234]歳(?:以上)?',ctx)
    if not age: raise ValueError(f'年齢条件を抽出できません: {ctx}')
    cls=next((v for k,v in [('新馬','新馬'),('未勝利','未勝利'),('1勝','1勝'),('2勝','2勝'),('3勝','3勝'),('オープン','OP')] if k in ctx),None)
    if cls is None: raise ValueError(f'クラスを抽出できません: {ctx}')
    grade=re.search(r'\((J[・.]?)?G(III|II|I|[123])\)',flat)
    if grade:
        cls=('J・' if grade[1] else '')+'G'+{'I':'1','II':'2','III':'3'}.get(grade[2],grade[2])
    elif '(L)' in flat: cls='L'
    weight=next((w for w in ['ハンデ','定量','別定','馬齢'] if w in flat),default_weight)
    if not weight: raise ValueError('重量種別と既定値を確認できません。')
    detail='・'.join(x for x in ['内','外','直'] if x in course)
    if '内→外回り' in flat: detail='内→外'
    elif '外→内回り' in flat: detail='外→内'
    name=[]
    for line in text.splitlines():
        if re.search(r'[\d,]+\([^)]*(芝|ダ)',line): continue
        if re.search(r'\((?:J[・.]?)?G(?:III|II|I|[123])\)|\(L\)',line): break
        line=re.sub(r'第\d+回','',line)
        line=re.sub(r'\((?:J[・.]?)?G(?:III|II|I|[123])\)|\(L\)','',line)
        line=re.sub(r'別定(?:S?[AB])?', '', line)
        for token in ['(若手騎手)','(牝)','牡・牝','(内→外回り)','(外→内回り)','内→外回り','外→内回り','混合','特指','指定','国際','ハンデ','定量','馬齢']:
            line=line.replace(token,'')
        line=line.strip()
        if line: name.append(line)
    # A thick shared border can belong to the neighbouring date. A named race
    # inside a thick boundary is special; an unnamed condition race is not.
    special=special and bool(name)
    race_name=''.join(name) if special else age[0]+cls+('クラス' if cls.endswith('勝') else '')
    if not race_name or '(cid:' in race_name: raise ValueError(f'レース名に未解決の文字があります: {race_name}')
    return dict(distance=distance,surface=surface,age_condition=age[0],race_name=race_name,
                gender='牝馬限定' if '(牝)' in flat else '牡・牝' if '牡・牝' in flat else '',weight_type=weight,
                weight_detail=(re.search(r'別定(?:S?[AB])?',flat)[0] if '別定' in flat else weight),
                track_detail=detail,is_obstacle='障害' if '障害' in ctx else '平地',
                race_kind='特別' if special else '一般',**{'class':cls})

def extract_program(path: Path) -> tuple[list[dict],list[dict]]:
    records=[]; issues=[]
    with pdfplumber.open(path) as doc:
        for page_no,page in enumerate(doc.pages,1):
            title=compact(page.crop((0,0,page.width,60)).extract_text() or '')
            if '競馬番組' not in title: continue
            year_match=re.search(r'(20\d{2})年',title)
            location=next((v for v in LOCATIONS if v in title),None)
            if not year_match or not location:
                issues.append(dict(file=path.name,page=page_no,error='年度・競馬場が不明')); continue
            year=int(year_match[1]); cells=[(box,cell_text(page,box)) for table in page.find_tables() for box in table.cells]
            headers=[]
            for box,text in cells:
                found=re.search(r'(\d{1,2})月(\d{1,2})日',text)
                if found and box[1]<130:
                    headers.append((box,date(year,int(found[1]),int(found[2])).isoformat()))
            if not headers:
                issues.append(dict(file=path.name,page=page_no,error='開催日列がありません')); continue
            first_x=min(b[0] for b,_ in headers)
            # Footer references use the meeting's day number, including split
            # PDFs whose first day can be 7, 8, etc. Values are in thousands of yen.
            footer_prizes={}
            for line in normalize(page.extract_text() or '').splitlines():
                ref=re.search(r'\((\d+)[−-](\d+)\)',line)
                if not ref: continue
                amounts=re.search(r'((?:\d[\d,]*\s+){4}\d[\d,]*)\s*$',line)
                if amounts:
                    values=[int(v.replace(',',''))*1000 for v in amounts[1].split()]
                    footer_prizes[(int(ref[1]),int(ref[2]))]=values
            prize_headers={text:box for box,text in cells if text in ['一般','特別'] and box[1]<130 and box[0]>=max(b[2] for b,_ in headers)-2}
            foot=compact(page.extract_text() or '')
            default_weight='馬齢' if '負担重量を特に記載していない競走は馬齢重量' in foot else ''
            for header,day in headers:
                x0,_,x1,top=header
                header_text=cell_text(page,header)
                meeting_day=re.match(r'\d+',header_text)
                for box,text in cells:
                    if abs(box[0]-x0)>2 or abs(box[2]-x1)>2 or box[1]<top-1: continue
                    if not re.search(r'[\d,]{4,6}\([^)]*(芝|ダ)',compact(text)): continue
                    mid=(box[1]+box[3])/2
                    left=[(b,t) for b,t in cells if b[2]<=x0+1 and abs(b[2]-x0)<2 and b[1]<=mid<b[3]]
                    number_box,number_text=left[0] if left else (None,'')
                    digits=re.findall(r'(?<!\d)\d{1,2}(?!\d)',number_text)
                    if len(digits)!=1:
                        issues.append(dict(file=path.name,page=page_no,date=day,box=box,error=f'競走番号が不明: {number_text}')); continue
                    num=int(digits[0])
                    context=''.join(t for b,t in cells if b[2]<first_x and b[1]<=mid<b[3])
                    # Underlines beneath race names can be detected as table
                    # borders. The number cell spans the complete race, including
                    # its grade, gender and weight underneath the underline.
                    box=(box[0],number_box[1],box[2],number_box[3])
                    text=cell_text(page,box)
                    # Special races have a thick enclosing vertical edge spanning this cell.
                    special=any(e.get('linewidth',0)>=1.5 and abs(e['x0']-e['x1'])<1 and
                                min(abs(e['x0']-number_box[0]),abs(e['x0']-box[2]))<2 and e['top']-1<=mid<=e['bottom']+1 for e in page.edges)
                    try:
                        values=parse_cell(text,context,special,default_weight)
                        amounts=footer_prizes.get((int(meeting_day[0]),num)) if meeting_day else None
                        if amounts is None:
                            prize_header=prize_headers.get(values['race_kind'])
                            if prize_header:
                                prize_cells=[t for b,t in cells if abs(b[0]-prize_header[0])<2 and abs(b[2]-prize_header[2])<2 and b[1]<=mid<b[3]]
                                if len(prize_cells)==1 and prize_cells[0]:
                                    raw=prize_cells[0].splitlines()
                                    if len(raw)==5 and all(re.fullmatch(r'\d[\d,]*',v) for v in raw):
                                        amounts=[int(v.replace(',',''))*1000 for v in raw]
                        if amounts is None or len(amounts)!=5 or any(v<=0 for v in amounts) or amounts!=sorted(amounts,reverse=True):
                            raise ValueError('本賞金の1〜5着を確認できません。')
                        values.update({f'prize_{i}_yen':value for i,value in enumerate(amounts,1)})
                        records.append(dict(date=day,location=location,race_num=num,race_id=race_id(day,location,num),
                            source_file=path.name,source_page=page_no,source_bbox=json.dumps(box),source_text=text,
                            weight_source='競走欄' if any(w in text for w in ['ハンデ','定量','別定','馬齢']) else '脚注',
                            source_notes='\n'.join(foot.split('※')[1:]),data_type='番組予定',**values))
                    except ValueError as exc:
                        issues.append(dict(file=path.name,page=page_no,date=day,race_num=num,box=box,text=text,context=context,error=str(exc)))
            for header,day in headers:
                actual=[r['race_num'] for r in records if r['date']==day and r['source_page']==page_no]
                if sorted(actual)!=list(range(1,13)):
                    issues.append(dict(file=path.name,page=page_no,date=day,error=f'競走番号の欠落・重複: {actual}'))
                totals=[int(t.replace(',',''))*1000 for b,t in cells
                        if abs(b[0]-header[0])<2 and abs(b[2]-header[2])<2
                        and b[1]>page.height*.65 and re.fullmatch(r'\d[\d,]+',t)]
                actual_prize=sum(r[f'prize_{i}_yen'] for r in records for i in range(1,6)
                                 if r['date']==day and r['source_page']==page_no)
                if len(totals)!=1 or totals[0]!=actual_prize:
                    issues.append(dict(file=path.name,page=page_no,date=day,error='本賞金の日計が原本と一致しません。'))
    if not records and not issues: issues.append(dict(file=path.name,error='番組表がありません'))
    return records,issues

def validate_program(records: list[dict]) -> list[dict]:
    issues=[]; groups=defaultdict(list)
    for row in records:
        groups[(row['date'],row['location'])].append(row['race_num'])
        if not 800<=row['distance']<=5000: issues.append(dict(race_id=row['race_id'],error='距離の範囲外'))
    for (day,location),nums in groups.items():
        if sorted(nums)!=list(range(1,13)):
            issues.append(dict(date=day,location=location,error=f'競走番号の欠落・重複: {nums}'))
    return issues

def main(argv=None):
    parser=argparse.ArgumentParser(description='ローカルPDFを月別CSVに変換します。Webへのアクセスは行いません。')
    parser.add_argument('--input',required=True,type=Path)
    parser.add_argument('--output',type=Path,default=Path('data/generated'))
    parser.add_argument('--report',type=Path,default=Path('output/import'))
    parser.add_argument('--dry-run',action='store_true',help='変更件数を確認し、月別CSVは更新しません。')
    args=parser.parse_args(argv)
    files=sorted(args.input.glob('*.pdf')) if args.input.is_dir() else [args.input]
    if not files: parser.error('PDFがありません。')
    rows=[]; issues=[]; summary=[]
    for path in files:
        extracted,errors=extract_program(path)
        rows+=extracted; issues+=errors
        summary.append(dict(file=path.name,sha256=hashlib.sha256(path.read_bytes()).hexdigest(),races=len(extracted),issues=len(errors)))
        print(f'{path.name}: {len(extracted)}件 / 要確認 {len(errors)}件',flush=True)
    issues+=validate_program(rows)
    args.report.mkdir(parents=True,exist_ok=True)
    (args.report/'report.json').write_text(json.dumps(dict(files=summary,total=len(rows),issues=issues),ensure_ascii=False,indent=2),encoding='utf-8')
    if rows: pd.DataFrame(rows).to_csv(args.report/'extracted.csv',index=False,encoding='utf-8-sig')
    if issues:
        print('要確認事項があります。公開用CSVは更新しません。'); return 1
    args.output.mkdir(parents=True,exist_ok=True)
    data=pd.DataFrame(rows)
    processed={(r['date'][:4],r['location'],r['source_file']) for r in rows}
    removed=[]
    affected_months=set(data.date.str[:7])
    # Updating one PDF must not erase the other meetings in the same month.
    old_paths=sorted(args.output.glob('race_data_*.csv'))
    preserved=[]
    for path in old_paths:
        old=pd.read_csv(path,dtype=str,keep_default_na=False)
        if 'source_file' not in old:
            print(f'{path}: 出典列がないため安全に統合できません。別の出力先を指定してください。'); return 1
        matched=[(day[:4],location,source) in processed for day,location,source in zip(old.date,old.location,old.source_file)]
        mask=pd.Series(matched,index=old.index,dtype=bool)
        removed.extend(old[mask].to_dict('records'))
        affected_months.update(old.loc[mask,'date'].str[:7])
        preserved.append(old.loc[~mask])
    def keyed(records):
        return {r['race_id']:{k:str(v) for k,v in r.items() if k not in ('source_text','source_bbox') and str(v)} for r in records}
    previous,current=keyed(removed),keyed(rows)
    changes=dict(added=len(current.keys()-previous.keys()),updated=sum(previous[k]!=current[k] for k in previous.keys() & current.keys()),deleted=len(previous.keys()-current.keys()))
    if preserved: data=pd.concat([data,*preserved],ignore_index=True).fillna('')
    duplicates=data[data.duplicated(['date','location','race_num'],keep=False)]
    if not duplicates.empty:
        issues.append(dict(error='異なる出典の競走が重複しています。',race_ids=list(duplicates.race_id)))
        (args.report/'report.json').write_text(json.dumps(dict(files=summary,total=len(rows),issues=issues),ensure_ascii=False,indent=2),encoding='utf-8')
        print('既存データと重複しています。公開用CSVは更新しません。'); return 1
    data['race_num']=pd.to_numeric(data['race_num'])
    data=data.sort_values(['date','location','race_num'])
    print(f"追加 {changes['added']}件 / 変更 {changes['updated']}件 / 削除 {changes['deleted']}件")
    (args.report/'report.json').write_text(json.dumps(dict(files=summary,total=len(rows),issues=issues,changes=changes),ensure_ascii=False,indent=2),encoding='utf-8')
    if args.dry_run: return 0
    pending=[]
    for month in sorted(affected_months):
        group=data[data.date.str.startswith(month)]
        target=args.output/f"race_data_{month.replace('-','_')}.csv"
        temp=target.with_suffix('.csv.tmp')
        group.drop(columns=['source_text','source_bbox'],errors='ignore').to_csv(temp,index=False,encoding='utf-8-sig')
        pending.append((temp,target))
    # Validate every prepared file before replacing any published month.
    load_races([temp for temp,_ in pending])
    for temp,target in pending: temp.replace(target)
    print(f'{len(rows)}件を出力しました。'); return 0

if __name__=='__main__': raise SystemExit(main())
