"""Browser-local rotation draft, independent of the Streamlit session."""
import streamlit as st

draft_component=st.components.v2.component(
    'rotation_draft',html='<div class="draft-status" role="status"></div>',js="""
export default function({data,parentElement,setTriggerValue}){
 const status=parentElement.querySelector('.draft-status');
 const open=indexedDB.open('jra-rotation-draft',1);
 let disposed=false;
 function failed(){if(!disposed)status.textContent='下書きを保存・読込できません。計画をJSONで保存してください。'}
 open.onupgradeneeded=()=>open.result.createObjectStore('draft');
 open.onerror=failed;
 open.onsuccess=()=>{
   const db=open.result;
   if(disposed){db.close();return}
   const tx=db.transaction('draft',data.payload?'readwrite':'readonly');
   const store=tx.objectStore('draft'), read=store.get('latest');
   tx.onerror=failed;
   tx.oncomplete=()=>db.close();
   read.onsuccess=()=>{
     if(disposed)return;
     const old=read.result;
     status.replaceChildren();
     if(data.payload){
       const changed=!old||old.payload!==data.payload;
       if(changed)store.put({payload:data.payload,base:data.base,time:Date.now()},'latest');
       tx.oncomplete=()=>{db.close();if(!disposed)status.textContent='このブラウザに下書き保存済み'};
     }else if(old){
       const b=document.createElement('button');
       b.textContent='前回の続き：'+old.base+'（'+new Date(old.time).toLocaleString('ja-JP')+'）';
       b.onclick=()=>setTriggerValue('restore',old.payload);
       status.append(b);
     }
   };
 };
 return ()=>{disposed=true};
}
""")
