#!/usr/bin/env python3
"""Redacted post-IOKit metadata analysis. No raw identities or message contents."""
import argparse
from collections import Counter,defaultdict
import json
from pathlib import Path
import re

ROW=re.compile(r'iokitdiag seq=(\d+) tick=(\d+) pid=(\d+) op=(\d+) phase=(\d+) arg=(\d+) kr=(0x[0-9a-f]+) result=(0x[0-9a-f]+) valid=([01]) tid=(\d+)')

def analyze_boot(text):
    header=re.search(r'boot_v1 count=(\d+) fullmask=(\d+)',text)
    if not header:return {'status':'UNAVAILABLE'}
    rows=[]
    for seq,kind,phase,caller,tick,value in re.findall(r'bootseq=(\d+) kind=(\d+) phase=(\d+) caller=(0x[0-9a-f]+) tick=(\d+) value=(\d+)',text):
        entry={'sequence':int(seq),'kind':int(kind),'phase':int(phase),'caller_code_offset':caller}
        if kind=='1':entry.update(operation='IOAESAccelerator_lookup',result_available=phase=='9',service_present=bool(int(value)) if phase=='9' else None)
        elif kind=='2':entry.update(operation='calendar_seconds',result_available=phase=='9',seconds=int(value) if phase=='9' else None)
        rows.append(entry)
    return {'status':'COMPLETE' if [r['sequence'] for r in rows]==list(range(int(header[1]))) else 'INCOMPLETE',
        'io_saturated':bool(int(header[2])&2),'clock_saturated':bool(int(header[2])&4),'events':rows,
        'scope':'first eight observations per kind, original FairPlay executable caller range only; no arguments or service data'}

