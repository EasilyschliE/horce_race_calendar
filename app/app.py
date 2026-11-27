"""Search local JRA race programs and compare branching rotation plans."""
from html import escape
from pathlib import Path
import copy
import inspect
from importlib import reload
import sys
import streamlit as st

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from app.race_data import load_races, input_paths, search_races, LOCATIONS, CLASSES
from app import rotation
# A hot deployment may retain the previous module while rerunning this entry point.
if not hasattr(rotation,'week_distance'):
    reload(rotation)
from app.rotation import week_distance, freeze_names, display_branches, fork_plan, fork_name, next_root_name, new_plan, update_branch, validate_plan, import_plan, export_plan, interval_label
from app import presentation
# A running Streamlit session can rerun this script while its imported
# module still exposes the renderer from before the grid-view upgrade.
if 'view' not in inspect.signature(presentation.render_rotation).parameters:
    reload(presentation)
from app.presentation import render_race_card, render_rotation, legend_html, display_name, prize_label
from app.draft import draft_component
from app.board import board_component, board_svg

st.set_page_config(page_title='JRA レースカレンダー',layout='wide')
st.html('<style>'+Path(__file__).with_name('styles.css').read_text(encoding='utf-8')+'</style>')

@st.cache_data(show_spinner=False)
def cached_data(signatures):
    return load_races([Path(p) for p,_,_ in signatures])

for key,value in dict(navigation='レース検索',result_ids=None,applied_filters={},result_page=0,
                      plan=None,pending_base=None,candidate_ids=None,candidate_context=None,
                      candidate_page=0,active_branch=0,revision=0,plan_history=[],saved_plan=None).items():
    if key not in st.session_state: st.session_state[key]=value
if st.session_state.pop('clear_candidate_name_on_rerun',False):
    st.session_state.candidate_name=''
    st.session_state.setdefault('candidate_submitted',{})['name']=''
try:
    paths=input_paths()
    data=cached_data(tuple((str(p),p.stat().st_mtime_ns,p.stat().st_size) for p in paths))
except (OSError,ValueError) as exc:
    st.error(f'データを読み込めません。{exc}'); st.stop()
known_ids=set(data.race_id)
data=data.loc[~data.date.str.startswith('2026-')]
lookup={r['race_id']:r for r in data.to_dict('records')}

def navigate(value):
    st.session_state.navigation=value

def set_plan(plan):
    checked=validate_plan(plan)
    freeze_names(checked)
    st.session_state.draft_payload=export_plan(checked).decode()
    current=st.session_state.plan
    if current is not None and current!=checked:
        st.session_state.plan_history=(st.session_state.plan_history+[copy.deepcopy(current)])[-20:]
    st.session_state.plan=checked

def undo_plan():
    st.session_state.plan=st.session_state.plan_history.pop()
    st.session_state.draft_payload=export_plan(st.session_state.plan).decode()
    st.session_state.active_branch=min(st.session_state.active_branch,len(st.session_state.plan['branches'])-1)
    st.session_state.candidate_ids=None
    st.session_state.revision+=1

def mark_saved():
    st.session_state.saved_plan=export_plan(st.session_state.plan)

def choose_chart_race():
    event=st.session_state.get('rotation_chart',{}).get('pick')
    plan=st.session_state.plan
    if not isinstance(event,dict) or plan is None: return
    branch,index=event.get('branch'),event.get('index')
    if type(branch) is not int or type(index) is not int: return
    if not 0<=branch<len(plan['branches']): return
    if not -2<=index<len(plan['branches'][branch]['races']): return
    st.session_state.active_branch=branch
    st.session_state[f'edit_{branch}_{st.session_state.revision}']=index
    st.session_state[f'edit_mode_{branch}_{st.session_state.revision}']='このレースの後ろに追加' if event.get('after') else 'このレースを変更'
    st.session_state.candidate_ids=None

def change_board_note():
    event=st.session_state.rotation_chart.get('note',{})
    plan=copy.deepcopy(st.session_state.plan)
    if event.get('revision')!=st.session_state.revision or not plan: return
    notes=plan.setdefault('board_notes',[])
    index=event.get('index')
    note={k:event.get(k) for k in ('x','y','text')}
    if event.get('width') is not None: note['width']=event['width']
    if event.get('anchor'):
        note.update(anchor=event['anchor'],dx=event['dx'],dy=event['dy'])
    if index==-1: notes.append(note)
    elif type(index) is int and 0<=index<len(notes):
        if event.get('remove'): notes.pop(index)
        else: notes[index]=note
    else: return
    set_plan(plan)

