#!/usr/bin/env python3
"""Compile isolated boundary observers that export fixed diagnostic metadata."""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess
from x910_prepare_iokit_observer import one

DECL = '\nextern void x910_post_event(unsigned int, unsigned int, unsigned int, unsigned int);\n'

def instrument(name, text):
    # Each call observes already-computed metadata, never changes it.
    if name == 'systemcalls.c':
        text = one(text, '\nvoid\nunix_syscall(', DECL+'\nvoid\nunix_syscall(')
        text = one(text, '\tAUDIT_SYSCALL_ENTER(code, proc, uthread);', '\tx910_post_event(3, 0, code, 0);\n\tAUDIT_SYSCALL_ENTER(code, proc, uthread);')
        text = one(text, '\tarm_prepare_syscall_return(callp, state, uthread, error);', '\tx910_post_event(3, 9, code, (unsigned int)error);\n\tarm_prepare_syscall_return(callp, state, uthread, error);')
        text = one(text, '\tarm_prepare_syscall_return(callp, regs, uthread, error);', '\tx910_post_event(3, 9, code, (unsigned int)error);\n\tarm_prepare_syscall_return(callp, regs, uthread, error);')
    elif name == 'bsd_arm64.c':
        text = one(text, '\nvoid\nmach_syscall(', DECL+'\nuintptr_t x910_post_main_base(void);\nuintptr_t x910_post_main_base(void) { return current_task()->mach_header_vm_address; }\n'+'\nvoid\nmach_syscall(')
        text = one(text, '\tretval = mach_call(&args);', '\tx910_post_event(4, 0, call_number, 0);\n\tretval = mach_call(&args);')
        text = one(text, 'skip_machcall:\n', 'skip_machcall:\n\tx910_post_event(mach_trap_table[call_number].mach_trap_returns_port ? 7 : 4, 9,\n\t    call_number, mach_trap_table[call_number].mach_trap_returns_port ? (retval != 0) : (unsigned int)retval);\n')
    elif name == 'kern_exit.c':
        text = one(text, '\nint\nexit1(proc_t p, int rv, int *retval)\n{', DECL+'\nint\nexit1(proc_t p, int rv, int *retval)\n{\n\tx910_post_event(5, 9, 1, (unsigned int)rv);')
    elif name == 'mach_msg.c':
        text = '#include <mach/mig_errors.h>\n' + text
        send = '\tmr = ipc_kmsg_send(kmsg, options, msg_timeout);'
        text = one(text, send, '''	extern bool x910_mescal_trace_active(void);
	extern void x910_mescal_trace_receiver(int receiver);
	if (__improbable(x910_mescal_trace_active())) {
		x910_mescal_trace_receiver(ipc_port_get_receiver_task(
		    ikm_header(kmsg)->msgh_remote_port, NULL));
	}
'''+send)
        receive = '\t/* Save destination port context for the trailer before copyout */'
        text = one(text, receive, '''	extern bool x910_mescal_delivery_window(void);
	extern uint32_t x910_mescal_delivery_class(uint32_t sender);
	extern void x910_mescal_delivery_result(uint32_t category, uint32_t status, uint32_t envelope);
	uint32_t diagnostic_delivery = 0, diagnostic_envelope = 0;
	if (__improbable(x910_mescal_delivery_window())) {
		diagnostic_delivery = x910_mescal_delivery_class(
		    ipc_kmsg_get_trailer(kmsg)->msgh_audit.val[5]);
		if (diagnostic_delivery) {
			const mach_msg_header_t *header = ikm_header(kmsg);
			if (header->msgh_bits & MACH_MSGH_BITS_COMPLEX) {
				diagnostic_envelope = 4;
			} else if (header->msgh_size == sizeof(*header)) {
				diagnostic_envelope = 1;
			} else if (header->msgh_size <= sizeof(*header) + 16) {
				diagnostic_envelope = 2;
			} else {
				diagnostic_envelope = 3;
			}
			/* The exact simple MIG error form is the only one with a status field.
			 * Export a fixed category, never the message ID, ports or payload bytes. */
			if (diagnostic_delivery == 2 && !(header->msgh_bits & MACH_MSGH_BITS_COMPLEX) &&
			    header->msgh_size == sizeof(mig_reply_error_t)) {
				const uint8_t *user_data = ikm_udata(kmsg, 0, false);
				if (user_data && !memcmp(user_data, &NDR_record, sizeof(NDR_record))) {
					kern_return_t reply_status;
					uint32_t category;
					memcpy(&reply_status, user_data + sizeof(NDR_record), sizeof(reply_status));
					switch (reply_status) {
					case KERN_SUCCESS: category = 1; break;
					case MIG_BAD_ID: category = 2; break;
					case MIG_BAD_ARGUMENTS: category = 3; break;
					case KERN_INVALID_ARGUMENT: category = 4; break;
					case KERN_FAILURE: category = 5; break;
					case KERN_NOT_SUPPORTED: category = 6; break;
					case MIG_TYPE_ERROR: category = 7; break;
					case MIG_REMOTE_ERROR: category = 8; break;
					default: category = 9; break;
					}
					diagnostic_envelope |= category << 8;
				}
			}
		}
	}
'''+receive)
        done = '\t/* kmsg freed */\n\nout:\n\tif (msgr_out)'
        text = one(text, done, '''	if (diagnostic_delivery) {
		x910_mescal_delivery_result(diagnostic_delivery, (uint32_t)mr, diagnostic_envelope);
	}
'''+done)
    elif name == 'hvg_sysctl.c':
        text = one(text, '\treturn SYSCTL_OUT(req, &vmm_present, sizeof(vmm_present));',
                   '''	extern void x910_mescal_vmm_result(int value, int status);
	int result = SYSCTL_OUT(req, &vmm_present, sizeof(vmm_present));
	x910_mescal_vmm_result(vmm_present, result);
	return result;''')
    else:
        raise ValueError('unsupported unit')
    return text

