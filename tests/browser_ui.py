"""Optional Chrome smoke test. Run from repository root with localhost:8501 running.
Requires playwright and installed Google Chrome. Creates only local screenshots/test plans.
"""
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from playwright.sync_api import sync_playwright,expect
from app.race_data import load_races,input_paths
from app.rotation import new_plan,update_branch,export_plan
out=Path('output/screenshots/redesign');out.mkdir(parents=True,exist_ok=True)
data=load_races(input_paths());data=data[data.date.str.startswith('2027')]
def find(name):return data[data.race_name.eq(name)].iloc[0].to_dict()
plan=new_plan(find('皐月賞'))
plan=update_branch(plan,0,[find('東京優駿')])
plan=update_branch(plan,1,[find('NHKマイルカップ'),find('東京優駿')])
plan=update_branch(plan,2,[find('京都新聞杯'),find('東京優駿')])
(out/'comparison.json').write_bytes(export_plan(plan))
with sync_playwright() as p:
 b=p.chromium.launch(channel='chrome',headless=True)
 page=b.new_page(viewport={'width':360,'height':800});errors=[]
 page.on('pageerror',lambda e:errors.append(str(e)))
 page.goto('http://127.0.0.1:8501',wait_until='networkidle')
 expect(page.get_by_role('button',name='検索する',exact=True)).to_be_visible(timeout=20000)
 page.screenshot(path=str(out/'search-mobile.png'))
 print('search y',page.get_by_role('button',name='検索する',exact=True).bounding_box()['y'])
 page.get_by_role('textbox',name='レース名',exact=True).fill('皐月賞')
 expect(page.locator('.race-card')).to_have_count(0)
 page.get_by_role('button',name='検索する',exact=True).click()
 page.get_by_role('button',name='基準レースに設定',exact=True).click()
 expect(page.locator('.rotation-mobile')).to_be_visible(timeout=20000)
 page.locator('[data-testid=stMain]').evaluate('(e)=>e.scrollTop=0')
 page.screenshot(path=str(out/'plan-mobile.png'))
 print('base card y',page.locator('.rotation-mobile .race-card').first.bounding_box()['y'])
 page.get_by_text('保存した計画を読み込む',exact=True).click()
 page.locator('input[type=file]').set_input_files(str(out/'comparison.json'))
 page.get_by_role('button',name='読み込んで置き換える',exact=True).click()
 expect(page.locator('.rotation-mobile').get_by_text('中5週',exact=False)).to_be_visible()
 page.set_viewport_size({'width':1440,'height':1050})
 page.locator('[data-testid=stMain]').evaluate('(e)=>e.scrollTop=0')
 page.screenshot(path=str(out/'comparison-desktop.png'))
 # Direct card selection chooses the matching branch and race in the editor.
 page.locator('.rotation-desktop button[data-branch="1"][data-index="0"]').click()
 expect(page.get_by_role('button',name='このレースを削除',exact=True)).to_be_visible()
 expect(page.get_by_role('combobox',name='編集するレース',exact=True)).to_have_value('1走目：NHKマイルカップ')
 page.get_by_role('button',name='このレースを削除',exact=True).click()
 expect(page.locator('.rotation-desktop button[data-branch="1"][data-index="0"]')).to_have_attribute('aria-label','日本ダービーを編集')
 page.get_by_role('button',name='元に戻す',exact=True).click()
 expect(page.locator('.rotation-desktop button[data-branch="1"][data-index="0"]')).to_have_attribute('aria-label','NHKマイルカップを編集')
 # Add action also switches the active branch.
 page.locator('.rotation-desktop button[data-branch="2"][data-index="-1"]').click()
 expect(page.locator('.st-key-race_editor')).to_contain_text('プランC')
 expect(page.get_by_role('button',name='このレースを削除',exact=True)).to_have_count(0)
 page.set_viewport_size({'width':360,'height':800})
 page.locator('.rotation-mobile').get_by_text('3案を比較',exact=True).click()
 expect(page.locator('.overview-row')).to_have_count(3)
 page.locator('.rotation-mobile').screenshot(path=str(out/'comparison-mobile.png'))
 assert page.evaluate('document.documentElement.scrollWidth <= innerWidth')
 with page.expect_download() as dl:page.get_by_role('button',name='計画を保存',exact=True).click()
 dl.value.save_as(str(out/'saved.json'))
 expect(page.locator('.save-status')).to_have_text('保存済み')
 assert not errors,errors
 print('direct edit, delete, undo, add, comparison, save state: OK; errors:',errors)
 b.close()