def reset_edit_mode(branch,revision):
    st.session_state[f'edit_mode_{branch}_{revision}']='このレースを変更'
    st.session_state.candidate_ids=None

def replace_plan(plan):
    set_plan(plan)
    st.session_state.pending_base=None
    st.session_state.candidate_ids=None
    st.session_state.active_branch=0
    st.session_state.revision+=1

def begin_plan(race):
    # Copy applied search conditions once; subsequent candidate edits persist.
    inherited=copy.deepcopy(st.session_state.get('filter_submitted',{}))
    inherited['name']=''
    st.session_state.candidate_submitted=inherited
    for name,value in inherited.items():
        st.session_state.pop('candidate_'+name,None)
    replace_plan(new_plan(race))
    navigate('ローテーション')

def apply_distance_preset(prefix,low,high):
    # A form submit flushes every draft field before this callback. It changes
    # the numeric range only and never calls run_search.
    st.session_state[prefix+'_min']=low
    st.session_state[prefix+'_max']=high

def remove_detail_filter(prefix, field, value):
    key=f'{prefix}_{field}'
    if field=='distance':
        apply_distance_preset(prefix,800,5000)
    elif field=='female':
        st.session_state[key]=False
    else:
        st.session_state[key]=[item for item in st.session_state[key] if item!=value]

def clear_search_filters(prefix):
    defaults=dict(name='',years=[],months=[],locations=[],surface=[],classes=[],
                  min=800,max=5000,ages=[],obstacles=[],weights=[],tracks=[],female=False)
    if prefix=='candidate': defaults.update(gap_low=None,gap_high=None,goal_low=None)
    st.session_state[prefix+'_submitted']=defaults
    for suffix,value in defaults.items():
        st.session_state[prefix+'_'+suffix]=copy.deepcopy(value)
    if prefix=='filter':
        st.session_state.result_ids=None
        st.session_state.applied_filters={}
        st.session_state.result_page=0
    else:
        st.session_state.candidate_ids=None
        st.session_state.candidate_page=0

def start_plan(race):
    if st.session_state.plan is not None:
        st.session_state.pending_base=race
    else:
        begin_plan(race)

CLASS_GROUPS={
    '重賞以上（平地・障害）':['G1','G2','G3','J・G1','J・G2','J・G3'],
    'OP競走（L・OP）':['L','OP'],
    '条件戦（1〜3勝）':['1勝','2勝','3勝'],
}

