"""Actual library/LibStub tests in isolated Lua 5.1 and LuaJIT VMs."""
import importlib
import os
from pathlib import Path
import unittest
import zipfile

ROOT = Path(__file__).resolve().parents[1]
MAJOR = 'LibMortoizeWrathAPI-1.0'

def payload(name):
    mutant = os.environ.get('LWM_TEST_SOURCE')
    if mutant and name == MAJOR+'.lua':
        return Path(mutant).read_text(encoding='utf-8-sig')
    archive = os.environ.get('LWM_TEST_ARCHIVE')
    if archive:
        with zipfile.ZipFile(archive) as package:
            return package.read(MAJOR + '/' + name).decode('utf-8-sig')
    return (ROOT/'Source'/MAJOR/name).read_text(encoding='utf-8-sig')

FIXTURE = '''
strmatch = string.match
function CreateFrame() error("unexpected runtime frame") end
C_Timer = setmetatable({}, {__index=function() error("unexpected timer lookup") end})
function pack(...) return {n=select("#",...),...} end
legacy = pack(42.5,"SWING_DAMAGE","source","Source",1353,"dest","Dest",1354,
              987,-1,1,nil,0,5,false,nil)
native = pack(42.5,"SWING_DAMAGE",false,"source","Source",1353,1,"dest","Dest",1354,2,
              987,-1,1,nil,0,5,false,nil)
function equalTuple(a,b)
  if a.n ~= b.n then return false end
  for i=1,a.n do if not rawequal(a[i],b[i]) then return false end end
  return true
end
function invoke(e) return pack(LibStub("LibMortoizeWrathAPI-1.0"):GetCombatLogEventInfo(unpack(e,1,e.n))) end
function inspect(e) return LibStub("LibMortoizeWrathAPI-1.0"):CaptureCombatLogEvent(unpack(e,1,e.n)) end
getterCalls=0
function installNative()
  CombatLogGetCurrentEventInfo=function() getterCalls=getterCalls+1;return unpack(native,1,native.n) end
end
function library() return LibStub("LibMortoizeWrathAPI-1.0") end
'''

