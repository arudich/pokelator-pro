"""Reduce a downloaded Champions index to the fields used by the static app.

Download https://championsbattledata.com/data/pokemon-index.json, then run:
    python3 scripts/build_roster.py /path/to/pokemon-index.json /path/to/usage-cache
The upstream 'baseStats' values are uninvested level-50 stats, not species bases.
"""
import json
import csv
import sys
import re
import unicodedata
from pathlib import Path

USAGE_CATEGORIES = {'move': 'moves', 'held_item': 'items', 'ability': 'abilities',
                    'stat_alignment': 'natures', 'stat_points': 'spreads'}
SPREAD_LABELS = {'hp': 'HP', 'atk': 'Atk', 'def': 'Def', 'spa': 'SpA', 'spd': 'SpD', 'spe': 'Spe'}


def verify_usage_summary(reference, summaries, species):
    if reference.keys() != summaries.keys():
        raise ValueError(f'{species}: current usage CSV formats disagree with the source index')
    for format, usage in reference.items():
        summary = summaries[format]
        if usage['rank'] != summary.get('position'):
            raise ValueError(f'{species} {format}: usage rank disagrees with the source index')
        for source_category, category in USAGE_CATEGORIES.items():
            rows = usage[category]
            if category == 'spreads':
                values = [' / '.join(f'{label} {row["investment"][stat]}'
                                     for stat, label in SPREAD_LABELS.items()) for row in rows]
            else:
                values = [row['name'] for row in rows]
            expected = summary['values'].get(source_category, [])
            top = summary['top'].get(source_category)
            if values != expected or (rows and (not top or rows[0]['percent'] != top.get('percentage_value'))):
                raise ValueError(f'{species} {format}: {category} disagree with the source index')
            if category == 'items' and not rows and not top:
                usage['itemsReported'] = False



def cosmetic_choices(pokemon):
    families=json.loads((Path(__file__).resolve().parents[1]/'config/cosmetic-forms.json').read_text())
    choices=[]
    existing={entry['name'] for entry in pokemon}
    for family in families:
        base=next((entry for entry in pokemon if entry['name'].startswith(family['base'])),None)
        if not base:continue
        for form in family['forms']:
            name=family['template'].replace('{form}',form)
            if name in existing:continue
            slug=re.sub(r'[^A-Za-z0-9]+','-',unicodedata.normalize('NFKD',form).encode('ascii','ignore').decode()).strip('-')
            choices.append({'name':name,'id':family['base']+'-'+slug,'baseId':base['id'],'form':form,
                'image':'pokemon_champions_assets/pokemon/'+name+'.png'})
    return choices