def main():
    p=argparse.ArgumentParser()
    p.add_argument('--source-root', type=Path, required=True)
    p.add_argument('--objects', type=Path, required=True)
    p.add_argument('--out', type=Path, required=True)
    p.add_argument('--mescal-recipient', action='store_true',
                   help='Compile only the Mach send receiver classification unit')
    p.add_argument('--mescal-vmm', action='store_true',
                   help='Compile only the virtualization sysctl observation unit')
    a=p.parse_args()
    if a.mescal_recipient and a.mescal_vmm:
        p.error('select one optional observer')
    a.out.mkdir(parents=True,exist_ok=False)
    report={}
    units={'systemcalls.c':('bsd/dev/arm/systemcalls.c','bsd/DEVELOPMENT/systemcalls.o.json'),
           'bsd_arm64.c':('osfmk/arm64/bsd_arm64.c','osfmk/DEVELOPMENT/bsd_arm64.o.json'),
           'kern_exit.c':('bsd/kern/kern_exit.c','bsd/DEVELOPMENT/kern_exit.o.json')}
    if a.mescal_recipient:
        units={'mach_msg.c':('osfmk/ipc/mach_msg.c','osfmk/DEVELOPMENT/mach_msg.o.json')}
    if a.mescal_vmm:
        units={'hvg_sysctl.c':('bsd/kern/hvg_sysctl.c','bsd/DEVELOPMENT/hvg_sysctl.o.json')}
    for name,(source,db) in units.items():
        src=a.source_root/source
        before=src.read_bytes()
        (a.out/(name+'.before')).write_bytes(before)
        candidate=a.out.resolve()/name
        candidate.write_text(instrument(name,before.decode()))
        config=json.JSONDecoder().raw_decode((a.objects/db).read_text())[0]
        assert Path(config['file']).resolve()==src.resolve()
        argv=[str(candidate) if x==config['file'] else x for x in config['arguments']]
        output=Path(name).with_suffix('.o').name if name in ('mach_msg.c','hvg_sysctl.c') else name+'.o'
        argv[argv.index('-o')+1]=str(a.out.resolve()/output)
        argv+=['-iquote',str(src.parent)]
        (a.out/(name+'.command.json')).write_text(json.dumps(argv,indent=2))
        with (a.out/(name+'.log')).open('w') as log:
            rc=subprocess.run(argv,cwd=config['directory'],stdout=log,stderr=subprocess.STDOUT).returncode
        assert before==src.read_bytes()
        report[name]={'compile_rc':rc,'input_sha256':hashlib.sha256(before).hexdigest(),'input_unchanged':True}
        if rc:
            (a.out/'report.json').write_text(json.dumps(report,indent=2));raise SystemExit(name+' compile failed')
    (a.out/'report.json').write_text(json.dumps(report,indent=2))
    print(f'{len(units)} copied boundary units compiled; source unchanged')

if __name__=='__main__':main()
