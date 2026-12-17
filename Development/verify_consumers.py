"""Explicit multi-consumer gate; reads real source trees or actual addon ZIPs.

This verifies embedding and facade wiring. Product-specific full Runtime/TOC,
task/incident/UI suites are separate required gates, not replaced by this one.
"""
import argparse
import hashlib
import importlib
import itertools
import json
from pathlib import Path, PurePosixPath
import xml.etree.ElementTree as ET
import zipfile

MAJOR='LibMortoizeWrathAPI-1.0'
SPECS={
 'WA':('WeakAuras/Libs/'+MAJOR,'WeakAuras/WrathClassicAPI.lua'),
 'RF':('Mortoizes_RaidFails/Libs/'+MAJOR,'Mortoizes_RaidFails/WrathAPI.lua'),
 'MRC':('Mortoizes_RaidCooldowns/Libs/'+MAJOR,'Mortoizes_RaidCooldowns/WrathAPI.lua')}
FILES=[MAJOR+'.lua',MAJOR+'.xml','LibStub/LibStub.lua','LICENSE','THIRD_PARTY.json']

def reader(path):
    if path.suffix=='.zip':
        needed={folder+'/'+name for folder,_ in SPECS.values() for name in FILES}
        needed.update(adapter for _,adapter in SPECS.values())
        with zipfile.ZipFile(path) as archive:
            assert archive.testzip() is None
            data={rel:archive.read(rel) for rel in needed.intersection(archive.namelist())}
        return data.__getitem__
    return lambda rel:(path/rel).read_bytes()

BOOT='''
strmatch=string.match
function CreateFrame() error("unexpected helper frame") end
function pack(...) return {n=select("#",...),...} end
function equalTuple(a,b)
  if a.n~=b.n then return false end
  for i=1,a.n do if not rawequal(a[i],b[i]) then return false end end
  return true
end
WeakAuras={};Private={};MortoizesRaidFails={};received={}
MortoizesRaidCooldowns={HandleCombat=function(self,...) received[#received+1]=pack(...) end}
legacy=pack(123.25,"SPELL_CAST_SUCCESS","s","Source",1353,"d","Dest",1354,45477,"Icy Touch",16,false,nil)
native=pack(123.25,"SPELL_CAST_SUCCESS",false,"s","Source",1353,0,"d","Dest",1354,0,45477,"Icy Touch",16,false,nil)
getterCalls=0
function installNative()
 CombatLogGetCurrentEventInfo=function() getterCalls=getterCalls+1;return unpack(native,1,native.n) end
end
function runConsumers(e)
 local wa=pack(Private.GetCombatLogEventInfo(unpack(e,1,e.n)))
 local rf=pack(MortoizesRaidFails:GetCombatLogEventInfo(unpack(e,1,e.n)))
 local before=#received
 MortoizesRaidCooldowns:HandleCombatLogEvent(unpack(e,1,e.n))
 if e.n<8 then assert(wa.n==0 and rf.n==0 and #received==before)
 else assert(equalTuple(wa,e) and equalTuple(rf,e) and #received==before+1 and equalTuple(received[#received],e)) end
end
'''

def load_xml(vm,read,rel):
    for node in ET.fromstring(read(rel)):
        if node.tag.rsplit('}',1)[-1] in ['Script','Include']:
            value=node.attrib['file'].replace('\\','/')
            assert not PurePosixPath(value).is_absolute() and '..' not in PurePosixPath(value).parts
            child=str(PurePosixPath(rel).parent/value)
            if child.endswith('.xml'):load_xml(vm,read,child)
            else:vm.execute(read(child).decode('utf-8-sig'))

