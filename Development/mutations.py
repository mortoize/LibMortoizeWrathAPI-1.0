"""Meaningful negative controls: each compiling contract mutation must fail tests."""
import importlib
import json
import os
from pathlib import Path
import subprocess
import sys

ROOT=Path(__file__).resolve().parents[1]
SOURCE=ROOT/'Source/LibMortoizeWrathAPI-1.0/LibMortoizeWrathAPI-1.0.lua'
CASES={
    'ignore_arity': ('if values.n ~= select("#", ...) + 3 then','if false then'),
    'accept_eq_metamethod': ('if not rawequal(values[index], (select(legacyIndex, ...))) then','if values[index] ~= (select(legacyIndex, ...)) then'),
    'read_retained_short_callback': ('if select("#", ...) < 8 then','if false then'),
    'wrong_source_guid': ('return values[1], values[2], values[4], values[5], values[6]','return values[1], values[2], values[5], values[5], values[6]'),
    'never_native_provider': ('return "ok", "native", capture(normalized(values))','return "ok", "legacy", capture(normalized(values))'),
    'ignore_guid_rebind': ('return getUnitGUID(self, unit) == expectedGUID','return true'),
    'leak_unit_api_error': ('if not success then\n    return nil, "api-error"','if false then\n    return nil, "api-error"'),
    'lose_trailing_nil': ('return { n = select("#", ...), ... }','return { n = #{...}, ... }'),
    'aura_reverse_source_order': ('records[index] = row','table.insert(records,1,row)'),
    'aura_ignore_request_limit': ('for index = 1, limit do','for index = 1, math.min(limit,40) do'),
    'aura_partial_commit': ('if status ~= "ok" or auraGetter() ~= getter then return "error" end','if false then return "error" end'),
    'aura_skip_binding_guard': ('if not auraBindingCurrent(unit,expected,guid,exists,visible,getter) then return "error" end','if false then return "error" end'),
    'aura_empty_is_error': ('if n <= 1 and row == nil then return "end" end','if n <= 1 and row == nil then return "error" end'),
}

def main():
    text=SOURCE.read_text(encoding='utf-8-sig')
    folder=ROOT/'.checks/mutations'
    folder.mkdir(parents=True,exist_ok=True)
    results=[]
    for name,(before,after) in CASES.items():
        assert before in text,name
        mutant=text.replace(before,after,1)
        for engine in ['lua51','luajit21']:
            vm=importlib.import_module('lupa.'+engine).LuaRuntime()
            assert vm.eval('function(s) return loadstring(s)~=nil end')(mutant),name+' must compile'
        path=folder/(name+'.lua')
        path.write_text(mutant,encoding='utf-8',newline='\n')
        result=subprocess.run([sys.executable,'-B','-m','unittest','discover','-s','Development','-p','test_library.py','-q'],
                              cwd=ROOT,env=dict(os.environ,LWM_TEST_SOURCE=str(path)),capture_output=True,text=True)
        (folder/(name+'.log')).write_text(result.stdout+result.stderr,encoding='utf-8')
        failures=result.stdout+result.stderr
        engines={engine:('test_library.Test_'+engine+'.') in failures for engine in ['lua51','luajit21']}
        results.append(dict(mutation=name,compiled_on_both_engines=True,killed=result.returncode!=0,
                            killed_engines=engines))
    receipt=dict(mutations=len(results),killed=sum(r['killed'] for r in results),results=results,
                 scope='Offline test sensitivity; not native C behavior or performance evidence')
    (ROOT/'.checks/MUTATIONS.json').write_text(json.dumps(receipt,indent=2)+'\n',encoding='utf-8')
    print(json.dumps(receipt))
    assert all(r['killed'] and all(r['killed_engines'].values()) for r in results),'A behavioral mutation survived on an engine'

if __name__=='__main__':
    main()