def search_form(prefix,after=None,before=None):
    saved=st.session_state.get(prefix+'_submitted',{})
    with st.form('race_search' if prefix=='filter' else 'candidate_search'):
        name=st.text_input('レース名',value=None if prefix+'_name' in st.session_state else saved.get('name',''),key=f'{prefix}_name',placeholder='例：日本ダービー、皐月賞')
        # Reserve the condition area above the actions, but register Search
        # first so Enter submits the search rather than a distance preset.
        details=st.container()
        with st.container(key=prefix+'_search_actions'):
            search_col,clear_col=st.columns(2)
            submitted=search_col.form_submit_button('検索する' if prefix=='filter' else '次走候補を検索',type='primary',width='stretch')
            clear_col.form_submit_button('検索条件をクリア',on_click=clear_search_filters,args=(prefix,),width='stretch')
        with details:
            years=sorted(data.date.str[:4].unique(),reverse=True)
            default_year=after[:4] if after else (years[0] if years else '')
            a,b=st.columns(2)
            selected_years=a.multiselect('開催年',years,default=None if prefix+'_years' in st.session_state else saved.get('years',[default_year] if default_year in years else []),key=f'{prefix}_years')
            ages=b.multiselect('競走の年齢条件',sorted(x for x in data.age_condition.unique() if x),default=None if prefix+'_ages' in st.session_state else saved.get('ages',[]),format_func=lambda age: age+'限定' if age.endswith('歳') else age,placeholder='すべて',key=f'{prefix}_ages')
            a,b=st.columns(2)
            surface=a.multiselect('馬場',sorted(data.surface.unique()),default=None if prefix+'_surface' in st.session_state else saved.get('surface',[]),key=f'{prefix}_surface',placeholder='芝・ダート')
            classes=b.multiselect('格・クラス',list(CLASS_GROUPS)+[v for v in CLASSES if v in data['class'].unique()],default=None if prefix+'_classes' in st.session_state else saved.get('classes',[]),key=f'{prefix}_classes',placeholder='重賞・OP・条件戦・個別の格から選択')
            st.caption('距離（m）')
            with st.container(key=prefix+'_distance_presets'):
                cols=st.columns(5)
                for col,(label,limits) in zip(cols,[('短距離',(800,1400)),('マイル',(1401,1799)),('中距離',(1800,2400)),('長距離',(2401,5000)),('指定なし',(800,5000))]):
                    col.form_submit_button(label,on_click=apply_distance_preset,args=(prefix,*limits),width='stretch')
            gap_low=gap_high=goal_low=None
            if prefix=='candidate':
                with st.expander('出走間隔で絞り込む'):
                    st.caption('0は同週・連闘。空欄の場合は制限しません。')
                    a,b=st.columns(2)
                    gap_low=a.number_input('前走から最低 中何週',min_value=0,value=saved.get('gap_low'),step=1,key='candidate_gap_low')
                    gap_high=b.number_input('前走から最大 中何週',min_value=0,value=saved.get('gap_high'),step=1,key='candidate_gap_high')
                    if before:
                        goal_low=st.number_input('次の予定まで最低 中何週',min_value=0,value=saved.get('goal_low'),step=1,key='candidate_goal_low')
            with st.expander('詳細条件（開催月・競馬場・距離指定など）'):
                a,b=st.columns(2)
                months=a.multiselect('開催月',list(range(1,13)),format_func=lambda x:f'{x}月',default=None if prefix+'_months' in st.session_state else saved.get('months',[]),key=f'{prefix}_months',placeholder='すべて')
                locations=b.multiselect('競馬場',[v for v in LOCATIONS if v in data.location.unique()],default=None if prefix+'_locations' in st.session_state else saved.get('locations',[]),key=f'{prefix}_locations',placeholder='すべて')
                a,b=st.columns(2)
                low=a.number_input('最短距離（m）',min_value=800,max_value=5000,value=None if prefix+'_min' in st.session_state else saved.get('min',800),step=100,key=f'{prefix}_min')
                high=b.number_input('最長距離（m）',min_value=800,max_value=5000,value=None if prefix+'_max' in st.session_state else saved.get('max',5000),step=100,key=f'{prefix}_max')
                a,b=st.columns(2)
                obstacles=a.multiselect('レース種別',['平地','障害'],default=None if prefix+'_obstacles' in st.session_state else saved.get('obstacles',[]),key=f'{prefix}_obstacles')
                weights=b.multiselect('重量種別',['定量','ハンデ','別定','馬齢'],default=None if prefix+'_weights' in st.session_state else saved.get('weights',[]),key=f'{prefix}_weights')
                tracks=st.multiselect('コース詳細',sorted(x for x in data.track_detail.unique() if x),default=None if prefix+'_tracks' in st.session_state else saved.get('tracks',[]),key=f'{prefix}_tracks')
                female=st.checkbox('牝馬限定のみ',value=None if prefix+'_female' in st.session_state else saved.get('female',False),key=f'{prefix}_female')
            hidden=[(field,value,f'{value}月' if field=='months' else str(value))
                    for field,values in [('months',months),('locations',locations),('obstacles',obstacles),
                                         ('weights',weights),('tracks',tracks)] for value in values]
            if female: hidden.append(('female',True,'牝馬限定'))
            if low is not None and high is not None and (low,high)!=(800,5000):
                hidden.append(('distance',None,f'{low:,}〜{high:,}m'))
            if hidden:
                st.caption('詳細条件（選択して解除）')
                with st.container(horizontal=True):
                    for field,value,label in hidden:
                        st.form_submit_button(f'{label} ×',on_click=remove_detail_filter,args=(prefix,field,value))
    if not submitted: return None
    if low is None or high is None:
        st.error('最短距離と最長距離を入力してください。'); return None
    if gap_low is not None and gap_high is not None and gap_low>gap_high:
        st.error('前走からの最低間隔は最大間隔以下にしてください。'); return None
    distance=(low,high)
    if low>high:
        st.error('最短距離は最長距離以下にしてください。'); return None
    suffixes=['name','years','months','locations','surface','classes','min','max','ages','obstacles','weights','tracks','female']
    st.session_state[prefix+'_submitted']={key:copy.deepcopy(st.session_state[prefix+'_'+key]) for key in suffixes}
    if prefix=='candidate': st.session_state[prefix+'_submitted'].update(gap_low=gap_low,gap_high=gap_high,goal_low=goal_low)
    return dict(gap_low=gap_low,gap_high=gap_high,goal_low=goal_low,name=name,years=selected_years,month_numbers=months,locations=locations,surface=surface,classes=classes,
                distance=distance,ages=ages,obstacles=obstacles,weights=weights,tracks=tracks,female=female,after=after,before=before)

