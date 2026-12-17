-- SPDX-License-Identifier: MIT
-- Copyright (c) 2026 Mortoize
-- Callback-local adapters only: no event frame, timers, shared event or aura cache.
local MAJOR, MINOR, API_VERSION = "LibMortoizeWrathAPI-1.0", 2, 1
local globals = _G
local type, select, pcall, rawequal, rawget = type, select, pcall, rawequal, rawget
local unpack = unpack
local huge = math.huge

local function finite(value)
  return type(value) == "number" and value == value and value > -huge and value < huge
end

local function flags(value)
  return finite(value) and value >= 0 and value % 1 == 0
end

local function optionalString(value)
  return value == nil or type(value) == "string"
end

local function nativeGetter()
  local getter = rawget(globals, "CombatLogGetCurrentEventInfo")
  if type(getter) == "function" then
    return getter
  end
  local namespace = rawget(globals, "C_CombatLog")
  if type(namespace) == "table" and type(rawget(namespace, "GetCurrentEventInfo")) == "function" then
    return rawget(namespace, "GetCurrentEventInfo")
  end
end

local function capture(...)
  return { n = select("#", ...), ... }
end

local function callGetter(getter)
  return capture(getter())
end

local function validHeader(values)
  return values.n >= 11
    and finite(values[1])
    and type(values[2]) == "string" and values[2] ~= ""
    and type(values[3]) == "boolean"
    and optionalString(values[4]) and optionalString(values[5]) and flags(values[6]) and flags(values[7])
    and optionalString(values[8]) and optionalString(values[9]) and flags(values[10]) and flags(values[11])
end

local function sameCallback(values, ...)
  if values.n ~= select("#", ...) + 3 then
    return false
  end
  local legacyIndex = 0
  for index = 1, values.n do
    if index ~= 3 and index ~= 7 and index ~= 11 then
      legacyIndex = legacyIndex + 1
      if not rawequal(values[index], (select(legacyIndex, ...))) then
        return false
      end
    end
  end
  return true
end

local function comparedNative(...)
  local getter = nativeGetter()
  if not getter then
    return
  end
  local success, values = pcall(callGetter, getter)
  if success and validHeader(values) and sameCallback(values, ...) then
    return values
  end
end

local function normalized(values)
  return values[1], values[2], values[4], values[5], values[6], values[8], values[9], values[10], unpack(values, 12, values.n)
end

local function getCombatLogEventInfo(_, ...)
  -- The complete supplied callback is our event-context reference. The native
  -- latest-event registry alone cannot prove callback identity after reentrancy.
  if select("#", ...) < 8 then
    return
  end
  local values = comparedNative(...)
  if values then
    return normalized(values)
  end
  return ...
end

local function captureCombatLogEvent(_, ...)
  if select("#", ...) < 8 then
    return "unknown", nil, nil
  end
  local values = comparedNative(...)
  if values then
    return "ok", "native", capture(normalized(values))
  end
  return "ok", "legacy", capture(...)
end

local function getUnitGUID(_, unit)
  if type(unit) ~= "string" or unit == "" then
    return nil, "invalid-unit"
  end
  local getter = rawget(globals, "UnitGUID")
  if type(getter) ~= "function" then
    return nil, "unavailable"
  end
  local success, guid = pcall(getter, unit)
  if not success then
    return nil, "api-error"
  end
  if type(guid) ~= "string" or guid == "" then
    return nil, "unknown-unit"
  end
  return guid
end

local function isUnitBindingCurrent(self, unit, expectedGUID)
  if type(expectedGUID) ~= "string" or expectedGUID == "" then
    return false
  end
  return getUnitGUID(self, unit) == expectedGUID
end

-- Native common-field reads only. A missing/invalid capability is returned to
-- the consumer; its complete original legacy query retains fallback ownership.
-- Snapshots are newly owned, source-ordered data, never a shared retained cache.
local auraFilters = {HELPFUL=true,HARMFUL=true,["HELPFUL|PLAYER"]=true,
  ["HARMFUL|PLAYER"]=true,["PLAYER|HELPFUL"]=true,["PLAYER|HARMFUL"]=true,
  ["HELPFUL|RAID"]=true,["HARMFUL|RAID"]=true,["RAID|HELPFUL"]=true,["RAID|HARMFUL"]=true}

local function auraGetter()
  local namespace = rawget(globals, "C_UnitAuras")
  if type(namespace) == "table" then
    local getter = rawget(namespace, "GetAuraDataByIndex")
    if type(getter) == "function" then return getter end
  end
end

local function present(value)
  return value == true or finite(value) and value > 0
end

local function auraIdentity(unit)
  local guid, exists, visible = rawget(globals,"UnitGUID"),rawget(globals,"UnitExists"),rawget(globals,"UnitIsVisible")
  if type(guid) ~= "function" or type(exists) ~= "function" or type(visible) ~= "function" then return end
  if not present(exists(unit)) or not present(visible(unit)) then return end
  local value = guid(unit)
  if type(value) ~= "string" or value == "" then return end
  return value, guid, exists, visible
end

local function validAuraRequest(unit, index, filter)
  return type(unit) == "string" and unit ~= "" and flags(index) and index >= 1
    and index <= 512 and auraFilters[filter] == true
end

