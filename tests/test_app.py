import unittest
from unittest.mock import patch
from pathlib import Path
from streamlit.testing.v1 import AppTest
APP=Path(__file__).resolve().parents[1]/'app'/'app.py'

class AppTests(unittest.TestCase):
    def test_edit_middle_then_insert_after_it_keeps_date_window(self):
        from app.race_data import load_races,input_paths
        from app.rotation import new_plan,update_branch
        data=load_races(input_paths()); data=data[data.date.str.startswith('2027')]
        def find(name): return data[data.race_name.str.contains(name)].iloc[0].to_dict()
        base=data[(data.date=='2027-01-05')&(data.location=='中山')&(data.race_num==6)].iloc[0].to_dict()
        plan=update_branch(new_plan(base),0,[find('弥生'),find('皐月賞'),find('東京優駿')])
        at=AppTest.from_file(APP,default_timeout=20)
        at.session_state['plan']=plan; at.session_state['navigation']='ローテーション';at.run()
        next(s for s in at.selectbox if s.label=='編集するレース').set_value(0).run()
        at.text_input(key='candidate_name').set_value('共同通信杯')
        at.button(key='FormSubmitter:candidate_search-次走候補を検索').click().run()
        next(b for b in at.button if b.label=='このレースに変更').click().run()
        self.assertEqual(next(s for s in at.selectbox if s.label=='編集するレース').value,0)
        self.assertEqual(at.text_input(key='candidate_name').value,'')
        next(r for r in at.radio if r.label=='操作').set_value('このレースの後ろに追加').run()
        at.text_input(key='candidate_name').set_value('弥生')
        at.button(key='FormSubmitter:candidate_search-次走候補を検索').click().run()
        self.assertGreater(len(at.session_state['candidate_ids']),0)
        next(b for b in at.button if b.label=='この位置に追加').click().run()
        names=[r['race_name'] for r in at.session_state['plan']['branches'][0]['races']]
        self.assertEqual(names,[find('共同通信杯')['race_name'],find('弥生')['race_name'],find('皐月賞')['race_name'],find('東京優駿')['race_name']])
        self.assertEqual(len(at.exception),0)

    def test_clear_removes_hidden_filters_and_results(self):
        at=AppTest.from_file(APP,default_timeout=20).run()
        at.text_input(key='filter_name').set_value('皐月賞')
        at.multiselect(key='filter_months').set_value([4])
        at.multiselect(key='filter_classes').set_value(['G1'])
        at.multiselect(key='filter_locations').set_value(['中山'])
        at.checkbox(key='filter_female').check()
        at.number_input(key='filter_min').set_value(1800)
        at.button(key='FormSubmitter:race_search-検索する').click().run()
        next(b for b in at.button if b.label=='検索条件をクリア').click().run()
        self.assertEqual(len(at.exception),0)
        self.assertEqual(at.text_input(key='filter_name').value,'')
        for suffix in ['years','months','classes','locations','surface','ages','obstacles','weights','tracks']:
            self.assertEqual(at.multiselect(key='filter_'+suffix).value,[])
        self.assertFalse(at.checkbox(key='filter_female').value)
        self.assertEqual(at.number_input(key='filter_min').value,800)
        self.assertEqual(at.number_input(key='filter_max').value,5000)
        self.assertIsNone(at.session_state['result_ids'])
        self.assertEqual(at.session_state['applied_filters'],{})

    def test_candidate_clear_preserves_plan_and_main_search(self):
        at=AppTest.from_file(APP,default_timeout=20).run()
        at.text_input(key='filter_name').set_value('皐月賞')
        at.multiselect(key='filter_classes').set_value(['G1'])
        at.button(key='FormSubmitter:race_search-検索する').click().run()
        original=at.session_state['result_ids'][:]
        next(b for b in at.button if b.label=='基準レースに設定').click().run()
        plan=at.session_state['plan']
        next(b for b in at.button if b.label=='検索条件をクリア').click().run()
        self.assertEqual(at.multiselect(key='candidate_classes').value,[])
        self.assertEqual(at.session_state['plan'],plan)
        self.assertEqual(at.session_state['result_ids'],original)
        at.button(key='FormSubmitter:candidate_search-次走候補を検索').click().run()
        from app.race_data import load_races,input_paths
        found=load_races(input_paths()).set_index('race_id').loc[at.session_state['candidate_ids']]
        self.assertTrue((found.date>plan['base']['date']).all())

    def test_empty_distance_reports_error_without_crashing(self):
        at=AppTest.from_file(APP,default_timeout=20).run()
        next(b for b in at.button if b.label=='中距離').click().run()
        at.number_input(key='filter_min').set_value(None)
        at.button(key='FormSubmitter:race_search-検索する').click().run()
        self.assertEqual(len(at.exception),0)
        self.assertTrue(any('入力してください' in error.value for error in at.error))

    def test_base_inherits_filters_except_race_name(self):
        at=AppTest.from_file(APP,default_timeout=20).run()
        at.text_input(key='filter_name').set_value('皐月賞')
        at.multiselect(key='filter_classes').set_value(['G1','G2'])
        at.multiselect(key='filter_months').set_value([4,5])
        at.multiselect(key='filter_surface').set_value(['芝'])
        at.number_input(key='filter_min').set_value(1800)
        at.number_input(key='filter_max').set_value(2400)
        at.button(key='FormSubmitter:race_search-検索する').click().run()
        next(b for b in at.button if b.label=='基準レースに設定').click().run()
        self.assertEqual(at.multiselect(key='candidate_classes').value,['G1','G2'])
        self.assertEqual(at.multiselect(key='candidate_months').value,[4,5])
        self.assertEqual(at.multiselect(key='candidate_surface').value,['芝'])
        self.assertEqual(at.number_input(key='candidate_min').value,1800)
        self.assertEqual(at.text_input(key='candidate_name').value,'')

    def test_distance_preset_preserves_other_fields_without_searching(self):
        at=AppTest.from_file(APP,default_timeout=20).run()
        at.text_input(key='filter_name').set_value('マイル')
        at.multiselect(key='filter_classes').set_value(['G1'])
        next(b for b in at.button if b.label=='マイル').click().run()
        self.assertIsNone(at.session_state['result_ids'])
        self.assertEqual(at.text_input(key='filter_name').value,'マイル')
        self.assertEqual(at.multiselect(key='filter_classes').value,['G1'])
        self.assertEqual((at.number_input(key='filter_min').value,at.number_input(key='filter_max').value),(1401,1799))
        at.number_input(key='filter_max').set_value(1800)
        at.button(key='FormSubmitter:race_search-検索する').click().run()
        self.assertEqual(tuple(at.session_state['applied_filters']['distance']),(1401,1800))

    def test_import_replaces_existing_plan_before_widgets_render(self):
        from io import BytesIO
        from app.rotation import new_plan,export_plan
        from app.race_data import load_races,input_paths
        data=load_races(input_paths())
        races=data[data.date.str.startswith('2027')]
        original=new_plan(races[races.race_name.eq('皐月賞')].iloc[0].to_dict())
        replacement=new_plan(races[races.race_name.eq('東京優駿')].iloc[0].to_dict())
        at=AppTest.from_file(APP,default_timeout=20)
        at.session_state['navigation']='ローテーション'
        at.session_state['plan']=original
        at.session_state['active_branch']=2
        with patch('streamlit.file_uploader',return_value=BytesIO(export_plan(replacement))):
            at.run()
            next(b for b in at.button if b.label=='読み込んで置き換える').click().run()
        self.assertEqual(len(at.exception),0)
        self.assertEqual(at.session_state['plan'],replacement)
        self.assertEqual(at.session_state['active_branch'],0)
        at.button(key='undo_plan').click().run()
        self.assertEqual(at.session_state['plan'],original)

    def test_numeric_distance_is_always_applied(self):
        from app.race_data import load_races,input_paths
        at=AppTest.from_file(APP,default_timeout=20).run()
        at.number_input(key='filter_min').set_value(2400)
        at.number_input(key='filter_max').set_value(2400)
        at.button(key='FormSubmitter:race_search-検索する').click().run()
        self.assertEqual(tuple(at.session_state['applied_filters']['distance']),(2400,2400))
        found=load_races(input_paths()).set_index('race_id').loc[at.session_state['result_ids']]
        self.assertTrue(found.distance.eq(2400).all())

    def test_plan_edit_can_be_undone(self):
        at=AppTest.from_file(APP,default_timeout=20).run()
        at.text_input(key='filter_name').set_value('皐月賞')
        at.button(key='FormSubmitter:race_search-検索する').click().run()
        next(b for b in at.button if b.label=='基準レースに設定').click().run()
        at.text_input(key='candidate_name').set_value('日本ダービー')
        at.button(key='FormSubmitter:candidate_search-次走候補を検索').click().run()
        next(b for b in at.button if b.label=='この案に追加').click().run()
        self.assertEqual(len(at.session_state['plan']['branches'][0]['races']),1)
        at.button(key='undo_plan').click().run()
        self.assertEqual(at.session_state['plan']['branches'][0]['races'],[])
        self.assertEqual(len(at.exception),0)

    def test_search_is_explicit_and_keeps_results_until_resubmitted(self):
        at=AppTest.from_file(APP,default_timeout=20).run()
        self.assertEqual(len(at.exception),0)
        self.assertIsNone(at.session_state['result_ids'])
        at.multiselect(key='filter_classes').set_value(['G1'])
        at.button(key='FormSubmitter:race_search-検索する').click().run()
        self.assertEqual(len(at.exception),0)
        first=at.session_state['result_ids'][:]
        self.assertGreater(len(first),0)
        at.text_input(key='filter_name').set_value('一致しない名称').run()
        self.assertEqual(at.session_state['result_ids'],first)
        # AppTest does not preserve unsent form edits across a simulated rerun.
        at.text_input(key='filter_name').set_value('一致しない名称')
        at.button(key='FormSubmitter:race_search-検索する').click().run()
        self.assertEqual(at.session_state['result_ids'],[])

    def test_base_selection_opens_rotation_without_research(self):
        at=AppTest.from_file(APP,default_timeout=20).run()
        at.multiselect(key='filter_classes').set_value(['G1'])
        at.button(key='FormSubmitter:race_search-検索する').click().run()
        add=next(b for b in at.button if b.label=='基準レースに設定')
        add.click().run()
        self.assertEqual(len(at.exception),0)
        self.assertEqual(at.session_state['navigation'],'ローテーション')
        self.assertIsNotNone(at.session_state['plan'])

    def test_add_copy_replace_delete_and_preserve_search(self):
        at=AppTest.from_file(APP,default_timeout=20).run()
        at.text_input(key='filter_name').set_value('皐月賞')
        at.button(key='FormSubmitter:race_search-検索する').click().run()
        original=at.session_state['result_ids'][:]
        next(b for b in at.button if b.label=='基準レースに設定').click().run()
        at.text_input(key='candidate_name').set_value('東京優駿')
        at.button(key='FormSubmitter:candidate_search-次走候補を検索').click().run()
        next(b for b in at.button if b.label=='この案に追加').click().run()
        self.assertEqual(len(at.exception),0)
        self.assertEqual(at.session_state['plan']['branches'][0]['races'][0]['race_name'],'東京優駿')
        at.radio(key='active_branch').set_value(1).run()
        next(b for b in at.button if b.label=='選択中の案に複製する').click().run()
        self.assertEqual(len(at.session_state['plan']['branches'][1]['races']),1)
        edit=next(s for s in at.selectbox if s.label=='編集するレース')
        edit.set_value(0).run()
        at.text_input(key='candidate_name').set_value('NHK')
        at.button(key='FormSubmitter:candidate_search-次走候補を検索').click().run()
        next(b for b in at.button if b.label=='このレースに変更').click().run()
        self.assertEqual(at.session_state['plan']['branches'][1]['races'][0]['race_name'],'NHKマイルカップ')
        next(s for s in at.selectbox if s.label=='編集するレース').set_value(0).run()
        at.button(key='delete_1_0').click().run()
        self.assertEqual(at.session_state['plan']['branches'][1]['races'],[])
        self.assertEqual(len(at.session_state['plan']['branches'][0]['races']),1)
        at.radio(key='navigation').set_value('レース検索').run()
        self.assertEqual(at.session_state['result_ids'],original)
        self.assertEqual(at.text_input(key='filter_name').value,'皐月賞')
        self.assertEqual(len(at.exception),0)

    def test_pagination_caps_cards_and_keeps_applied_conditions(self):
        at=AppTest.from_file(APP,default_timeout=20).run()
        at.button(key='FormSubmitter:race_search-検索する').click().run()
        ids=at.session_state['result_ids'][:]
        self.assertEqual(sum(b.label=='基準レースに設定' for b in at.button),20)
        at.button(key='result_page_next').click().run()
        self.assertEqual(at.session_state['result_page'],1)
        self.assertEqual(at.session_state['result_ids'],ids)
        self.assertEqual(sum(b.label=='基準レースに設定' for b in at.button),20)

    def test_saved_plan_outside_dataset_year_still_opens(self):
        from app.rotation import new_plan
        base=dict(race_id='20300101-05-11',date='2030-01-01',race_name='収録外',location='東京',race_num=11,distance=1600,surface='芝',**{'class':'G1'})
        at=AppTest.from_file(APP,default_timeout=20)
        at.session_state['plan']=new_plan(base)
        at.session_state['navigation']='ローテーション'
        at.run()
        self.assertEqual(len(at.exception),0)

    def test_empty_dataset_keeps_saved_plan_accessible(self):
        from app.rotation import new_plan
        base=dict(race_id='20300101-05-11',date='2030-01-01',race_name='収録外',location='東京',race_num=11,distance=1600,surface='芝',**{'class':'G1'})
        with patch('app.race_data.input_paths',return_value=[]):
            at=AppTest.from_file(APP,default_timeout=20)
            at.session_state['plan']=new_plan(base); at.session_state['navigation']='ローテーション'; at.run()
            self.assertEqual(len(at.exception),0)
            self.assertTrue(any(x.label=='編集する案' for x in at.radio))
