"""Refresh candidates atomically; CI runs browser/damage checks before publishing.

Requires Python, Git, Node with npm (build-time only), and network access.
    python3 scripts/refresh_site_data.py
"""
import base64
import hashlib
import html
import io
import json
import re
import shutil
import subprocess
import tarfile
import tempfile
import time
import urllib.request
from datetime import datetime,timezone
from email.utils import parsedate_to_datetime
from pathlib import Path
from urllib.error import HTTPError

from build_ability_effects import build as build_abilities
from build_item_hints import build as build_items, build_descriptions
from build_roster import build as build_roster
from download_usage import download
from refresh_meta_usage import snapshot
from validate_site_data import payload,validate

ROOT=Path(__file__).resolve().parents[1]


def throttle_delay(retry_after, fallback):
    if retry_after:
        try:
            if retry_after.strip().isdigit():
                return int(retry_after)
            return max(0,parsedate_to_datetime(retry_after).timestamp()-time.time())
        except (ValueError,TypeError,OverflowError):
            pass
    return fallback


def fetch(url):
    last=None
    remaining_wait=300
    for attempt in range(3):
        try:
            request=urllib.request.Request(url,headers={'User-Agent':'PokelatorPro nightly refresh (github.com/arudich/pokelator-pro)'})
            with urllib.request.urlopen(request,timeout=60) as response:return response.read()
        except Exception as error:
            last=error
            if attempt==2:break
            delay=2**attempt
            if isinstance(error,HTTPError) and error.code in (429,503):
                retry_after=error.headers.get('Retry-After') if error.headers else None
                delay=throttle_delay(retry_after,(30,120)[attempt])
                if delay>remaining_wait:
                    print(f'{url} returned HTTP {error.code} with Retry-After beyond the remaining {remaining_wait:g}s retry budget.',flush=True)
                    break
                print(f'{url} returned HTTP {error.code}. Retrying in {delay:g}s.',flush=True)
            time.sleep(delay)
            remaining_wait-=delay
    raise RuntimeError(f'Could not download {url}: {last}')


def package(name,directory):
    metadata=json.loads(fetch('https://registry.npmjs.org/'+name+'/latest'))
    if not re.fullmatch(r'\d+\.\d+\.\d+',metadata['version']) or metadata.get('license')!='MIT':raise ValueError('Unexpected npm release or license')
    url=metadata['dist']['tarball']
    if not url.startswith('https://registry.npmjs.org/'):raise ValueError('Unexpected package host')
    raw=fetch(url);integrity=metadata['dist'].get('integrity','')
    if not integrity.startswith('sha512-') or base64.b64encode(hashlib.sha512(raw).digest()).decode()!=integrity[7:]:raise ValueError('Package integrity mismatch')
    directory.mkdir(parents=True)
    with tarfile.open(fileobj=io.BytesIO(raw),mode='r:gz') as archive:
        total=0
        for member in archive:
            if member.isdir():continue
            path=Path(member.name)
            if not member.isfile() or path.is_absolute() or '..' in path.parts or path.parts[0]!='package':raise ValueError('Unsafe package member')
            total+=member.size
            if total>100_000_000:raise ValueError('Unexpected package size')
            target=directory/path;target.parent.mkdir(parents=True,exist_ok=True)
            target.write_bytes(archive.extractfile(member).read())
    return directory/'package',{'package':name,'version':metadata['version'],'source':url,'integrity':integrity,'sha256':hashlib.sha256(raw).hexdigest()}


def run(command,cwd=None,timeout=600):
    return subprocess.run(command,cwd=cwd,check=True,timeout=timeout,stdout=subprocess.PIPE,text=True).stdout


def engine_commit(repository,branch,run=run):
    """Newest commit of the calculator's source branch.

    Smogon serves its own calculator from this branch and publishes npm releases
    only occasionally, so a release can lack species the game already has.
    """
    if not re.fullmatch(r'https://github\.com/[\w.-]+/[\w.-]+',repository) or not re.fullmatch(r'[\w./-]+',branch):
        raise ValueError('Unexpected engine repository or branch')
    ref='refs/heads/'+branch
    rows=[line.split('\t') for line in run(['git','ls-remote',repository,ref],timeout=120).splitlines()]
    commits=[row[0] for row in rows if len(row)==2 and row[1]==ref]
    if len(commits)!=1 or not re.fullmatch(r'[0-9a-f]{40}',commits[0]):raise ValueError('Engine source commit unavailable')
    return commits[0]


