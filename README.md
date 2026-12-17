# LibMortoizeWrathAPI-1.0

Shared, embeddable WrathClassicAPI compatibility helpers for original WoW 3.3.5a (Interface 30300), Lua 5.1 and LuaJIT.

The library keeps capability selection and callback-local data adaptation separate from addon-owned gameplay, UI, persistence and network behavior. Legacy operation remains supported without WrathClassicAPI.

Version `0.1.0-RC1`, API contract 1, LibStub minor 1. This candidate implements stateless capability, unit-binding and combat-log adapters. It creates no frames, subscriptions, timers, shared event caches or aura caches.

## Embedding

Copy `Source/LibMortoizeWrathAPI-1.0` into the addon's library directory and load its XML before the consumer adapter:

```text
Libs\LibMortoizeWrathAPI-1.0\LibMortoizeWrathAPI-1.0.xml
```

The XML includes the unchanged public-domain LibStub bootstrap. Each addon can run independently. Multiple embedded copies select one compatible library instance. Preserve the MIT license and LibStub attribution, pin the source commit and verify payload hashes. A bundle is an embedding kit, not a standalone addon to enable in the game.

```lua
local api = LibStub("LibMortoizeWrathAPI-1.0", true)
-- Check API_VERSION == 1 and the specific method before using a partial copy.
local a, b = api:GetContractVersion() -- 1, LibStub minor
local status, provider, generation = api:GetCapability("combatlog")
```

`GetCapability` describes current function presence, not native behavioral or performance certification. `generation` is the contract minor in this stateless version. Getters resolve current host functions on every call; provider failures are not permanently cached. Unknown capability names return `unsupported`.

## Combat-log contract

`api:GetCombatLogEventInfo(...)` is called synchronously with the **actual current callback's complete legacy arguments**. It returns the legacy eight-field header and full original payload, preserving explicit return count, internal/trailing nil and false. A matching native 11-field header is normalized; missing, malformed, throwing, stale or mismatched native data falls back to the original callback exactly once. Payload tables/userdata, if present, require raw identity.

Fewer than eight supplied arguments yield no result and do not call a retained native getter. Native-only operation is intentionally unqualified: a schema-correct latest-event tuple cannot establish callback identity after pre-entry reentrancy. A version marker cannot enable this path. Addons must drop unknown ingress before their normalizers.

For explicit diagnostics/retention, `api:CaptureCombatLogEvent(...)` returns `"ok", provider, record` or `"unknown", nil, nil`. The record is a new, caller-owned canonical legacy tuple with `.n`; it is never retained by the library. This diagnostic form allocates an extra output table. The tuple getter is the normal hot-path interface.

No cross-callback timestamp/frame deduplication occurs. No callbacks are queued or gameplay actions performed. Consumer-specific coarse filters, proc timelines and decisions remain addon-owned. A native getter plus comparison can add work to a complete legacy callback; full consumer workload must be measured before claiming a speed improvement.

## Unit identity

`GetUnitGUID(unit)` returns the nonempty GUID string, or `nil, reason`: `invalid-unit`, `unavailable`, `api-error`, `unknown-unit`. No raw API error is exposed. `IsUnitBindingCurrent(unit, guid)` compares a fresh GUID; callers still own pre/post query checks and pull/world/roster epochs. A token is not a durable identity or group-membership proof.

## Validation and development

Use Python 3.11+ and the pinned `Development/requirements.txt`:

```text
python -m unittest discover -s Development -p test_library.py -v
python Development/mutations.py
python Development/package.py
```

The package command verifies XML/payload, creates a versioned embedding ZIP with commit/hash manifest, verifies its actual payload and reruns the same Lua 5.1/LuaJIT tests from the ZIP. CI performs the same checks. Native current-client behavior, full raid workload and FPS acceptance remain separate.

Eight compiling behavioral mutations must be rejected on both engines. For an explicit multi-product candidate check, `Development/verify_consumers.py --wa <source-or-ZIP> --rf <Source-or-ZIP> --mrc <Source-or-ZIP> --output <receipt.json>` loads the actual embedded XML and actual ingress adapters in all six load orders. Its 156 cases test embedding/facade wiring; the products' full Runtime/task/incident/UI suites are separate gates. It requires explicit local source or installer inputs and does not fetch unreviewed peers.

The initial main branch contains repository metadata; candidate code is developed on `feature/wrath-api-helper` until user acceptance. The library is independently authored MIT code; it does not embed WeakAuras, private auras or Merfin code. Public-domain LibStub is preserved separately.
