import copy
import unittest
from app.rotation import interval_label, new_plan, validate_plan, import_plan, export_plan, update_branch

def race(day, ident='a'):
    return dict(race_id=day.replace('-','')+'-05-11',date=day,race_name='テスト',location='東京',race_num=11,surface='芝',distance=2400,**{'class':'G1'})

class RotationTests(unittest.TestCase):
    def test_week_boundaries(self):
        for a,b,want in [('2027-04-18','2027-05-30','中5週'),('2026-12-27','2027-01-02','連闘'),('2027-01-02','2027-01-03','同週')]:
            self.assertEqual(interval_label(a,b),want)
        for b in ['2027-04-18','2027-04-17']:
            with self.assertRaises(ValueError): interval_label('2027-04-18',b)

    def test_edit_keeps_other_branch_and_rejects_reverse(self):
        plan=new_plan(race('2027-04-18'))
        changed=update_branch(plan,0,[race('2027-05-30','b')])
        self.assertEqual(plan['branches'][0]['races'],[])
        self.assertEqual(changed['branches'][1]['races'],[])
        with self.assertRaises(ValueError): update_branch(plan,0,[race('2027-04-17','b')])

    def test_json_roundtrip_and_invalid_shapes(self):
        plan=new_plan(race('2027-04-18'))
        self.assertEqual(import_plan(export_plan(plan)),plan)
        for raw in [b'[]',b'null',b'{}',b'x'*1000001,b'{"version":NaN}']:
            with self.assertRaises(ValueError): import_plan(raw)
        broken=copy.deepcopy(plan); broken['branches']=[]
        with self.assertRaises(ValueError): validate_plan(broken)
        broken=copy.deepcopy(plan); broken['base']['distance']=True
        with self.assertRaises(ValueError): validate_plan(broken)

    def test_import_rejects_false_identity_noncanonical_date_and_metadata(self):
        for changes in [dict(race_id='20270101-05-11'),dict(date='20270418'),dict(date='2027-W15-7'),dict(source_notes={}),dict(weight_detail=[]),dict(prize_1_yen=-1),dict(prize_1_yen=True),dict(prize_1_yen='2000')]:
            plan=new_plan(race('2027-04-18')); plan['base'].update(changes)
            with self.assertRaises(ValueError): import_plan(__import__('json').dumps(plan).encode())

    def test_rejoin_and_compact_roundtrip_preserve_siblings(self):
        from app.rotation import fork_plan,display_branches
        import json
        base,trial,classic,goal=[race(day) for day in ('2027-01-05','2027-03-07','2027-04-18','2027-05-30')]
        original=update_branch(new_plan(base),0,[trial,classic,goal])
        alternate=race('2027-04-24')
        plan=fork_plan(original,0,1,alternate,rejoin=2)
        self.assertEqual(plan['branches'][-1]['races'],[trial,alternate,goal])
        self.assertEqual(plan['branches'][0],original['branches'][0])
        plan=fork_plan(plan,0,1,race('2027-05-01'),rejoin=2)
        plan=fork_plan(plan,3,1,race('2027-04-25'),rejoin=2)
        shown,_=display_branches(plan['branches'])
        self.assertEqual([b['name'] for b in shown[3:]],['プランA-2','プランA-3','プランA-4'])
        raw=export_plan(plan)
        self.assertEqual(len(json.loads(raw)['snapshots']),7)
        self.assertEqual(import_plan(raw),plan)
        damaged=json.loads(raw)
        damaged['branches'][0]['races']=['missing']
        with self.assertRaises(ValueError): import_plan(json.dumps(damaged).encode())
