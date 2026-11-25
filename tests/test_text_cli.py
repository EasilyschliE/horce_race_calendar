import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
import pandas as pd
from app.text_to_csv import parse_jra_text

TEXT='2027年1月4日\n1回中山1日\n1 レース 3歳未勝利  1,200（ダ） （牝） 馬齢 10時00分'

class TextCliTests(unittest.TestCase):
    def test_stdin_import_is_repeatable_and_does_not_need_source_edit(self):
        with tempfile.TemporaryDirectory() as temp:
            cmd=[sys.executable,'-X','utf8','app/text_to_csv.py','--output',temp]
            for _ in range(2):
                result=subprocess.run(cmd,input=TEXT,text=True,encoding='utf-8',capture_output=True)
                self.assertEqual(result.returncode,0,result.stderr)
            data=pd.read_csv(Path(temp)/'race_data_2027_01.csv')
            self.assertEqual(len(data),1)
            self.assertEqual(data.iloc[0]['gender'],'牝馬限定')

    def test_identical_paste_preserves_metadata_and_conflict_preserves_file(self):
        with tempfile.TemporaryDirectory() as temp:
            path=Path(temp)/'race_data_2027_01.csv'
            data=parse_jra_text(TEXT); data['race_kind']='一般'; data['source_file']='original.pdf'; data['source_notes']='確認済み'
            data.to_csv(path,index=False,encoding='utf-8-sig')
            cmd=[sys.executable,'-X','utf8','app/text_to_csv.py','--output',temp]
            result=subprocess.run(cmd,input=TEXT,text=True,encoding='utf-8',capture_output=True)
            self.assertEqual(result.returncode,0,result.stderr)
            self.assertEqual(pd.read_csv(path).iloc[0]['source_file'],'original.pdf')
            before=path.read_bytes()
            result=subprocess.run(cmd,input=TEXT.replace('1,200','1,800'),text=True,encoding='utf-8',capture_output=True)
            self.assertNotEqual(result.returncode,0)
            self.assertEqual(path.read_bytes(),before)

    def test_hurdle_grade_and_mixed_surface(self):
        text='2027年1月4日\n1回中山1日\n11 レース 障害4歳以上 J・GⅠ  4,100（芝・ダ） 定量 15時00分'
        row=parse_jra_text(text).iloc[0]
        self.assertEqual(row['class'],'J・G1')
        self.assertEqual(row['surface'],'芝・ダート')
