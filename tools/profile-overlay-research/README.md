# Exact v16 payload synthetic offline overlay rehearsal
The actual previously delivered v16 (private original signer) payload was
verified locally to match the public prior disposable APK on all 1302
non-signature ZIP members. CI downloads only the authorized public artifact,
verifies pinned archive/APK SHA256, re-signs it with a fresh disposable
certificate and verifies unchanged non-signature payload. The candidate
normal runtime is unchanged except explicitly confirmed saved profile UI.
It uses identical package com.btcaipro.app.previewhistory but a temporary
CI signer, not the actual user's certificate. Never distribute these APKs.

On an offline disposable emulator, original v16 UI must save all 15
synthetic risk inputs and select two exact strategy families, set explicit
light theme contrasting system dark. After install -r candidate v17, same
UID and first install time and one launcher are required. Actual fresh UI
reads all saved inputs and theme, then explicitly selects profile, cancels
and verifies empty native property with changed generation, updates the
saved synthetic risk, and confirms the new native profile. No market starts,
private payload is never written to output, no strategy publication. This
does not prove production independent-time native integration or the actual
user signer candidate. Actual original signer overlay remains separate.