class ContractCases:
    def setUp(self):
        self.vm = importlib.import_module('lupa.'+self.engine).LuaRuntime(unpack_returned_tuples=True)
        self.vm.execute(FIXTURE)
        self.vm.execute(payload('LibStub/LibStub.lua'))
        self.vm.execute(payload(MAJOR+'.lua'))
        self.g = self.vm.globals()

    def run_lua(self, code):
        self.vm.execute(code)

    def test_complete_legacy_without_native_is_unchanged(self):
        self.run_lua('assert(equalTuple(invoke(legacy),legacy));local s,p,e=inspect(legacy);assert(s=="ok" and p=="legacy" and equalTuple(e,legacy))')

    def test_native_positive_control_full_arity_and_false_nil(self):
        self.run_lua('installNative();local s,p,e=inspect(legacy);assert(s=="ok" and p=="native" and equalTuple(e,legacy));assert(e.n==16 and e[15]==false and e[16]==nil);assert(equalTuple(invoke(legacy),legacy));assert(getterCalls==2)')

    def test_global_and_namespace_capabilities_are_independent(self):
        self.run_lua('installNative();C_CombatLog={GetCurrentEventInfo=CombatLogGetCurrentEventInfo};CombatLogGetCurrentEventInfo=nil;local s,p,e=inspect(legacy);assert(p=="native" and equalTuple(e,legacy))')

    def test_missing_and_nonfunction_namespace_do_not_break_legacy(self):
        for value in ['nil','false','7','"partial"','{}','{GetCurrentEventInfo=true}']:
            with self.subTest(value=value):
                self.run_lua('CombatLogGetCurrentEventInfo=nil;C_CombatLog='+value+';local s,p,e=inspect(legacy);assert(p=="legacy" and equalTuple(e,legacy))')

    def test_namespace_index_metamethod_cannot_break_fallback(self):
        self.run_lua('C_CombatLog=setmetatable({},{__index=function() error("partial provider") end});assert(equalTuple(invoke(legacy),legacy))')

    def test_getter_failure_and_empty_result_preserve_callback(self):
        for body in ['error("failure")','return','return nil','return false','return 1,2,3']:
            with self.subTest(body=body):
                self.run_lua('CombatLogGetCurrentEventInfo=function() '+body+' end;local s,p,e=inspect(legacy);assert(p=="legacy" and equalTuple(e,legacy))')

    def test_each_header_and_payload_mismatch_uses_original(self):
        self.run_lua('''
        installNative()
        local changes={[1]=43,[2]="SPELL_DAMAGE",[4]="other-source",[5]="Other",[6]=0,
          [8]="other-dest",[9]="Other",[10]=0,[12]=986,[13]=0,[14]=2,[15]=1,[16]=3,[17]=7,[18]=true,[19]=false}
        for i,value in pairs(changes) do
          local old=native[i];native[i]=value
          local s,p,e=inspect(legacy);assert(p=="legacy" and equalTuple(e,legacy),i)
          native[i]=old
        end
        ''')

    def test_added_fields_must_have_supported_types(self):
        self.run_lua('''
        installNative()
        for _,i in ipairs({3,7,11}) do
          local old=native[i];native[i]="bad"
          local s,p,e=inspect(legacy);assert(p=="legacy" and equalTuple(e,legacy))
          native[i]=old
        end
        ''')

    def test_nonfinite_or_fractional_header_flags_are_rejected(self):
        self.run_lua('''
        installNative()
        for _,i in ipairs({1,6,7,10,11}) do
          local old=native[i]
          for _,bad in ipairs({0/0,math.huge,-math.huge}) do
            native[i]=bad;local s,p,e=inspect(legacy);assert(p=="legacy" and equalTuple(e,legacy))
          end
          native[i]=old
        end
        for _,i in ipairs({6,7,10,11}) do
          local old=native[i];native[i]=1.5;local s,p,e=inspect(legacy);assert(p=="legacy");native[i]=old
        end
        ''')

    def test_return_count_mismatch_even_trailing_nil_is_rejected(self):
        self.run_lua('installNative();native.n=18;local s,p,e=inspect(legacy);assert(p=="legacy" and equalTuple(e,legacy));native.n=20;s,p,e=inspect(legacy);assert(p=="legacy" and equalTuple(e,legacy))')

    def test_no_payload_event_allows_nil_source(self):
        self.run_lua('legacy=pack(10,"UNIT_DIED",nil,nil,0,"dead",nil,0);native=pack(10,"UNIT_DIED",false,nil,nil,0,0,"dead",nil,0,0);installNative();local s,p,e=inspect(legacy);assert(p=="native" and equalTuple(e,legacy) and e.n==8)')

    def test_opaque_payload_identity_uses_raw_equality(self):
        self.run_lua('''
        local mt={__eq=function() return true end}
        local a=setmetatable({},mt);local b=setmetatable({},mt)
        legacy[9]=a;native[12]=b;installNative()
        local s,p,e=inspect(legacy);assert(p=="legacy" and rawequal(e[9],a))
        native[12]=a;s,p,e=inspect(legacy);assert(p=="native" and rawequal(e[9],a))
        ''')

    def test_short_callbacks_never_read_retained_getter(self):
        self.run_lua('''
        installNative();WRATH_CLASSIC_API_VERSION=10400
        for count=0,7 do
          local e={n=count};assert(invoke(e).n==0)
          local s,p,row=inspect(e);assert(s=="unknown" and p==nil and row==nil)
        end
        assert(getterCalls==0)
        local s,p=library():GetCapability("combatlog.nativeOnly");assert(s=="unqualified" and p=="native")
        ''')

    def test_duplicate_identical_callbacks_are_both_delivered(self):
        self.run_lua('installNative();local a=invoke(legacy);local b=invoke(legacy);assert(equalTuple(a,b) and getterCalls==2)')

    def test_owned_capture_survives_mutation_and_later_events(self):
        self.run_lua('installNative();local s,p,a=inspect(legacy);a[9]=-123;local _,_,b=inspect(legacy);assert(b[9]==987 and legacy[9]==987 and native[12]==987);native[12]=555;legacy[9]=555;invoke(legacy);assert(b[9]==987)')

    def test_preentry_nested_latest_event_uses_legacy_reference(self):
        self.run_lua('installNative();native[4]="nested-source";local s,p,e=inspect(legacy);assert(p=="legacy" and equalTuple(e,legacy));assert(invoke({n=0}).n==0)')

    def test_reentrant_getter_keeps_each_callback_owned(self):
        self.run_lua('''
        local depth=0
        CombatLogGetCurrentEventInfo=function()
          getterCalls=getterCalls+1
          if depth==0 then
            depth=1;local s,p,row=inspect(legacy);assert(p=="native" and row[9]==987);depth=0
          end
          return unpack(native,1,native.n)
        end
        local s,p,row=inspect(legacy);assert(p=="native" and row[9]==987 and getterCalls==2)
        ''')

    def test_partial_provider_recovers_without_cached_failure(self):
        self.run_lua('CombatLogGetCurrentEventInfo=function() error("temporary") end;assert(equalTuple(invoke(legacy),legacy));installNative();local s,p,e=inspect(legacy);assert(p=="native" and equalTuple(e,legacy));CombatLogGetCurrentEventInfo=nil;assert(equalTuple(invoke(legacy),legacy))')

    def test_unit_binding_unknown_and_rebind_are_distinct(self):
        self.run_lua('''
        local api=library();local g,r=api:GetUnitGUID("raid1");assert(g==nil and r=="unavailable")
        local current="one";UnitGUID=function() return current end
        g,r=api:GetUnitGUID("raid1");assert(g=="one" and r==nil and api:IsUnitBindingCurrent("raid1",g))
        current="two";assert(not api:IsUnitBindingCurrent("raid1",g))
        current=nil;g,r=api:GetUnitGUID("raid1");assert(g==nil and r=="unknown-unit")
        UnitGUID=function() error("invalid unit") end;g,r=api:GetUnitGUID("raid1");assert(g==nil and r=="api-error")
        g,r=api:GetUnitGUID({});assert(g==nil and r=="invalid-unit")
        ''')

    def test_capability_is_presence_not_native_only_certification(self):
        self.run_lua('''
        local a=library();local contract,minor=a:GetContractVersion();assert(contract==1 and minor==2)
        local s,p,g=a:GetCapability("combatlog");assert(s=="available" and p=="legacy" and g==2)
        s,p=a:GetCapability("combatlog.nativeOnly");assert(s=="absent" and p==nil)
        installNative();s,p=a:GetCapability("combatlog");assert(s=="available" and p=="native")
        s,p=a:GetCapability("combatlog.nativeOnly");assert(s=="unqualified" and p=="native")
        s,p=a:GetCapability("not-an-api");assert(s=="unsupported" and p==nil)
        ''')

    def test_six_embedded_copies_keep_one_instance(self):
        self.run_lua('first=library();first.consumerToken={}')
        for _ in range(6):
            self.vm.execute(payload('LibStub/LibStub.lua'))
            self.vm.execute(payload(MAJOR+'.lua'))
            self.run_lua('assert(rawequal(first,library()) and rawequal(first.consumerToken,library().consumerToken))')

    def test_older_minor_upgrades_same_facade_without_state_reset(self):
        self.run_lua('LibStub.minors["LibMortoizeWrathAPI-1.0"]=0;first=library();first.ownerToken={}')
        self.vm.execute(payload(MAJOR+'.lua'))
        self.run_lua('assert(rawequal(first,library()) and first.ownerToken==library().ownerToken and library().MINOR==2)')

    def test_newer_minor_is_not_downgraded(self):
        self.run_lua('LibStub.minors["LibMortoizeWrathAPI-1.0"]=9;library().MINOR=9;library().GetContractVersion=function() return 1,9 end;first=library()')
        self.vm.execute(payload(MAJOR+'.lua'))
        self.run_lua('local a,b=library():GetContractVersion();assert(a==1 and b==9 and rawequal(first,library()))')

    def test_missing_or_malformed_stub_has_no_runtime_side_effects(self):
        for value in ['nil','false','{}','{NewLibrary=true}','{NewLibrary=function() error("bad") end}']:
            with self.subTest(value=value):
                self.run_lua('saved=LibStub;LibStub='+value)
                self.vm.execute(payload(MAJOR+'.lua'))
                self.run_lua('LibStub=saved;assert(library().MINOR==2)')

    def test_constructor_adds_no_unrelated_globals(self):
        self.run_lua('keys={};for k in pairs(_G) do keys[k]=true end')
        self.vm.execute(payload(MAJOR+'.lua'))
        self.run_lua('for k in pairs(_G) do assert(keys[k],k) end')

