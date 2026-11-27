"""SVG rotation board shared by the interactive view and image download."""
from html import escape
import textwrap
import json
from itertools import groupby
import unicodedata
from app.presentation import race_style, display_name, prize_label
from app.rotation import interval_label, display_branches
import streamlit as st

def note_layout(note):
    # Use full-width and half-width cells in the SVG monospace text.
    def cells(char):
        if unicodedata.combining(char): return 0
        return 2 if unicodedata.east_asian_width(char) in ('W','F') else 1
    paragraphs=note['text'].expandtabs(4).split('\n')
    width=note.get('width', min(360,max(64,20+8*max(sum(map(cells,line)) for line in paragraphs))))
    limit=(width-20)//8
    lines=[]
    for paragraph in paragraphs:
        line=''
        used=0
        for char in paragraph:
            size=cells(char)
            if used+size>limit and line:
                lines.append(line)
                line=''
                used=0
            line+=char
            used+=size
        lines.append(line)
    return width,lines

def board_svg(plan, active, known, subset=None):
    branches,order=display_branches(plan['branches'])
    notes=plan.get('board_notes',[])
    visible=[(i,branches[i]) for i in order if branches[i]['races'] and (not subset or i in subset)]
    # Keep the plan selector order: an earlier race date does not move a later plan above A.
    visits={}
    edges={}
    races={}
    predecessors={}
    for row,(bi,branch) in enumerate(visible):
        prev=None
        for idx,r in enumerate(branch['races']):
            ident=r['race_id']
            races[ident]=r
            visits.setdefault(ident,[]).append((row,bi,idx))
            edges.setdefault((prev,ident),[]).append(row)
            predecessors.setdefault(ident,set()).add(prev)
            prev=ident

    # A race can be the second start on one route and the third on another.
    # Assign columns after all predecessors, reserving its entire vertical span.
    columns={None:-1}
    occupied={}
    for ident in sorted(visits,key=lambda k:races[k]['date']):
        span=range(visits[ident][0][0],visits[ident][-1][0]+1)
        col=1+max(columns[p] for p in predecessors[ident])
        while not occupied.setdefault(col,set()).isdisjoint(span): col+=1
        occupied[col].update(span)
        columns[ident]=col
    width=356+(max(columns.values())+1)*436
    height=190*max(1,len(visible))+22
    boxes=[]
    legacy_y=height
    base_y=62+max(0,len(visible)-1)*95
    positions={plan['base']['race_id']:(18,base_y)}
    for ident,owners in visits.items():
        positions[ident]=(448+436*columns[ident],62+190*owners[0][0])
    for index,note in enumerate(notes):
        if isinstance(note,str):
            box=dict(x=18,y=legacy_y,text=note)
        else:
            box=note
            anchor=note.get('anchor')
            if anchor in positions:
                ax,ay=positions[anchor]
                box=dict(note,x=max(0,ax+note['dx']),y=max(0,ay+note['dy']))
            elif anchor and any(r['race_id']==anchor for b in branches for r in b['races']):
                continue
        note_width,lines=note_layout(box)
        h=24+20*len(lines)
        boxes.append((index,box,lines,h,note_width))
        if isinstance(note,str): legacy_y+=h+8
        width=max(width,box['x']+note_width+12)
        height=max(height,box['y']+h+12)
    sizing='style="max-width:100%;height:auto"' if not visible else ''
    parts=[f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}" {sizing} font-family="sans-serif" font-size="14" fill="#182c3a"><rect width="100%" height="100%" fill="#fafcfb"/>']
    def text(x,y,value,size=14,color='#182c3a',bold=False):
        parts.append(f'<text x="{x}" y="{y}" font-size="{size}" fill="{color}" font-weight="{700 if bold else 400}">{escape(str(value))}</text>')
    def card(x,y,r,branch,index,h=126,choices=()):
        style=race_style(r)
        title=display_name(r)
        options=escape(json.dumps(choices,ensure_ascii=False),quote=True)
        parts.append(f'<g data-race="{escape(r["race_id"])}" data-title="{escape(title)}" data-options="{options}" role="button" tabindex="0" aria-label="{escape(title)}の次走を検索" data-branch="{branch}" data-index="{index}" style="cursor:pointer"><title>{escape(title)}の次走を検索</title>')
        parts.append(f'<rect x="{x}" y="{y}" width="320" height="{h}" rx="7" fill="{style["bg"]}" stroke="{style["border"]}"/>')
        band={'芝':'#47b66d','ダート':'#b47a44'}.get(r['surface'],'#697d89')
        parts.append(f'<rect x="{x+1}" y="{y+5}" width="4" height="{h-10}" fill="{band}"/>')
        y+=(h-126)//2
        text(x+13,y+20,f"{r['date']}　{r['location']} {r['race_num']}R　{r['class']}",12,style['text'])
        for i,line in enumerate(textwrap.wrap(title,16)[:2]):
            text(x+13,y+44+i*19,line,17,style['name'],True)
        text(x+13,y+83,f"{r['surface']} {r['distance']:,}m　{r.get('age_condition','')}　{r.get('gender','')}",13,style['text'])
        text(x+13,y+106,'1着本賞金 '+prize_label(r.get('prize_1_yen')),12,style['text'])
        if r['race_id'] not in known: text(x+200,y+106,'収録外',12,style['text'])
        parts.append('</g>')
    base_y=62+max(0,len(visible)-1)*95
    for (prev,ident),rows in edges.items():
        for _,entries in groupby(enumerate(rows),key=lambda entry:entry[1]-entry[0]):
            rows=[row for _,row in entries]
            start=338 if prev is None else 768+436*columns[prev]
            end=448+436*columns[ident]
            lane=125+95*(rows[0]+rows[-1])
            sy=base_y+63 if prev is None else lane
            prior=plan['base'] if prev is None else races[prev]
            edge=prior['race_id']+'>'+ident
            dash='stroke-dasharray="7 5"' if edge in plan.get('dashed_edges',[]) else ''
            path=f'M {start} {sy} H {start+18} V {lane}'
            if end-start>436:
                gutter=lane-84
                path+=f' V {gutter} H {end-90} V {lane}'
            parts.append(f'<path d="{path} H {end-2}" fill="none" {dash} stroke="#657c80" stroke-width="2"/><path d="M{end-9} {lane-5} l8 5 -8 5" fill="#657c80"/>')
            text(end-78,lane-9,interval_label(prior['date'],races[ident]['date']),13)
    for ident,owners in visits.items():
        for _,entries in groupby(enumerate(owners),key=lambda entry:entry[1][0]-entry[0]):
            owners=[visit for _,visit in entries]
            first,last=owners[0][0],owners[-1][0]
            x,y=448+436*columns[ident],62+190*first
            _,bi,idx=next((visit for visit in owners if visit[1]==active),owners[0])
            labels=[branches[i]['name'] for _,i,_ in owners]
            short='・'.join(labels) if len(labels)<=3 else f'{labels[0]}ほか{len(labels)-1}案'
            owner_list=[(i,step,branches[i]['name']) for _,i,step in owners]
            label_attrs=''
            if len(labels)>3:
                label_attrs=f' role="button" tabindex="0" aria-label="参照する案を表示" data-owner-list="{escape(json.dumps(owner_list,ensure_ascii=False))}" style="cursor:pointer"'
            parts.append(f'<g{label_attrs}><title>'+escape('・'.join(labels))+'</title>')
            text(x,y-8,short,14,'#176647',bi==active)
            parts.append('</g>')
            choices=[(i,step,branches[i]['name']) for _,i,step in owners] if len(owners)>1 and bi!=active else []
            card(x,y,races[ident],bi,idx,126+190*(last-first),choices)
    text(18,base_y-8,'基準レース',14,bold=True)
    card(18,base_y,plan['base'],active,-2)
    for i,box,lines,h,note_width in boxes:
        x,y=box['x'],box['y']
        parts.append(f'<g tabindex="0" role="button" aria-label="メモを編集" data-note="{i}" data-x="{x}" data-y="{y}" data-anchor="{escape(box.get("anchor",""))}" data-width="{note_width}" data-value="{escape(box["text"])}" transform="translate({x} {y})" style="touch-action:none;cursor:move"><rect width="{note_width}" height="{h}" rx="6" fill="#fff4bd" stroke="#b39745"/>')
        parts.append('<g font-family="monospace" xml:space="preserve">')
        for j,line in enumerate(lines): text(10,24+j*20,line)
        parts.append(f'</g><path class="note-grip" d="M{note_width-6} {h//2-6}v12" stroke="#816900" stroke-width="3"/><rect data-resize="" x="{note_width-12}" y="0" width="12" height="{h}" fill="transparent" style="cursor:ew-resize"><title>ドラッグして幅を変更</title></rect>')
        parts.append('</g>')
    parts.append('</svg>')
    return ''.join(parts)

