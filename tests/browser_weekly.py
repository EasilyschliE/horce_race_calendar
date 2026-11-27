"""Run from repository root with revised app on localhost:8502; requires Playwright/Chrome."""
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from playwright.sync_api import sync_playwright,expect
from app.race_data import load_races,input_paths
from app.rotation import new_plan,update_branch,export_plan
out=Path('output/screenshots/weekly');out.mkdir(parents=True,exist_ok=True)
d=load_races(input_paths());d=d[d.date.str.startswith('2027')]
def find(name):return d[d.race_name.str.contains(name)].iloc[0].to_dict()
base=d[(d.date=='2027-01-05')&(d.location=='中山')&(d.race_num==6)].iloc[0].to_dict()
plan=update_branch(new_plan(base),0,[find('弥生'),find('皐月賞'),find('東京優駿')])
plan=update_branch(plan,1,[find('弥生'),find('青葉賞'),find('東京優駿')])
(out/'original.json').write_bytes(export_plan(plan))
with sync_playwright() as p:
 b=p.chromium.launch(channel='chrome',headless=True);page=b.new_page(viewport={'width':1440,'height':1050});errors=[]
 page.on('pageerror',lambda e:errors.append(str(e)))
 page.goto('http://127.0.0.1:8502',wait_until='networkidle')
 page.locator('.st-key-navigation').get_by_text('ローテーション',exact=True).click()
 page.get_by_text('保存した計画を読み込む',exact=True).click()
 page.locator('input[type=file]').set_input_files(str(out/'original.json'))
 page.get_by_role('button',name='読み込んで置き換える',exact=True).click()
 page.locator('.st-key-grid_view').get_by_text('全週表示',exact=True).click()
 expect(page.locator('.week-heading')).to_have_count(21)
 headings=page.locator('.week-heading').evaluate_all('(els)=>els.map(e=>({week:e.dataset.week,x:e.getBoundingClientRect().x,width:e.getBoundingClientRect().width}))')
 stride=headings[1]['x']-headings[0]['x']
 assert all(abs(headings[i]['x']-headings[i-1]['x']-stride)<1 for i in range(1,len(headings))),headings
 pos={v['week']:v['x'] for v in headings}
 assert abs(pos['2027-04-19']-pos['2027-04-12']-stride)<1
 assert abs(pos['2027-04-12']-pos['2027-03-01']-6*stride)<1
 print('21 consecutive weeks, one-week adjacent and six-week spacing:',stride)
 # Capture the adjacent Satsuki/Aoba weeks and the actual blank weeks to Derby.
 page.locator('.rotation-scroll').evaluate('(e)=>{const target=e.querySelector(".week-heading[data-week=\\"2027-04-12\\"]");e.scrollLeft=target.getBoundingClientRect().left-e.getBoundingClientRect().left-30}')
 page.locator('.rotation-scroll').screenshot(path=str(out/'weekly-desktop.png'))
 scroll_before=page.locator('.rotation-scroll').evaluate('(e)=>e.scrollLeft')
 for branch_label in ['プランB','プランA']:
  page.locator('.st-key-active_branch').get_by_text(branch_label,exact=True).click()
  expect(page.locator('.branch-row.is-active > .branch-title')).to_contain_text(branch_label)
  assert abs(page.locator('.rotation-scroll').evaluate('(e)=>e.scrollLeft')-scroll_before)<1

 page.locator('.rotation-desktop button[data-branch="0"][data-index="0"]').click()
 expect(page.get_by_role('combobox',name='編集するレース',exact=True)).to_have_value('1走目：'+find('弥生')['race_name'])
 page.get_by_role('textbox',name='レース名',exact=True).fill('ゆりかもめ賞')
 page.get_by_role('button',name='次走候補を検索',exact=True).click()
 expect(page.get_by_role('button',name='このレースに変更',exact=True)).to_be_visible()
 page.get_by_role('button',name='このレースに変更',exact=True).click()
 expect(page.get_by_role('combobox',name='編集するレース',exact=True)).to_have_value('1走目：ゆりかもめ賞')
 expect(page.get_by_role('radio',name='このレースの後ろに追加',exact=True)).to_be_checked()
 expect(page.get_by_role('textbox',name='レース名',exact=True)).to_have_value('')
 page.get_by_role('textbox',name='レース名',exact=True).fill('フリージア賞')
 page.get_by_role('button',name='次走候補を検索',exact=True).click()
 expect(page.get_by_role('button',name='この位置に追加',exact=True)).to_be_visible()
 page.get_by_role('button',name='この位置に追加',exact=True).click()
 expect(page.get_by_role('combobox',name='編集するレース',exact=True)).to_have_value('2走目：フリージア賞')
 with page.expect_download() as dl:page.get_by_role('button',name='計画を保存',exact=True).click()
 dl.value.save_as(str(out/'edited.json'))
 import json
 changed=json.loads((out/'edited.json').read_text(encoding='utf-8'))
 assert [r['race_name'] for r in changed['branches'][0]['races']]==['ゆりかもめ賞','フリージア賞',find('皐月賞')['race_name'],find('東京優駿')['race_name']]
 assert changed['branches'][1]==plan['branches'][1]
 page.set_viewport_size({'width':360,'height':800})
 expect(page.locator('.rotation-mobile')).to_be_visible()
 assert page.evaluate('document.documentElement.scrollWidth<=innerWidth')
 expect(page.locator('[data-testid=stException]')).to_have_count(0)
 assert not errors,errors
 print('Replace middle with ゆりかもめ賞 -> insert フリージア賞 -> preserve tail/other branch -> JSON and mobile: OK')
 b.close()
