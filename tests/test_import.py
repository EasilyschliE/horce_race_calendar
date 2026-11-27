import unittest
import tempfile
import pandas as pd
from pathlib import Path
from app.import_pdf import extract_program, validate_program, parse_cell, main

SOURCE=Path(__file__).resolve().parents[1]/'data'/'2027年度 競馬番組（春季）'

class ImportTests(unittest.TestCase):
    def test_prizes_from_general_special_and_grade_tables(self):
        maiden=next(r for r in self.rows if r['date']=='2027-03-13' and r['race_num']==1)
        grade=next(r for r in self.rows if r['race_name']=='高松宮記念')
        special=next(r for r in self.rows if r['race_name']=='大寒桜賞')
        self.assertEqual(maiden['prize_1_yen'],6100000)
        self.assertEqual(special['prize_1_yen'],11600000)
        self.assertEqual(grade['prize_1_yen'],170000000)
        self.assertEqual(grade['prize_5_yen'],17000000)

    @classmethod
    def setUpClass(cls):
        cls.rows,cls.issues=extract_program(SOURCE/'chukyo1.pdf')

    def test_chukyo_schedule_and_conditions(self):
        self.assertEqual(self.issues,[])
        self.assertEqual(len(self.rows),72)
        row=next(r for r in self.rows if r['date']=='2027-03-13' and r['race_num']==1)
        self.assertEqual((row['distance'],row['surface'],row['age_condition'],row['class'],row['weight_type'],row['race_kind']), (1200,'ダート','3歳','未勝利','馬齢','一般'))
        row=next(r for r in self.rows if r['date']=='2027-03-22' and r['race_num']==11)
        self.assertEqual((row['race_name'],row['class'],row['gender'],row['weight_type']),('農林水産省賞典愛知杯','G3','牝馬限定','別定'))
        row=next(r for r in self.rows if r['date']=='2027-03-28' and r['race_num']==11)
        self.assertEqual((row['race_name'],row['class'],row['distance']),('高松宮記念','G1',1200))

    def test_duplicate_and_missing_numbers_detected(self):
        self.assertEqual(validate_program(self.rows),[])
        self.assertTrue(validate_program(self.rows[:-1]))
        self.assertTrue(validate_program(self.rows+[self.rows[0]]))

    def test_names_do_not_include_weight_suffix_or_trial_conditions(self):
        row=parse_cell('1,200(ダ)\n灘ステークス\n特指\n別定A','4歳以上オープン',True,'馬齢')
        self.assertEqual(row['race_name'],'灘ステークス')
        self.assertEqual(row['weight_detail'],'別定A')
        row=parse_cell('1,600(芝・外)\n第45回\nニュージーランド\nトロフィー\n(GII)\n(NHK)\nマイルカップ\nトライアル\n牡・牝\n指定','3歳オープン',True,'馬齢')
        self.assertEqual(row['race_name'],'ニュージーランドトロフィー')
        self.assertEqual(row['gender'],'牡・牝')

    def test_unresolved_cid_at_start_is_not_silently_trimmed(self):
        with self.assertRaises(ValueError):
            parse_cell('1,200(芝)\n(cid:99999)特別\n定量','4歳以上2勝クラス',True,'馬齢')

    def test_single_pdf_update_preserves_other_sources_in_month(self):
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp); output=root/'data'; output.mkdir()
            existing=[dict(r,source_file='other.pdf',location='東京',race_id=r['race_id'].replace('-07-','-05-')) for r in self.rows]
            pd.DataFrame(existing).to_csv(output/'race_data_2027_03.csv',index=False)
            self.assertEqual(main(['--input',str(SOURCE/'chukyo1.pdf'),'--output',str(output),'--report',str(root/'report')]),0)
            loaded=pd.read_csv(output/'race_data_2027_03.csv')
            self.assertEqual(len(loaded),144)
            self.assertEqual(set(loaded.source_file),{'other.pdf','chukyo1.pdf'})

    def test_same_filename_in_other_year_and_emptied_month(self):
        import json
        from unittest.mock import patch
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp)
            args=['--input',str(SOURCE/'chukyo1.pdf'),'--output',temp,'--report',str(root/'report')]
            for month in ('2026-03','2027-04'):
                old=[dict(row,date=month+row['date'][7:],race_id=month.replace('-','')+row['race_id'][6:]) for row in self.rows]
                pd.DataFrame(old).to_csv(root/f"race_data_{month.replace('-','_')}.csv",index=False)
            prior=root/'race_data_2026_03.csv'
            snapshot=prior.read_bytes()
            stale=root/'race_data_2027_04.csv'
            with patch('app.import_pdf.extract_program',return_value=(self.rows,[])):
                self.assertEqual(main(args+['--dry-run']),0)
                self.assertEqual(len(pd.read_csv(stale)),72)
                self.assertEqual(main(args),0)
                self.assertEqual(json.loads((root/'report/report.json').read_text('utf8'))['changes'],dict(added=72,updated=0,deleted=72))
                self.assertEqual(main(args+['--dry-run']),0)
                self.assertEqual(json.loads((root/'report/report.json').read_text('utf8'))['changes'],dict(added=0,updated=0,deleted=0))
            self.assertEqual(prior.read_bytes(),snapshot)
            self.assertTrue(pd.read_csv(stale).empty)

    def test_underlined_names_do_not_split_grade_gender_or_weight(self):
        fixtures={'nakayama1.pdf':[('京成杯','G3','','馬齢')],
                  'kyoto1.pdf':[('日経新春杯','G2','','ハンデ')],
                  'nakayama2.pdf':[('フラワーカップ','G3','牝馬限定','馬齢'),('中山牝馬ステークス','G3','牝馬限定','ハンデ')],
                  'kyoto3-1.pdf':[('天皇賞(春)','G1','','定量')]}
        for filename,expected in fixtures.items():
            rows,issues=extract_program(SOURCE/filename)
            self.assertEqual(issues,[])
            for name,grade,gender,weight in expected:
                matches=[r for r in rows if name in r['race_name']]
                self.assertEqual(len(matches),1,(filename,name))
                r=matches[0]
                self.assertEqual((r['class'],r['gender'],r['weight_type']),(grade,gender,weight),(filename,name))

    def test_hurdle_course_direction_is_preserved(self):
        row=parse_cell('2,890(芝)\n(外→内回り)\n混合\n定量','障害競走4歳以上未勝利',False,'馬齢')
        self.assertEqual(row['track_detail'],'外→内')
