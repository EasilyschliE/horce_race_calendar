"""Search local JRA race programs and compare branching rotation plans."""
from html import escape
from pathlib import Path
import copy
import sys
import streamlit as st

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from app.race_data import load_races, input_paths, search_races, LOCATIONS, CLASSES
from app.rotation import new_plan, update_branch, validate_plan, import_plan, export_plan, interval_label
from app.presentation import render_race_card, render_rotation, legend_html, display_name, prize_label
from app.chart_component import rotation_chart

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
lookup={r['race_id']:r for r in data.to_dict('records')}

def navigate(value):
    st.session_state.navigation=value

def set_plan(plan):
    checked=validate_plan(plan)
    current=st.session_state.plan
    if current is not None and current!=checked:
        st.session_state.plan_history=(st.session_state.plan_history+[copy.deepcopy(current)])[-20:]
    st.session_state.plan=checked

def undo_plan():
    st.session_state.plan=st.session_state.plan_history.pop()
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
    if not -1<=index<len(plan['branches'][branch]['races']): return
    st.session_state.active_branch=branch
    st.session_state[f'edit_{branch}_{st.session_state.revision}']=index
    st.session_state[f'edit_mode_{branch}_{st.session_state.revision}']='このレースを変更'
    st.session_state.candidate_ids=None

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

def clear_search_filters(prefix):
    defaults=dict(name='',years=[],months=[],locations=[],surface=[],classes=[],
                  min=800,max=5000,ages=[],obstacles=[],weights=[],tracks=[],female=False)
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

def search_form(prefix,after=None,before=None):
    saved=st.session_state.get(prefix+'_submitted',{})
    with st.form('race_search' if prefix=='filter' else 'candidate_search'):
        name=st.text_input('レース名',value=None if prefix+'_name' in st.session_state else saved.get('name',''),key=f'{prefix}_name',placeholder='例：日本ダービー、皐月賞')
        classes=st.multiselect('クラス',[v for v in CLASSES if v in data['class'].unique()],default=None if prefix+'_classes' in st.session_state else saved.get('classes',[]),key=f'{prefix}_classes',placeholder='G1・G2・G3など（複数選択可）')
        # Reserve the condition area above the actions, but register Search
        # first so Enter submits the search rather than a distance preset.
        details=st.container()
        with st.container(key=prefix+'_search_actions'):
            search_col,clear_col=st.columns(2)
            submitted=search_col.form_submit_button('検索する' if prefix=='filter' else '次走候補を検索',type='primary',width='stretch')
            clear_col.form_submit_button('検索条件をクリア',on_click=clear_search_filters,args=(prefix,),width='stretch')
        with details.expander('開催・馬場・距離などで絞り込む'):
            years=sorted(data.date.str[:4].unique(),reverse=True)
            default_year=after[:4] if after else years[0]
            a,b=st.columns(2)
            selected_years=a.multiselect('開催年',years,default=None if prefix+'_years' in st.session_state else saved.get('years',[default_year] if default_year in years else []),key=f'{prefix}_years')
            months=b.multiselect('開催月',list(range(1,13)),format_func=lambda x:f'{x}月',default=None if prefix+'_months' in st.session_state else saved.get('months',[]),key=f'{prefix}_months',placeholder='すべて')
            a,b=st.columns(2)
            locations=a.multiselect('競馬場',[v for v in LOCATIONS if v in data.location.unique()],default=None if prefix+'_locations' in st.session_state else saved.get('locations',[]),key=f'{prefix}_locations',placeholder='すべて')
            surface=b.multiselect('馬場',sorted(data.surface.unique()),default=None if prefix+'_surface' in st.session_state else saved.get('surface',[]),key=f'{prefix}_surface',placeholder='芝・ダート')
            st.caption('距離プリセット：数値欄に反映します。検索は実行しません。')
            with st.container(key=prefix+'_distance_presets'):
                cols=st.columns(5)
                for col,(label,limits) in zip(cols,[('短距離',(800,1400)),('マイル',(1401,1799)),('中距離',(1800,2400)),('長距離',(2401,5000)),('指定なし',(800,5000))]):
                    col.form_submit_button(label,on_click=apply_distance_preset,args=(prefix,*limits),width='stretch')
            a,b=st.columns(2)
            low=a.number_input('最短距離（m）',min_value=800,max_value=5000,value=None if prefix+'_min' in st.session_state else saved.get('min',800),step=100,key=f'{prefix}_min')
            high=b.number_input('最長距離（m）',min_value=800,max_value=5000,value=None if prefix+'_max' in st.session_state else saved.get('max',5000),step=100,key=f'{prefix}_max')
            a,b=st.columns(2)
            ages=a.multiselect('年齢条件',sorted(x for x in data.age_condition.unique() if x),default=None if prefix+'_ages' in st.session_state else saved.get('ages',[]),key=f'{prefix}_ages')
            obstacles=b.multiselect('レース種別',['平地','障害'],default=None if prefix+'_obstacles' in st.session_state else saved.get('obstacles',[]),key=f'{prefix}_obstacles')
            a,b=st.columns(2)
            weights=a.multiselect('重量種別',['定量','ハンデ','別定','馬齢'],default=None if prefix+'_weights' in st.session_state else saved.get('weights',[]),key=f'{prefix}_weights')
            tracks=b.multiselect('コース詳細',sorted(x for x in data.track_detail.unique() if x),default=None if prefix+'_tracks' in st.session_state else saved.get('tracks',[]),key=f'{prefix}_tracks')
            female=st.checkbox('牝馬限定のみ',value=None if prefix+'_female' in st.session_state else saved.get('female',False),key=f'{prefix}_female')
        details.caption('対象年：'+('・'.join(selected_years) if selected_years else 'すべて')+' ／ 入力した条件は検索ボタンで反映')
    if not submitted: return None
    if low is None or high is None:
        st.error('最短距離と最長距離を入力してください。'); return None
    distance=(low,high)
    if low>high:
        st.error('最短距離は最長距離以下にしてください。'); return None
    suffixes=['name','years','months','locations','surface','classes','min','max','ages','obstacles','weights','tracks','female']
    st.session_state[prefix+'_submitted']={key:copy.deepcopy(st.session_state[prefix+'_'+key]) for key in suffixes}
    return dict(name=name,years=selected_years,month_numbers=months,locations=locations,surface=surface,classes=classes,
                distance=distance,ages=ages,obstacles=obstacles,weights=weights,tracks=tracks,female=female,after=after,before=before)

