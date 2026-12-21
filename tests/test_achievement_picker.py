import unittest

from playwright.sync_api import expect

import test_app as app_tests


class AchievementPickerTests(unittest.TestCase):
    setUpClass = classmethod(app_tests.AppTests.setUpClass.__func__)
    tearDownClass = classmethod(app_tests.AppTests.tearDownClass.__func__)
    setUp = app_tests.AppTests.setUp
    tearDown = app_tests.AppTests.tearDown
    load = app_tests.AppTests.load
    evaluate = app_tests.AppTests.evaluate

    def open_grid(self):
        self.page.locator('#teamGridButton').click()
        grid=self.page.locator('#pokemonGridResults')
        expect(grid).to_be_visible()
        return grid

    def grid_state(self):
        return self.evaluate("""()=>{const rows=gridUsagePicker.items.filter(item=>!item.savedBuild);
          return {count:rows.length,achieved:rows.filter(item=>achievements.achieved.has(pokedexNumber(item))).length}}""")

    def test_grid_button_opens_every_pokemon_and_marks_achieved_images(self):
        self.load()
        total=self.evaluate('pokemonCatalog.length')
        marked=self.evaluate("""()=>{const numbers=[...new Set(pokemonCatalog.map(pokedexNumber))].slice(0,3);
          numbers.forEach(number=>achievements.achieved.add(number));
          return pokemonCatalog.filter(species=>numbers.includes(pokedexNumber(species))).length}""")
        search=self.page.locator('#teamPokemonInput')
        search.click()
        picker=self.page.locator('#searchResults')
        expect(picker).to_be_visible()
        self.assertEqual(picker.get_by_role('button',name='Grid',exact=True).count(),0)
        self.assertEqual(picker.locator('.search-item.achieved').count(),
            self.evaluate('activeUsagePicker.items.filter(item=>achievements.achieved.has(pokedexNumber(item))).length'))
        search.press('Escape')
        self.assertEqual(self.page.locator('.team-add-row button').all_inner_texts(),['Filters','Add','Grid'])

        grid=self.open_grid()
        self.assertEqual(self.grid_state(),{'count':total,'achieved':marked})
        self.assertEqual(grid.locator('.search-item.achieved').count(),
            self.evaluate('gridUsagePicker.items.filter(item=>achievements.achieved.has(pokedexNumber(item))).length'))
        # The rainbow border is on the image, not on the whole row.
        styles=grid.locator('.search-item.achieved').first.evaluate("""row=>{const image=getComputedStyle(row.querySelector('.search-item-image'));
          const plain=getComputedStyle(document.querySelector('#pokemonGridResults .search-item:not(.achieved)'));
          return {image:image.backgroundImage,width:image.borderTopWidth,row:getComputedStyle(row).backgroundImage,plain:plain.backgroundImage}}""")
        self.assertIn('linear-gradient',styles['image'])
        self.assertEqual(styles['width'],'2px')
        self.assertEqual(styles['row'],styles['plain'])
        self.page.locator('#teamGridButton').click()
        expect(grid).to_be_hidden()
        self.assertFalse(self.errors)

    def test_trophy_filter_cycles_through_three_modes(self):
        self.load()
        total=self.evaluate('pokemonCatalog.length')
        marked=self.evaluate("""()=>{const number=pokedexNumber(pokemonCatalog[0]);achievements.achieved.add(number);
          return pokemonCatalog.filter(species=>pokedexNumber(species)===number).length}""")
        grid=self.open_grid()
        trophy=grid.locator('[data-filter-chip="achievements"]')
        expect(trophy).to_have_attribute('aria-pressed','false')
        self.assertEqual(trophy.locator('svg').count(),1)
        self.assertEqual(grid.get_by_role('button',name='Reset Filters',exact=True).count(),0)
        trophy.click()
        expect(trophy).to_have_attribute('data-achievement-mode','hide')
        expect(trophy).to_have_attribute('aria-pressed','true')
        self.assertEqual(self.grid_state(),{'count':total-marked,'achieved':0})
        trophy.click()
        expect(trophy).to_have_attribute('data-achievement-mode','only')
        self.assertEqual(self.grid_state(),{'count':marked,'achieved':marked})
        controls=grid.locator('.picker-controls button').all_inner_texts()
        self.assertEqual(controls[controls.index('Reset Filters')+1],'Show Base Stats')
        trophy.click()
        expect(trophy).to_have_attribute('data-achievement-mode','')
        self.assertEqual(self.grid_state(),{'count':total,'achieved':marked})

        # The same three modes are offered in the Filters menu.
        self.page.locator('#teamGridButton').click()
        self.page.locator('.our-team-panel .pokemon-filter-toggle').click()
        panel=self.page.locator('#teamPokemonInputFilters')
        panel.locator('[data-filter-section=achievements]>summary').click()
        self.assertEqual(panel.locator('[data-filter-achievement]').evaluate_all('buttons=>buttons.map(button=>button.dataset.filterAchievement)'),['','hide','only'])
        panel.locator('[data-filter-achievement=only]').click()
        panel.locator('[data-filter-apply]').click()
        self.assertEqual(self.evaluate("activeUsagePicker.items.filter(item=>!item.savedBuild).length"),marked)
        self.assertFalse(self.errors)

    def test_grid_filter_row_applies_changes_immediately_and_view_change_closes_it(self):
        self.load()
        total=self.evaluate('pokemonCatalog.length')
        grid=self.open_grid()
        panel=self.page.locator('#teamPokemonInputFilters')
        self.assertEqual(grid.locator('[data-filter-chip]').evaluate_all('chips=>chips.map(chip=>chip.dataset.filterChip)'),
            ['moves','abilities','types','resists','stabTargets','priority','sort','achievements'])
        self.assertEqual(grid.get_by_role('button',name='Edit filters').count(),0)
        chip=grid.locator('[data-filter-chip="types"]')
        chip.click()
        expect(panel).to_be_visible()
        self.assertTrue(panel.evaluate("el=>el.matches(':popover-open')"))
        self.assertEqual(panel.locator('[data-filter-section]').evaluate_all('sections=>sections.map(section=>section.dataset.filterSection)'),['types'])
        self.assertEqual(panel.locator('[data-filter-apply]').count(),0)
        button=panel.locator('[data-filter-type="types"]').first
        chosen=button.get_attribute('data-type')
        button.click()
        expect(panel).to_be_visible()
        expected=self.evaluate('type=>pokemonCatalog.filter(species=>species.types.includes(type)).length',chosen)
        self.assertLess(expected,total)
        self.assertEqual(self.grid_state()['count'],expected)
        expect(grid.locator('[data-filter-chip="types"]')).to_have_attribute('aria-pressed','true')
        expect(grid.locator('[data-filter-chip="types"]')).to_contain_text(chosen)
        grid.get_by_role('button',name='Reset Filters',exact=True).click()
        expect(panel).to_be_hidden()
        self.assertEqual(self.grid_state()['count'],total)

        grid.locator('[data-filter-chip="types"]').click()
        expect(panel).to_be_visible()
        self.page.locator('#achievementsButton').dispatch_event('click')
        expect(grid).to_be_hidden()
        expect(panel).to_be_hidden()
        self.assertIsNone(self.evaluate('gridUsagePicker'))
        self.assertFalse(self.errors)

    def test_picker_sorts_by_champions_usage_by_default_and_smogon_on_request(self):
        self.load()
        result=self.evaluate("""()=>{
          const rows=buildTeamSearchResults('').filter(row=>!row.savedBuild);
          const champions=rows.map(row=>[row.pickerSort,row.pickerSortValue ?? null,getUsage(row)?.rank ?? null]);
          teamPokemonFilters.sort='usage';
          const smogon=buildTeamSearchResults('').filter(row=>!row.savedBuild).map(row=>[row.pickerSort,row.pickerSortValue ?? null,pokemonUsageReference(row)?.rank ?? null]);
          const active=teamPokemonFilters.active;teamPokemonFilters.reset();
          return {champions,smogon,active,resetActive:teamPokemonFilters.active,sort:teamPokemonFilters.sort}}""")
        for key,name in [('champions','champions'),('smogon','usage')]:
            rows=result[key]
            self.assertTrue(rows and all(row[0]==name and row[1]==row[2] for row in rows),key)
            ranked=[row[1] for row in rows if row[1] is not None]
            self.assertEqual(ranked,sorted(ranked))
            self.assertTrue(all(row[1] is None for row in rows[len(ranked):]))
        self.assertTrue(result['active'])
        self.assertFalse(result['resetActive'])
        self.assertEqual(result['sort'],'champions')
        self.page.locator('#teamPokemonInput').click()
        picker=self.page.locator('#searchResults')
        self.assertIn('Champions battle data ranking',picker.locator('.choice-source').first.inner_text())
        first=self.evaluate("activeUsagePicker.items[0].pickerSortValue")
        expect(picker.locator('.choice-heading small').first).to_have_text(f'#{first} Champions')
        self.page.locator('#teamPokemonInput').press('Escape')
        self.page.locator('.our-team-panel .pokemon-filter-toggle').click()
        panel=self.page.locator('#teamPokemonInputFilters')
        panel.locator('[data-filter-section=sort]>summary').click()
        self.assertEqual(panel.locator('[data-filter-sort]').all_inner_texts()[:2],['Usage (Champions)','Usage (Smogon)'])
        self.assertFalse(self.errors)


if __name__ == '__main__':
    unittest.main()