def verify_engine_source(checkout,name):
    metadata=json.loads((checkout/'calc/package.json').read_text())
    if metadata.get('name')!=name or metadata.get('license')!='MIT' or not re.fullmatch(r'\d+\.\d+\.\d+',str(metadata.get('version'))):
        raise ValueError('Unexpected engine source package or license')
    if 'MIT License' not in (checkout/'LICENSE').read_text():raise ValueError('Unexpected engine source license')
    return metadata['version']


def engine_source(name,repository,branch,directory,run=run):
    """Check out one exact upstream commit and build its browser bundles.

    Git verifies every fetched object against the commit hash. Dependencies come
    from upstream's lockfiles and their install scripts are not run.
    """
    commit=engine_commit(repository,branch,run)
    directory.mkdir(parents=True)
    run(['git','init','-q'],cwd=directory)
    run(['git','fetch','-q','--depth','1',repository,commit],cwd=directory)
    run(['git','checkout','-q','--detach','FETCH_HEAD'],cwd=directory)
    if run(['git','rev-parse','HEAD'],cwd=directory).strip()!=commit:raise ValueError('Engine source commit mismatch')
    version=verify_engine_source(directory,name)
    calc=directory/'calc'
    for folder in [directory,calc]:run(['npm','ci','--ignore-scripts','--no-audit','--no-fund'],cwd=folder,timeout=900)
    run(['node',str(calc/'node_modules/typescript/bin/tsc'),'-p','.'],cwd=calc)
    run(['node','bundle'],cwd=calc)
    return calc,{'package':name,'version':version+'+'+commit[:7],'commit':commit,'source':repository+'/tree/'+commit}


def write_js(path,variable,data,comment='Generated nightly; sources recorded in data/refresh-status.json.'):
    path.write_text('// '+comment+'\nwindow.'+variable+' = '+json.dumps(data,ensure_ascii=False,separators=(',',':'))+';\n')


def patch_mega_fire_boost(bundle):
    # Add the volatile to the Champions attack modifiers after the ability chain.
    # The ability and the volatile can both apply, e.g. Solar Power in sun.
    anchor = '(t.hasAbility("Thick Fat")&&i.hasType("Fire","Ice")||t.hasAbility("Water Bubble")'
    branch = 'a.hasAbility("Fire Mane")&&i.hasType("Fire")?(o.push(6144),s.attackerAbility=a.ability)'
    start = bundle.find(branch)
    end = bundle.find(anchor, start)
    if start < 0 or not 0 < end - start < 500 or not bundle[start:end].endswith('(o.push(8192),s.attackerAbility=a.ability),'):
        raise ValueError('Champions attack modifiers changed; review the Mega Fire Boost patch')
    return bundle[:end] + 'a.species.championsFireBoost&&i.hasType("Fire")&&o.push(6144),' + bundle[end:]

def engine_id(name):
    return re.sub('[^a-z0-9]', '', name.lower())


def source_family(form):
    """Species a source form belongs to, from 'X-Mega', 'X-Form' or 'Mega X'."""
    name = re.sub(r'^Mega ', '', form['id'])
    return engine_id(re.split(r'-(?=[A-Z])', name)[0])


