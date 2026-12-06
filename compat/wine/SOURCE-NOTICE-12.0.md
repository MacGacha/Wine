# MacGacha source-built Wine 12.0-rc1 candidate

Base: official Wine `wine-12.0-rc1`, commit
`42c95e676ec8d00245af5839d39ba330dc6576d0`.
The WineHQ source archive and detached release signature are recorded in
`source-runtime-12.0.lock.json`. Wine remains LGPL-2.1-or-later.
See COPYING.LIB, AUTHORS and NOTICES.md in the runtime.

The compatibility delta carries the paired MSync client/server, ARM64
wineserver for x86 clients, D3DMetal and FSR bridges, cursor corrections,
IOSurface surface queue and keyboard fixes from the Wine 11.22 port. It
retains Wine 12.0-rc1's direct mouse delivery, GCMouse support and server-side
key repeat. Protocol tables are regenerated from the Wine 12.0-rc1 protocol
with the retained extensions. The independent opt-in Dock icon patch also
applies. No separate crypt32 correction is applied.

Only three named build and staging scripts are copied from the exact Wine
11.20 fork archive retained in the lock. Runtime source changes enter through
the checksum-pinned delta and changed-file manifest. Original inputs, notices,
build scripts and receipts accompany the candidate under source-inputs.

Dependencies and tools come from the pinned `source-build.lock.json` inputs.
Their configuration and source-delivery limits remain in SOURCE-NOTICE.md.
Runtime dependency notices remain under share/licenses and
lib/GStreamer.framework/Versions/1.0/share/licenses.

Apple graphics and sidecars are excluded. DXMT and consented D3DMetal are
separate inputs. Neither the Wine 11.20 nor Wine 11.22 Surround module is
qualified for this ABI. MacGacha build orchestration and wrapper are
GPL-3.0-only with the project NOTICE term. This local candidate does not
authorize publication.
