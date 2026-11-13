#!/usr/bin/env python3
"""Summarize ONLY allowlisted observer metadata; do not export raw PIDs/logs."""
import argparse
from collections import Counter, defaultdict
import json
from pathlib import Path
import re

ROW = re.compile(r'\biokitdiag seq=(\d+) tick=(\d+) pid=(\d+) op=(\d+) phase=(\d+) arg=(\d+) kr=(0x[0-9a-f]+) result=(0x[0-9a-f]+) valid=([01])\b')
HEADER = re.compile(r'\biokitdiag v1 count=(\d+) full=([01]) allocation_failed=([01])\b')

def correlate_same_boot(text, kernel_logs):
    """Caller must supply logs of this exact boot; never export process IDs."""
    groups = defaultdict(list)
    for m in ROW.finditer(text):
        row = m.groups()
        if int(row[3]) in (1, 2):
            groups[row[2]].append(row)
    exits = {}
    for log in kernel_logs:
        for m in re.finditer(r'sheng-exit: fairplayd\.A2\[(\d+)\] status (0x[0-9a-f]+) reason ns (\d+) code (0x[0-9a-f]+)', log):
            exits[m[1]] = m.groups()[1:]
    matched = []
    for pid, rows in groups.items():
        if pid not in exits:
            continue
        terminal = [x for x in rows if x[4] == '9']
        matched.append({
            'successful_open_returns': sum(x[3]=='1' and x[6]=='0x0' and x[7]=='0x0' and x[8]=='1' for x in terminal),
            'successful_method_returns': sum(x[3]=='2' and x[6]=='0x0' for x in terminal),
            'clean_exit': exits[pid] == ('0x0','0','0x0'),
        })
    return {'matched_processes': matched, 'same_boot_required': True,
            'raw_identifiers_exported': False}

def summarize(text):
    headers = list(HEADER.finditer(text))
    if len(headers) != 1:
        return {'status':'HEADER_MISSING_OR_AMBIGUOUS','raw_identifiers_exported':False}
    count, full, failed = map(int,headers[0].groups())
    rows=[]
    for m in ROW.finditer(text):
        seq,tick,pid,op,phase,arg,kr,result,valid=m.groups()
        rows.append(dict(seq=int(seq),pid=int(pid),op=int(op),phase=int(phase),arg=int(arg),kr=int(kr,16),result=int(result,16),valid=int(valid)))
    sequences=[x['seq'] for x in rows]
    if sequences != list(range(count)):
        return {'status':'INCOMPLETE_OR_PENDING_SNAPSHOT','event_count':count,
                'complete_rows':len(rows),'raw_identifiers_exported':False}
    daemon=[x for x in rows if x['op'] in (1,2)]
    ends=[x for x in daemon if x['phase']==9]
    opens=[x for x in ends if x['op']==1]
    methods=[x for x in ends if x['op']==2]
    controls=[x for x in rows if x['op']==101 and x['phase']==9]
    by_pid=defaultdict(list)
    for x in daemon:by_pid[x['pid']].append(x)
    patterns=Counter()
    for events in by_pid.values():
        terminal=[x for x in events if x['phase']==9]
        # Pattern is metadata only; labels in the output contain no PID.
        pattern=tuple((x['op'],x['arg'],x['kr'],x['result'],x['valid']) for x in terminal)
        patterns[pattern]+=1
    return {'status':'COMPLETE_SNAPSHOT','event_count':count,'buffer_full':bool(full),
            'allocation_failed':bool(failed),'raw_identifiers_exported':False,
            'distinct_daemon_processes':len(by_pid),
            'daemon_open_returns':len(opens),
            'daemon_successful_opens':sum(x['kr']==0 and x['valid']==1 and x['result']==0 for x in opens),
            'daemon_method_returns':len(methods),
            'daemon_successful_methods':sum(x['kr']==0 for x in methods),
            'daemon_method_selector_counts':dict(Counter(x['arg'] for x in methods)),
            'control_open_returns':[{'mach_status':hex(x['kr']),'iokit_status':hex(x['result']) if x['valid'] else None} for x in controls],
            'process_operation_patterns':[{'count':n,'returns':[{'operation':op,'argument':arg,'kr':hex(kr),'result':hex(result) if valid else None} for op,arg,kr,result,valid in pattern]} for pattern,n in patterns.items()],
            'all_iokit_coverage_claimed':False,'daemon_exit_status_measured':False,
            'license_or_account_success_claimed':False}

def main():
    p=argparse.ArgumentParser()
    p.add_argument('--input',required=True,type=Path)
    p.add_argument('--out',required=True,type=Path)
    p.add_argument('--same-boot-kernel-logs', type=Path)
    a=p.parse_args()
    result=summarize(a.input.read_text())
    if a.same_boot_kernel_logs:
        result['kernel_exit_correlation'] = correlate_same_boot(
            a.input.read_text(), [p.read_text(errors='replace')
            for p in sorted(a.same_boot_kernel_logs.glob('*.txt'))])
    a.out.write_text(json.dumps(result,indent=2)+'\n')
    print('IOKit snapshot:',result['status'],'opens',result.get('daemon_successful_opens'),'methods',result.get('daemon_successful_methods'))

if __name__=='__main__': main()