def defer_unsupported_forms(roster, engine_species):
    """Hold source forms the engine cannot calculate, and say why.

    engine_species lists the engine's Champions forms as {id, name, baseSpecies}.
    A held form is 'form-id-unmatched' when the engine knows its species and has
    forms of it that no source form uses: the two probably name one form
    differently, so those engine forms are listed. Otherwise the engine lacks
    the form ('form-unsupported') or the whole species ('species-unsupported').
    """
    aliases = {'Aegislash': 'Aegislash-Shield', 'Vivillon-Icy Snow': 'Vivillon'}
    engine_ids = {species['id'] for species in engine_species}
    supported, deferred = [], []
    for form in roster['pokemon']:
        if engine_id(aliases.get(form['id'], form['id'])) in engine_ids:
            supported.append(form)
        else:
            deferred.append({field: form[field] for field in ('id', 'name', 'abilities')})
    claimed = {engine_id(aliases.get(form['id'], form['id'])) for form in supported}
    families = {}
    for species in engine_species:
        families.setdefault(engine_id(species.get('baseSpecies') or species['name']), []).append(species)
    for form in deferred:
        family = families.get(source_family(form))
        candidates = sorted(species['name'] for species in family or [] if species['id'] not in claimed)
        if candidates:
            form['reason'] = 'form-id-unmatched'
            form['engineCandidates'] = candidates
        else:
            form['reason'] = 'form-unsupported' if family else 'species-unsupported'
    roster['pokemon'] = supported
    roster['deferredForms'] = deferred


def pokedex_numbers(source):
    numbers={name:int(number) for name,number in re.findall(r'^\t([a-z0-9]+): \{\s*\n\s*num: (\d+),',source,re.M) if int(number)>0}
    if len(set(numbers.values()))<1000:raise ValueError('Incomplete National Pokédex data')
    return dict(sorted(numbers.items()))


