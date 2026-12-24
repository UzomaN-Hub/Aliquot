# 068: Uploaded pictures are rebuilt from their pixels

**Date:** 2026-12-19 · **Status:** Accepted

## Context
The only uploads in Aliquot are a lab's **logo** (Lab settings) and its **landing-page background** (Lab settings → Landing page). Both are Manager-only. Until now each file was checked by size and by its first bytes (PNG or JPEG; SVG refused, because it can carry script), then stored exactly as received.

That leaves a gap. A file can begin with a genuine PNG or JPEG header and still carry anything after it, or inside its metadata: a script, a zip archive, malware (a "polyglot"). Phone photos also carry the camera's details and often its **GPS location**. Uzoma asked that every uploaded file be cross-checked so nothing harmful gets in.

## Decision
Every uploaded picture goes through `core/images.rebuild` (Pillow), on a worker thread:
1. **First bytes:** PNG or JPEG only, never judged by name or declared type.
2. **Pixel count before decoding:** over 40 million pixels is refused ("image bombs": tiny files that expand to exhaust memory).
3. **Verify and fully decode:** broken, fake or cut-off files are refused with a plain message.
4. **Rebuild:**
   - turn the picture upright, as the camera meant;
   - shrink it to at most 1,024 px for a logo or 2,560 px for a background;
   - save a **new file from the pixels alone**.
   No metadata, location, text chunks, colour profile, extra frames or trailing bytes survive.

Only the rebuilt file is stored and served. It is still served with `nosniff` and a locked-down security policy (decision 062).

## Alternatives considered
- **A virus scanner (ClamAV).** It only catches *known* malware, needs about 1 GB of memory (more than the free server has), and adds a service to run. For files that may only be pictures, rebuilding is stronger: unknown payloads are dropped too.
- **A paid scanning API.** It costs money (decision 066) and sends lab files to another company.
- **Stripping metadata only.** Hidden bytes after the picture data would survive.

## Consequences
- Pillow is a direct dependency (it was already installed with WeasyPrint); listed in STACK.md.
- Colour profiles are dropped, so an unusual wide-gamut photo may look very slightly different. That's an acceptable price for a logo or background.
- Tests: `core/tests/test_images.py` covers:
  - payloads hidden after the picture and in its text notes are dropped;
  - GPS and camera details are dropped;
  - fakes, cut-off files, programs and SVG are refused;
  - the bomb is refused before decoding;
  - big pictures are shrunk.
  The lab-settings and landing tests upload real pictures and check that the served file is the rebuilt one.
- Any future upload (e.g. a signature image) must go through `rebuild`, or a decision of its own for non-picture files.
- **Advisory GHSA-rr9w-vmjp-9cg9** (24 Dec 2026). Pillow ≤ 13.0.0 can crash when ImageMath divides values from a crafted TIFF, and no fixed version exists yet. Aliquot uses neither ImageMath nor TIFF: the first-bytes check refuses TIFF, and Pillow is told to decode only PNG and JPEG (tested). pip-audit sets aside this one id, with the reason in `security.yml`. Remove the exception when Dependabot brings a patched Pillow.
