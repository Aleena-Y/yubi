# AI assistance audit log

LLM engines/utilities used during construction: opencode CLI with the
`subq-savant-1.4-free` model for code generation, refactoring and review;
QuantLib 1.44 as an independent numerical oracle in tests.

## Documented AI mistakes and fixes

1. **ACT/ACT ISMA period walk.** The first generated implementation of the
   multi-period branch carried an unused `step` variable and two overlapping
   advance branches, making it ambiguous whether a coupon period moved once
   or twice at a boundary.  Diagnosis: the loop mixed the while-condition
   with a post-slice advance.  Fix: rewrote the walk to align the reference
   period forward (or backward) and advance only when the cursor reaches
   `p_end`; parity against `ql.ActualActual(ql.ActualActual.ISMA)` now passes
   for regular, stub and multi-period segments.

2. **`PricingResult.to_dict`.** The generated comprehension used
   `f.type is date and value.isoformat()`, which returns `False` for every
   non-date field because `and` short-circuits.  Diagnosis: dataclass field
   types are strings under `from __future__ import annotations`, and the
   boolean expression was not a conditional.  Fix: explicit loop with
   `isinstance(value, date)`.

3. **Schedule boundary before issue date.** The backward generator appended
   the first boundary at or before the issue date and then appended the issue
   date, producing a spurious stub before issuance.  Diagnosis: the loop
   appended before testing the stop condition.  Fix: filter boundaries below
   the issue date and append the issue date afterwards; regression tests pin
   the front-stub dates.