def main():
    config=json.loads((ROOT/'config/refresh.json').read_text())
    checked=datetime.now(timezone.utc).isoformat()
    with tempfile.TemporaryDirectory(prefix='pokelator-refresh-') as directory:
        work=Path(directory);stage=work/'candidate'
        shutil.copytree(ROOT/'data',stage/'data');shutil.copytree(ROOT/'vendor',stage/'vendor')
        print('Downloading Champions roster and current usage…',flush=True)
        index_raw=fetch(config['roster']);index=json.loads(index_raw);index_path=work/'pokemon-index.json';index_path.write_bytes(index_raw)
        download(index_path,work/'usage',refresh=True)
        roster=build_roster(index,work/'usage',verify_usage=True)
        print('Refreshing published Champions meta usage…',flush=True)
        meta=snapshot(cutoff=config['usageRatingCutoff'],discover=config['discoverCurrentRegulation'],fetcher=fetch)
        previous=payload(ROOT/'data/meta-usage.js')
        if any(meta['formats'][label]['month']<previous['formats'][label]['month'] for label in ['Singles','Doubles']):raise ValueError('Refusing to move meta snapshot backwards')
        write_js(stage/'data/meta-usage.js','META_USAGE',meta)
        print('Refreshing calculator and supplemental move metadata…',flush=True)
        engine_dir,engine=engine_source(config['enginePackage'],config['engineRepository'],config['engineBranch'],work/'calc-source')
        print(f'Built calculator {engine["version"]} from {engine["source"]}',flush=True)
        move_dir,moves=package(config['movePackage'],work/'dex')
        engine_species=subprocess.check_output(['node','-e',
            'const {Generations}=require(process.argv[1]); console.log(JSON.stringify([...Generations.get(0).species].map(({id,name,baseSpecies})=>({id,name,baseSpecies}))));',
            str(engine_dir)])
        defer_unsupported_forms(roster,json.loads(engine_species))
        if roster['deferredForms']:
            print(f'Holding {len(roster["deferredForms"])} source forms pending calculator support',flush=True)
            for form in roster['deferredForms']:
                if form['reason']=='form-id-unmatched':
                    print(f'  {form["name"]} ({form["id"]}): the engine supports this species; check for a naming mismatch. '
                          f'Unused engine forms: {", ".join(form["engineCandidates"])}',flush=True)
        write_js(stage/'data/champions-roster.js','CHAMPIONS_ROSTER',roster)
        calc_bundle=(engine_dir/'dist/production.min.js').read_text()
        (stage/'vendor/smogon-calc.min.js').write_text(patch_mega_fire_boost(calc_bundle))
        shutil.copy2(engine_dir/'dist/data/production.min.js',stage/'vendor/smogon-data.min.js')
        engine['championsPatch']='mega-fire-boost'
        (stage/'vendor/engine.json').write_text(json.dumps(engine,indent=2)+'\n')
        (stage/'vendor/SHA256SUMS').write_text(''.join(hashlib.sha256((stage/'vendor'/name).read_bytes()).hexdigest()+'  vendor/'+name+'\n' for name in ['smogon-calc.min.js','smogon-data.min.js']))
        champions_raw=fetch(config['championsMoveOverrides']);champions_path=work/'champions-moves.ts';champions_path.write_bytes(champions_raw)
        moves['championsOverrides']={'source':config['championsMoveOverrides'],'sha256':hashlib.sha256(champions_raw).hexdigest()}
        move_meta={**moves,'license':'MIT','downloadedAt':checked[:10]};meta_path=work/'move-source.json';meta_path.write_text(json.dumps(move_meta))
        subprocess.run(['node',str(ROOT/'scripts/extract_balance_moves.cjs'),str(move_dir),str(meta_path),str(stage/'data/balance-moves.js'),str(champions_path)],check=True)
        print('Refreshing Pokédex numbers, ability/item descriptions and sprite references…',flush=True)
        urls={'abilities':'https://raw.githubusercontent.com/smogon/pokemon-showdown/master/data/text/abilities.ts',
          'pokedex':'https://raw.githubusercontent.com/smogon/pokemon-showdown/master/data/pokedex.ts',
          'items':'https://play.pokemonshowdown.com/data/items.js','itemText':'https://raw.githubusercontent.com/smogon/pokemon-showdown/master/data/text/items.ts',
          'sprites':'https://championsbattledata.com/items/'}
        source_bytes={key:fetch(url) for key,url in urls.items()};sources={key:value.decode() for key,value in source_bytes.items()}
        write_js(stage/'data/pokedex-numbers.js','POKEDEX_NUMBERS',pokedex_numbers(sources['pokedex']),'National Pokédex numbers from Pokémon Showdown (MIT; vendor/SHOWDOWN-LICENSE).')
        abilities=build_abilities(sources['abilities']);write_js(stage/'data/ability-effects.js','ABILITY_EFFECTS',abilities,'Descriptions: Pokemon Showdown (MIT; vendor/SHOWDOWN-LICENSE).')
        write_js(stage/'data/item-descriptions.js','ITEM_DESCRIPTIONS',build_descriptions(sources['itemText']),'Descriptions: Pokemon Showdown (MIT; vendor/SHOWDOWN-LICENSE).')
        hints=build_items(sources['items'],sources['itemText'],sources['sprites']);write_js(stage/'data/item-hints.js','ITEM_HINTS',hints,'Descriptions: Pokemon Showdown (MIT); sprites: Champions Battle Data.')
        sprites={html.unescape(name):'https://championsbattledata.com'+html.unescape(path) for path,name in re.findall(r'<img class="static-item-icon" src="([^"]+)"[^>]*\s*/><a [^>]+>([^<]+)</a>',sources['sprites'])}
        if len(sprites)<20 or 'Life Orb' not in sprites:raise ValueError('Incomplete item sprite index')
        write_js(stage/'data/item-sprites.js','ITEM_SPRITES',sprites)
        missing=sorted({name for p in roster['pokemon'] for name in p['abilities'] if re.sub('[^a-z0-9]','',name.lower()) not in abilities})
        if missing:raise ValueError('Missing ability descriptions: '+', '.join(missing))
        coverage_changes=validate(stage,verified_usage=True)
        status={'checkedAt':checked,'rosterGeneratedAt':roster['generatedAt'],'rosterSource':config['roster'],'rosterSha256':hashlib.sha256(index_raw).hexdigest(),
          'engine':engine,'moveMetadata':moves,'formats':{key:{field:value[field] for field in ['month','format','source','sha256']} for key,value in meta['formats'].items()},
          'sources':{key:{'url':urls[key],'sha256':hashlib.sha256(raw).hexdigest()} for key,raw in source_bytes.items()},
          'usageDiscovery':meta.get('discovery',{}),'usageCoverageChanges':coverage_changes}
        (stage/'data/refresh-status.json').write_text(json.dumps(status,indent=2)+'\n')
        # No live checkout files change until every download/build/structural check succeeds.
        for folder in ['data','vendor']:
            for source in (stage/folder).iterdir():
                if source.is_file():shutil.copy2(source,ROOT/folder/source.name)
        print('Candidate snapshot saved. Run the browser regression suite before publishing.',flush=True)


if __name__=='__main__':main()