board_component=st.components.v2.component('jra_race_board',html="""
<div class="board-controls" style="display:flex;align-items:center;flex-wrap:wrap;gap:10px;margin:6px 0">
 <button type="button" class="note-tool" aria-pressed="false">メモを配置</button>
 <label>倍率 <input class="board-zoom" type="range" min="25" max="200" step="5"><output></output></label>
 <label><input type="checkbox" class="board-auto-height"> 高さを自動調整</label>
 <label>表示の高さ <input class="board-height" type="range" min="160" max="1200" step="10"><output></output></label>
 <button type="button" class="board-reset">表示を戻す</button>
</div><div class="race-board"></div>""",isolate_styles=False,js="""
export default function({data,parentElement,setTriggerValue}){
 const root=parentElement.querySelector('.race-board'),left=root.scrollLeft,top=root.scrollTop;
 root.style.cssText='overflow:auto;max-width:100%;border:1px solid #cdd8df;border-radius:6px;user-select:none;touch-action:none';
 root.innerHTML=data.svg;
 const svg=root.querySelector('svg'),box=svg.viewBox.baseVal;
 const zoom=parentElement.querySelector('.board-zoom'),height=parentElement.querySelector('.board-height');
 const automatic=parentElement.querySelector('.board-auto-height');
 const savedHeight=sessionStorage.getItem('jra.board.manualHeight');
 automatic.checked=savedHeight===null;
 zoom.value=sessionStorage.getItem('jra.board.zoom')||100;
 if(savedHeight!==null)height.value=savedHeight;
 function resize(){
   const scale=Number(zoom.value)/100;
   svg.style.cssText='display:block;max-width:none;width:'+box.width*scale+'px;height:'+box.height*scale+'px';
   if(automatic.checked){
     const viewport=window.visualViewport?.height||window.innerHeight;
     const cap=Math.min(1000,Math.floor(viewport*0.75/10)*10);
     height.value=Math.max(160,Math.min(cap,Math.ceil((box.height*scale+18)/10)*10));
   }
   root.style.height=height.value+'px';
   zoom.nextElementSibling.value=zoom.value+'%';height.nextElementSibling.value=height.value+'px';
 }
 zoom.oninput=()=>{sessionStorage.setItem('jra.board.zoom',zoom.value);resize()};
 function saveMode(){
   if(automatic.checked)sessionStorage.removeItem('jra.board.manualHeight');
   else sessionStorage.setItem('jra.board.manualHeight',height.value);
   resize()
 }
 automatic.onchange=saveMode;
 height.oninput=()=>{automatic.checked=false;saveMode()};
 window.addEventListener('resize',resize);
 window.visualViewport?.addEventListener('resize',resize);
 parentElement.querySelector('.board-reset').onclick=()=>{
   sessionStorage.removeItem('jra.board.zoom');sessionStorage.removeItem('jra.board.manualHeight');
   zoom.value=100;automatic.checked=true;resize();root.scrollTo(0,0)
 };
 resize();root.scrollTo(left,top);
 if(data.focus){const node=svg.querySelector('[data-race="'+CSS.escape(data.focus)+'"]');node?.scrollIntoView({block:'nearest',inline:'nearest'})}

 let timer, sx, sy, fired=false;
 function selectRace(branch,index){setTriggerValue('pick',{branch,index,after:true});document.querySelector('.st-key-race_editor')?.scrollIntoView({block:'start'});}
 function pick(card){
   const choices=JSON.parse(card.dataset.ownerList||card.dataset.options||'[]');
   if(!choices.length){selectRace(Number(card.dataset.branch),Number(card.dataset.index));return}
   const dlg=document.createElement('dialog'),title=document.createElement('p');
   title.textContent='このレースを編集する案';dlg.append(title);
   for(const [branch,index,label] of choices){
     const btn=document.createElement('button');btn.textContent=label;
     btn.onclick=()=>{dlg.close();selectRace(branch,index)};dlg.append(btn)
   }
   const cancel=document.createElement('button');cancel.textContent='キャンセル';cancel.onclick=()=>dlg.close();dlg.append(cancel);
   dlg.onclose=()=>dlg.remove();root.append(dlg);dlg.showModal();
 }
 const tool=parentElement.querySelector('.note-tool');
 let placing=false;
 function placement(on){placing=on;tool.setAttribute('aria-pressed',String(on));tool.textContent=on?'ドラッグで幅を指定（キャンセル）':'メモを配置';root.style.cursor=on?'crosshair':''}
 tool.style.cssText='border:1px solid #9eafa6;border-radius:6px;background:white;padding:9px 14px;margin-bottom:6px;cursor:pointer';
 tool.onclick=()=>placement(!placing);placement(false);
 let drag=null;
 const point=e=>{const svg=root.querySelector('svg');return new DOMPoint(e.clientX,e.clientY).matrixTransform(svg.getScreenCTM().inverse())};
 const bounded=v=>Math.min(30000,Math.max(0,Math.round(v)));
 function emit(index,x,y,text,remove=false,width,anchor){
   const old=svg.querySelector('[data-note="'+index+'"]');
   anchor=anchor??old?.dataset.anchor??'';
   const card=anchor&&svg.querySelector('[data-race="'+CSS.escape(anchor)+'"] rect');
   const dx=card?bounded(x)-Number(card.getAttribute('x')):0,dy=card?bounded(y)-Number(card.getAttribute('y')):0;
   setTriggerValue('note',{index,x:bounded(x),y:bounded(y),text,remove,width,anchor:card?anchor:'',dx,dy,revision:data.revision})
 }
 function edit(index,x,y,value,cx,cy,width){
   const dlg=document.createElement('dialog'), input=document.createElement('textarea');
   dlg.style.cssText='position:fixed;margin:0;padding:12px;border:1px solid #a99348;border-radius:6px;background:#fff4bd;width:min(280px,90vw);box-sizing:border-box';
   if(width)dlg.style.width=Math.min(innerWidth-12,Math.max(120,width*Number(zoom.value)/100))+'px';
   dlg.style.left=Math.max(0,Math.min(cx,innerWidth-285))+'px';dlg.style.top=Math.max(0,Math.min(cy,innerHeight-170))+'px';
   input.value=value;input.maxLength=2000;input.rows=3;input.setAttribute('aria-label','メモ本文');input.style.width='100%';dlg.append(input);
   const select=document.createElement('select');select.setAttribute('aria-label','メモの固定先');
   select.add(new Option('自由配置',''));
   for(const card of new Map(Array.from(svg.querySelectorAll('[data-race]'),el=>[el.dataset.race,el])).values())select.add(new Option(card.dataset.title+' に固定',card.dataset.race));
   select.value=svg.querySelector('[data-note="'+index+'"]')?.dataset.anchor||'';
   dlg.append(select);
   function button(label,fn){const b=document.createElement('button');b.textContent=label;b.onclick=fn;dlg.append(b)}
   button('保存',()=>{if(input.value.trim()){emit(index,x,y,input.value,false,width,select.value);dlg.close()}});
   button('キャンセル',()=>dlg.close());if(index>=0)button('削除',()=>{emit(index,x,y,value,true);dlg.close()});
   dlg.onclose=()=>dlg.remove();root.append(dlg);dlg.showModal();input.focus();
 }
 const pointers=new Map();
 let pinch=null,blocked=false,outline=null;
 const noteWidth=w=>Math.max(48,Math.min(4000,Math.round(w)));
 function pair(){
   const [a,b]=Array.from(pointers.values());
   return {x:(a.x+b.x)/2,y:(a.y+b.y)/2,d:Math.max(1,Math.hypot(a.x-b.x,a.y-b.y))}
 }
 function cleanup(){
   if(drag?.n){
     drag.n.setAttribute('transform','translate('+drag.x+' '+drag.y+')');
     if(drag.original)drag.n.innerHTML=drag.original
   }
   outline?.remove();outline=null;drag=null;clearTimeout(timer)
 }
 root.onpointerdown=e=>{
   if(e.button!==0||e.target.closest('dialog'))return;
   pointers.set(e.pointerId,{x:e.clientX,y:e.clientY});e.target.setPointerCapture(e.pointerId);
   if(pointers.size>=2){
     cleanup();blocked=true;fired=true;
     if(pointers.size===2){const m=pair(),r=root.getBoundingClientRect();
       pinch={...m,z:+zoom.value,ax:root.scrollLeft+m.x-r.left,ay:root.scrollTop+m.y-r.top}}
     return
   }
   fired=false;blocked=false;sx=e.clientX;sy=e.clientY;
   const n=e.target.closest('[data-note]'),p=point(e);
   drag={n,p,x:n?+n.dataset.x:p.x,y:n?+n.dataset.y:p.y,kind:n?(e.target.closest('[data-resize]')?'width':'move'):placing?'draw':'pan',left:root.scrollLeft,top:root.scrollTop};
   if(drag.kind==='width')drag.original=n.innerHTML;
   const c=e.target.closest('[data-index]');if(c&&!placing)timer=setTimeout(()=>{fired=true;pick(c)},500)
 };
 root.onpointermove=e=>{
   if(!pointers.has(e.pointerId))return;
   pointers.set(e.pointerId,{x:e.clientX,y:e.clientY});
   if(blocked){
     if(pinch&&pointers.size===2){const m=pair(),r=root.getBoundingClientRect();
       zoom.value=pinch.z*m.d/pinch.d;resize();const ratio=Number(zoom.value)/pinch.z;
       root.scrollTo(pinch.ax*ratio-m.x+r.left,pinch.ay*ratio-m.y+r.top)}
     return
   }
   if(!drag||(!drag.moved&&Math.hypot(e.clientX-sx,e.clientY-sy)<5))return;
   clearTimeout(timer);drag.moved=true;fired=true;
   const p=point(e);
   if(drag.kind==='pan')root.scrollTo(drag.left+sx-e.clientX,drag.top+sy-e.clientY);
   if(drag.kind==='move'){
     drag.dx=bounded(drag.x+p.x-drag.p.x);drag.dy=bounded(drag.y+p.y-drag.p.y);
     drag.n.setAttribute('transform','translate('+drag.dx+' '+drag.dy+')')
   }
   if(drag.kind==='width'){
     drag.width=noteWidth(+drag.n.dataset.width+p.x-drag.p.x);
     const n=drag.n,w=drag.width,g=n.querySelector('g'),lines=[];
     const measure=document.createElement('canvas').getContext('2d');measure.font='14px monospace';
     for(const paragraph of n.dataset.value.split('\\n')){
       let line='';
       for(const ch of paragraph){if(line&&measure.measureText(line+ch).width>w-20){lines.push(line);line=''}line+=ch}
       lines.push(line)
     }
     g.replaceChildren();lines.forEach((line,i)=>{const t=document.createElementNS(svg.namespaceURI,'text');t.setAttribute('x',10);t.setAttribute('y',24+i*20);t.textContent=line;g.append(t)});
     const h=24+20*lines.length;
     n.firstElementChild.setAttribute('width',w);n.firstElementChild.setAttribute('height',h);
     n.querySelector('[data-resize]').setAttribute('x',w-12);n.querySelector('[data-resize]').setAttribute('height',h);
     n.querySelector('.note-grip').setAttribute('d','M'+(w-6)+' '+(h/2-6)+'v12')
   }
   if(drag.kind==='draw'){
     drag.dx=bounded(Math.min(drag.x,p.x));drag.width=noteWidth(Math.abs(p.x-drag.x));
     if(!outline){outline=document.createElementNS(svg.namespaceURI,'rect');outline.setAttribute('fill','#fff4bd');outline.setAttribute('stroke','#b39745');svg.append(outline)}
     for(const [k,v] of Object.entries({x:drag.dx,y:drag.y,width:drag.width,height:40}))outline.setAttribute(k,v)
   }
 };
 root.onpointerup=e=>{
   if(!pointers.delete(e.pointerId))return;
   clearTimeout(timer);
   if(blocked){sessionStorage.setItem('jra.board.zoom',zoom.value);pinch=null;return}
   if(drag?.moved){
     if(drag.kind==='draw')edit(-1,drag.dx,drag.y,'',e.clientX,e.clientY,drag.width);
     if(drag.n)emit(+drag.n.dataset.note,drag.dx??drag.x,drag.dy??drag.y,drag.n.dataset.value,false,drag.width??+drag.n.dataset.width)
   }
   outline?.remove();outline=null;drag=null
 };
 root.onpointercancel=e=>{pointers.delete(e.pointerId);cleanup();pinch=null;blocked=true;fired=true};
 root.onclick=e=>{if(fired||e.target.closest('dialog')||!e.target.closest('svg'))return;
   const list=e.target.closest('[data-owner-list]');if(list&&!placing){pick(list);return}
   const n=e.target.closest('[data-note]');if(n){edit(+n.dataset.note,+n.dataset.x,+n.dataset.y,n.dataset.value,e.clientX,e.clientY,+n.dataset.width);return}
   if(placing){const p=point(e);edit(-1,p.x,p.y,'',e.clientX,e.clientY);return}
   const c=e.target.closest('[data-index]');if(c)pick(c)};
 root.onkeydown=e=>{if(e.key==='Enter'||e.key===' '){const n=e.target.closest('[data-note]'),c=e.target.closest('[data-index],[data-owner-list]');
 if(n){e.preventDefault();const rect=n.getBoundingClientRect();edit(+n.dataset.note,+n.dataset.x,+n.dataset.y,n.dataset.value,rect.left,rect.top,+n.dataset.width)}
 else if(c){e.preventDefault();pick(c)}}};
 return ()=>{clearTimeout(timer);window.removeEventListener('resize',resize);window.visualViewport?.removeEventListener('resize',resize)};
}
""")
