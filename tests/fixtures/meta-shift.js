/* Test-only changes to usage rankings, builds, and coverage. */
(data, kind, shifted, fixtures) => {
  if (kind === 'roster') {
    if (shifted) for (const format of ['Singles', 'Doubles']) {
      const maximum = Math.max(...data.pokemon.map(p => p.usage?.[format]?.rank || 0));
      for (const species of data.pokemon) {
        const usage = species.usage?.[format];
        if (!usage) continue;
        // Choose by ID, not roster position: a newly added Pokémon must not
        // change which existing forms lose their usage or items.
        const index = [...species.id].reduce((hash, character) => (hash * 31 + character.charCodeAt(0)) % 100003, 7);
        if (index % 7 === (format === 'Singles' ? 0 : 3)) {
          delete species.usage[format];
          species.expectedUsageFormats = species.expectedUsageFormats?.filter(value => value !== format);
          continue;
        }
        if (index % 9 === 2) {
          usage.items = [];
          usage.itemsReported = false;
        }
        usage.rank = maximum + 1 - usage.rank;
        for (const category of ['moves', 'items', 'abilities', 'natures', 'spreads']) {
          const rows = usage[category] || [], percentages = rows.map(row => row.percent).reverse();
          rows.forEach((row, i) => { row.percent = percentages[i]; row.rank = rows.length - i; });
          rows.sort((a, b) => a.rank - b.rank);
        }
        for (const row of usage.spreads || []) {
          const i = row.investment;
          [i.atk, i.spa] = [i.spa, i.atk];
          [i.def, i.spd] = [i.spd, i.def];
        }
      }
    }
    // Named regression scenarios are intentionally independent of the current ladder.
    for (const species of data.pokemon) if (fixtures[species.name]) species.usage = fixtures[species.name];
  } else if (shifted) {
    for (const format of Object.values(data.formats)) {
      const rows = Object.values(format.species), values = rows.map(row => row.percent).reverse();
      rows.forEach((row, i) => { row.percent = values[i]; row.rank = rows.length + 1 - row.rank; });
    }
  }
}
