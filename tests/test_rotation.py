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

    def test_shared_first_race_reserves_existing_sibling_number(self):
        from app.rotation import freeze_names
        p=new_plan(race('2027-01-05'))
        first=race('2027-03-07')
        for branch in (0,2,1):
            p=update_branch(p,branch,[first])
            freeze_names(p)
        self.assertEqual([b['name'] for b in p['branches']],['プランA','プランA-3','プランA-2'])

    def test_nonadjacent_finish_does_not_cover_middle_route(self):
        from xml.etree import ElementTree as ET
        from app.board import board_svg
        p=new_plan(race('2027-01-01'))
        goal=race('2027-05-30')
        for i,day in enumerate(('2027-03-01','2027-03-02','2027-03-03')):
            p=update_branch(p,i,[race(day)]+([goal] if i!=1 else []))
        root=ET.fromstring(board_svg(p,0,set()))
        cards=root.findall(f'.//{{*}}g[@data-race="{goal["race_id"]}"]')
        self.assertEqual([g.find('{*}rect').get('height') for g in cards],['126','126'])

    def test_later_plan_with_earlier_opener_merges_at_shared_trial(self):
        from xml.etree import ElementTree as ET
        from app.board import board_svg
        from app.rotation import fork_plan
        base,early,trial,classic,aoba,goal=[race(day) for day in
            ('2027-01-05','2027-02-20','2027-03-07','2027-04-18','2027-04-24','2027-05-30')]
        plan=update_branch(new_plan(base),0,[trial,classic,goal])
        plan=fork_plan(plan,0,1,aoba,rejoin=2)
        plan=update_branch(plan,1,[early,aoba,goal])
        root=ET.fromstring(board_svg(plan,1,set()))
        def rects(r):
            return root.findall(f'.//{{*}}g[@data-race="{r["race_id"]}"]/{{*}}rect[1]')
        self.assertEqual([r.get('height') for r in rects(aoba)],['316'])
        self.assertLess(int(rects(classic)[0].get('y')),int(rects(aoba)[0].get('y')))
        self.assertEqual(rects(goal)[0].get('height'),'506')
