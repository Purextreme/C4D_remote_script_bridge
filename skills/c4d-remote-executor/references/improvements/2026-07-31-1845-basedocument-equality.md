# BaseDocument wrappers require C4D equality

- Status: candidate
- Observed: 2026-07-31
- Cinema 4D: 2024.5.1
- Area: API

## Context

Automatic backup caching and active-document checks needed to recognize the same unsaved document across bridge requests.

## Failed approach

`id(c4d.documents.GetActiveDocument())` and Python `is` treated two wrappers for the same active document as different. `BaseDocument.GetGUID()` also failed with `AttributeError` because the method is not present.

## Working approach

Compare `BaseDocument` wrappers with C4D's overloaded `==`. Keep a document wrapper in the operation cache and use equality when resolving an unsaved document across requests.

## Evidence

A focused read-only C4D probe returned different Python IDs, `is_same=false`, and `equals=true`. The corrected implementation then passed `SAFE-001`, including backup reuse for an unsaved dirty document, with `ok=true` and `diagnostics.is_main_thread=true`.

## Scope

Verified only in Cinema 4D 2024.5.1. This personal Skill intentionally adds no historical-version fallback. Review this candidate separately before absorbing it into the SDK knowledge files.
