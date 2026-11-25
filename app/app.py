"""Search local JRA race programs and compare branching rotation plans."""
from html import escape
from pathlib import Path
import copy
import sys
import streamlit as st

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from app.race_data import load_races, input_paths, search_races, LOCATIONS, CLASSES
from app.rotation import new_plan, update_branch, validate_plan, import_plan, export_plan, interval_label
from app.presentation import render_race_card, render_rotation, legend_html, display_name

st.set_page_config(page_title='JRA レースカレンダー',layout='wide')
st.html('<style>'+Path(__file__).with_name('styles.css').read_text(encoding='utf-8')+'</style>')

@st.cache_data(show_spinner=False)
def cached_data(signatures):
    return load_races([Path(p) for p,_,_ in signatures])

for key,value in dict(navigation='レース検索',result_ids=None,applied_filters={},result_page=0,
                      plan=None,pending_base=None,candidate_ids=None,candidate_context=None,
                      candidate_page=0,active_branch=0,revision=0).items():
    if key not in st.session_state: st.session_state[key]=value
try:
    paths=input_paths()
    data=cached_data(tuple((str(p),p.stat().st_mtime_ns,p.stat().st_size) for p in paths))
except (OSError,ValueError) as exc:
    st.error(f'データを読み込めません。{exc}'); st.stop()
lookup={r['race_id']:r for r in data.to_dict('records')}

def navigate(value):
    st.session_state.navigation=value

def replace_plan(plan):
    st.session_state.plan=validate_plan(plan)
    st.session_state.pending_base=None
    st.session_state.candidate_ids=None
    st.session_state.active_branch=0
    st.session_state.revision+=1

def start_plan(race):
    if st.session_state.plan is not None:
        st.session_state.pending_base=race
    else:
        replace_plan(new_plan(race))
        navigate('ローテーション')

def search_form(prefix,after=None,before=None):
    # Streamlit removes widget values when a screen is not rendered. Keep the
    # last submitted values separately so returning never resets applied filters.
    saved=st.session_state.get(prefix+'_submitted',{})
    with st.form('race_search' if prefix=='filter' else 'candidate_search'):
        a,b=st.columns([2,1])
        name=a.text_input('レース名',value=saved.get('name',''),key=f'{prefix}_name',placeholder='レース名の一部で検索')
        years=sorted(data.date.str[:4].unique(),reverse=True)
        default_year=after[:4] if after else years[0]
        selected_years=b.multiselect('開催年',years,default=saved.get('years',[default_year] if default_year in years else []),key=f'{prefix}_years')
        a,b=st.columns(2)
        months=a.multiselect('開催月',list(range(1,13)),format_func=lambda x:f'{x}月',default=saved.get('months',[]),key=f'{prefix}_months',placeholder='すべての月')
        locations=b.multiselect('競馬場',[v for v in LOCATIONS if v in data.location.unique()],default=saved.get('locations',[]),key=f'{prefix}_locations',placeholder='すべての競馬場')
        a,b=st.columns(2)
        surface=a.multiselect('馬場',sorted(data.surface.unique()),default=saved.get('surface',[]),key=f'{prefix}_surface',placeholder='芝・ダート')
        classes=b.multiselect('クラス',[v for v in CLASSES if v in data['class'].unique()],default=saved.get('classes',[]),key=f'{prefix}_classes',placeholder='すべてのクラス')
        presets={'指定なし':(800,5000),'短距離（〜1,400m）':(800,1400),'マイル（1,401〜1,799m）':(1401,1799),
                 '中距離（1,800〜2,400m）':(1800,2400),'長距離（2,401m〜）':(2401,5000),'数値で指定':None}
        a,b,c=st.columns([2,1,1])
        preset=a.selectbox('距離区分',list(presets),index=list(presets).index(saved.get('preset','指定なし')),key=f'{prefix}_preset')
        low=b.number_input('最短距離（m）',min_value=800,max_value=5000,value=saved.get('min',800),step=100,key=f'{prefix}_min')
        high=c.number_input('最長距離（m）',min_value=800,max_value=5000,value=saved.get('max',5000),step=100,key=f'{prefix}_max')
        with st.expander('年齢・性別などの詳細条件'):
            a,b=st.columns(2)
            ages=a.multiselect('年齢条件',sorted(x for x in data.age_condition.unique() if x),default=saved.get('ages',[]),key=f'{prefix}_ages')
            obstacles=b.multiselect('レース種別',['平地','障害'],default=saved.get('obstacles',[]),key=f'{prefix}_obstacles')
            a,b=st.columns(2)
            weights=a.multiselect('重量種別',['定量','ハンデ','別定','馬齢'],default=saved.get('weights',[]),key=f'{prefix}_weights')
            tracks=b.multiselect('コース詳細',sorted(x for x in data.track_detail.unique() if x),default=saved.get('tracks',[]),key=f'{prefix}_tracks')
            female=st.checkbox('牝馬限定のみ',value=saved.get('female',False),key=f'{prefix}_female')
        submitted=st.form_submit_button('検索する' if prefix=='filter' else '次走候補を検索',type='primary',width='stretch')
    if not submitted: return None
    distance=presets[preset] or (low,high)
    if distance[0]>distance[1]:
        st.error('最短距離は最長距離以下にしてください。'); return None
    suffixes=['name','years','months','locations','surface','classes','preset','min','max','ages','obstacles','weights','tracks','female']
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
        st.write(f"{race.get('age_condition','')} / {race.get('is_obstacle','平地')} / {race.get('weight_detail') or race.get('weight_type') or '重量未収録'}")
        source=race.get('source_file','')
        page=race.get('source_page','')
        st.caption(f"競走区分: {race.get('race_kind','不明')} / {race.get('data_type','')} / 出典: {source}"+(f' {page}ページ' if page else ''))
        if race.get('source_notes'): st.caption('番組表の注記\n\n'+race['source_notes'])

