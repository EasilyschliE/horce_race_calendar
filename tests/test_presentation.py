import unittest
from app.presentation import race_style, render_race_card, render_rotation
from app.rotation import new_plan, update_branch

def race(**kw):
    r=dict(date='2027-04-18',race_name='皐月賞',location='中山',race_num=11,distance=2000,surface='芝',gender='',race_kind='特別',**{'class':'G1'})
    r.update(kw); r['race_id']=r['date'].replace('-','')+'-06-11'; return r

def luminance(h):
    parts=[int(h[i:i+2],16)/255 for i in (1,3,5)]
    parts=[c/12.92 if c<=.04045 else ((c+.055)/1.055)**2.4 for c in parts]
    return sum(a*b for a,b in zip(parts,[.2126,.7152,.0722]))

class PresentationTests(unittest.TestCase):
    def test_week_grid_includes_empty_weeks_and_groups_same_week(self):
        import re
        from datetime import date,timedelta
        plan=new_plan(race(date='2027-03-07'))
        plan=update_branch(plan,0,[race(date='2027-04-18'),race(date='2027-04-24',race_name='青葉賞'),race(date='2027-05-30',race_name='東京優駿')])
        plan=update_branch(plan,1,[race(date='2027-04-24'),race(date='2027-04-25')])
        html=render_rotation(plan,view='全週表示')
        weeks=re.findall(r'class="week-heading" data-week="([\d-]+)"',html)
        expected=[(date(2027,3,1)+timedelta(weeks=i)).isoformat() for i in range(13)]
        self.assertEqual(weeks,expected)
        self.assertEqual(weeks.index('2027-04-19')-weeks.index('2027-04-12'),1)
        self.assertIn('1列＝1週間',html)

    def test_default_compacts_only_long_empty_gaps_across_all_branches(self):
        import re
        plan=new_plan(race(date='2027-03-07'))
        plan=update_branch(plan,0,[race(date='2027-04-18'),race(date='2027-05-30')])
        plan=update_branch(plan,1,[race(date='2027-04-24')])
        html=render_rotation(plan)
        weeks=re.findall(r'class="week-heading" data-week="([\d-]+)"',html)
        self.assertEqual(weeks,['2027-03-01','2027-04-12','2027-04-19','2027-05-24'])
        self.assertIn('5週省略',html)
        self.assertIn('4週省略',html)
        self.assertIn('data-view="縮小"',html)
        self.assertEqual(weeks.index('2027-04-19')-weeks.index('2027-04-12'),1)

    def test_nearby_races_keep_empty_week_and_zoom_does_not_change_dates(self):
        import re
        plan=update_branch(new_plan(race(date='2027-04-18')),0,[race(date='2027-05-02')])
        expected=['2027-04-12','2027-04-19','2027-04-26']
        for view in ['縮小','標準','拡大']:
            html=render_rotation(plan,view=view)
            self.assertEqual(re.findall(r'class="week-heading" data-week="([\d-]+)"',html),expected)
            self.assertNotIn('週省略',html)

    def test_prize_label_distinguishes_missing_and_amount(self):
        self.assertIn('1着本賞金 20,000万円',render_race_card(race(prize_1_yen=200000000)))
        self.assertIn('1着本賞金 未収録',render_race_card(race()))
    def test_comparison_aligns_weeks_and_marks_active_branch(self):
        plan=new_plan(race())
        plan=update_branch(plan,0,[race(date='2027-05-30',race_name='東京優駿')])
        plan=update_branch(plan,1,[race(date='2027-05-29',race_name='比較レース')])
        html=render_rotation(plan,active=1)
        self.assertIn('data-week="2027-05-24"',html)
        self.assertIn('branch-row is-active',html)
        self.assertIn('編集',html)
        self.assertIn('data-branch="1" data-index="0"',html)
        self.assertIn('data-index="-1"',html)

    def test_female_names_remain_legible_across_grades(self):
        for grade in ['G1','G2','G3','J・G1','L','OP','2勝','未勝利']:
            for kind in ['特別','一般','不明']:
                for female in ['', '牝馬限定']:
                    s=race_style(race(**{'class':grade,'race_kind':kind,'gender':female}))
                    self.assertEqual((s['text'],s['name']),('#FFFFFF','#FFFFFF'))
                    for fg in [s['text'],s['name']]:
                        a,b=sorted([luminance(s['bg']),luminance(fg)])
                        self.assertGreaterEqual((b+.05)/(a+.05),4.5,(grade,kind,female,s))

    def test_derby_uses_g1_blue_and_trial_keeps_g2_style(self):
        for name in ['東京優駿','日本ダービー','東京優駿(日本ダービー)']:
            self.assertEqual(race_style(race(race_name=name))['bg'],'#233E83')
        self.assertNotEqual(race_style(race(race_name='皐月賞トライアル',**{'class':'G2'}))['text'],'#FFE28A')

    def test_html_escaping_and_semantic_labels(self):
        html=render_race_card(race(race_name='<script>alert(1)</script>',gender='牝馬限定',surface='ダート'))
        self.assertNotIn('<script>',html)
        for text in ['&lt;script&gt;','牝馬限定','ダート','G1']: self.assertIn(text,html)

    def test_rotation_has_named_branches_intervals_and_missing_notice(self):
        plan=update_branch(new_plan(race()),0,[race(race_id='b',date='2027-05-30',race_name='東京優駿')])
        html=render_rotation(plan,known_ids={'20270418-06-11'})
        for text in ['中5週','42日','プランA','プランB','プランC','収録データにありません']: self.assertIn(text,html)