local function ownAura(...)
  local n = select("#", ...)
  local row = ...
  if n <= 1 and row == nil then return "end" end
  if n ~= 1 or type(row) ~= "table" then return "error" end
  local name, icon = rawget(row,"name"),rawget(row,"icon")
  local applications, dispel = rawget(row,"applications"),rawget(row,"dispelName")
  local duration, expiry = rawget(row,"duration"),rawget(row,"expirationTime")
  local source, stealable = rawget(row,"sourceUnit"),rawget(row,"isStealable")
  local id, instance = rawget(row,"spellId"),rawget(row,"auraInstanceID")
  if type(name) ~= "string" or name == "" or not flags(applications)
    or not finite(duration) or duration < 0 or not finite(expiry) or expiry < 0
    or not flags(id) or id < 1 or not optionalString(dispel) or not optionalString(source)
    or not (icon == nil or type(icon) == "string" or finite(icon) and icon >= 0)
    or not (stealable == nil or type(stealable) == "boolean")
    or not (instance == nil or flags(instance) and instance >= 1) then return "error" end
  return "ok", {name=name,icon=icon,applications=applications,dispelName=dispel,
    duration=duration,expirationTime=expiry,sourceUnit=source,isStealable=stealable,
    spellId=id,auraInstanceID=instance}
end

local function auraBindingCurrent(unit, expected, guid, exists, visible, getter)
  return auraGetter() == getter and rawget(globals,"UnitGUID") == guid
    and rawget(globals,"UnitExists") == exists and rawget(globals,"UnitIsVisible") == visible
    and present(exists(unit)) and present(visible(unit)) and guid(unit) == expected
end

local function readAura(unit, index, filter)
  if not validAuraRequest(unit,index,filter) then return "unsupported" end
  local getter = auraGetter()
  if not getter then return "unsupported" end
  local expected, guid, exists, visible = auraIdentity(unit)
  if not expected then return "unsupported" end
  local status, row = ownAura(getter(unit,index,filter))
  if not auraBindingCurrent(unit,expected,guid,exists,visible,getter) then return "error" end
  return status, row
end

local function readAuraByIndex(_, unit, index, filter)
  local ok, status, row = pcall(readAura,unit,index,filter)
  if not ok then return "error" end
  return status, row
end

local function captureAuras(unit, filter, limit)
  if not validAuraRequest(unit,limit,filter) then return "unsupported" end
  local getter = auraGetter()
  if not getter then return "unsupported" end
  local expected, guid, exists, visible = auraIdentity(unit)
  if not expected then return "unsupported" end
  local records, complete = {}, false
  for index = 1, limit do
    local status, row = ownAura(getter(unit,index,filter))
    if status == "end" then complete = true; break end
    if status ~= "ok" or auraGetter() ~= getter then return "error" end
    records[index] = row
  end
  if not auraBindingCurrent(unit,expected,guid,exists,visible,getter) then return "error" end
  return "ok", {records=records,count=#records,limit=limit,filter=filter,guid=expected,
    provider="native",complete=complete}
end

local function captureUnitAuras(_, unit, filter, limit)
  local ok, status, snapshot = pcall(captureAuras,unit,filter,limit)
  if not ok then return "error" end
  return status, snapshot
end

local function getCapability(_, capability)
  if capability == "combatlog" or capability == "combatlog.nativeOnly" then
    if nativeGetter() then
      if capability == "combatlog.nativeOnly" then
        return "unqualified", "native", MINOR
      end
      return "available", "native", MINOR
    end
    if capability == "combatlog" then
      return "available", "legacy", MINOR
    end
    return "absent", nil, MINOR
  elseif capability == "unit.identity" then
    if type(rawget(globals, "UnitGUID")) == "function" then
      return "available", "legacy", MINOR
    end
    return "absent", nil, MINOR
  elseif capability == "aura.ordered" or capability == "aura.snapshot" then
    if auraGetter() then
      if type(rawget(globals,"UnitGUID")) == "function" and type(rawget(globals,"UnitExists")) == "function"
        and type(rawget(globals,"UnitIsVisible")) == "function" then return "available", "native", MINOR end
      return "partial", "native", MINOR
    end
    return "absent", nil, MINOR
  end
  return "unsupported", nil, MINOR
end

local function getContractVersion()
  return API_VERSION, MINOR
end

-- Build implementations before announcing a new minor. Version 1 owns no
-- retained callback state, borrowed records, frames or subscription handles.
local stub = rawget(globals, "LibStub")
if type(stub) ~= "table" or type(rawget(stub, "NewLibrary")) ~= "function" then
  return
end
local success, library = pcall(rawget(stub, "NewLibrary"), stub, MAJOR, MINOR)
if not success or type(library) ~= "table" then
  return
end
library.API_VERSION, library.MINOR = API_VERSION, MINOR
library.GetContractVersion = getContractVersion
library.GetCapability = getCapability
library.GetCombatLogEventInfo = getCombatLogEventInfo
library.CaptureCombatLogEvent = captureCombatLogEvent
library.GetUnitGUID = getUnitGUID
library.IsUnitBindingCurrent = isUnitBindingCurrent
library.ReadAuraByIndex = readAuraByIndex
library.CaptureUnitAuras = captureUnitAuras
