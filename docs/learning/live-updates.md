# Live updates: SSE, Redis pub/sub, tickets, and camera scanning

**Where it's used:**
- `apps/api/app/core/realtime.py` (publish, tickets, listen);
- `apps/api/app/modules/realtime/` (ticket and stream endpoints);
- `apps/web/src/lib/realtime/use-live-updates.ts`;
- `apps/web/src/features/samples/components/worklist.tsx` and `camera-scanner.tsx`.

Decision 036.

## The problem
Chidinma has the worklist open. Tunde receives a tube at reception on another computer. How does Chidinma's screen learn about it without her pressing refresh?

## 1. Server-Sent Events (SSE)
**What:** the browser opens one long HTTP request, and the server keeps writing small messages down it:

```
event: change
data: {"type": "sample.received", "section": "chem_path", "sample_id": "…"}

```

The browser's built-in `EventSource` reads them and reconnects by itself if the line drops.

**Why not WebSockets:** those are two-way. We only need server → browser, and SSE is plain HTTP, so it's simpler.

**Without it:** every screen would ask "anything new?" every few seconds, which is slow to show changes and wasteful. We still do that every 30 s, but only as a fallback.

## 2. Redis pub/sub
**What:** the post office between API processes. After a receive is saved, the API **publishes** a note on a channel named after the lab and section (`aliquot:live:<lab>:<section>`). Every open stream for that lab and section is **subscribed** and gets it at once.

**Why:** the request that saved the change and the stream that Chidinma is holding may be running in different API processes. Redis connects them.

**The note carries ids only, never patient names.** The browser then asks the normal API for the fresh worklist, which checks permissions as usual.

**If Redis is down:** publishing quietly does nothing, the ticket says "off", and pages refresh every 30 s. The database is always the truth.

## 3. Tickets
`EventSource` can't send an `Authorization` header, so the signed-in token can't go with it. Instead:
1. The page asks for a **ticket** through the normal, signed-in API.
2. The API stores a hash of a random ticket in Redis for 60 s.
3. The page opens `…/v1/realtime/stream?ticket=…`.
4. The API reads and deletes the ticket in one step (`GETDEL`), so it works **once**.

A ticket in a URL is safe here because it's useless a minute later, or after one use, and it holds no patient data.

## 4. Not keeping the computer awake
The stream re-checks every 30 s that the session is still live, but **without recording activity**. Otherwise an open worklist would keep a shared computer signed in forever, and the 15-minute idle rule (decision 030) would never fire.

## 5. Camera scanning with ZXing
`@zxing/browser` reads barcodes from the camera picture, **in the browser**: no video is uploaded anywhere.

It's fairly large, so Reception loads it only when someone taps "Use camera" (`next/dynamic`). The camera turns off as soon as a code is read or the panel closes.

Phones need `https://` for camera access. `localhost` is allowed while developing.