def run_search(filters):
    expanded={grade for item in filters.get('classes',[]) for grade in CLASS_GROUPS.get(item,[item])}
    found=search_races(data,{**filters,'classes':list(expanded)})
    if filters['years']: found=found[found.date.str[:4].isin(filters['years'])]
    if filters['month_numbers']: found=found[found.date.str[5:7].astype(int).isin(filters['month_numbers'])]
    if filters.get('gap_low') is not None or filters.get('gap_high') is not None:
        gaps={d:max(0,week_distance(filters['after'],d)-1) for d in found.date.unique()}
        found=found[found.date.map(gaps).between(filters['gap_low'] or 0,filters['gap_high'] if filters['gap_high'] is not None else float('inf'))]
    if filters.get('goal_low') is not None and filters.get('before'):
        gaps={d:max(0,week_distance(d,filters['before'])-1) for d in found.date.unique()}
        found=found[found.date.map(gaps)>=filters['goal_low']]
    return list(found.race_id)

def summary(filters,total):
    tags=[]
    for k in ['years','locations','classes','surface','ages','obstacles','weights','tracks']:
        tags+=list(filters.get(k) or [])
    tags += [f'{m}月' for m in filters.get('month_numbers',[])]
    if filters.get('name'): tags.append(filters['name'])
    if filters.get('female'): tags.append('牝馬限定')
    if filters.get('distance') and tuple(filters['distance'])!=(800,5000): tags.append(f'{filters["distance"][0]:,}〜{filters["distance"][1]:,}m')
    for key,label in [('gap_low','前走から最低'),('gap_high','前走から最大'),('goal_low','次の予定まで最低')]:
        if filters.get(key) is not None: tags.append(f'{label} 中{filters[key]}週')
    chips=''.join(f'<span class="filter-chip">{escape(str(t))}</span>' for t in tags)
    st.html(f'<div class="summary-bar"><strong>{total:,}件</strong>{chips}</div>')

