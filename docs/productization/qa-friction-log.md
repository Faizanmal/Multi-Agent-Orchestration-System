# QA friction and product behavior log

No user study or production telemetry was available during Phase 25. No timing, completion, pricing-comprehension, or recovery metrics are fabricated here.

| Measure | How to capture in synthetic staging | Result |
| --- | --- | --- |
| Time to first run | Browser journey timestamp from workspace creation to first persisted run completion; report median and p90 across clean synthetic sessions. | Unknown; not measured |
| Failure recovery | Inject a provider outage and worker restart; measure time from visible failure to durable recovered/terminal state and whether retry is clear. | Unknown; not measured |
| Unrecognized state | Ask testers to identify run status, approval state, and proposed versus executed effects without facilitator help. Record confusion and wrong interpretations. | Unknown; not measured |
| Pricing clarity | Ask testers to explain plan, quota, and cancellation state after billing page visit; do not trigger live checkout or charge. | Unknown; not measured |

## Privacy and instrumentation

Use synthetic accounts and documents. Store only event timestamps, journey step, outcome, coarse device class, and correlation IDs scoped to the test workspace. Do not capture keystrokes, document bodies, credentials, raw payment data, or cross-session identity. Delete disposable staging tenants and their artifacts after the agreed reset period.

## Current friction observed from testability

- The product journeys cannot be verified without a running frontend/backend and disposable persistent database.
- Public demo fallback can be tested only through its explicit unavailable state until the backend is reachable; a fabricated successful run is not acceptable.
- A release-gate UI test needs persisted workflow and evaluation state; the browser case is authored to exercise that server path, but has not run here.