class AuraCases:
    def aura_vm(self):
        self.run_lua('''
        guid='owner';visible=true;exists=true;auraReads=0;rows={}
        function UnitGUID()return guid end
        function UnitExists()return exists end
        function UnitIsVisible()return visible end
        function Aura(id,name,count)
          return {name=name or ('Aura'..id),icon=123,applications=count or 0,
            duration=10,expirationTime=120,sourceUnit='player',isStealable=false,
            spellId=id,auraInstanceID=id,dispelName='Magic'}
        end
        originalReader=function(unit,index,filter)
          assert(unit=='player' and (filter=='HELPFUL' or filter=='HARMFUL' or filter=='PLAYER|HARMFUL'))
          auraReads=auraReads+1;return rows[index]
        end
        C_UnitAuras={GetAuraDataByIndex=originalReader}
        function Read(i,f)return library():ReadAuraByIndex('player',i or 1,f or 'HELPFUL')end
        function Capture(n,f)return library():CaptureUnitAuras('player',f or 'HELPFUL',n==nil and 40 or n)end
        ''')

    def test_aura_capability_is_separate_and_recovers(self):
        self.aura_vm();self.run_lua('''
        local s,p,m=library():GetCapability('aura.ordered');assert(s=='available'and p=='native'and m==2)
        C_UnitAuras=nil;assert(Read()=='unsupported');assert(Capture()=='unsupported')
        C_UnitAuras={GetAuraDataByIndex=originalReader};rows[1]=Aura(1);assert(Read()=='ok')
        ''')

    def test_aura_source_order_multiplicity_filter_and_owned_records(self):
        self.aura_vm();self.run_lua('''
        rows={Aura(91,'Same',0),Aura(3,'Same',2),Aura(91,'Third',4)}
        local s,x=Capture(60);assert(s=='ok'and x.count==3 and x.complete and x.limit==60 and x.guid=='owner'and x.provider=='native')
        assert(x.records[1].spellId==91 and x.records[2].spellId==3 and x.records[3].spellId==91)
        assert(x.records[1].applications==0 and x.records[1].isStealable==false)
        rows[1].name='provider changed';assert(x.records[1].name=='Same');x.records[2].name='consumer changed';assert(rows[2].name=='Same')
        local t,y=Capture(60,'PLAYER|HARMFUL');assert(t=='ok'and y.filter=='PLAYER|HARMFUL'and y.records[2].name=='Same')
        ''')

    def test_aura_empty_zero_return_and_nil_are_valid_end(self):
        self.aura_vm();self.run_lua('''
        assert(Read()=='end');local s,x=Capture();assert(s=='ok'and x.count==0 and x.complete)
        C_UnitAuras.GetAuraDataByIndex=function()return end
        assert(Read()=='end');s,x=Capture();assert(s=='ok'and x.count==0 and x.complete)
        ''')

    def test_aura_limits_have_explicit_coverage_not_universal_40(self):
        self.aura_vm();self.run_lua('''
        for i=1,61 do rows[i]=Aura(i)end
        local s,x=Capture(40);assert(s=='ok'and x.count==40 and not x.complete and auraReads==40)
        s,x=Capture(60);assert(s=='ok'and x.count==60 and not x.complete)
        s,x=Capture(255);assert(s=='ok'and x.count==61 and x.complete and x.records[41].spellId==41)
        rows[512]=Aura(512);assert(Read(512)=='ok')
        ''')

    def test_aura_invalid_request_never_invokes_getter(self):
        self.aura_vm();self.run_lua('''
        for _,n in ipairs({0,-1,.5,513,math.huge,'40',false})do assert(Capture(n)=='unsupported')end
        assert(library():CaptureUnitAuras('', 'HELPFUL',40)=='unsupported')
        assert(Capture(40,'UNKNOWN')=='unsupported'and auraReads==0)
        ''')

    def test_aura_remote_or_unknown_identity_uses_no_native_data(self):
        self.aura_vm();self.run_lua('''
        visible=false;assert(Read()=='unsupported');visible=nil;assert(Capture()=='unsupported')
        visible=1;exists=false;assert(Read()=='unsupported');exists=1;guid=nil;assert(Capture()=='unsupported')
        guid='owner';assert(Read()=='end');assert(auraReads==1)
        ''')

    def test_aura_missing_identity_functions_and_throw_are_safe(self):
        self.aura_vm();self.run_lua('''
        local old=UnitGUID;UnitGUID=nil;assert(Capture()=='unsupported')
        UnitGUID=function()error('identity')end;assert(Capture()=='error')
        UnitGUID=old;UnitIsVisible=function()error('visibility')end;assert(Read()=='error')
        ''')

    def test_aura_malformed_field_discards_complete_staged_query(self):
        self.aura_vm();self.run_lua('''
        rows={Aura(1),Aura(2)}
        local changes={name=false,applications='2',duration=0/0,expirationTime=math.huge,
          sourceUnit={},dispelName=false,spellId=0,icon=true,isStealable=1,auraInstanceID=-1}
        for key,value in pairs(changes)do
          local old=rows[2][key];rows[2][key]=value
          local s,x=Capture();assert(s=='error'and x==nil,key);rows[2][key]=old
        end
        ''')

    def test_aura_scalar_extra_arity_and_error_are_not_empty(self):
        self.aura_vm();self.run_lua('''
        for _,f in ipairs({function()return false end,function()return 1 end,function()return nil,nil end,
          function()return Aura(1),nil end,function()error('read')end})do
          C_UnitAuras.GetAuraDataByIndex=f;assert(Read()=='error');local s,x=Capture();assert(s=='error'and not x)
        end
        ''')

    def test_aura_guid_rebind_and_provider_swap_discard_staged_rows(self):
        self.aura_vm();self.run_lua('''
        rows={Aura(1),Aura(2)}
        C_UnitAuras.GetAuraDataByIndex=function(u,i,f)if i==2 then guid='replacement'end;return originalReader(u,i,f)end
        local s,x=Capture();assert(s=='error'and not x)
        guid='owner';C_UnitAuras.GetAuraDataByIndex=function(u,i,f)
          if i==2 then C_UnitAuras.GetAuraDataByIndex=originalReader end;return originalReader(u,i,f)end
        s,x=Capture();assert(s=='error'and not x);assert(Capture()=='ok')
        ''')

    def test_aura_identity_getter_change_is_detected(self):
        self.aura_vm();self.run_lua('''
        rows={Aura(1)};C_UnitAuras.GetAuraDataByIndex=function(u,i,f)
          if i==1 then UnitGUID=function()return 'owner'end end;return originalReader(u,i,f)end
        assert(Read()=='error');local s,x=Capture();assert(s=='error'and not x)
        ''')

    def test_aura_nested_read_does_not_replace_outer_owned_snapshot(self):
        self.aura_vm();self.run_lua('''
        rows={Aura(1),Aura(2)};local nested=false
        C_UnitAuras.GetAuraDataByIndex=function(u,i,f)
          if i==2 and not nested then nested=true;local s,x=Capture(1);assert(s=='ok'and x.records[1].spellId==1);x.records[1].spellId=99 end
          return originalReader(u,i,f)
        end
        local s,x=Capture();assert(s=='ok'and x.count==2 and x.records[1].spellId==1 and x.records[2].spellId==2)
        ''')

    def test_aura_optional_fields_and_permanent_zero_are_preserved(self):
        self.aura_vm();self.run_lua('''
        rows={Aura(1)};rows[1].sourceUnit=nil;rows[1].dispelName=nil;rows[1].isStealable=nil;rows[1].auraInstanceID=nil
        rows[1].duration=0;rows[1].expirationTime=0
        local s,x=Read();assert(s=='ok'and x.duration==0 and x.expirationTime==0 and x.sourceUnit==nil and x.isStealable==nil and x.auraInstanceID==nil)
        ''')

    def test_aura_read_is_fresh_and_does_not_retain_global_cache(self):
        self.aura_vm();self.run_lua('''
        rows={Aura(1)};local s,x=Capture();rows[1]=Aura(2);local t,y=Capture()
        assert(s=='ok'and t=='ok'and x.records[1].spellId==1 and y.records[1].spellId==2 and auraReads==4)
        assert(library().auraCache==nil and library().subscriptions==nil and library().frame==nil)
        ''')


for _engine in ['lua51','luajit21']:
    globals()['Test_'+_engine] = type('Test_'+_engine,(AuraCases,ContractCases,unittest.TestCase),{'engine':_engine})

if __name__ == '__main__':
    unittest.main(verbosity=2)