def result_cards(ids,mode='base',branch=0,replace_index=None):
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
                label='このレースに変更' if replace_index is not None else 'この案に追加'
                if st.button(label,key='candidate_'+ident,width='stretch'):
                    races=copy.deepcopy(st.session_state.plan['branches'][branch]['races'])
                    if replace_index is None: races.append(race)
                    else: races[replace_index]=race
                    try:
                        st.session_state.plan=update_branch(st.session_state.plan,branch,races)
                        st.session_state.candidate_ids=None; st.session_state.revision+=1; st.rerun()
                    except ValueError as exc: st.error(str(exc))
            show_detail(race)
        col_index+=1

def pending_base():
    race=st.session_state.pending_base
    if race is None: return
    st.warning(f'「{display_name(race)}」から新しい計画を作成します。現在の計画を残す場合は先に保存してください。')
    a,b,c=st.columns(3)
    a.download_button('現在の計画を保存',export_plan(st.session_state.plan),'rotation.json','application/json',width='stretch')
    def confirm(): replace_plan(new_plan(race)); navigate('ローテーション')
    b.button('変更して新規計画',on_click=confirm,width='stretch')
    c.button('変更を取り消す',on_click=lambda:st.session_state.update(pending_base=None),width='stretch')

def search_screen():
    st.html('<div class="section-intro"><h2>レースを探す</h2><p>条件を選び「検索する」を押すと結果を更新します。</p></div>')
    with st.expander('検索条件',expanded=st.session_state.result_ids is None):
        filters=search_form('filter')
    if filters is not None:
        st.session_state.result_ids=run_search(filters)
        st.session_state.applied_filters=filters; st.session_state.result_page=0
        st.rerun()
    ids=st.session_state.result_ids
    if ids is None:
        st.html('<div class="empty-state"><h3>条件を指定して検索してください</h3><p>検索したレースから基準レースを選び、次走以降を3案まで比較できます。</p></div>'); return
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
    st.html('<div class="section-intro"><h2>ローテーション</h2><p>基準レースから次走をつなぎ、最大3案を比較します。</p></div>')
    with st.expander('保存した計画を読み込む'):
        uploaded=st.file_uploader('計画ファイル（JSON・1MBまで）',type=['json'])
        st.caption('読み込むと現在の計画を置き換えます。残す場合は先に保存してください。')
        if st.button('読み込んで置き換える',disabled=uploaded is None):
            try: replace_plan(import_plan(uploaded.getvalue())); st.rerun()
            except ValueError as exc: st.error(str(exc))
    plan=st.session_state.plan
    if plan is None:
        st.html('<div class="empty-state"><h3>基準レースを選択してください</h3><p>レース検索の結果から「基準レースに設定」を選びます。</p></div>')
        st.button('レース検索へ',on_click=navigate,args=('レース検索',)); return
    rev=st.session_state.revision
    a,b=st.columns([3,1]); a.subheader(plan['name'])
    b.download_button('計画を保存',export_plan(plan),f"rotation_{plan['base']['date']}.json",'application/json',width='stretch')
    st.caption('保存するとJSONをダウンロードします。再接続後はファイルから読み込んでください。')
    active=st.radio('編集する案',range(len(plan['branches'])),format_func=lambda i:plan['branches'][i]['name'],horizontal=True,key='active_branch')
    st.html(render_rotation(plan,active,set(lookup)))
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
                try: st.session_state.plan=validate_plan(changed); st.rerun()
                except ValueError as exc: st.error(str(exc))
        sources=[i for i in range(len(plan['branches'])) if i!=active]
        if sources:
            source=st.selectbox('複製元の案',sources,format_func=lambda i:plan['branches'][i]['name'])
            st.caption(f"複製すると「{plan['branches'][active]['name']}」のレースを置き換えます。")
            if st.button('選択中の案に複製する'):
                st.session_state.plan=update_branch(plan,active,plan['branches'][source]['races'])
                st.session_state.candidate_ids=None; st.session_state.revision+=1; st.rerun()
        if len(plan['branches'])<3 and st.button('案を追加'):
            changed=copy.deepcopy(plan); changed['branches'].append(dict(name=f'プラン{len(plan["branches"])+1}',races=[]))
            st.session_state.plan=validate_plan(changed); st.rerun()
    branch=plan['branches'][active]
    with st.expander('レース順と削除'):
        prev=plan['base']; st.write(f"基準: {prev['date']} {display_name(prev)}")
        for i,r in enumerate(branch['races']):
            a,b=st.columns([4,1])
            a.write(f"{i+1}. {r['date']} {display_name(r)}（{interval_label(prev['date'],r['date'])}）")
            if b.button('削除',key=f'delete_{active}_{i}',width='stretch'):
                st.session_state.plan=update_branch(plan,active,branch['races'][:i]+branch['races'][i+1:])
                st.session_state.candidate_ids=None; st.session_state.revision+=1; st.rerun()
            prev=r
        if not branch['races']: st.caption('次走はまだありません。')
    st.subheader(f"{branch['name']}の次走候補")
    if data.empty:
        st.info('検索用データがありません。保存済み計画の表示・編集・保存は利用できます。'); return
    edit=st.selectbox('追加・変更する位置',[-1]+list(range(len(branch['races']))),format_func=lambda i:'最後に次走を追加' if i==-1 else f"{i+1}走目を変更: {display_name(branch['races'][i])}",key=f'edit_{active}_{rev}')
    previous=branch['races'][-1] if edit==-1 and branch['races'] else plan['base'] if edit in [-1,0] else branch['races'][edit-1]
    following=branch['races'][edit+1] if edit>=0 and edit+1<len(branch['races']) else None
    context=(active,edit,previous['race_id'],following['race_id'] if following else None,rev)
    if st.session_state.candidate_context!=context:
        st.session_state.candidate_ids=None; st.session_state.candidate_context=context; st.session_state.candidate_page=0
    st.caption(f"{previous['date']} {display_name(previous)} より後"+(f"、{following['date']} より前" if following else '')+'のレースを検索します。')
    with st.expander('候補の検索条件',expanded=st.session_state.candidate_ids is None):
        filters=search_form('candidate',previous['date'],following['date'] if following else None)
    if filters is not None:
        st.session_state.candidate_ids=run_search(filters); st.session_state.candidate_page=0
        st.rerun()
    ids=st.session_state.candidate_ids
    if ids is not None:
        st.write(f'次走候補: {len(ids):,}件')
        if not ids: st.info('収録範囲内に一致する次走候補がありません。検索条件と収録期間を確認してください。')
        else: result_cards(pagination(ids,'candidate_page'),'candidate',active,None if edit==-1 else edit)

