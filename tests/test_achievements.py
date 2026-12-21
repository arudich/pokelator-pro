import json
import unittest
from pathlib import Path

import test_app as app_tests


class AchievementTests(unittest.TestCase):
    setUpClass = classmethod(app_tests.AppTests.setUpClass.__func__)
    tearDownClass = classmethod(app_tests.AppTests.tearDownClass.__func__)
    setUp = app_tests.AppTests.setUp
    tearDown = app_tests.AppTests.tearDown
    load = app_tests.AppTests.load
    evaluate = app_tests.AppTests.evaluate

    def open(self):
        self.load()
        self.page.locator('#achievementsButton').click()

    def numbers(self):
        return [int(value) for value in self.page.locator('.achievement-tile').evaluate_all('tiles=>tiles.map(tile=>tile.dataset.achievement)')]

    def test_estimated_share_matches_the_reference_sheet(self):
        # The owner's sheet: 262 ranked forms; share(r) = (1/r + ... + 1/262) / 262.
        self.load()
        shares=self.evaluate('[1,2,24,10,157,8].map(rank=>Achievements.share(rank,262))')
        self.assertAlmostEqual(shares[0],0.02346,places=5)
        self.assertAlmostEqual(shares[1],0.01965,places=5)
        self.assertAlmostEqual(shares[2]+shares[3],0.0219,places=4)   # two forms ranked 24 and 10
        self.assertAlmostEqual(shares[4]+shares[5],0.0155,places=4)   # two forms ranked 157 and 8
        self.assertAlmostEqual(self.evaluate('Array.from({length:262},(_,i)=>Achievements.share(i+1,262)).reduce((a,b)=>a+b)'),1)
        self.assertEqual(self.evaluate('[0,263,1.5].map(rank=>Achievements.share(rank,262))'),[0,0,0])

    def test_forms_combine_into_one_pokemon_with_one_usage_measure(self):
        self.load()
        form=lambda name,id,rank=None,record=None,mega=False:{'name':name,'id':id,'isMega':mega,
            'usage':{'Doubles':{'name':record or id,'rank':rank}} if rank else {}}
        catalog=[form('Mega Charizard X','Charizard-Mega-X',2,'Charizard',True),form('Charizard','Charizard',2),
                 form('Alolan Raichu','Raichu-Alola',1),form('Raichu','Raichu',4),form('Pikachu','Pikachu',3),form('Ditto','Ditto')]
        result=self.evaluate("""catalog=>{
          const numbers={Charizard:6,Raichu:26,Pikachu:25,Ditto:132};
          const entries=Achievements.species(catalog,form=>{const species=form.id.split('-')[0];return {number:numbers[species],species};});
          const measures=Achievements.usage(entries,'Doubles');
          return {entries:entries.map(entry=>[entry.number,entry.name,entry.icon.name,entry.forms.length]),
            measures:entries.map(entry=>measures.get(entry.number)),
            usage:Achievements.sorted(entries,'usage',measures).map(entry=>entry.name),
            dex:Achievements.sorted(entries,'dex',measures).map(entry=>entry.name)};
        }""",catalog)
        # One box per Pokémon, shown as its ordinary form, never a Mega.
        self.assertEqual(result['entries'],[[6,'Charizard','Charizard',2],[25,'Pikachu','Pikachu',1],
                                            [26,'Raichu','Raichu',2],[132,'Ditto','Ditto',1]])
        share=lambda rank:sum(1/k for k in range(rank,5))/4
        charizard,pikachu,raichu,ditto=result['measures']
        # A Mega shares its base form's usage record, so it is counted once.
        self.assertEqual(charizard['ranks'],[2]);self.assertAlmostEqual(charizard['share'],share(2))
        # Separately ranked forms are added together.
        self.assertEqual(raichu['ranks'],[1,4]);self.assertAlmostEqual(raichu['share'],share(1)+share(4))
        self.assertAlmostEqual(pikachu['share'],share(3))
        self.assertEqual((ditto['ranks'],ditto['share']),([],None))
        self.assertEqual(result['usage'],['Raichu','Charizard','Pikachu','Ditto'])
        self.assertEqual(result['dex'],['Charizard','Pikachu','Raichu','Ditto'])

    def test_view_lists_each_pokemon_once_in_dex_order(self):
        self.open()
        self.assertEqual(self.page.locator('#achievementsButton').get_attribute('aria-pressed'),'true')
        self.assertTrue(self.page.locator('#achievementsPanel').is_visible())
        for selector in ['.our-team-panel','.battle-panel','.opponent-panel','#teamBuilderPanel']:
            self.assertFalse(self.page.locator(selector).is_visible(),selector)
        numbers=self.numbers()
        expected=sorted(set(self.evaluate('pokerData.map(pokedexNumber)')))
        self.assertEqual(numbers,expected)
        self.assertEqual(self.page.locator('#achievementSort').input_value(),'dex')
        self.assertEqual(self.page.locator('#achievementCount').inner_text(),f'0 / {len(expected)} achieved')
        names=self.evaluate('achievementEntries.map(entry=>entry.name)')
        self.assertEqual(len(set(names)),len(names))
        # Every box is named for the Pokémon, never for a form or a Mega.
        forms=set(self.evaluate('[...calc.Generations.get(9).species].filter(s=>s.baseSpecies).map(s=>s.name)'))
        self.assertFalse([name for name in names if name in forms or name.startswith('Mega ')])
        self.assertFalse(self.evaluate('achievementEntries.filter(entry=>entry.icon.isMega).map(entry=>entry.name)'))
        self.page.locator('#battleViewButton').click()
        self.assertFalse(self.page.locator('#achievementsPanel').is_visible())
        self.assertTrue(self.page.locator('.our-team-panel').is_visible())

    def test_alphabetical_and_smogon_usage_sorts(self):
        self.open()
        sort=self.page.locator('#achievementSort')
        self.assertEqual(sort.locator('option').evaluate_all('options=>options.map(option=>option.value)'),['dex','usage','smogon','name'])
        self.assertEqual(sort.locator('option').all_inner_texts(),['Pokédex','Usage (Champions)','Usage (Smogon)','Alphabetical'])
        sort.select_option('name')
        expected=self.evaluate("[...achievementEntries].sort((a,b)=>a.name.localeCompare(b.name) || a.number-b.number).map(entry=>entry.number)")
        self.assertEqual(self.numbers(),expected)
        sort.select_option('smogon')
        for format in ['Doubles','Singles']:
            self.page.locator(f'[data-format="{format}"]').click()
            expected=self.evaluate("""()=>{
              const total=entry=>{const records=new Set(entry.forms.map(pokemonUsageReference).filter(Boolean));
                return records.size ? [...records].reduce((sum,record)=>sum+record.percent,0) : null;};
              return achievementEntries.map(entry=>[entry.number,total(entry)])
                .sort((a,b)=>(b[1] ?? -1)-(a[1] ?? -1) || a[0]-b[0]).map(row=>row[0])}""")
            self.assertEqual(self.numbers(),expected,format)
        self.page.reload()
        self.page.wait_for_selector('.achievement-tile')
        self.assertEqual(self.page.locator('#achievementSort').input_value(),'smogon')
        self.assertFalse(self.errors)

    def test_usage_sort_follows_the_selected_format(self):
        self.open()
        self.page.locator('#achievementSort').select_option('usage')
        for format in ['Doubles','Singles']:
            self.page.locator(f'[data-format="{format}"]').click()
            shown=self.numbers()
            expected=self.evaluate("""format=>{
              const ranks=new Map();
              for(const species of pokerData){const usage=species.usage?.[format];if(usage?.rank) ranks.set(usage.name,usage.rank);}
              const count=Math.max(...ranks.values()),share=rank=>{let sum=0;for(let k=rank;k<=count;k++)sum+=1/k;return sum/count;};
              const totals=new Map(),seen=new Set();
              for(const species of pokerData){
                const number=pokedexNumber(species),usage=species.usage?.[format];
                if(!totals.has(number)) totals.set(number,null);
                if(!usage?.rank || seen.has(usage.name)) continue;
                seen.add(usage.name);totals.set(number,(totals.get(number) || 0)+share(usage.rank));
              }
              return [...totals].sort((a,b)=>(b[1] ?? -1)-(a[1] ?? -1) || a[0]-b[0]).map(([number])=>number);
            }""",format)
            self.assertEqual(shown,expected,format)

    def test_click_marks_100_wins_and_survives_reload(self):
        self.open()
        first,second=self.numbers()[:2]
        tile=self.page.locator(f'[data-achievement="{first}"]')
        plain=tile.evaluate('tile=>getComputedStyle(tile).backgroundImage')
        tile.click()
        tile=self.page.locator(f'[data-achievement="{first}"]')
        self.assertEqual(tile.get_attribute('aria-pressed'),'true')
        rainbow=tile.evaluate('tile=>getComputedStyle(tile).backgroundImage')
        self.assertNotEqual(rainbow,plain)
        self.assertGreaterEqual(rainbow.count('rgb('),7)
        self.assertEqual(json.loads(self.evaluate("localStorage.getItem('pokelator-pro-achievements-v1')"))['achieved'],[first])
        self.page.reload();self.page.wait_for_selector('.achievement-tile')
        self.assertEqual(self.page.locator('.achievement-tile.achieved').evaluate_all('tiles=>tiles.map(tile=>Number(tile.dataset.achievement))'),[first])
        self.assertTrue(self.page.locator('#achievementCount').inner_text().startswith('1 / '))
        # Display options keep either group, and clicking again clears the mark.
        self.page.locator('#achievementShowUnachieved').uncheck()
        self.assertEqual(self.numbers(),[first])
        self.page.locator('#achievementShowUnachieved').check();self.page.locator('#achievementShowAchieved').uncheck()
        self.assertNotIn(first,self.numbers());self.assertIn(second,self.numbers())
        self.page.locator('#achievementShowUnachieved').uncheck()
        self.assertIn('No Pokémon match',self.page.locator('#achievementGrid').inner_text())
        self.page.locator('#achievementShowAchieved').check()
        self.page.locator(f'[data-achievement="{first}"]').click()
        self.assertEqual(self.page.locator('.achievement-tile').count(),0)
        self.assertEqual(json.loads(self.evaluate("localStorage.getItem('pokelator-pro-achievements-v1')"))['achieved'],[])

    def test_export_lists_every_pokemon_and_import_restores_it(self):
        self.open()
        chosen=self.numbers()[2:4]
        for number in chosen:self.page.locator(f'[data-achievement="{number}"]').click()
        with self.page.expect_download() as download:self.page.locator('#achievementExportButton').click()
        self.assertEqual(download.value.suggested_filename,'pokelator-achievements.json')
        data=json.loads(Path(download.value.path()).read_text())
        names=self.evaluate('achievementEntries.map(entry=>entry.name)')
        self.assertEqual((data['type'],data['version'],list(data['pokemon'])),('pokelator-pro-achievements',1,names))
        self.assertEqual(sorted(name for name,done in data['pokemon'].items() if done),
                         sorted(self.evaluate('numbers=>achievementEntries.filter(entry=>numbers.includes(entry.number)).map(entry=>entry.name)',chosen)))
        for number in chosen:self.page.locator(f'[data-achievement="{number}"]').click()
        self.assertEqual(self.page.locator('.achievement-tile.achieved').count(),0)
        upload=lambda packet:self.page.locator('#achievementImportInput').set_input_files(
            {'name':'achievements.json','mimeType':'application/json','buffer':json.dumps(packet).encode()})
        upload({**data,'pokemon':{**data['pokemon'],'Not A Pokémon':True}})
        self.page.wait_for_selector('.achievement-tile.achieved')
        self.assertEqual(sorted(self.page.locator('.achievement-tile.achieved').evaluate_all('tiles=>tiles.map(tile=>Number(tile.dataset.achievement))')),sorted(chosen))
        self.assertIn('Ignored 1 unknown name: Not A Pokémon',self.page.locator('#achievementStatus').inner_text())
        for packet in [{'type':'pokelator-pro-teams','version':1,'teams':[]},{**data,'version':2},{**data,'pokemon':{names[0]:'yes'}}]:
            upload(packet)
            self.page.wait_for_function("document.getElementById('achievementStatus').textContent.startsWith('Import failed')")
            self.assertEqual(self.page.locator('.achievement-tile.achieved').count(),2)
            self.evaluate("achievementMessage('')")


if __name__=='__main__':unittest.main()