def pagination(ids,key):
    per_page=8
    pages=max(1,(len(ids)+per_page-1)//per_page)
    if pages==1: return ids
    st.session_state[key]=min(st.session_state[key],pages-1)
    current=st.session_state[key]
    a,b,c=st.columns([1,2,1])
    def change(delta): st.session_state[key]+=delta
    a.button(f'前の{per_page}件',key=key+'_prev',disabled=current==0,on_click=change,args=(-1,),width='stretch')
    b.markdown(f'<div style="text-align:center;padding:10px">{current+1} / {pages}ページ</div>',unsafe_allow_html=True)
    c.button(f'次の{per_page}件',key=key+'_next',disabled=current>=pages-1,on_click=change,args=(1,),width='stretch')
    return ids[current*per_page:(current+1)*per_page]

def show_detail(race):
    with st.expander('レース詳細'):
        st.write('本賞金：'+' / '.join(f'{i}着 {prize_label(race.get(f"prize_{i}_yen"))}' for i in range(1,6)))
        st.caption('付加賞・各種手当は含みません。')
        st.write(f"{race.get('age_condition','')} / {race.get('is_obstacle','平地')} / {race.get('weight_detail') or race.get('weight_type') or '重量未収録'}")
        source=race.get('source_file','')
        page=race.get('source_page','')
        st.caption(f"競走区分: {race.get('race_kind','不明')} / {race.get('data_type','')} / 出典: {source}"+(f' {page}ページ' if page else ''))
        if race.get('source_notes'): st.caption('番組表の注記\n\n'+race['source_notes'])

def result_cards(ids,mode='base',branch=0,replace_index=None,insert_index=None,fork_target=None,previous=None,following=None,rejoin=None,independent=None):
    current_day=None; col_index=0; cols=None
    for ident in ids:
        if ident not in lookup: continue
        race=lookup[ident]
        if race['date']!=current_day:
            current_day=race['date']; col_index=0
            st.html(f'<div class="date-heading">{escape(current_day.replace("-","/"))}</div>')
        if col_index%2==0: cols=st.columns(2)
        with cols[col_index%2]:
            st.html(render_race_card(race))
            if mode=='base':
                st.button('基準レースに設定',key='base_'+ident,on_click=start_plan,args=(race,),width='stretch')
            else:
                gaps=[f"{display_name(previous)}から{interval_label(previous['date'],race['date'])}"]
                if following: gaps.append(f"{display_name(following)}まで{interval_label(race['date'],following['date'])}")
                st.caption(' ／ '.join(gaps))
                label='このレースに変更' if replace_index is not None else 'この位置に追加' if insert_index is not None else 'この案に追加'
                if fork_target is not None: label='別の案に分岐して追加'
                if independent is not None: label='独立案の1走目に追加'
                if st.button(label,key='candidate_'+ident,width='stretch'):
                    races=copy.deepcopy(st.session_state.plan['branches'][branch]['races'])
                    if replace_index is not None: races[replace_index]=race
                    elif insert_index is not None: races.insert(insert_index,race)
                    else: races.append(race)
                    try:
                        if independent is not None:
                            changed=copy.deepcopy(st.session_state.plan)
                            if independent==len(changed['branches']):
                                changed['branches'].append(dict(name=next_root_name(changed['branches']),races=[]))
                            set_plan(update_branch(changed,independent,[race]))
                            branch=independent
                            st.session_state.switch_branch=branch
                        elif fork_target is not None:
                            set_plan(fork_plan(st.session_state.plan,branch,insert_index,race,rejoin))
                            branch=fork_target
                            st.session_state.switch_branch=branch
                        else:
                            set_plan(update_branch(st.session_state.plan,branch,races))
                        st.session_state.focus_race=ident
                        st.session_state.reveal_branch=branch
                        st.session_state.candidate_ids=None
                        st.session_state.revision+=1
                        selected=replace_index if replace_index is not None else insert_index if insert_index is not None else -1
                        st.session_state[f'edit_{branch}_{st.session_state.revision}']=selected
                        st.session_state[f'edit_mode_{branch}_{st.session_state.revision}']='このレースの後ろに追加'
                        st.session_state.clear_candidate_name_on_rerun=True
                        st.rerun()
                    except ValueError as exc: st.error(str(exc))
            show_detail(race)
        col_index+=1

def pending_base():
    race=st.session_state.pending_base
    if race is None: return
    st.warning(f'「{display_name(race)}」から新しい計画を作成します。現在の計画を残す場合は先に保存してください。')
    a,b,c=st.columns(3)
    a.download_button('現在の計画を保存',export_plan(st.session_state.plan),'rotation.json','application/json',width='stretch')
    def confirm(): begin_plan(race)
    b.button('変更して新規計画',on_click=confirm,width='stretch')
    c.button('変更を取り消す',on_click=lambda:st.session_state.update(pending_base=None),width='stretch')

def search_screen():
    st.html('<div class="section-intro"><h2>レース検索</h2></div>')
    filters=search_form('filter')
    if filters is not None:
        st.session_state.result_ids=run_search(filters)
        st.session_state.applied_filters=filters; st.session_state.result_page=0
        st.rerun()
    ids=st.session_state.result_ids
    if ids is None:
        st.html('<div class="empty-state"><h3>基準にするレースを検索</h3><p>検索結果からレースを選び、複数案のローテーションを作成できます。</p></div>'); return
    ids=[i for i in ids if i in lookup]
    summary(st.session_state.applied_filters,len(ids))
    if not ids: st.info('条件に一致するレースはありません。期間やクラスを変更して再検索してください。'); return
    mode=st.radio('結果の表示',['カード','一覧表'],horizontal=True,label_visibility='collapsed',key='result_view')
    selected=pagination(ids,'result_page')
    if mode=='カード': result_cards(selected)
    else:
        columns=['date','location','race_num','race_name','class','surface','distance','age_condition','gender','weight_type']
        shown=data.set_index('race_id').loc[selected,columns].copy()
        shown.columns=['日付','競馬場','R','レース名','格','馬場','距離(m)','年齢','性別','重量']
        def color(v): return 'background-color:#285C3C;color:#FFFFFF' if v=='芝' else 'background-color:#faecdd;color:#764313' if v=='ダート' else ''
        st.dataframe(shown.style.map(color,subset=['馬場']),hide_index=True,width='stretch')
        ident=st.selectbox('計画の基準にするレース',selected,format_func=lambda i:f"{lookup[i]['date']} {display_name(lookup[i])}")
        st.button('基準レースに設定',on_click=start_plan,args=(lookup[ident],),key='table_base')

def rotation_screen():
    plan=st.session_state.plan
    plan_import()
    if plan is None:
        st.html('<div class="empty-state"><h3>基準レースを選択してください</h3><p>レース検索の結果から「基準レースに設定」を選びます。</p></div>')
        st.button('レース検索へ',on_click=navigate,args=('レース検索',)); return
    rev=st.session_state.revision
    if 'switch_branch' in st.session_state:
        st.session_state.active_branch=st.session_state.pop('switch_branch')
        st.session_state.reveal_branch=st.session_state.active_branch
    reveal=st.session_state.pop('reveal_branch',None)
    subset=st.session_state.get('board_subset',[])
    if subset:
        subset=[i for i in subset if i<len(plan['branches'])]
        if reveal is not None and reveal not in subset: subset.append(reveal)
        st.session_state.board_subset=subset
    shown,order=display_branches(plan['branches'])
    if st.button('独立案を追加'):
        changed=copy.deepcopy(plan)
        changed['branches'].append(dict(name=next_root_name(plan['branches']),races=[]))
        set_plan(changed)
        st.session_state.switch_branch=len(changed['branches'])-1
        st.rerun()
    active=st.radio('編集する案',order,format_func=lambda i:shown[i]['name'],horizontal=True,key='active_branch')
    with st.expander('図に表示する案'):
        subset=st.multiselect('比較する案',order,format_func=lambda i:shown[i]['name'],placeholder='すべての案',key='board_subset')
    svg=board_svg(plan,active,known_ids,subset)
    payload=export_plan(plan)
    st.html(f'<div class="plan-heading"><span class="save-status">'+('保存済み' if st.session_state.saved_plan==payload else '未保存の変更あり')+'</span></div>')
    with st.container(key='plan_toolbar'):
        a,b,c=st.columns(3)
        c.download_button('画像を保存（SVG）',svg.encode('utf-8'),'rotation.svg','image/svg+xml',width='stretch')
        a.download_button('計画を保存（JSON）',payload,f"rotation_{plan['base']['date']}.json",'application/json',width='stretch',on_click=mark_saved)
        b.button('元に戻す',key='undo_plan',disabled=not st.session_state.plan_history,on_click=undo_plan,width='stretch')
    st.caption('カードを長押し、またはクリックして次走を検索します。基準レースからは独立案を開始できます。')
    board_component(data={'svg':svg,'revision':rev,'focus':st.session_state.pop('focus_race',None)},key='rotation_chart',on_pick_change=choose_chart_race,on_note_change=change_board_note)
    # Actions stay next to the diagram, rather than in separate management panels.
    branch=shown[active]
    with st.container(key='race_editor'):
        st.html(f'<div class="editor-heading"><strong>{escape(branch["name"])}</strong><span>レースの追加・変更</span></div>')
        edit=st.selectbox('編集するレース',[-1,-2]+list(range(len(branch['races']))),format_func=lambda i:'基準レースから追加' if i==-2 else '＋ 最後に次走を追加' if i==-1 else f"{i+1}走目：{display_name(branch['races'][i])}",key=f'edit_{active}_{rev}',on_change=reset_edit_mode,args=(active,rev))
        insert_index=0 if edit==-2 else None
        rejoin=None
        fork_target=None
        independent=None
        if edit==-2:
            start_new=not branch['races'] or st.radio('基準レースからの追加先',
                ['独立案を開始','選択中の案の1走目前に挿入'],horizontal=True,key=f'root_action_{active}_{rev}')=='独立案を開始'
            if start_new:
                independent=active if not branch['races'] else next((i for i,b in enumerate(plan['branches']) if not b['races'] and 'parent' not in b),len(plan['branches']))
                target=shown[independent]['name'] if independent<len(shown) else next_root_name(plan['branches'])
                st.caption(f'追加先：{target} の1走目')
        if edit>=0:
            race=branch['races'][edit]
            st.caption(f"{race['date']} / {race['location']} / {race['surface']} {race['distance']:,}m")
            options=['このレースを変更','このレースの後ろに追加']
            options.append('ここから別の案に分岐')
            action=st.radio('操作',options,horizontal=True,key=f'edit_mode_{active}_{rev}')
            if action in options[1:]: insert_index=edit+1
            if action=='ここから別の案に分岐':
                fork_target=len(plan['branches'])
                st.caption(f"分岐先：{fork_name(plan['branches'],active)}")
                if edit+1<len(branch['races']):
                    rejoin=st.selectbox('合流先',[None,*range(edit+1,len(branch['races']))],format_func=lambda i:'指定なし' if i is None else display_name(branch['races'][i]),key=f'rejoin_{active}_{edit}_{rev}')
            parent=branch['races'][edit-1] if edit else plan['base']
            edge=parent['race_id']+'>'+race['race_id']
            dashed=edge in plan.get('dashed_edges',[])
            line=st.checkbox('このレースへの矢印を点線にする',value=dashed,key=f'edge_{active}_{edit}_{rev}')
            if line!=dashed:
                changed=copy.deepcopy(plan)
                edges=set(changed.get('dashed_edges',[]))
                if line: edges.add(edge)
                else: edges.discard(edge)
                changed['dashed_edges']=sorted(edges)
                set_plan(changed); st.rerun()
            if st.button('このレースを削除',key=f'delete_{active}_{edit}'):
                set_plan(update_branch(plan,active,branch['races'][:edit]+branch['races'][edit+1:]))
                st.session_state.candidate_ids=None; st.session_state.revision+=1; st.rerun()
        if not data.empty:
            previous=plan['base'] if edit==-2 else branch['races'][edit] if insert_index is not None else branch['races'][-1] if edit==-1 and branch['races'] else plan['base'] if edit in [-1,0] else branch['races'][edit-1]
            following=branch['races'][0] if edit==-2 and branch['races'] else branch['races'][edit+1] if edit>=0 and edit+1<len(branch['races']) else None
            if fork_target is not None: following=branch['races'][rejoin] if rejoin is not None else None
            if independent is not None: following=None
            context=(active,edit,independent,fork_target,insert_index,previous['race_id'],following['race_id'] if following else None,rev)
            if st.session_state.candidate_context!=context:
                st.session_state.candidate_ids=None; st.session_state.candidate_context=context; st.session_state.candidate_page=0
            st.caption(f"{previous['date']} {display_name(previous)} より後"+(f"、{following['date']} {display_name(following)} より前" if following else '')+'を検索')
            filters=search_form('candidate',previous['date'],following['date'] if following else None)
            if filters is not None:
                st.session_state.candidate_ids=run_search(filters)
                period=data.date.gt(previous['date'])
                if following: period &= data.date.lt(following['date'])
                st.session_state.candidate_period_count=int(period.sum())
                st.session_state.candidate_applied_filters=filters
                st.session_state.candidate_page=0; st.rerun()
            ids=st.session_state.candidate_ids
            if ids is not None:
                summary(st.session_state.get('candidate_applied_filters',{}),len(ids))
                if not ids:
                    count=st.session_state.candidate_period_count
                    st.info(f'この期間の収録レースは{count:,}件です。検索条件に一致する候補は0件です。' if count else '前後の日付の間に収録レースがありません。')
                    if count:
                        if filters_used:=st.session_state.get('candidate_applied_filters'):
                            if filters_used.get('classes'):
                                st.button('格・クラスを解除',on_click=lambda:st.session_state.update(candidate_classes=[],candidate_ids=None))
                            if tuple(filters_used.get('distance',()))!=(800,5000):
                                def clear_distance():
                                    apply_distance_preset('candidate',800,5000)
                                    st.session_state.candidate_ids=None
                                st.button('距離を解除',on_click=clear_distance)
                        st.button('日付を保って絞り込みをクリア',on_click=clear_search_filters,args=('candidate',))
                else: result_cards(pagination(ids,'candidate_page'),'candidate',active,None if edit==-1 or insert_index is not None else edit,insert_index,fork_target,previous,following,rejoin,independent)
        else:
            st.info('検索用データがありません。保存済み計画の表示・編集・保存は利用できます。')
    with st.expander('計画名・案の名前と複製'):
        with st.form('plan_names'):
            title=st.text_input('計画名',plan['name'],max_chars=100,key=f'plan_name_{rev}')
            names=[st.text_input(f'案{i+1}の名前',shown[i]['name'],max_chars=60,key=f'branch_name_{i}_{rev}') for i,b in enumerate(plan['branches'])]
            if st.form_submit_button('名前を更新'):
                changed=copy.deepcopy(plan); changed['name']=title
                for i,name in enumerate(names):
                    if name!=shown[i]['name']:
                        changed['branches'][i]['name']=name
                        changed['branches'][i]['auto_name']=False
                try: set_plan(changed); st.rerun()
                except ValueError as exc: st.error(str(exc))
        sources=[i for i in range(len(plan['branches'])) if i!=active]
        if sources:
            source=st.selectbox('複製元の案',sources,format_func=lambda i:shown[i]['name'])
            st.caption(f"複製すると「{shown[active]['name']}」のレースを置き換えます。")
            if st.button('選択中の案に複製する'):
                set_plan(update_branch(plan,active,plan['branches'][source]['races']))
                st.session_state.candidate_ids=None; st.session_state.revision+=1; st.rerun()

def plan_import():
    def load_uploaded(raw):
        try:
            replace_plan(import_plan(raw))
            st.session_state.saved_plan=export_plan(st.session_state.plan)
            st.session_state.import_error=None
        except ValueError as exc:
            st.session_state.import_error=str(exc)
    with st.expander('保存した計画を読み込む'):
        uploaded=st.file_uploader('計画ファイル（JSON・20MBまで）',type=['json'])
        st.caption('読み込むと現在の計画を置き換えます。残す場合は先に保存してください。')
        st.button('読み込んで置き換える',disabled=uploaded is None,on_click=load_uploaded,args=(uploaded.getvalue() if uploaded else b'',))
        if st.session_state.get('import_error'): st.error(st.session_state.import_error)
    st.caption('計画はJSONファイルで保存します。このブラウザでは下書きからも再開できます。')

period=f'{data.date.min()} 〜 {data.date.max()}' if not data.empty else '未収録'
st.html(f'<header class="app-heading"><h1>JRA レースカレンダー</h1><span class="data-period">{period} · {len(data):,}競走</span></header>')
st.radio('画面',['レース検索','ローテーション'],horizontal=True,key='navigation',label_visibility='collapsed')
def restore_draft():
    raw=st.session_state.get('local_draft',{}).get('restore')
    if not isinstance(raw,str): return
    try:
        replace_plan(import_plan(raw.encode()))
        navigate('ローテーション')
    except ValueError as exc:
        st.session_state.draft_error=str(exc)

draft_component(data={'payload':st.session_state.get('draft_payload') if st.session_state.plan else None,
                      'base':display_name(st.session_state.plan['base']) if st.session_state.plan else ''},
                key='local_draft',on_restore_change=restore_draft)
if err:=st.session_state.pop('draft_error',None): st.error(err)
pending_base()
if st.session_state.navigation=='レース検索':
    if data.empty: st.warning('検索用データがありません。手元のPDFまたはテキストを取り込んでください。')
    else: search_screen()
else: rotation_screen()
with st.expander('配色・収録データ'):
    st.html(legend_html())
    st.write(f'収録期間: {period} / {len(data):,}件')
    st.dataframe(data.groupby(['month','data_type']).size().rename('件数').reset_index().rename(columns={'month':'開催月','data_type':'データ種別'}),hide_index=True,width='stretch')
    sources=data.loc[data.data_type.eq('番組予定'),'source_file'].nunique()
    st.caption(f'番組PDF {sources}件を収録しています。収録期間内でもすべての開催を含むとは限りません。')
    st.caption('G1は青、G2はあずき色、G3は緑の背景です。芝のカードは白文字と緑の帯、ダートのカードは茶色の帯で表示します。')
    st.caption('番組予定のため、実際の出走馬や確定した出馬表とは異なります。元PDFの注記は各レースの詳細で確認できます。')
    st.link_button('JRA公式サイト','https://www.jra.go.jp/')
st.html('<footer class="footer-note">個人制作の非公式アプリです。開催・競走条件の変更はJRA公式情報をご確認ください。</footer>')
