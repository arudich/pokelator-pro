import json
import csv
import io
from pathlib import Path
import shutil
import sys
import tempfile
import unittest

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'scripts'))
from refresh_meta_usage import snapshot,parse_usage
from validate_site_data import payload,validate
from build_roster import build, verify_usage_summary
from refresh_site_data import defer_unsupported_forms,engine_commit,verify_engine_source

INDEX=''.join(f'<a href="{name}-1630.txt">' for name in ['gen9championsbssregmc','gen9championsvgc2026regmc'])
TABLE=('Total battles: 1000\n'+''.join(f' | {i} | Species{i} | 0.5% | 10 |\n' for i in range(1,101))).encode()


class RefreshSafetyTests(unittest.TestCase):
    def test_source_summary_catches_truncation_and_marks_unreported_items(self):
        moves=[{'name':name,'rank':rank,'percent':100}
               for rank,name in enumerate(('Protect','Iron Defense','Heavy Slam','Body Press'),1)]
        usage={'rank':12,'moves':moves,'items':[],'abilities':[],'natures':[],'spreads':[]}
        index={'Doubles':{'position':12,'values':{'move':[row['name'] for row in moves]},
                          'top':{'move':{'percentage_value':100}}}}
        verify_usage_summary({'Doubles':usage},index,'Aggron')
        self.assertIs(usage['itemsReported'],False)
        with self.assertRaisesRegex(ValueError,'moves disagree'):
            verify_usage_summary({'Doubles':{**usage,'moves':moves[:-1]}},index,'Aggron')
        with self.assertRaisesRegex(ValueError,'formats disagree'):
            verify_usage_summary({},index,'Aggron')

    def test_verified_coverage_changes_are_reported_while_expected_formats_stay_required(self):
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp);baseline=root/'previous'
            shutil.copytree(ROOT/'data',root/'data');shutil.copytree(ROOT/'vendor',root/'vendor')
            (baseline/'data').mkdir(parents=True)
            shutil.copyfile(root/'data/meta-usage.js',baseline/'data/meta-usage.js')
            roster=payload(root/'data/champions-roster.js')
            aggron=next(p for p in roster['pokemon'] if p['id']=='Aggron')
            usage={'name':'Aggron','rank':1,
                   'moves':[{'name':f'Move {rank}','percent':40,'rank':rank} for rank in range(1,11)],
                   'items':[{'name':'Leftovers','percent':100,'rank':1}],
                   'abilities':[{'name':'Sturdy','percent':100,'rank':1}],
                   'natures':[{'name':'Impish','percent':100,'rank':1}],
                   'spreads':[{'investment':dict.fromkeys(('hp','atk','def','spa','spd','spe'),0),
                               'percent':100,'rank':1}]}
            aggron['usage']={'Doubles':usage,'Singles':usage}
            aggron['expectedUsageFormats']=['Singles','Doubles']
            roster_file='data/champions-roster.js'
            (baseline/roster_file).write_text('window.CHAMPIONS_ROSTER = '+json.dumps(roster)+';')
            del aggron['usage']['Singles']
            usage.update(moves=[{**row,'percent':100} for row in usage['moves'][:4]],items=[],itemsReported=False)
            (root/roster_file).write_text('window.CHAMPIONS_ROSTER = '+json.dumps(roster)+';')
            with self.assertRaisesRegex(ValueError,'Aggron.*missing expected usage formats'):
                validate(root,baseline_root=baseline,verified_usage=True)
            aggron['expectedUsageFormats']=['Doubles']
            (root/roster_file).write_text('window.CHAMPIONS_ROSTER = '+json.dumps(roster)+';')
            notices=validate(root,baseline_root=baseline,verified_usage=True)
            self.assertIn('Doubles: 1 form with sharply shorter lists of moves',notices)
            unreported_items=1+sum(
                species['usage'].get('Doubles',{}).get('itemsReported') is False
                for species in roster['pokemon'] if species is not aggron
            )
            noun='form' if unreported_items==1 else 'forms'
            self.assertIn(f'Doubles: {unreported_items} {noun} without reported items',notices)
            self.assertIn('Singles: 1 form without reported usage',notices)

    def test_new_source_forms_wait_for_calculator_support(self):
        roster={'pokemon':[{'id':'Aegislash','name':'Aegislash','abilities':['Stance Change']},
                           {'id':'New-Form','name':'New Form','abilities':['No Ability']}]}
        defer_unsupported_forms(roster,[{'id':'aegislashshield','name':'Aegislash-Shield','baseSpecies':'Aegislash'}])
        self.assertEqual([form['id'] for form in roster['pokemon']],['Aegislash'])
        self.assertEqual(roster['deferredForms'],[{'id':'New-Form','name':'New Form','abilities':['No Ability'],
                                                   'reason':'species-unsupported'}])

    def test_held_forms_of_supported_species_are_flagged_as_naming_mismatches(self):
        engine=[{'id':'tatsugiri','name':'Tatsugiri'},
                {'id':'tatsugiricurlymega','name':'Tatsugiri-Curly-Mega','baseSpecies':'Tatsugiri'},
                {'id':'tatsugiridroopy','name':'Tatsugiri-Droopy','baseSpecies':'Tatsugiri'},
                {'id':'heatran','name':'Heatran'}]
        form=lambda id,name:{'id':id,'name':name,'abilities':['No Ability']}
        roster={'pokemon':[form('Tatsugiri','Tatsugiri'),form('Mega Tatsugiri','Mega Tatsugiri'),
                           form('Heatran','Heatran'),form('Heatran-Mega','Mega Heatran'),
                           form('Latias-Mega','Mega Latias'),form('Porygon-Z','Porygon-Z')]}
        defer_unsupported_forms(roster,engine)
        self.assertEqual([form['id'] for form in roster['pokemon']],['Tatsugiri','Heatran'])
        held={form['id']:form for form in roster['deferredForms']}
        self.assertEqual(held['Mega Tatsugiri']['reason'],'form-id-unmatched')
        self.assertEqual(held['Mega Tatsugiri']['engineCandidates'],['Tatsugiri-Curly-Mega','Tatsugiri-Droopy'])
        # A known species with no spare engine form is simply awaiting support.
        self.assertEqual(held['Heatran-Mega']['reason'],'form-unsupported')
        for id in ['Latias-Mega','Porygon-Z']:self.assertEqual(held[id]['reason'],'species-unsupported')
        for id in ['Heatran-Mega','Latias-Mega','Porygon-Z']:self.assertNotIn('engineCandidates',held[id])

    def test_source_mega_tatsugiri_uses_the_calculator_id(self):
        base={'saved_name':'Tatsugiri','showdown_name':'Tatsugiri','form_kind':'Base','hp':143,'attack':70,'defense':80,
              'sp_attack':140,'sp_defense':115,'speed':102,'image_path':'pokemon_champions_assets/pokemon/Tatsugiri.png',
              'types':['Dragon','Water'],'abilities':'Commander|Storm Drain'}
        mega=dict(base,saved_name='Mega Tatsugiri',showdown_name='Mega Tatsugiri',form_kind='Mega',abilities='Special Order',
                  image_path='pokemon_champions_assets/pokemon/Mega Tatsugiri.png')
        records=[{'showdownName':name,'summary':{'forms':[base,mega]},'learnableMoveNames':[move]}
                 for name,move in [('Tatsugiri-Droopy','Surf'),('Tatsugiri','Draco Meteor'),('Tatsugiri-Stretchy','Surf')]]
        roster={form['name']:form for form in build({'pokemon':records,'generatedAt':'fixture'})['pokemon']}
        self.assertEqual(set(roster),{'Tatsugiri','Mega Tatsugiri'})
        self.assertEqual((roster['Mega Tatsugiri']['id'],roster['Mega Tatsugiri']['isMega']),('Tatsugiri-Curly-Mega',True))
        # Both forms take their moves from the default Tatsugiri record.
        self.assertEqual([roster[name]['learnset'] for name in ('Tatsugiri','Mega Tatsugiri')],[['Draco Meteor']]*2)

    def test_engine_source_is_one_exact_commit_of_the_expected_mit_package(self):
        repository='https://github.com/smogon/damage-calc';commit='0123456789abcdef'*2+'01234567'
        listing=lambda text:lambda command,**options:text
        self.assertEqual(engine_commit(repository,'master',listing(commit+'\trefs/heads/master\n')),commit)
        for text in ['',commit[:39]+'\trefs/heads/master\n',commit+'\trefs/heads/other\n',
                     commit+'\trefs/heads/master\n'+commit+'\trefs/heads/master\n']:
            with self.subTest(text=text),self.assertRaisesRegex(ValueError,'commit unavailable'):
                engine_commit(repository,'master',listing(text))
        for bad in ['http://github.com/smogon/damage-calc','https://example.com/smogon/damage-calc',repository+'/tree/x']:
            with self.subTest(repository=bad),self.assertRaisesRegex(ValueError,'repository or branch'):
                engine_commit(bad,'master',listing(''))
        with self.assertRaisesRegex(ValueError,'repository or branch'):engine_commit(repository,'--upload-pack=x',listing(''))
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp);(root/'calc').mkdir();(root/'LICENSE').write_text('The MIT License (MIT)')
            package={'name':'@smogon/calc','license':'MIT','version':'0.12.0'}
            write=lambda **changes:(root/'calc/package.json').write_text(json.dumps({**package,**changes}))
            write();self.assertEqual(verify_engine_source(root,'@smogon/calc'),'0.12.0')
            for changes in [{'name':'other'},{'license':'GPL-3.0'},{'version':'0.12.0-beta'}]:
                write(**changes)
                with self.subTest(changes=changes),self.assertRaisesRegex(ValueError,'package or license'):
                    verify_engine_source(root,'@smogon/calc')
            write();(root/'LICENSE').write_text('All rights reserved')
            with self.assertRaisesRegex(ValueError,'source license'):verify_engine_source(root,'@smogon/calc')

    def test_csv_percentage_loss_is_rejected_even_when_rows_and_ranks_are_intact(self):
        fixture=ROOT/'tests/fixtures/furfrou-usage.csv'
        original=list(csv.DictReader(io.StringIO(fixture.read_text())))
        form={'saved_name':'Furfrou','showdown_name':'Furfrou','form_kind':'Base',
              'hp':150,'attack':100,'defense':100,'sp_attack':100,'sp_defense':100,'speed':100,
              'image_path':'pokemon_champions_assets/pokemon/Furfrou.png','types':['Normal'],'abilities':'Fur Coat'}
        record={'showdownName':'Furfrou','summary':{'forms':[form]},'learnableMoveNames':['Tackle'],
                'battleDataCsvs':[{'season':'Current','format':'Singles','path':'Singles/Furfrou.csv'}]}
        source={'pokemon':[record],'generatedAt':'fixture'}
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp);shutil.copytree(ROOT/'data',root/'data');shutil.copytree(ROOT/'vendor',root/'vendor')
            path=root/'csv/Singles/Furfrou.csv';path.parent.mkdir(parents=True)
            shutil.copyfile(fixture,path)
            roster=payload(ROOT/'data/champions-roster.js')
            species=next(p for p in roster['pokemon'] if p['id']=='Furfrou')
            built=build(source,path.parent.parent)['pokemon'][0]
            species['usage']['Singles']=built['usage']['Singles']
            baseline=root/'previous'
            (baseline/'data').mkdir(parents=True)
            shutil.copyfile(root/'data/meta-usage.js',baseline/'data/meta-usage.js')
            roster_file='data/champions-roster.js'
            (baseline/roster_file).write_text('window.CHAMPIONS_ROSTER = '+json.dumps(roster)+';')
            for source_category,category in [('stat_points','spreads'),('move','moves'),('held_item','items'),('ability','abilities'),('stat_alignment','natures')]:
                ranks=[row['rank'] for row in original if row['category']==source_category]
                for blank_ranks in ([ranks,['2']] if len(ranks)>1 else [ranks]):
                    with self.subTest(category=category,blank_ranks=blank_ranks):
                        rows=[dict(row) for row in original]
                        for row in rows:
                            if row['category']==source_category and row['rank'] in blank_ranks:row['percentage']=''
                        with path.open('w') as file:
                            writer=csv.DictWriter(file,fieldnames=rows[0].keys());writer.writeheader();writer.writerows(rows)
                        species['usage']['Singles']=build(source,path.parent.parent)['pokemon'][0]['usage']['Singles']
                        self.assertEqual([row['rank'] for row in species['usage']['Singles'][category]],list(range(1,len(ranks)+1)))
                        (root/roster_file).write_text('window.CHAMPIONS_ROSTER = '+json.dumps(roster)+';')
                        error=f'no usable {category} percentages' if blank_ranks==ranks else f'missing {category} percentage at rank 2'
                        with self.assertRaisesRegex(ValueError,'Furfrou Singles: '+error):
                            validate(root,baseline_root=baseline,verified_usage=True)

    def test_monthly_usage_rejects_interior_gaps_duplicates_and_malformed_rows(self):
        table=TABLE.decode()
        cases=[table.replace(' | 2 | Species2 | 0.5% | 10 |\n',''),
               table.replace(' | 2 | Species2 |',' | 1 | Species2 |'),
               table.replace('Species2 |','Species-1 |'),
               table.replace(' | 2 | Species2 | 0.5% |',' | 2 | Species2 | broken |')]
        for text in cases:
            with self.subTest(text=text[:120]),self.assertRaises(ValueError):parse_usage(text)
        self.assertEqual(len(parse_usage(table)),100)
        def fetch(url):return cases[0].encode() if url.endswith('.txt') else self.fetch(url)
        with self.assertRaisesRegex(RuntimeError,'refusing silent fallback.*consecutive'):
            snapshot(discover=True,fetcher=fetch,minimum_species=90)

    def test_stored_monthly_usage_rejects_one_missing_interior_rank(self):
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp);shutil.copytree(ROOT/'data',root/'data');shutil.copytree(ROOT/'vendor',root/'vendor')
            meta=payload(root/'data/meta-usage.js')
            records=meta['formats']['Doubles']['species']
            del records[next(key for key,row in records.items() if row['rank']==2)]
            (root/'data/meta-usage.js').write_text('window.META_USAGE = '+json.dumps(meta)+';')
            with self.assertRaisesRegex(ValueError,'unique and consecutive'):validate(root)

    def test_csv_body_identity_must_match_source_record_including_shared_forms(self):
        record={'showdownName':'Venusaur','summary':{'forms':[]},'battleDataCsvs':[
            {'season':'Current','format':'Singles','path':'Singles/Venusaur.csv'}]}
        for name,kind in [('Venusaur','Base'),('Venusaur-Mega','Mega')]:
            record['summary']['forms'].append({'saved_name':name,'showdown_name':name,'form_kind':kind,
                'hp':100,'attack':100,'defense':100,'sp_attack':100,'sp_defense':100,'speed':100,
                'image_path':'pokemon_champions_assets/pokemon/test.png','types':['Grass','Poison'],'abilities':'Overgrow'})
        with tempfile.TemporaryDirectory() as temp:
            path=Path(temp)/'Singles/Venusaur.csv';path.parent.mkdir()
            path.write_text('pokemon,column_position,category,rank,name,percentage\nVenusaur,10,ability,1,Overgrow,100%\n')
            self.assertEqual(len(build({'pokemon':[record],'generatedAt':'2026-11-20'},temp)['pokemon']),2)
            for body in ['Furfrou,10,ability,1,Fur Coat,100%',
                         'Venusaur,10,ability,1,Overgrow,100%\nFurfrou,10,move,1,Cotton Guard,67.9%']:
                path.write_text('pokemon,column_position,category,rank,name,percentage\n'+body+'\n')
                with self.assertRaisesRegex(ValueError,'CSV species mismatch.*Venusaur Singles.*Furfrou'):
                    build({'pokemon':[record],'generatedAt':'2026-11-20'},temp)

    def test_complete_furfrou_csv_cannot_be_imported_as_gogoat(self):
        fixture=ROOT/'tests/fixtures/furfrou-usage.csv'
        record={'showdownName':'Gogoat','summary':{'forms':[]},'battleDataCsvs':[
            {'season':'Current','format':'Singles','path':'Singles/Gogoat.csv'}]}
        with tempfile.TemporaryDirectory() as temp:
            path=Path(temp)/'Singles/Gogoat.csv';path.parent.mkdir();shutil.copyfile(fixture,path)
            with self.assertRaisesRegex(ValueError,'CSV species mismatch.*Gogoat Singles.*Furfrou'):
                build({'pokemon':[record],'generatedAt':'2026-11-20'},temp)

    def fetch(self,url):
        if url=='https://www.smogon.com/stats/':return b'<a href="2026-11/"><a href="2026-10/">'
        if url.endswith('/'):return INDEX.encode()
        return TABLE

    def test_transport_failure_in_newer_month_cannot_silently_use_older_month(self):
        def fetch(url):
            if '2026-11/' in url and url.endswith('.txt'):raise OSError('HTTP 429')
            return self.fetch(url)
        with self.assertRaisesRegex(RuntimeError,'2026-11.*refusing silent fallback.*429'):snapshot(discover=True,fetcher=fetch)

    def test_one_row_successful_http_response_is_not_a_complete_usage_snapshot(self):
        def fetch(url):return b'Total battles: 1000\n | 1 | Kingambit | 20% | 10 |' if url.endswith('.txt') else self.fetch(url)
        with self.assertRaisesRegex(RuntimeError,'Incomplete usage table'):snapshot(discover=True,fetcher=fetch)

    def test_month_without_a_published_pair_is_an_explicit_normal_fallback(self):
        def fetch(url):return b'<a href="unrelated-format-1630.txt">' if url=='https://www.smogon.com/stats/2026-11/' else self.fetch(url)
        data=snapshot(discover=True,fetcher=fetch)
        self.assertEqual(data['formats']['Singles']['month'],'2026-10')
        self.assertEqual(data['discovery']['skippedUnpublishedFormats'][0]['month'],'2026-11')

    def test_empty_or_challenge_archive_page_is_not_treated_as_unpublished(self):
        def fetch(url):return b'<html>Service unavailable</html>' if url=='https://www.smogon.com/stats/2026-11/' else self.fetch(url)
        with self.assertRaisesRegex(RuntimeError,'completeness cannot be verified'):snapshot(discover=True,fetcher=fetch)

    def test_mixed_quote_links_select_the_actual_newer_published_pair(self):
        def fetch(url):
            if url=='https://www.smogon.com/stats/':return b"<a href='2026-11/'><a href=2026-10/>"
            if url.endswith('/'):
                return b"<a href='gen9championsbssregmc-1630.txt'><a href='gen9championsvgc2026regmc-1630.txt'><a href=\"other-1630.txt\">"
            return TABLE
        data=snapshot(discover=True,fetcher=fetch)
        self.assertEqual(data['formats']['Singles']['month'],'2026-11')
        self.assertEqual(data['discovery']['skippedUnpublishedFormats'],[])

    def test_missing_format_and_empty_category_are_rejected_with_identity(self):
        for mutation,format in [('format','Singles'),('category','Doubles')]:
            with tempfile.TemporaryDirectory() as temp:
                root=Path(temp);shutil.copytree(ROOT/'data',root/'data');shutil.copytree(ROOT/'vendor',root/'vendor')
                roster=payload(root/'data/champions-roster.js')
                species=next(p for p in roster['pokemon'] if format in p['usage'])
                if mutation=='format':del species['usage'][format]
                else:species['usage'][format]['spreads']=[]
                (root/'data/champions-roster.js').write_text('window.CHAMPIONS_ROSTER = '+json.dumps(roster)+';')
                with self.assertRaisesRegex(ValueError,f'{species["id"]}.*{format}'):validate(root)

    def test_a_plausible_but_large_meta_coverage_drop_needs_review(self):
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp);shutil.copytree(ROOT/'data',root/'data');shutil.copytree(ROOT/'vendor',root/'vendor')
            meta=payload(root/'data/meta-usage.js')
            meta['formats']['Doubles']['species']=dict(list(meta['formats']['Doubles']['species'].items())[:150])
            (root/'data/meta-usage.js').write_text('window.META_USAGE = '+json.dumps(meta)+';')
            with self.assertRaisesRegex(ValueError,'Doubles: meta coverage fell'):validate(root)

    def test_missing_replaced_species_and_nonempty_truncation_need_review(self):
        for mutation in ['missing','replacement','truncated']:
            with tempfile.TemporaryDirectory() as temp:
                root=Path(temp);shutil.copytree(ROOT/'data',root/'data');shutil.copytree(ROOT/'vendor',root/'vendor')
                roster=payload(root/'data/champions-roster.js')
                if mutation=='missing':roster['pokemon']=[p for p in roster['pokemon'] if p['id']!='Gogoat']
                elif mutation=='replacement':next(p for p in roster['pokemon'] if p['id']=='Gogoat')['id']='UnexpectedReplacement'
                else:
                    species=next(p for p in roster['pokemon']
                                 if len(p['usage'].get('Doubles',{}).get('spreads',[]))>=5
                                 and (p['usage']['Doubles']['spreads'][0]['percent'] or 0)<95)
                    species['usage']['Doubles']['spreads']=species['usage']['Doubles']['spreads'][:1]
                (root/'data/champions-roster.js').write_text('window.CHAMPIONS_ROSTER = '+json.dumps(roster)+';')
                with self.assertRaisesRegex(ValueError,'Gogoat|Doubles: spreads sharply reduced'):validate(root)

    def test_concentrated_but_complete_distribution_is_not_called_truncated(self):
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp);shutil.copytree(ROOT/'data',root/'data');shutil.copytree(ROOT/'vendor',root/'vendor')
            roster=payload(root/'data/champions-roster.js')
            usage=next(p['usage']['Doubles'] for p in roster['pokemon']
                       if len(p['usage'].get('Doubles',{}).get('spreads',[]))>=5)
            usage['spreads']=usage['spreads'][:1];usage['spreads'][0]['percent']=100
            (root/'data/champions-roster.js').write_text('window.CHAMPIONS_ROSTER = '+json.dumps(roster)+';')
            validate(root)

    def test_interior_rank_gaps_are_rejected_but_short_consecutive_lists_are_valid(self):
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp);shutil.copytree(ROOT/'data',root/'data');shutil.copytree(ROOT/'vendor',root/'vendor')
            original=payload(root/'data/champions-roster.js')
            for category in ['moves','items','abilities','natures','spreads']:
                roster=json.loads(json.dumps(original))
                species=next(p for p in roster['pokemon']
                             if len(p['usage'].get('Doubles',{}).get(category,[]))>=3)
                del species['usage']['Doubles'][category][1]
                (root/'data/champions-roster.js').write_text('window.CHAMPIONS_ROSTER = '+json.dumps(roster)+';')
                with self.assertRaisesRegex(ValueError,'nonconsecutive '+category+' ranks'):validate(root)
            roster=json.loads(json.dumps(original))
            usage=next(p['usage']['Doubles'] for p in roster['pokemon']
                       if len(p['usage'].get('Doubles',{}).get('spreads',[]))>=3)
            usage['spreads']=usage['spreads'][:-1]
            (root/'data/champions-roster.js').write_text('window.CHAMPIONS_ROSTER = '+json.dumps(roster)+';')
            validate(root)