def analyze_software_aes(text):
    match=re.search(r'software_aes_v1 stage=(\d+) result=(0x[0-9a-f]+) kat=(\d+) interface=(\d+) registered=(\d+) completed=(\d+) unsupported_key=(\d+) software_explicit_keys_only=([01])',text)
    if not match:return {'status':'UNAVAILABLE'}
    stage,result,kat,api,registered,completed,unsupported,explicit=match.groups()
    extra={key:int(value) for key,value in re.findall(r'\b(device_key_requests|other_nonzero_key_requests|unsupported_operation_requests|rejected_key_kind|rejected_operation_kind|flagged_software_requests|local_software_uid|uid_ready|uid_file_created|uid_file_loaded|uid_file_error|rejected_actor|uid2204_calls)=(-?\d+)',text)}
    return {'status':'REGISTERED_KAT_PASSED' if registered=='1' and kat=='1' and api=='1' else 'NOT_QUALIFIED',
        'stage':int(stage),'start_result':result,'known_answer':int(kat),'interface_test':int(api),'registered':registered=='1',
        'completed_including_selftests':int(completed),'unsupported_including_selftests':int(unsupported),'explicit_software_keys_only':explicit=='1','request_kinds':extra}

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
        row=dict(seq=int(seq),tick=int(tick),pid=pid,op=int(op),phase=int(phase),number=int(arg),status=int(kr,16),aux=int(result,16),valid=valid=='1',tid=tid)
        rows.append(row);groups[pid].append(row)
    out={'status':'COMPLETE_SNAPSHOT' if [x['seq'] for x in rows]==list(range(int(header[1]))) else 'INCOMPLETE_SNAPSHOT',
         'events':int(header[1]),'full':header[2]=='1','allocation_failed':header[3]=='1',
         'raw_identifiers_exported':False,'processes':[],'boot_dependencies':analyze_boot(text),'software_aes':analyze_software_aes(text)}
    recipient_classes = {0:'other_user_process', 1:'fairplayd.A2', 2:'fairplaydeviceidentityd',
                         3:'launchd', 4:'securityd', 5:'mobilegestaltd', 6:'adid', 7:'no_user_receiver'}
    out['helper_mescal_transport'] = [
        {'sequence':x['seq'], 'trap':x['number'], 'return_status':hex(x['status'])}
        if x['op']==24 else {'sequence':x['seq'], 'receiver_class':recipient_classes.get(x['number'],'unknown')}
        for x in rows if x['op'] in (24,25) and x['valid']]
    out['concurrent_fairplay_bsd_failures'] = [
        {'sequence':x['seq'], 'syscall':names.get(x['number'],x['number']), 'errno':x['status']}
        for x in rows if x['op']==26 and x['valid']]
    out['helper_mescal_delivery'] = [
        {'sequence':x['seq'], 'direction':{1:'helper_to_fairplay',2:'fairplay_to_helper'}.get(x['number'],'unknown'),
         'receive_status':hex(x['status']),
         'envelope':{0:'unavailable',1:'header_only',2:'short_simple',3:'longer_simple',4:'complex'}.get(x['aux'] & 0xFF,'unknown'),
         'mig_reply':{1:'success',2:'bad_id',3:'bad_arguments',4:'invalid_argument',5:'failure',6:'not_supported',
                      7:'type_error',8:'remote_error',9:'other'}.get(x['aux'] >> 8)
                      if x['number']==2 and x['status']==0 and (x['aux'] & 0xFF)==2 else None}
        for x in rows if x['op']==27 and x['valid']]
    out['mescal_virtualization_queries'] = [
        {'sequence':x['seq'], 'role':{1:'helper',2:'fairplayd.A2',3:'mobilegestaltd'}.get(x['number'],'unknown'),
         'returned_virtual':bool(x['aux']) if x['valid'] else None, 'return_status':hex(x['status'])}
        for x in rows if x['op']==28]
    for pid,events in groups.items():
        if not any(x['op'] in (8,12,14,15,16,17,18,19,20) for x in events):continue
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
                if x['op']==3 and x['status'] in (0xffffffff,0xfffffffe):
                    item['return_convention']='ERESTART' if x['status']==0xffffffff else 'EJUSTRETURN'
                elif x['phase']==9 and x['status'] and x['op'] in (3,4):
                    labels=[s for s in errors.get(x['status'],[]) if (s.startswith('E') if x['op']==3 else not s.startswith('E'))]
                    item['status_names']=labels
                    failures[(x['op'],x['number'],hex(x['status']))]+=1
            trace.append(item)
        out['processes'].append({'ordinal':len(out['processes'])+1,'exit1_requested':any(x['op']==5 for x in events),
            'sample_from_exec':any(x['op']==18 for x in events),
            'checkpoint_reached':any(x['op']==8 for x in events),
            'scoped_aes_refusals':[{'key_source_kind':x['number'] if x['number']!=0xffffffff else 'other','operation_kind':x['aux'] if x['aux']!=0xffffffff else 'other','status':hex(x['status']),'sequence':x['seq']} for x in events if x['op']==20 and x['status']!=0],
            'scoped_aes_requests':[{'key_source_kind':x['number'] if x['number']!=0xffffffff else 'other','operation_kind':x['aux'] if x['aux']!=0xffffffff else 'other','status':hex(x['status']),'sequence':x['seq']} for x in events if x['op']==20],
            'scoped_driver_dependencies':[{'service':'IOAESAccelerator' if x['number']==1 else 'unknown','service_present':bool(x['status']),'sequence':x['seq']} for x in events if x['op']==19],
            'provider_context':[{'phase':'before' if x['phase']==5 else 'after','available':x['valid'],'provider_nonnull':bool(x['status']) if x['valid'] else None,'context_nonnull':bool(x['aux']) if x['valid'] else None} for x in events if x['op']==17],
            'selector21_reported_statuses':[{'status':hex(x['status']),'field_available':x['phase']==9} for x in events if x['op']==16],
            'dispatch_client_flags':[{'selector':x['number'],'fairplay_client_class':bool(x['status']),'userclient_2022':bool(x['aux'])} for x in events if x['op']==15 and x['phase']==0],
            'dispatch_targets':[{'selector':x['aux'],'module':{1:'reference_fairplay_text_range',2:'emitted_kernel_region'}.get(x['number'],'unclassified'),'code_offset':hex(x['status']) if x['number'] in (1,2) else None} for x in events if x['op']==15 and x['phase']==1],
            'registry_availability':[{'lookup':{1:'product_entry',2:'product_id'}.get(x['number'],'unknown'),'present':bool(x['status'])} for x in events if x['op']==14],
            'exit1_statuses':[hex(x['status']) for x in events if x['op']==5],
            'internal_crypto_results':[{'operation':{1:'aes_decrypt_key',2:'aes_decrypt_cbc'}.get(x['number'],'unknown'),'status':hex(x['status'])} for x in events if x['op']==12],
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