def build(index, usage_dir=None, verify_usage=False):
    roster = {}
    priorities = {}
    fields = {'hp': 'hp', 'atk': 'attack', 'def': 'defense',
              'spa': 'sp_attack', 'spd': 'sp_defense', 'spe': 'speed'}
    for record in index['pokemon']:
        summary = record['summary']
        current_usage = summary.get('battleSummary', {}).get('Current', {})
        usage = current_usage.get('Doubles', {})
        moves = usage.get('values', {}).get('move', [])[:4]
        learnset = record.get('learnableMoveNames', [])
        reference = {}
        if usage_dir:
            for source in record.get('battleDataCsvs', []):
                if source['season'] != 'Current' or source.get('daily'):
                    continue
                path = Path(usage_dir) / source['format'] / Path(source['path']).name
                with path.open() as file:
                    rows = list(csv.DictReader(file))
                # Validate the source species, not each derived cosmetic/Mega form.
                # Those forms legitimately share their source record's usage.
                identities = {row.get('pokemon', '').strip() for row in rows}
                if identities != {record['showdownName']}:
                    raise ValueError(f"CSV species mismatch for {record['showdownName']} {source['format']} in {path}: found {sorted(identities)}")
                # This is species usage order, not a move/item's conditional rank.
                positions = {int(row['column_position']) for row in rows if row.get('column_position')}
                if len(positions) > 1 or any(position < 1 for position in positions):
                    raise ValueError(f'Invalid species usage rank in {path}')
                def usage_rows(category):
                    result = []
                    for row in rows:
                        if row['category'] != category or not row['name']:
                            continue
                        value = row['percentage'].strip().rstrip('%')
                        percent = float(value) if value else None
                        if percent is not None and not 0 <= percent <= 100:
                            raise ValueError(f'Invalid percentage in {path}')
                        result.append({'name': row['name'], 'percent': percent,
                                       'rank': int(row['rank'])})
                    return sorted(result, key=lambda row: row['rank'])
                spreads = []
                spread_fields = {'hp': 'hp_points', 'atk': 'attack_points', 'def': 'defense_points',
                                 'spa': 'sp_atk_points', 'spd': 'sp_def_points', 'spe': 'speed_points'}
                for row in rows:
                    if row['category'] != 'stat_points':
                        continue
                    investment = {stat: int(row[column]) for stat, column in spread_fields.items()}
                    if any(value < 0 or value > 32 for value in investment.values()) or sum(investment.values()) > 66:
                        raise ValueError(f'Invalid stat spread in {path}')
                    value = row['percentage'].strip().rstrip('%')
                    percent = float(value) if value else None
                    if percent is not None and not 0 <= percent <= 100:
                        raise ValueError(f'Invalid spread percentage in {path}')
                    spreads.append({'investment': investment, 'percent': percent, 'rank': int(row['rank'])})
                reference[source['format']] = {'name': record['showdownName'],
                    'rank': next(iter(positions), None),
                    'source': 'https://championsbattledata.com/' + source['path'],
                    'moves': usage_rows('move'), 'items': usage_rows('held_item'),
                    'abilities': usage_rows('ability'),
                    'natures': usage_rows('stat_alignment'),
                    'spreads': sorted(spreads, key=lambda row: row['rank'])}
            if verify_usage:
                verify_usage_summary(reference, current_usage, record['showdownName'])
        forms = summary['forms']
        # The index lists a shared Mega under its male ID on both sex records.
        # Keep the female parent's moves and usage with the female calculator ID.
        if record['showdownName'] == 'Meowstic-F' and not any(f['showdown_name'] == 'Meowstic-F-Mega' for f in forms):
            forms = [dict(f, showdown_name='Meowstic-F-Mega', saved_name='Mega Meowstic Female')
                     if f['showdown_name'] == 'Meowstic-M-Mega' else f for f in forms]
        # The index gives the one Mega shared by all three Tatsugiri forms a
        # display name as its ID. Use the calculator's ID for the default form.
        forms = [dict(f, showdown_name='Tatsugiri-Curly-Mega') if f['showdown_name'] == 'Mega Tatsugiri' else f
                 for f in forms]
        for form in forms:
            name = form['saved_name']
            stats = {key: form[source] for key, source in fields.items()}
            if not all(isinstance(value, (int, float)) and value > 0 for value in stats.values()):
                raise ValueError(f'Invalid stats for {name}')
            image = form['image_path']
            if not image.startswith('pokemon_champions_assets/pokemon/') or not image.endswith('.png'):
                raise ValueError(f'Invalid image path for {name}')
            record_name = record.get('showdownName', '')
            form_name = form['showdown_name']
            parent_name = form_name.split('-Mega')[0]
            priority = (record_name == form_name,
                        record_name == parent_name or (record_name == 'Meowstic' and parent_name == 'Meowstic-M'),
                        -len(record_name))
            if name in priorities and priorities[name] > priority:
                continue
            priorities[name] = priority
            roster[name] = dict(name=name, id=form['showdown_name'],
                                form=form.get('form_kind') or 'Base',
                                isMega=form.get('form_kind', '').startswith('Mega'),
                                types=form['types'], stats=stats, image=image,
                                abilities=form['abilities'].split('|'),
                                moves=moves or learnset[:4], learnset=learnset,
                                usage=reference,expectedUsageFormats=sorted({source['format'] for source in record.get('battleDataCsvs',[]) if source['season']=='Current' and not source.get('daily')}))
    return {'source': 'https://championsbattledata.com/data/pokemon-index.json',
            'generatedAt': index['generatedAt'], 'statModel': 'Champions uninvested level 50',
            'pokemon': sorted(roster.values(), key=lambda p: p['name']),
            'cosmeticForms':cosmetic_choices(list(roster.values()))}


if __name__ == '__main__':
    if len(sys.argv) != 3:
        raise SystemExit('Usage: build_roster.py INDEX_JSON USAGE_CACHE_DIRECTORY')
    data = build(json.loads(Path(sys.argv[1]).read_text()), sys.argv[2], verify_usage=True)
    target = Path(__file__).resolve().parents[1] / 'data' / 'champions-roster.js'
    target.write_text('// Generated by scripts/build_roster.py; see docs/DATA-SOURCES.md.\n'
                      'window.CHAMPIONS_ROSTER = ' + json.dumps(data, ensure_ascii=False,
                                                               separators=(',', ':')) + ';\n')
    print(f"Wrote {len(data['pokemon'])} species/forms to {target.name}")
