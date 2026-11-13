#!/usr/bin/env python3
"""Redacted post-IOKit metadata analysis. No raw identities or message contents."""
import argparse
from collections import Counter,defaultdict
import json
from pathlib import Path
import re

ROW=re.compile(r'iokitdiag seq=(\d+) tick=(\d+) pid=(\d+) op=(\d+) phase=(\d+) arg=(\d+) kr=(0x[0-9a-f]+) result=(0x[0-9a-f]+) valid=([01]) tid=(\d+)')

def public_names(root):
    names={}
    for line in (root/'bsd/kern/syscalls.master').read_text().splitlines():
        m=re.match(r'\s*(\d+)\s+\w+\s+\w+\s+\{\s*\S+\s+(\w+)\(',line)
        if m:names[int(m[1])]=m[2]
    alternatives=defaultdict(set)
    for number,name in re.findall(r'/\*\s*(\d+)\s*\*/\s*MACH_TRAP\(\s*(\w+)',(root/'osfmk/kern/syscall_sw.c').read_text()):
        if name != 'kern_invalid':alternatives[int(number)].add(name)
    traps={number:next(iter(options)) if len(options)==1 else 'configuration_dependent_trap'
           for number,options in alternatives.items()}
    errors={}
    for path in ('bsd/sys/errno.h','osfmk/mach/message.h','osfmk/mach/kern_return.h'):
        for name,value in re.findall(r'^#define\s+((?:E[A-Z0-9_]+|MACH_(?:SEND|RCV)_[A-Z0-9_]+|KERN_[A-Z0-9_]+))\s+((?:0x[0-9a-fA-F]+)|[0-9]+)\b',(root/path).read_text(),re.M):
            errors.setdefault(int(value,0),[]).append(name)
    return names,traps,errors

def analyze(text, names=None,traps=None,errors=None):
    names=names or {};traps=traps or {};errors=errors or {}
    header=re.search(r'v1 count=(\d+) full=([01]) allocation_failed=([01])',text)
    if not header:return {'status':'NO_HEADER'}
    groups=defaultdict(list)
    rows=[]
    for m in ROW.finditer(text):
        seq,tick,pid,op,phase,arg,kr,result,valid,tid=m.groups()
        row=dict(seq=int(seq),tick=int(tick),pid=pid,op=int(op),phase=int(phase),number=int(arg),status=int(kr,16),aux=int(result,16),tid=tid)
        rows.append(row);groups[pid].append(row)
    out={'status':'COMPLETE_SNAPSHOT' if [x['seq'] for x in rows]==list(range(int(header[1]))) else 'INCOMPLETE_SNAPSHOT',
         'events':int(header[1]),'full':header[2]=='1','allocation_failed':header[3]=='1',
         'raw_identifiers_exported':False,'processes':[]}
    for pid,events in groups.items():
        if not any(x['op']==8 for x in events):continue
        tids={};trace=[];failures=Counter()
        for x in events:
            if x['op'] not in (3,4,5,7,8):continue
            tids.setdefault(x['tid'],len(tids)+1)
            item={'thread':tids[x['tid']],'operation':x['op'],'phase':x['phase'],'number':x['number']}
            if x['op']==3:item['name']=names.get(x['number'],'unknown_syscall')
            elif x['op'] in (4,7):item['name']=traps.get(x['number'],'unknown_trap')
            if x['op']==7:item['port_present']=bool(x['status'])
            else:
                item['status']=hex(x['status'])
                if x['phase']==9 and x['status'] and x['op'] in (3,4):
                    labels=[s for s in errors.get(x['status'],[]) if (s.startswith('E') if x['op']==3 else not s.startswith('E'))]
                    item['status_names']=labels
                    failures[(x['op'],x['number'],hex(x['status']))]+=1
            trace.append(item)
        out['processes'].append({'ordinal':len(out['processes'])+1,'exit1_requested':any(x['op']==5 for x in events),
            'exit1_statuses':[hex(x['status']) for x in events if x['op']==5],
            'exit_unwind':[{'frames_examined':x['number'],'error':x['status'],'base_present':bool(x['aux'])} for x in events if x['op']==10 and x['phase']==0],
            'checkpoint_unwind':[{'frames_examined':x['number'],'error':x['status'],'base_present':bool(x['aux'])} for x in events if x['op']==11 and x['phase']==0],
            'checkpoint_executable_offsets':[{'frame':x['number'],'offset':hex(x['status'])} for x in events if x['op']==11 and x['phase']==1],
            'exit_executable_offsets':[{'frame':x['number'],'offset':hex(x['status'])} for x in events if x['op']==10 and x['phase']==1],
            'error_categories':[{'operation':k[0],'number':k[1],'status':k[2],'count':v} for k,v in failures.items()],
            'trace':trace})
    shapes=Counter()
    requested={}
    # Operation 9 carries counts, not status codes or response contents.
    for m in ROW.finditer(text):
        seq,tick,pid,op,phase,arg,kr,result,valid,tid=m.groups()
        if op!='9':continue
        key=(pid,tid,arg)
        if phase=='6':requested[key]=(int(kr,16),int(result,16))
        elif phase=='7' and key in requested:
            before=requested.pop(key)
            shapes[(int(arg),before[0],int(kr,16),before[1],int(result,16))]+=1
    out['output_shapes']=[{'selector':k[0],'requested_inband_bytes':k[1],'reported_inband_bytes':k[2],
        'requested_descriptor_bytes':k[3],'reported_descriptor_bytes':k[4],'count':n} for k,n in shapes.items()]
    out['caution']='Errno may reflect expected feature probes. Blocking Mach continuations may omit a normal-return event. exit1 is a request marker.'
    return out

def analyze_ams(text):
    events=[(int(state),int(task)) for state,task in re.findall(r'amsdiag event=\d+\.\d+ state=(\d+) task=(\d+)',text)]
    tasks=defaultdict(Counter)
    for state,task in events:
        if task:tasks[task][state]+=1
    quality={key:int(value) for key,value in re.findall(r'\b(events|lines|unresolved_pid|bad_entry|bad_offset|bad_header|bad_timestamp|decode_error) (\d+)',text)}
    return {'event_counts':dict(Counter(s for s,t in events)), 'tasks_seen':len(tasks),
            'tasks_encoding_or_start':sum(bool(c[1]) for c in tasks.values()),
            'tasks_encoding_with_finish':sum(bool(c[1] and c[2]) for c in tasks.values()),
            'tasks_encoding_with_error':sum(bool(c[1] and c[3]) for c in tasks.values()),
            'stream_summary_present':'oslogbg ' in text,'quality':quality,
            'raw_messages_exported':False,'caution':'Missing completion events alone do not establish a stalled request.'}

def main():
    p=argparse.ArgumentParser();p.add_argument('--input',type=Path,required=True);p.add_argument('--source-root',type=Path,required=True);p.add_argument('--ams',type=Path);p.add_argument('--out',type=Path,required=True)
    a=p.parse_args();n,t,e=public_names(a.source_root);report=analyze(a.input.read_text(),n,t,e)
    if a.ams:report['ams']=analyze_ams(a.ams.read_text())
    a.out.write_text(json.dumps(report,indent=2)+'\n');print('post-IOKit:',report['status'],'armed processes',len(report.get('processes',[])))
if __name__=='__main__':main()