period=f'{data.date.min()} 〜 {data.date.max()}' if not data.empty else '未収録'
mark='<svg class="app-mark" viewBox="0 0 44 44" aria-hidden="true"><rect x="3" y="3" width="38" height="38" rx="9" fill="none" stroke="currentColor" stroke-width="3"/><path d="M12 28V16h8v12m-8-6h20m-7-6h7v12" fill="none" stroke="currentColor" stroke-width="3"/></svg>'
st.html(f'<header class="app-heading"><div class="heading-left">{mark}<div><h1>JRA レースカレンダー</h1><p>レース検索・ローテーション作成</p></div></div><div class="data-period">収録期間<br>{period}</div></header>')
st.radio('画面',['レース検索','ローテーション'],horizontal=True,key='navigation',label_visibility='collapsed')
st.html(legend_html())
pending_base()
if st.session_state.navigation=='レース検索':
    if data.empty: st.warning('検索用データがありません。手元のPDFまたはテキストを取り込んでください。')
    else: search_screen()
else: rotation_screen()
with st.expander('収録データ・配色について'):
    st.write(f'収録期間: {period} / {len(data):,}件')
    st.dataframe(data.groupby(['month','data_type']).size().rename('件数').reset_index().rename(columns={'month':'開催月','data_type':'データ種別'}),hide_index=True,width='stretch')
    sources=data.loc[data.data_type.eq('番組予定'),'source_file'].nunique()
    st.caption(f'番組PDF {sources}件を収録しています。収録期間内でもすべての開催を含むとは限りません。')
    st.caption('格の配色はJRAのゼッケンに準拠。日本ダービーは白地・金の枠、他のクラシックは紫紺地・黄色の格表示です。芝・ダートと牝馬限定の色は本アプリの表示規則です。')
    st.caption('番組予定のため、実際の出走馬や確定した出馬表とは異なります。元PDFの注記は各レースの詳細で確認できます。')
    st.link_button('JRA公式サイト','https://www.jra.go.jp/')
st.html('<footer class="footer-note">個人制作の非公式アプリです。開催・競走条件の変更はJRA公式情報をご確認ください。</footer>')
