"""Validated local race data and side-effect-free search."""
from pathlib import Path
from datetime import date
import pandas as pd

LOCATIONS = ['札幌','函館','福島','新潟','東京','中山','中京','京都','阪神','小倉']
CLASSES = ['G1','G2','G3','J・G1','J・G2','J・G3','L','OP','3勝','2勝','1勝','新馬','未勝利','その他']
BASE_COLUMNS = ['date','location','race_num','is_obstacle','age_condition','race_name','class','track_detail','surface','distance','gender','weight_type']
PRIZE_COLUMNS = [f'prize_{i}_yen' for i in range(1,6)]
COLUMNS = PRIZE_COLUMNS + BASE_COLUMNS + ['race_id','race_kind','source_file','source_page','data_type','weight_detail','source_notes']
ROOT = Path(__file__).resolve().parents[1]
RACE_ALIASES={'東京優駿':'日本ダービー','優駿牝馬':'オークス'}

def race_id(day: str, location: str, race_num: int) -> str:
    date.fromisoformat(day)
    if location not in LOCATIONS or not 1 <= race_num <= 12:
        raise ValueError('競馬場またはレース番号が不正です。')
    return f"{day.replace('-','')}-{LOCATIONS.index(location)+1:02d}-{race_num:02d}"

def input_paths() -> list[Path]:
    """Explicit legacy location plus generated data, never arbitrary recursive CSVs."""
    data = ROOT / 'data'
    direct = list(data.glob('race_data_*.csv'))
    legacy = list((data / '2027年度 競馬番組（春季）').glob('race_data_2026_*.csv'))
    return sorted(direct + legacy + list((data/'generated').glob('race_data_*.csv')))

def load_races(paths: list[Path]) -> pd.DataFrame:
    frames=[]
    for path in paths:
        frame=pd.read_csv(path, dtype=str, keep_default_na=False)
        missing=set(BASE_COLUMNS)-set(frame.columns)
        if missing: raise ValueError(f'{path.name}: 必須列がありません: {sorted(missing)}')
        for col in COLUMNS:
            if col not in frame: frame[col]=''
        for col in PRIZE_COLUMNS:
            present=frame[col].ne('')
            values=pd.to_numeric(frame.loc[present,col],errors='coerce')
            if (values.isna() | (values%1!=0) | (values<0) | (values>10**10)).any():
                raise ValueError(f'{path.name}: 本賞金が不正です。')
            frame[col]=frame[col].astype(object)
            frame.loc[present,col]=values.astype('int64').tolist()
        for col in ['race_num','distance']:
            numbers=pd.to_numeric(frame[col], errors='coerce')
            upper=12 if col=='race_num' else 10000
            if (numbers.isna() | (numbers%1!=0) | (numbers<1) | (numbers>upper)).any():
                raise ValueError(f'{path.name}: {col}が不正です。')
            frame[col]=numbers.astype(int)
        try:
            frame['race_id']=[race_id(r.date,r.location,r.race_num) for r in frame.itertuples()]
        except (ValueError, TypeError) as exc:
            raise ValueError(f'{path.name}: 日付・競馬場・レース番号を確認してください。') from exc
        frame['race_kind']=frame['race_kind'].replace('', '不明')
        frame['source_file']=frame['source_file'].replace('',path.name)
        frame['data_type']=frame['data_type'].replace('', '従来データ')
        frames.append(frame[COLUMNS])
    if not frames: return pd.DataFrame(columns=COLUMNS+['month'])
    result=pd.concat(frames,ignore_index=True)
    for ident, group in result[result.duplicated('race_id',keep=False)].groupby('race_id'):
        if len(group[BASE_COLUMNS+['race_kind']].drop_duplicates())>1:
            raise ValueError(f'内容の異なる重複レース: {ident} ({", ".join(group.source_file)})')
    result=result.drop_duplicates('race_id').sort_values(['date','location','race_num']).reset_index(drop=True)
    result['month']=result.date.str[:7]
    return result

def search_races(data: pd.DataFrame, filters: dict) -> pd.DataFrame:
    keep=pd.Series(True,index=data.index)
    mapping={'months':'month','locations':'location','surface':'surface','classes':'class','ages':'age_condition','obstacles':'is_obstacle','weights':'weight_type','tracks':'track_detail'}
    for key,col in mapping.items():
        if filters.get(key): keep &= data[col].isin(filters[key])
    if filters.get('name'):
        searchable=data.race_name.map(lambda n:n+' '+RACE_ALIASES.get(n,''))
        keep &= searchable.str.contains(filters['name'].strip(),regex=False,case=False)
    if filters.get('female'): keep &= data.gender.eq('牝馬限定')
    if filters.get('distance'): keep &= data.distance.between(*filters['distance'])
    if filters.get('after'): keep &= data.date.gt(filters['after'])
    if filters.get('before'): keep &= data.date.lt(filters['before'])
    return data.loc[keep].copy()