def run_search(filters):
    found=search_races(data,filters)
    if filters['years']: found=found[found.date.str[:4].isin(filters['years'])]
    if filters['month_numbers']: found=found[found.date.str[5:7].astype(int).isin(filters['month_numbers'])]
    return list(found.race_id)

def summary(filters,total):
    tags=[]
    for k in ['years','locations','classes','surface','ages','obstacles','weights','tracks']:
        tags+=list(filters.get(k) or [])
    tags += [f'{m}月' for m in filters.get('month_numbers',[])]
    if filters.get('name'): tags.append(filters['name'])
    if filters.get('female'): tags.append('牝馬限定')
    if filters.get('distance') and tuple(filters['distance'])!=(800,5000): tags.append(f'{filters["distance"][0]:,}〜{filters["distance"][1]:,}m')
    chips=''.join(f'<span class="filter-chip">{escape(str(t))}</span>' for t in tags)
    st.html(f'<div class="summary-bar"><strong>{total:,}件</strong>{chips}</div>')

def pagination(ids,key):
    pages=max(1,(len(ids)+19)//20)
    st.session_state[key]=min(st.session_state[key],pages-1)
    current=st.session_state[key]
    a,b,c=st.columns([1,2,1])
    def change(delta): st.session_state[key]+=delta
    a.button('前の20件',key=key+'_prev',disabled=current==0,on_click=change,args=(-1,),width='stretch')
    b.markdown(f'<div style="text-align:center;padding:10px">{current+1} / {pages}ページ</div>',unsafe_allow_html=True)
    c.button('次の20件',key=key+'_next',disabled=current>=pages-1,on_click=change,args=(1,),width='stretch')
    return ids[current*20:(current+1)*20]

def show_detail(race):
    with st.expander('レース詳細'):
        st.write('本賞金：'+' / '.join(f'{i}着 {prize_label(race.get(f"prize_{i}_yen"))}' for i in range(1,6)))
        st.caption('付加賞・各種手当は含みません。')
        st.write(f"{race.get('age_condition','')} / {race.get('is_obstacle','平地')} / {race.get('weight_detail') or race.get('weight_type') or '重量未収録'}")
        source=race.get('source_file','')
        page=race.get('source_page','')
        st.caption(f"競走区分: {race.get('race_kind','不明')} / {race.get('data_type','')} / 出典: {source}"+(f' {page}ページ' if page else ''))
        if race.get('source_notes'): st.caption('番組表の注記\n\n'+race['source_notes'])

def result_cards(ids,mode='base',branch=0,replace_index=None,insert_index=None):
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
                label='このレースに変更' if replace_index is not None else 'この位置に追加' if insert_index is not None else 'この案に追加'
                if st.button(label,key='candidate_'+ident,width='stretch'):
                    races=copy.deepcopy(st.session_state.plan['branches'][branch]['races'])
                    if replace_index is not None: races[replace_index]=race
                    elif insert_index is not None: races.insert(insert_index,race)
                    else: races.append(race)
                    try:
                        set_plan(update_branch(st.session_state.plan,branch,races))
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
        st.html('<div class="empty-state"><h3>基準にするレースを検索</h3><p>検索結果からレースを選び、最大3案のローテーションを作成できます。</p></div>'); return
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
        def color(v): return 'background-color:#e4f4e7;color:#18562d' if v=='芝' else 'background-color:#faecdd;color:#764313' if v=='ダート' else ''
        st.dataframe(shown.style.map(color,subset=['馬場']),hide_index=True,width='stretch')
        ident=st.selectbox('計画の基準にするレース',selected,format_func=lambda i:f"{lookup[i]['date']} {display_name(lookup[i])}")
        st.button('基準レースに設定',on_click=start_plan,args=(lookup[ident],),key='table_base')

def rotation_screen():
    plan=st.session_state.plan
    if plan is None:
        plan_import()
        st.html('<div class="empty-state"><h3>基準レースを選択してください</h3><p>レース検索の結果から「基準レースに設定」を選びます。</p></div>')
        st.button('レース検索へ',on_click=navigate,args=('レース検索',)); return
    rev=st.session_state.revision
    st.html(f'<div class="plan-heading"><h2>{escape(plan["name"])}</h2><span class="save-status">'+('保存済み' if st.session_state.saved_plan==export_plan(plan) else '未保存の変更あり')+'</span></div>')
    with st.container(key='plan_toolbar'):
        a,b=st.columns(2)
        a.download_button('計画を保存',export_plan(plan),f"rotation_{plan['base']['date']}.json",'application/json',width='stretch',on_click=mark_saved)
        b.button('元に戻す',key='undo_plan',disabled=not st.session_state.plan_history,on_click=undo_plan,width='stretch')
    active=st.radio('編集する案',range(len(plan['branches'])),format_func=lambda i:plan['branches'][i]['name'],horizontal=True,key='active_branch')
    rotation_chart(data={'html':render_rotation(plan,active,set(lookup))},key='rotation_chart',on_pick_change=choose_chart_race)
    # Actions stay next to the diagram, rather than in separate management panels.
    branch=plan['branches'][active]
    with st.container(key='race_editor'):
        st.html(f'<div class="editor-heading"><strong>{escape(branch["name"])}</strong><span>レースの追加・変更</span></div>')
        edit=st.selectbox('編集するレース',[-1]+list(range(len(branch['races']))),format_func=lambda i:'＋ 最後に次走を追加' if i==-1 else f"{i+1}走目：{display_name(branch['races'][i])}",key=f'edit_{active}_{rev}',on_change=reset_edit_mode,args=(active,rev))
        insert_index=None
        if edit>=0:
            race=branch['races'][edit]
            st.caption(f"{race['date']} / {race['location']} / {race['surface']} {race['distance']:,}m")
            action=st.radio('操作',['このレースを変更','このレースの後ろに追加'],horizontal=True,key=f'edit_mode_{active}_{rev}')
            if action=='このレースの後ろに追加': insert_index=edit+1
            if st.button('このレースを削除',key=f'delete_{active}_{edit}'):
                set_plan(update_branch(plan,active,branch['races'][:edit]+branch['races'][edit+1:]))
                st.session_state.candidate_ids=None; st.session_state.revision+=1; st.rerun()
        if not data.empty:
            previous=branch['races'][edit] if insert_index is not None else branch['races'][-1] if edit==-1 and branch['races'] else plan['base'] if edit in [-1,0] else branch['races'][edit-1]
            following=branch['races'][edit+1] if edit>=0 and edit+1<len(branch['races']) else None
            context=(active,edit,insert_index,previous['race_id'],following['race_id'] if following else None,rev)
            if st.session_state.candidate_context!=context:
                st.session_state.candidate_ids=None; st.session_state.candidate_context=context; st.session_state.candidate_page=0
            st.caption(f"{previous['date']} {display_name(previous)} より後"+(f"、{following['date']} より前" if following else '')+'を検索')
            filters=search_form('candidate',previous['date'],following['date'] if following else None)
            if filters is not None:
                st.session_state.candidate_ids=run_search(filters)
                st.session_state.candidate_applied_filters=filters
                st.session_state.candidate_page=0; st.rerun()
            ids=st.session_state.candidate_ids
            if ids is not None:
                summary(st.session_state.get('candidate_applied_filters',{}),len(ids))
                if not ids: st.info('一致する候補がありません。検索条件と収録期間を確認してください。')
                else: result_cards(pagination(ids,'candidate_page'),'candidate',active,None if edit==-1 or insert_index is not None else edit,insert_index)
        else:
            st.info('検索用データがありません。保存済み計画の表示・編集・保存は利用できます。')
    with st.expander('全案を一覧で比較'):
        for item in plan['branches']:
            st.markdown('**'+escape(item['name'])+'**')
            previous=plan['base']
            st.text(f"基準: {previous['date']} {display_name(previous)}")
            for race in item['races']:
                st.text(f"{interval_label(previous['date'],race['date'])} → {race['date']} {display_name(race)}")
                previous=race
            if not item['races']: st.caption('次走はまだありません。')
    with st.expander('計画名・案の名前と複製'):
        with st.form('plan_names'):
            title=st.text_input('計画名',plan['name'],max_chars=100,key=f'plan_name_{rev}')
            names=[st.text_input(f'案{i+1}の名前',b['name'],max_chars=60,key=f'branch_name_{i}_{rev}') for i,b in enumerate(plan['branches'])]
            if st.form_submit_button('名前を更新'):
                changed=copy.deepcopy(plan); changed['name']=title
                for i,name in enumerate(names): changed['branches'][i]['name']=name
                try: set_plan(changed); st.rerun()
                except ValueError as exc: st.error(str(exc))
        sources=[i for i in range(len(plan['branches'])) if i!=active]
        if sources:
            source=st.selectbox('複製元の案',sources,format_func=lambda i:plan['branches'][i]['name'])
            st.caption(f"複製すると「{plan['branches'][active]['name']}」のレースを置き換えます。")
            if st.button('選択中の案に複製する'):
                set_plan(update_branch(plan,active,plan['branches'][source]['races']))
                st.session_state.candidate_ids=None; st.session_state.revision+=1; st.rerun()
        if len(plan['branches'])<3 and st.button('案を追加'):
            changed=copy.deepcopy(plan); changed['branches'].append(dict(name=f'プラン{len(plan["branches"])+1}',races=[]))
            set_plan(changed); st.rerun()
    plan_import()

def plan_import():
    def load_uploaded(raw):
        try:
            replace_plan(import_plan(raw))
            st.session_state.saved_plan=export_plan(st.session_state.plan)
            st.session_state.import_error=None
        except ValueError as exc:
            st.session_state.import_error=str(exc)
    with st.expander('保存した計画を読み込む'):
        uploaded=st.file_uploader('計画ファイル（JSON・1MBまで）',type=['json'])
        st.caption('読み込むと現在の計画を置き換えます。残す場合は先に保存してください。')
        st.button('読み込んで置き換える',disabled=uploaded is None,on_click=load_uploaded,args=(uploaded.getvalue() if uploaded else b'',))
        if st.session_state.get('import_error'): st.error(st.session_state.import_error)
    st.caption('計画はJSONファイルで保存します。再接続後はファイルから復元してください。')

period=f'{data.date.min()} 〜 {data.date.max()}' if not data.empty else '未収録'
st.html(f'<header class="app-heading"><h1>JRA レースカレンダー</h1><span class="data-period">{period} · {len(data):,}競走</span></header>')
st.radio('画面',['レース検索','ローテーション'],horizontal=True,key='navigation',label_visibility='collapsed')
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
    st.caption('格の配色はJRAのゼッケンに準拠。日本ダービーもG1の青地で表示し、クラシックは黄色の格表示です。芝・ダートと牝馬限定の色は本アプリの表示規則です。')
    st.caption('番組予定のため、実際の出走馬や確定した出馬表とは異なります。元PDFの注記は各レースの詳細で確認できます。')
    st.link_button('JRA公式サイト','https://www.jra.go.jp/')
st.html('<footer class="footer-note">個人制作の非公式アプリです。開催・競走条件の変更はJRA公式情報をご確認ください。</footer>')
