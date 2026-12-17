-- SPDX-License-Identifier: MIT
-- Copyright (c) 2026 Mortoize
-- Callback-local adapters only: no event frame, timers, shared event or aura cache.
local MAJOR, MINOR, API_VERSION = "LibMortoizeWrathAPI-1.0", 1, 1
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
