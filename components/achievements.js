/* 100-win achievements: one entry per Pokémon, whatever its forms. No DOM or storage side effects. */
(() => {
  'use strict';
  const type='pokelator-pro-achievements';

  // Expected share of the form ranked `rank` among `count` ranked forms:
  // the sum of 1/k for k from rank to count, divided by count.
  function share(rank,count) {
    if(!Number.isInteger(rank) || !Number.isInteger(count) || rank<1 || rank>count) return 0;
    let tail=0;
    for(let k=rank;k<=count;k++) tail+=1/k;
    return tail/count;
  }

  // One entry per National Pokédex number. `describe(form)` returns
  // {number,species} for a roster form, or null to leave it out.
  function species(catalog,describe) {
    const groups=new Map();
    for(const form of catalog) {
      const info=describe(form);
      if(!info || !Number.isInteger(info.number)) continue;
      if(!groups.has(info.number)) groups.set(info.number,{number:info.number,name:info.species,forms:[]});
      groups.get(info.number).forms.push(form);
    }
    const id=value=>String(value).toLowerCase().replace(/[^a-z0-9]/g,'');
    return [...groups.values()].sort((a,b)=>a.number-b.number).map(group=>{
      const ordinary=group.forms.filter(form=>!form.isMega);
      const icon=ordinary.find(form=>id(form.calcId || form.id)===id(group.name)) || ordinary[0] || group.forms[0];
      return {...group,icon};
    });
  }

  // A Pokémon's usage measure is the sum of the expected shares of its
  // separately ranked forms. Forms that share one usage record, such as a
  // Mega and its base, count once.
  function usage(entries,format) {
    const ranks=new Map();
    for(const entry of entries) for(const form of entry.forms) {
      const record=form.usage?.[format];
      if(record && Number.isInteger(record.rank) && record.rank>0) ranks.set(record.name,record.rank);
    }
    const count=Math.max(0,...ranks.values());
    return new Map(entries.map(entry=>{
      const own=new Map();
      for(const form of entry.forms) {
        const record=form.usage?.[format];
        if(record && ranks.has(record.name)) own.set(record.name,record.rank);
      }
      const formRanks=[...own.values()].sort((a,b)=>a-b);
      return [entry.number,{ranks:formRanks,share:formRanks.length ? formRanks.reduce((sum,rank)=>sum+share(rank,count),0) : null}];
    }));
  }

  function sorted(entries,order,measures) {
    const list=[...entries];
    if(order==='name') return list.sort((a,b)=>a.name.localeCompare(b.name) || a.number-b.number);
    if(order!=='usage' && order!=='smogon') return list.sort((a,b)=>a.number-b.number);
    const value=entry=>measures.get(entry.number)?.share;
    return list.sort((a,b)=>(value(b) ?? -1)-(value(a) ?? -1) || a.number-b.number);
  }

  // The file lists every Pokémon by name with whether it is achieved.
  const pack=(entries,achieved)=>({type,version:1,
    pokemon:Object.fromEntries(entries.map(entry=>[entry.name,achieved.has(entry.number)]))});

  function parse(text,entries,achieved) {
    let data;
    try {data=JSON.parse(text);} catch {throw new Error('Choose a Pokelator Pro achievements file.');}
    if(data?.type!==type || data.version!==1 || !data.pokemon || typeof data.pokemon!=='object' || Array.isArray(data.pokemon)) {
      throw new Error('Choose a Pokelator Pro achievements file (version 1).');
    }
    const byName=new Map(entries.map(entry=>[entry.name.toLowerCase(),entry.number]));
    const result=new Set(achieved),unknown=[];
    for(const [name,value] of Object.entries(data.pokemon)) {
      if(typeof value!=='boolean') throw new Error(`${name} must be true or false.`);
      const number=byName.get(name.toLowerCase());
      if(number===undefined) {unknown.push(name);continue;}
      if(value) result.add(number); else result.delete(number);
    }
    return {achieved:result,unknown};
  }

  // With published usage percentages, a Pokémon's measure is the sum over
  // its forms' distinct usage records; a record shared by forms counts once.
  function percentUsage(entries,reference) {
    return new Map(entries.map(entry=>{
      const records=new Set(entry.forms.map(reference).filter(record=>Number.isFinite(record?.percent)));
      return [entry.number,{share:records.size ? [...records].reduce((sum,record)=>sum+record.percent,0)/100 : null}];
    }));
  }
  window.Achievements={share,species,usage,percentUsage,sorted,pack,parse};
})();