def verify(inputs):
    readers={name:reader(path) for name,path in inputs.items()}
    hashes={name:{rel:hashlib.sha256(readers[name](folder+'/'+rel)).hexdigest() for rel in FILES}
            for name,(folder,_) in SPECS.items()}
    assert hashes['WA']==hashes['RF']==hashes['MRC'],'Embedded library bytes diverged'
    results=[]
    profiles=['native','absent','getter-error','stale','namespace','partial-stub','partial-version','partial-method','short','late-load','minor-upgrade','same-minor-repair','consumer-error']
    for engine,order,profile in itertools.product(['lua51','luajit21'],itertools.permutations(SPECS),profiles):
        vm=importlib.import_module('lupa.'+engine).LuaRuntime(unpack_returned_tuples=True)
        vm.execute(BOOT)
        for name,(_,adapter) in SPECS.items():
            args=('WeakAuras',vm.globals().Private) if name=='WA' else ()
            vm.execute(readers[name](adapter).decode('utf-8-sig'),*args)
        if profile=='late-load':vm.execute('runConsumers(legacy)')
        for name in order:
            folder,_=SPECS[name]
            load_xml(vm,readers[name],folder+'/'+MAJOR+'.xml')
            vm.execute('local now=LibStub("'+MAJOR+'");if first then assert(rawequal(first,now)) else first=now end')
        vm.execute('installNative()')
        if profile=='absent':vm.execute('CombatLogGetCurrentEventInfo=nil')
        elif profile=='getter-error':vm.execute('CombatLogGetCurrentEventInfo=function() error("provider") end')
        elif profile=='stale':vm.execute('native[4]="nested-event"')
        elif profile=='namespace':vm.execute('C_CombatLog={GetCurrentEventInfo=CombatLogGetCurrentEventInfo};CombatLogGetCurrentEventInfo=nil')
        elif profile=='partial-stub':vm.execute('LibStub=setmetatable({},{__index=function() error("lookup") end})')
        elif profile=='partial-version':vm.execute('LibStub.libs["'+MAJOR+'"]=setmetatable({},{__index=function() error("version") end})')
        elif profile=='partial-method':vm.execute('LibStub.libs["'+MAJOR+'"]=setmetatable({API_VERSION=1},{__index=function() error("method") end})')
        elif profile=='short':
            vm.execute('runConsumers({n=0});runConsumers({n=3,[2]="SPELL_DAMAGE"});assert(getterCalls==0)')
        elif profile=='minor-upgrade':
            vm.execute('expectedMinor=LibStub("'+MAJOR+'").MINOR+1;local lib=LibStub:NewLibrary("'+MAJOR+'",expectedMinor);lib.MINOR=expectedMinor;lib.GetContractVersion=function() return 1,expectedMinor end')
            for name in order:
                folder,_=SPECS[name];load_xml(vm,readers[name],folder+'/'+MAJOR+'.xml')
            vm.execute('assert(LibStub("'+MAJOR+'").MINOR==expectedMinor)')
        elif profile=='same-minor-repair':
            vm.execute('local a=LibStub("'+MAJOR+'");savedContract=a.GetContractVersion;a.GetContractVersion=nil;runConsumers(legacy);a.GetContractVersion=savedContract')
        elif profile=='consumer-error':
            vm.execute('MortoizesRaidCooldowns.HandleCombat=function() error("consumer-error") end;local ok,e=pcall(MortoizesRaidCooldowns.HandleCombatLogEvent,MortoizesRaidCooldowns,unpack(legacy,1,legacy.n));assert(not ok and tostring(e):find("consumer-error",1,true))')
        if profile not in ['short','consumer-error']:
            vm.execute('runConsumers(legacy);runConsumers(legacy)')
            if profile in ['native','namespace','minor-upgrade','late-load']:vm.execute('assert(getterCalls==6)')
            elif profile=='same-minor-repair':vm.execute('assert(getterCalls==8)')
        results.append(dict(engine=engine,load_order=list(order),profile=profile,result='PASS'))
    return dict(result='PASS',cases=len(results),tests=results,embedded_payload_sha256=hashes['WA'],
                scope='Actual library XML and three actual product ingress adapters; not full native/Runtime/UI/FPS acceptance')

if __name__=='__main__':
    parser=argparse.ArgumentParser()
    for name in SPECS:parser.add_argument('--'+name.lower(),type=Path,required=True,help='Source directory containing addon roots, or actual installer ZIP')
    parser.add_argument('--output',type=Path,required=True)
    args=parser.parse_args()
    result=verify({name:getattr(args,name.lower()) for name in SPECS})
    args.output.parent.mkdir(parents=True,exist_ok=True)
    args.output.write_text(json.dumps(result,indent=2)+'\n',encoding='utf-8')
    print(json.dumps({k:v for k,v in result.items() if k!='tests'}))
