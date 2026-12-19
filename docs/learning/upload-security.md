# Upload security: rebuild, don't trust

**The problem.** A file's name and declared type are just labels the sender chose. Even the first bytes only prove how a file *starts*. A "polyglot" is a file that is a valid picture *and* something else: a script, a zip archive, a program tucked after the picture data or inside its metadata.

**What we do.** We never keep what was uploaded. We open it as a picture, read its pixels, and save a **brand-new** PNG or JPEG from those pixels (`apps/api/app/core/images.py`). Anything that isn't pixels has nowhere to live in the new file.

**The other checks along the way**
- **Size limit** before reading (300 KB logo, 3 MB background).
- **First bytes:** PNG or JPEG only; SVG is refused, because it's text that can contain script.
- **Image bombs:** we read the width and height from the header and refuse anything over 40 million pixels *before* decoding. A 50-million-pixel bomb is a few KB on disk but would need about 150 MB of memory.
- **Privacy bonus:** phone photos carry the camera model and often the GPS location where they were taken. Rebuilding drops them.
- **Worker thread:** decoding a big photo is CPU work, so it runs off the event loop (the same lesson as decision 067).

**Why not a virus scanner?** Scanners recognise *known* malware by signature. Rebuilding removes *unknown* payloads too. And the free scanner (ClamAV) needs about 1 GB of memory just to load its database.

**Where it's used:** `tenants/service.py` (`set_logo`, `set_background`), tests in `core/tests/test_images.py`, decision 068.
