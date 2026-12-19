"""Exercise the platform-query change with the same default boot policy as X910."""
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest


class PlatformQueryTests(unittest.TestCase):
    def test_default_media_clients_and_servers_see_the_same_platform(self):
        patches = Path(__file__).resolve().parents[2] / "patches/xnu-12377"
        names = [name for name in (patches / "series").read_text().splitlines()
                 if name.endswith("-x910-vmm-user.patch")]
        self.assertEqual(len(names), 1)
        # Exercise the actual C addition to sysctl_vmm_present, stopping at
        # SYSCTL_OUT. The diagnostic observer is outside the production patch.
        lines = (patches / names[0]).read_text().splitlines()
        start = next(i for i, line in enumerate(lines) if line.strip() == "vmm_present = !!vmm_present;")
        end = next(i for i, line in enumerate(lines) if "return SYSCTL_OUT" in line)
        policy = "\n".join(line[1:] for line in lines[start+1:end] if line.startswith("+"))
        source = r"""
#include <assert.h>
#include <stdbool.h>
#include <string.h>
#ifndef __arm64__
#define __arm64__ 1
#endif
struct request { const char *p; };
static const char *kernproc = "kernel";
static const char *proc_best_name(const char *p) {return p;}
static int PE_parse_boot_argn(const char *name,int *out,unsigned size) {
    assert(size==sizeof(int));
    if (strcmp(name,"x910-backlight")) return 0;
    *out=1;
    return 1;
}
static int query(int vmm_present,struct request *req) {
""" + policy + r"""
    return vmm_present;
}
int main(void) {
    const char *hidden[] = { "backboardd", "adid", "fairplayd.A2", "fairplaydeviceidentityd",
                             "AppStore", "Music", "itunescloudd", "appstored", "mediaplaybackd",
                             "akd", "accountsd", "amsaccountsd", "Preferences" };
    for (unsigned i=0; i<sizeof(hidden)/sizeof(hidden[0]); ++i) {
        struct request req = { hidden[i] };
        assert(query(1,&req)==0);
        assert(query(0,&req)==0);
    }
    const char *visible[] = { "x910-helper", "Safari", kernproc, NULL };
    for (unsigned i=0; i<sizeof(visible)/sizeof(visible[0]); ++i) {
        struct request req = { visible[i] };
        assert(query(1,&req)==1);
        assert(query(0,&req)==0);
    }
    return 0;
}
"""
        with tempfile.TemporaryDirectory() as tmp:
            executable = Path(tmp) / "test-platform"
            subprocess.run([shutil.which("clang") or "cc", "-Wall", "-Werror", "-xc", "-",
                            "-o", executable], input=source, text=True, check=True, timeout=30)
            subprocess.run([executable], check=True, timeout=10)


if __name__ == "__main__":
    unittest.main()
