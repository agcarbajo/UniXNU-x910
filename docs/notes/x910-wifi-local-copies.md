# x910-wifi-local-copies

> Owner allows the Wi-Fi passphrase inside local-only diagnostic copies of the tablet's Data; scrubbing optional; still never print or commit it

2026-11-07 the owner said the iPadOS 27 install holds nothing important and Data copies to the Mac (backup27_store.py / build27_data_image.py) are fine for any diagnostic purpose; if they stay local and never go to a repository, the Wi-Fi passphrase need not be scrubbed from them (round.sh's scrub27_psk.py step is optional).

**Why:** the scrub was a precaution for credentials leaving the machine; local-only copies are acceptable to the owner.

**How to apply:** do Data copies freely for diagnosis; never print the passphrase, never commit or upload a copy or a file containing it, never put a network block in the addon (see [x910-ipados27-lessons](x910-ipados27-lessons.md)).
