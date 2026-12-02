# Sample reception: scanners, steps and recollections

**Where it's used:**
- `apps/api/app/modules/samples/service.py` (`SAMPLE_ACTIONS`, `collect`, `receive`, `reject`, `_recollect`);
- `apps/api/migrations/versions/20261202_0013_sample_reception.py`;
- `apps/web/src/features/samples/components/reception.tsx`.

Decision 035.

## 1. A USB barcode scanner is a keyboard
Most lab scanners plug in over USB and pretend to be a keyboard. Scanning a label "types" `261202-0001-CP1` very fast, then presses **Enter**.

So the Reception page needs no scanner code: one text field inside a `<form>`. Enter submits the form, and the page looks the barcode up. After Receive or Reject, the field empties and keeps focus, so the next scan goes straight in.

**What goes wrong without care:** if focus moves to a button after receiving, the next scan types into nothing, or presses that button with Enter. That's why the code calls `input.current?.focus()` after every action.

Scanners may also send lower case or stray spaces, so the barcode is trimmed and uppercased on both the web and the API.

## 2. The same transition table as a lab's life
See [lab-lifecycle.md](lab-lifecycle.md). A sample is allowed to move only along the table:

```
collect: awaiting collection → collected      (Front Desk)
receive: collected → received                 (the section's scientists)
reject:  collected or received → rejected     (the section's scientists)
```

The bench will add in progress → resulted → released (Stages 7–8). Each is one more row.

## 3. Why a recollection is a new sample
A rejected tube is never "fixed". The patient gives a new tube. So rejecting:
1. marks the old sample `rejected`, with who, when and why;
2. creates a **new** sample on the same request, with a new barcode (CP1 → CP2);
3. links the new one back with `recollection_of_id`.

The history stays honest: you can see that tube CP1 was haemolysed at 09:20 and that CP2 replaced it. If we reused CP1's barcode, two different tubes would share one code.

## 4. Lazy imports to break a circle
`requests` imports `samples`, because making a request makes its containers. `samples` needs to read a little about its request (lab number, priority, payment). Importing `requests` at the top of `samples` would make Python import each module from inside the other, and one would be half-built.

The fix is to import inside the function that needs it:

```python
async def _bench_request(session, request_id):
    from app.modules.requests import service as requests  # noqa: PLC0415
    return await requests.for_bench(session, request_id)
```

By the time the function runs, both modules are fully loaded. `staff` → `auth` does the same.

## 5. The database double-checks
The service enforces the order of steps. Migration 0013 adds CHECKs so no bug can leave a sample half-recorded: `collected_at` only with `collected_by`, and a rejected sample always with who, when and a known reason.
