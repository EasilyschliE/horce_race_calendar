import tempfile
import unittest
from pathlib import Path
import pandas as pd
from app.race_data import load_races, search_races, race_id


def sample(**changes):
    row = dict(date='2027-04-18', location='中山', race_num=11, race_name='皐月賞',
               distance=2000, surface='芝', age_condition='3歳', gender='',
               weight_type='馬齢', track_detail='', is_obstacle='平地', race_kind='特別')
    row['class'] = 'G1'
    row.update(changes)
    return row


class RaceDataTests(unittest.TestCase):
    def write(self, root, name, rows):
        path = Path(root) / name
        pd.DataFrame(rows).to_csv(path, index=False)
        return path

    def test_load_deduplicates_and_rejects_conflicts(self):
        with tempfile.TemporaryDirectory() as root:
            a = self.write(root, 'a.csv', [sample()])
            b = self.write(root, 'b.csv', [sample()])
            data = load_races([a, b])
            self.assertEqual(len(data), 1)
            self.assertEqual(data.iloc[0].race_id, '20270418-06-11')
            self.write(root, 'b.csv', [sample(distance=1800)])
            with self.assertRaisesRegex(ValueError, '重複'):
                load_races([a,b])

    def test_bad_date_and_fractional_distance_rejected(self):
        with tempfile.TemporaryDirectory() as root:
            for changes in [dict(date='2027-02-30'), dict(distance=1200.5),dict(race_num=0)]:
                p = self.write(root, 'a.csv', [sample(**changes)])
                with self.assertRaises(ValueError): load_races([p])

    def test_search_combines_filters_and_literal_name(self):
        with tempfile.TemporaryDirectory() as root:
            p = self.write(root,'a.csv',[sample(),sample(date='2027-04-25',race_name='特別(春)',surface='ダート',gender='牝馬限定',distance=1800)])
            data=load_races([p])
            found=search_races(data,dict(name='(春)',surface=['ダート'],female=True,distance=(1600,2000)))
            self.assertEqual(list(found.race_name), ['特別(春)'])
            self.assertEqual(len(search_races(data,dict(classes=['G3']))),0)
            self.assertEqual(len(search_races(data,dict(after='2027-04-18'))),1)

    def test_empty_input_has_schema(self):
        self.assertIn('race_id',load_races([]).columns)

    def test_displayed_aliases_are_searchable(self):
        with tempfile.TemporaryDirectory() as root:
            p=self.write(root,'a.csv',[sample(race_name='東京優駿')])
            data=load_races([p])
            self.assertEqual(len(search_races(data,dict(name='日本ダービー'))),1)

