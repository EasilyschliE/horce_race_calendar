import unittest
from unittest.mock import patch
from pathlib import Path
from streamlit.testing.v1 import AppTest
APP=Path(__file__).resolve().parents[1]/'app'/'app.py'

class AppTests(unittest.TestCase):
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
        edit=next(s for s in at.selectbox if s.label=='追加・変更する位置')
        edit.set_value(0).run()
        at.text_input(key='candidate_name').set_value('NHK')
        at.button(key='FormSubmitter:candidate_search-次走候補を検索').click().run()
        next(b for b in at.button if b.label=='このレースに変更').click().run()
        self.assertEqual(at.session_state['plan']['branches'][1]['races'][0]['race_name'],'NHKマイルカップ')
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
