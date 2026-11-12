"""Is the W-row 'offer' attributed to the right swap? LegacyDisplayProbe.cpp native_legacy_swap_stage gives each flip (stage 1) to the
oldest swap without offered/done, and a blank frame's stage 2 marks the oldest swap without done (not the blank swap), so after a blank
frame every flip may be credited to the swap before it. Test: with correct attribution a swap often flips before the next one is validated
(offer < next interval); with the one-swap shift, offer >= next interval always.
usage: shifttest.py <logdir>..."""
import re,sys
from pathlib import Path
for arg in sys.argv[1:]:
    d=Path(arg);text=(d/'slots.txt').read_text(errors='replace');W={}
    for m in re.finditer(r'^W(\d+) t=(\d+)\.(\d+)s \+(\d+)ms offer=(-?\d+)ms',text,re.M):
        W[int(m.group(1))]=(int(m.group(2))*1000+int(m.group(3)),int(m.group(5)))
    ns=sorted(W);tot=below=0;eq=0
    for a in ns:
        if a+1 not in W or W[a][1]<0:continue
        iv=W[a+1][0]-W[a][0];o=W[a][1];tot+=1
        if o<iv:below+=1
        if 0<=o-iv<=2:eq+=1
    bl=re.findall(r'blank (\d+) flips',text);
    first_blank=None
    print(f"{d.parent.name}: swaps {tot} offer<next-interval {below} ({100*below/max(tot,1):.1f}%), offer within 0-2 ms above next interval {eq} | blank counter last {bl[-1] if bl else '?'}")
