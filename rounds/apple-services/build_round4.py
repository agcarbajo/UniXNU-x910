#!/usr/bin/env python3
"""Build Round 4: BootWatchdogPolicy perf+rotation fix + expanded VMM-hide & mediaplaybackd injection + updated compat & helper."""
import argparse
import json
import os
from pathlib import Path
import plistlib
import re
import shutil
import struct
import subprocess
import sys
import time
import tomllib
import uuid
import zlib

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "tools/host"))
sys.path.insert(0, str(REPO / "scripts"))
import gb_runner as gb
from x910_addon_repro_compare import digest
from x910_boot_utc_adt import candidate as adt_candidate, refresh as adt_refresh
from x910_product_profile_candidate import parse_dt

WORK = Path(os.environ.get("X910_WORK_DIR", str(Path.home() / "x910-work/appstore-dec19")))
GOLDEN = WORK / "esp-golden-backup"
R3 = WORK / "round3"
OUT = WORK / "round4"

B = Path(os.environ.get("X910_BUILD_ROOT", str(Path.home() / "x910-build/27")))
U = B / "UniXNU-ipados27"
T = U / "out/x910/ipados-27.0.1-24A446/x910_ipados27_minimal/tree"
OBJ = T / "build/xnu/ios-obj/DEVELOPMENT_ARM64_BCM2837"
ST = T / "build/sheng-source-storage"
ARCHIVE_ORIG = ST / "libShengSourceStorage.a"

F = Path("/Users/agcar/x910-work/amsdirect-20261113")
N = Path("/Users/agcar/x910-work/appstore-dec10/catalog-default-platform-20261212")
Y = Path("/Users/agcar/x910-work/appstore-dec10/volatile-mobile-owners-20261212")
PRIOR_HVG = F / "fairplay-vmm-sysctl-20261120"
PRIOR_MEDIA = Path("/Users/agcar/x910-work/appstore-dec10/boot-policy-control/media")

ENV = dict(
    os.environ,
    DEVELOPER_DIR="/Applications/Xcode_26.6.app/Contents/Developer",
    UNIXNU_XNU_ARCH="arm64e",
    UNIXNU_IOS_VERSION="27.0",
    UNIXNU_UEFI="/Volumes/DATA/Proyectos/x910/iPad OS/sources/uefi-sheng",
    PATH="/Users/agcar/x910-build/bin27nm:/Users/agcar/x910-build/bin27:/Users/agcar/x910-build/bin:/opt/local/bin:"
    + os.environ["PATH"],
)

VMM_HIDE_PROCS = [
    "backboardd",
    "mobilegestaltd",
    "adid",
    "fairplayd",
    "fairplayd.A2",
    "fairplaydeviceidentityd",
    "lskdd",
    "lskdP7d",
    "fpassetmanagerd",
    "mediamlxpc",
    "akd",
    "absd",
    "apsd",
    "Preferences",
    "AppStore",
    "Music",
    "MobileStore",
    "MusicKitUI",
    "StoreKitUISceneService",
    "musicd",
    "mediaplaybackd",
    "mediaserverd",
    "audiomxd",
    "AudioConverterService",
    "medialibraryd",
    "itunescloudd",
    "appstored",
    "itunesstored",
    "storekitd",
    "amsaccountsd",
    "amsengagementd",
    "jetpackassetd",
    "accountsd",
    "appleaccountd",
    "appleidsetupd",
    "cdpd",
    "followupd",
    "cloudd",
    "nsurlsessiond",
    "dasd",
    "installcoordinationd",
    "installd",
    "StreamingUnzipService",
    "containermanagerd",
]

KERN_EXEC_INJECT_SELECT = r"""
	/* X910 Apple Services compat dylib injection (kill-switch: x910-no-apple-compat=1) */
	{
		static int x910_compat_off = -1;
		int off = __atomic_load_n(&x910_compat_off, __ATOMIC_RELAXED);
		if (off < 0) {
			uint32_t v = 0;
			off = (PE_parse_boot_argn("x910-no-apple-compat", &v, sizeof(v)) && v != 0) ? 1 : 0;
			__atomic_store_n(&x910_compat_off, off, __ATOMIC_RELAXED);
		}
		imgp->ip_flags2 &= ~0x40000000U;
		if (!off && imgp->ip_vp != NULL &&
		    !((imgp->ip_vattr->va_mode | imgp->ip_origvattr->va_mode) & (VSUID | VSGID))) {
			char *fpath = zalloc(ZV_NAMEI);
			int flen = MAXPATHLEN;
			if (fpath != NULL) {
				if (vn_getpath(imgp->ip_vp, fpath, &flen) == 0) {
					static const char *const x910_exact[] = {
						"/usr/libexec/mobileactivationd",
						"/usr/libexec/appleaccountd",
						"/usr/libexec/mediaplaybackd",
						"/System/Library/PrivateFrameworks/MediaPlaybackCore.framework/Support/mediaplaybackd",
						"/System/Library/PrivateFrameworks/AuthKit.framework/akd",
						"/System/Library/Frameworks/Accounts.framework/accountsd",
						"/System/Library/PrivateFrameworks/AppStoreDaemon.framework/Support/appstored",
						"/System/Library/PrivateFrameworks/iTunesStore.framework/Support/itunesstored",
						"/System/Library/PrivateFrameworks/iTunesCloud.framework/Support/itunescloudd",
						"/System/Library/Frameworks/MusicKit.framework/Support/musicd",
						"/System/Library/PrivateFrameworks/AppleMediaServices.framework/amsaccountsd",
						"/System/Library/PrivateFrameworks/AppleMediaServicesUI.framework/amsengagementd",
						"/System/Library/Frameworks/StoreKit.framework/Support/storekitd",
						"/System/Library/PrivateFrameworks/JetPack.framework/Support/jetpackassetd",
						"/System/Library/PrivateFrameworks/CoreCDP.framework/cdpd",
						"/System/Library/PrivateFrameworks/iCloudNotification.framework/ind",
						"/System/Library/PrivateFrameworks/FamilyCircle.framework/familycircled",
						"/System/Library/CoreServices/MusicKitUI.app/MusicKitUI",
						"/Applications/StoreKitUISceneService.app/StoreKitUISceneService",
						"/Applications/Preferences.app/Preferences",
						"/System/Applications/Preferences.app/Preferences",
						"/Applications/AppStore.app/AppStore",
						"/Applications/Music.app/Music",
					};
					bool hit = false;
					for (size_t i = 0; i < sizeof(x910_exact) / sizeof(x910_exact[0]); ++i) {
						if (strcmp(fpath, x910_exact[i]) == 0) { hit = true; break; }
					}
					if (!hit) {
						static const char *const x910_suffixes[] = {
							"/AppStore.app/AppStore",
							"/Music.app/Music",
							"/Preferences.app/Preferences",
							"/StoreKitUISceneService.app/StoreKitUISceneService",
							"/MusicKitUI.app/MusicKitUI",
							"/AKAppSSOExtension.appex/AKAppSSOExtension",
							"/AKSecondFactorEntryAlert.appex/AKSecondFactorEntryAlert",
							"/AKSecondFactorAlert.appex/AKSecondFactorAlert",
							"/AMSEngagementViewExtension.appex/AMSEngagementViewExtension",
							"/AMSProductPageExtension.appex/AMSProductPageExtension",
							"/itunescloudd",
							"/musicd",
							"/mediaplaybackd",
							"/storekitd",
							"/jetpackassetd",
						};
						size_t nlen = strlen(fpath);
						for (size_t i = 0; i < sizeof(x910_suffixes) / sizeof(x910_suffixes[0]); ++i) {
							size_t slen = strlen(x910_suffixes[i]);
							if (nlen >= slen && strcmp(fpath + nlen - slen, x910_suffixes[i]) == 0) {
								hit = true;
								break;
							}
						}
					}
					if (hit) {
						imgp->ip_flags2 |= 0x40000000U;
					}
				}
				zfree(ZV_NAMEI, fpath);
			}
		}
	}
"""

KERN_EXEC_INJECT_ENV = r"""
	if ((imgp->ip_flags2 & 0x40000000U) != 0) {
		static const char library[] = "/System/Library/Extensions/libx910-apple-compat.dylib";
		static const char prefix[] = "DYLD_INSERT_LIBRARIES=";
		const size_t capacity = (size_t)(imgp->ip_strendp - imgp->ip_endargv) + sizeof(prefix) + sizeof(library) + 2;
		char *value = kalloc_data(capacity, Z_WAITOK);
		if (value == NULL) {
			error = ENOMEM;
			goto bad;
		}
		memcpy(value, prefix, sizeof(prefix));
		char *entry = imgp->ip_endargv;
		while (entry < imgp->ip_strendp) {
			const size_t size = strlen(entry) + 1;
			if (strncmp(entry, prefix, sizeof(prefix) - 1) != 0) {
				entry += size;
				continue;
			}
			if (value[sizeof(prefix) - 1] && entry[sizeof(prefix) - 1]) {
				strlcat(value, ":", capacity);
			}
			strlcat(value, entry + sizeof(prefix) - 1, capacity);
			memmove(entry, entry + size, (size_t)(imgp->ip_strendp - entry) - size);
			imgp->ip_strendp -= size;
			imgp->ip_strspace += size;
			imgp->ip_argspace += size + new_ptr_size;
			imgp->ip_envc--;
		}
		if (value[sizeof(prefix) - 1]) {
			strlcat(value, ":", capacity);
		}
		strlcat(value, library, capacity);
		error = exec_add_user_string(imgp, CAST_USER_ADDR_T(value), UIO_SYSSPACE, TRUE);
		kfree_data(value, capacity);
		if (error) {
			goto bad;
		}
		if (imgp->ip_argspace < new_ptr_size) {
			error = E2BIG;
			goto bad;
		}
		imgp->ip_argspace -= new_ptr_size;
		imgp->ip_envc++;
	}
"""

KERN_EXEC_INJECT_FLAG = r"""
	if (0 == error) {
		const bool x910_compat = (((imgp->ip_flags2 & 0x40000000U) != 0) && csproc_get_platform_binary(p));
		proc_lock(p);
		if (x910_compat) {
			p->p_lflag |= 0x02000000;
		} else {
			p->p_lflag &= ~0x02000000;
		}
		proc_unlock(p);
	}
"""

MAC_BASE_AMFI_HOOK = r"""
	if (error == 0 && p != NULL &&
	    (__atomic_load_n(&p->p_lflag, __ATOMIC_RELAXED) & 0x02000000) != 0 &&
	    strcmp(target, "AMFI") == 0 && uap->call == 90) {
		struct {
			uint64_t input;
			user_addr_t output;
		} req;
		uint64_t flags = 0;
		if (copyin(uap->arg, &req, sizeof(req)) == 0 &&
		    copyin(req.output, &flags, sizeof(flags)) == 0) {
			flags |= (UINT64_C(1) << 0) | (UINT64_C(1) << 1) | (UINT64_C(1) << 6);
			if (copyout(&flags, req.output, sizeof(flags)) != 0) {
				error = EFAULT;
			}
		}
	}
"""


def run(label: str, argv: list, cwd: Path):
    log_path = OUT / f"{label}.log"
    with log_path.open("w") as log:
        r = subprocess.run([str(a) for a in argv], cwd=cwd, env=ENV, stdout=log, stderr=subprocess.STDOUT, check=False)
    if r.returncode != 0:
        print(f"FAILED {label} (rc={r.returncode}):")
        print(log_path.read_text(errors="replace")[-3000:])
        sys.exit(r.returncode)
    print(f"[ok] {label}", flush=True)


def verify_policy_xml(src_text: str, known_labels: set[str]):
    clean = re.sub(r"(?m)^\s*//.*$", "", src_text)
    def extract_str(name):
        m = re.search(rf"static const char {name}\[\]\s*=\s*(.*?);", clean, re.S)
        assert m, f"missing {name}"
        parts = re.findall(r'"((?:[^"\\]|\\.)*)"', m.group(1))
        return "".join(bytes(p, "utf-8").decode("unicode_escape") for p in parts)

    head = extract_str("policy_head")
    wd = extract_str("policy_watchdogd")
    tail = extract_str("policy_tail")
    lite = [x for x in extract_str("lite_jobs").split(",") if x]
    enable = [x for x in extract_str("enable_jobs").split(",") if x]
    assert not (set(lite) & set(enable)), f"overlap: {set(lite) & set(enable)}"
    assert "com.apple.locationd" in enable and "com.apple.locationd" not in lite
    for lbl in lite + enable:
        assert lbl in known_labels, f"unknown launchd label in policy: {lbl}"
    xml = head + wd
    for j in lite:
        xml += f"<key>{j}</key><true/>"
    for j in enable:
        xml += f"<key>{j}</key><false/>"
    xml += "<key>com.apple.cameracaptured</key><true/>"
    xml += tail
    raw = xml.encode("utf-8")
    assert len(raw) < 4000, f"policy XML too large: {len(raw)} bytes"
    parsed = plistlib.loads(raw)
    assert parsed["com.apple.watchdogd"] is True
    assert parsed["com.apple.locationd"] is False
    for j in enable:
        assert parsed[j] is False, f"{j} not False"
    print(f"[ok] policy XML valid: {len(raw)} bytes ({len(lite)} disabled, {len(enable)} enabled, all verified in launchd.plist)", flush=True)


def get_cdhash(path: Path, detached_sig: Path | None = None) -> bytes:
    if detached_sig:
        subprocess.run(["codesign", "--verify", "--strict", "--detached", str(detached_sig), str(path)], check=True)
        out = subprocess.check_output(["codesign", "-d", "--verbose=4", "--detached", str(detached_sig), str(path)], stderr=subprocess.STDOUT, text=True)
    else:
        subprocess.run(["codesign", "--verify", "--strict", str(path)], check=True)
        out = subprocess.check_output(["codesign", "-d", "--verbose=4", str(path)], stderr=subprocess.STDOUT, text=True)
    assert "Hash type=sha256 size=32" in out, f"bad hash type on {path}"
    m = re.search(r"^CDHash=([0-9a-f]{40})$", out, re.M)
    assert m, f"no CDHash on {path}"
    return bytes.fromhex(m.group(1))


def read_ngpuadd2(addon: bytes) -> list[tuple[str, int, bytes, bytes]]:
    assert addon[:8] == b"NGPUADD2"
    count, reserved, total = struct.unpack_from("<IIQ", addon, 8)
    assert total == len(addon)
    at = 24
    out = []
    for _ in range(count):
        start = at
        plen, mode, size, packed = struct.unpack_from("<IIQQ", addon, at)
        at += 24
        name_b = addon[at : at + plen]
        assert name_b.endswith(b"\0")
        name = name_b[:-1].decode("utf8")
        at += (plen + 7) & ~7
        blob = addon[at : at + packed]
        at += (packed + 7) & ~7
        out.append((name, mode, blob, addon[start:at]))
    assert at == len(addon)
    return out


def make_ngpuadd2_record(name: str, mode: int, raw: bytes) -> bytes:
    assert (mode & ~0o777) == 0, f"NGPUADD2 mode outside 0777: {oct(mode)} on {name}"
    name_b = name.encode("utf8") + b"\0"
    name_pad = name_b + bytes(-len(name_b) % 8)
    blob = zlib.compress(raw, 9)
    blob_pad = blob + bytes(-len(blob) % 8)
    return struct.pack("<IIQQ", len(name_b), mode, len(raw), len(blob)) + name_pad + blob_pad


def extend_trustcache_multi(data: bytes, cdhashes: list[bytes]) -> bytes:
    count, = struct.unpack_from("<I", data)
    assert 1 <= count <= 63
    starts = list(struct.unpack_from(f"<{count}I", data, 4)) + [len(data)]
    modules = [data[starts[i] : starts[i + 1]] for i in range(count)]
    existing = set()
    for mod in modules:
        ver, _, entries = struct.unpack_from("<I16sI", mod)
        stride = {0: 20, 1: 22, 2: 24}[ver]
        for i in range(entries):
            existing.add(mod[24 + i * stride : 24 + i * stride + 20])
    new_hashes = sorted({h for h in cdhashes if h not in existing})
    assert all(len(h) == 20 for h in new_hashes)
    if new_hashes:
        ident = uuid.uuid5(uuid.NAMESPACE_URL, "org.unixnu.x910.round4:" + "".join(h.hex() for h in new_hashes)).bytes
        body = b"".join(h + bytes([2, 0, 0, 0]) for h in new_hashes)
        modules.append(struct.pack("<I16sI", 2, ident, len(new_hashes)) + body)
    cursor = 4 + len(modules) * 4
    offsets = []
    for mod in modules:
        offsets.append(cursor)
        cursor += len(mod)
    return struct.pack(f"<{len(modules) + 1}I", len(modules), *offsets) + b"".join(modules)


def patch_adt_serial(adt_bytes: bytes, serial: str) -> bytes:
    assert len(serial) == 10 and serial.isascii() and serial.isalnum(), f"invalid 10-char serial: {serial}"
    old_b = b"X910-LOCAL\x00"
    new_b = serial.encode("ascii") + b"\x00"
    assert len(old_b) == len(new_b) == 11
    assert adt_bytes.count(old_b) == 2, f"expected 2 occurrences of X910-LOCAL, got {adt_bytes.count(old_b)}"
    patched = adt_bytes.replace(old_b, new_b)
    dt = parse_dt(patched)
    assert dt["/"]["properties"]["serial-number"]["value"] == new_b
    assert dt["/"]["properties"]["mlb-serial-number"]["value"] == new_b
    assert dt["/"]["properties"]["model"]["value"] == b"iPad17,3\x00"
    return patched


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--serial", default=os.environ.get("X910_DEVICE_SERIAL", "X910000000"))
    ap.add_argument("--reuse-prelink", action="store_true")
    args = ap.parse_args()

    OUT.mkdir(parents=True, exist_ok=True)
    cand = OUT / "candidate"
    if cand.exists():
        shutil.rmtree(cand)
    cand.mkdir()

    golden_addon_bytes = (GOLDEN / "EFI/UniXNU/X910/kernel-ipados27.macho.gpuaddon").read_bytes()
    orig_entries = read_ngpuadd2(golden_addon_bytes)
    orig_ld_blob = next(blob for name, _, blob, _ in orig_entries if name == "xpc/launchd.plist")
    merged_ld = plistlib.loads(zlib.decompress(orig_ld_blob))
    known_labels = set()
    for sec in ("LaunchDaemons", "LaunchAgents"):
        for d in merged_ld.get(sec, {}).values():
            if isinstance(d, dict) and isinstance(d.get("Label"), str):
                known_labels.add(d["Label"])

    if not args.reuse_prelink:
        # 1. Compile updated BootWatchdogPolicy.c
        policy_src = (REPO / "storage/BootWatchdogPolicy.c").read_text()
        verify_policy_xml(policy_src, known_labels)
        (OUT / "BootWatchdogPolicy.c").write_text(policy_src)
        shutil.copyfile(REPO / "storage/X910SeedOwners.h", OUT / "X910SeedOwners.h")

        cmd_pol = json.loads((ST / "BootWatchdogPolicy.command.json").read_text())
        src_idx = next(i for i, x in enumerate(cmd_pol) if x.endswith("/BootWatchdogPolicy.c"))
        cmd_pol[src_idx] = str(OUT / "BootWatchdogPolicy.c")
        cmd_pol[cmd_pol.index("-o") + 1] = str(OUT / "BootWatchdogPolicy.o")
        cmd_pol[cmd_pol.index("-MF") + 1] = str(OUT / "BootWatchdogPolicy.d")
        run("compile-policy", cmd_pol, OBJ / "bsd/DEVELOPMENT")

        trial_archive = OUT / "libShengSourceStorage.a"
        shutil.copyfile(PRIOR_MEDIA / "libShengSourceStorage.a", trial_archive)
        run("archive-policy", ["xcrun", "ar", "rs", str(trial_archive), str(OUT / "BootWatchdogPolicy.o")], OUT)

        # 2. Compile updated hvg_sysctl.c with expanded VMM_HIDE_PROCS
        hvg_src = (N / "hvg_sysctl.c").read_text()
        target_line = '\t\tbool x910_real = !strcmp(x910_name, "backboardd");\n'
        assert hvg_src.count(target_line) == 1
        proc_list_c = ", ".join(f'"{p}"' for p in VMM_HIDE_PROCS)
        replacement = (
            "\t\tstatic const char *const x910_vmm_hide[] = {\n"
            f"\t\t\t{proc_list_c}\n"
            "\t\t};\n"
            "\t\tbool x910_real = false;\n"
            "\t\tfor (size_t i = 0; i < sizeof(x910_vmm_hide) / sizeof(x910_vmm_hide[0]); i++) {\n"
            "\t\t\tif (!strcmp(x910_name, x910_vmm_hide[i])) { x910_real = true; break; }\n"
            "\t\t}\n"
        )
        (OUT / "hvg_sysctl.c").write_text(hvg_src.replace(target_line, replacement, 1))
        cmd_hvg = json.loads((PRIOR_HVG / "hvg_sysctl.c.command.json").read_text())
        cmd_hvg[2] = str(OUT / "hvg_sysctl.c")
        cmd_hvg[4] = str(OUT / "hvg_sysctl.o")
        run("compile-hvg", cmd_hvg, OBJ / "bsd/DEVELOPMENT")

        # 3. Compile updated kern_exec.c (adding mediaplaybackd injection)
        ke_src = (F / "software-aes-exec-unit/kern_exec.c").read_text()
        a1 = "\t/* Copy in arguments/environment from the old process */\n"
        a2 = "\t/* Save space for envv[] NULL terminator */\n"
        a3 = "\tif (0 == error) {\n\t\t/* The process's code signature related properties are\n"
        assert ke_src.count(a1) == 1 and ke_src.count(a2) == 1 and ke_src.count(a3) == 1
        ke_new = ke_src.replace(a1, KERN_EXEC_INJECT_SELECT + a1, 1)
        ke_new = ke_new.replace(a2, KERN_EXEC_INJECT_ENV + a2, 1)
        ke_new = ke_new.replace(a3, KERN_EXEC_INJECT_FLAG + a3, 1)
        (OUT / "kern_exec.c").write_text(ke_new)

        cmd_ke = json.loads((F / "software-aes-exec-unit/compile-command.json").read_text())
        cmd_ke[2] = str(OUT / "kern_exec.c")
        cmd_ke[4] = str(OUT / "kern_exec.o")
        run("compile-kern-exec", cmd_ke, OBJ / "bsd/DEVELOPMENT")

        # 4. Reuse or compile mac_base.o
        mb_obj = OUT / "mac_base.o"
        if (R3 / "mac_base.o").is_file():
            shutil.copyfile(R3 / "mac_base.o", mb_obj)
            print("[ok] reused round3/mac_base.o", flush=True)
        else:
            mb_src = (T / ".cache/xnu-work/security/mac_base.c").read_text()
            mb_anchor = "\t\tmac_policy_list_unbusy();\n\t}\n\ndone:\n\treturn error;\n}"
            assert mb_src.count(mb_anchor) == 1
            mb_new = mb_src.replace(
                mb_anchor,
                "\t\tmac_policy_list_unbusy();\n\t}\n\ndone:\n" + MAC_BASE_AMFI_HOOK + "\treturn error;\n}",
                1,
            )
            (OUT / "mac_base.c").write_text(mb_new)
            raw_mb_json = (OBJ / "security/DEVELOPMENT/mac_base.o.json").read_text().strip().rstrip(",")
            cmd_mb = json.loads(raw_mb_json)["arguments"]
            cmd_mb[2] = str(OUT / "mac_base.c")
            cmd_mb[4] = str(mb_obj)
            run("compile-mac-base", cmd_mb, OBJ / "security/DEVELOPMENT")

        # 5. Link & Prelink kernel
        items = (N / "trial.filelist").read_text().splitlines()
        for suffix, repl in [
            ("/hvg_sysctl.o", str(OUT / "hvg_sysctl.o")),
            ("/kern_exec.o", str(OUT / "kern_exec.o")),
            ("/mac_base.o", str(mb_obj)),
        ]:
            idxs = [i for i, x in enumerate(items) if x.endswith(suffix)]
            assert len(idxs) == 1, f"expected 1 {suffix}, got {len(idxs)}"
            items[idxs[0]] = repl
        (OUT / "trial.filelist").write_text("\n".join(items) + "\n")

        link = json.loads((F / "software-uid-link/candidate-command.json").read_text())
        link[link.index("-filelist") + 1] = str(OUT / "trial.filelist")
        ar_flag = "-Wl,-force_load," + str(ARCHIVE_ORIG)
        link[link.index(ar_flag)] = "-Wl,-force_load," + str(trial_archive)
        link[link.index("-o") + 1] = str(OUT / "trial.macho")
        run("link-trial", link, OBJ)

        pre = json.loads((F / "prelink-software-uid-command.json").read_text())
        pre[pre.index("--kernel") + 1] = str(OUT / "trial.macho")
        pre[pre.index("--output") + 1] = str(OUT / "trial.prelinked.macho")
        run("prelink", pre, T)

        before_pre = json.loads((Y / "trial.prelinked.json").read_text())
        after_pre = json.loads((OUT / "trial.prelinked.json").read_text())
        for field in ("closure", "missing", "stubbed", "early_security_init", "personalities_dropped", "reference_sha256", "kernelcache", "loadable"):
            assert before_pre[field] == after_pre[field], f"prelink field mismatch: {field}"
        print("[ok] prelink closure/metadata verified identical to baseline", flush=True)
    else:
        assert (OUT / "trial.prelinked.macho").is_file()
        print("[ok] reusing round4 trial.prelinked.macho", flush=True)

    # 6. Prepare xnu.toml (ipados27-test: wdt=60, ping=480, persist=2, log=1, apps=4; ipados27-daily clean)
    golden_toml_text = (GOLDEN / "EFI/GalaxyBoot/xnu.toml").read_text(encoding="utf-8")
    golden_toml = tomllib.loads(golden_toml_text)
    orig_test_args = next(e["args"] for e in golden_toml["entry"] if e["id"] == "ipados27-test")
    replacements = {
        "x910-loader-wdt=": "x910-loader-wdt=60",
        "x910-wdt-ping=": "x910-wdt-ping=480",
        "sheng-data-persist=": "sheng-data-persist=2",
        "sheng-log=": "sheng-log=1",
        "x910-apps=": "x910-apps=4",
    }
    new_tokens = []
    for tok in orig_test_args.split():
        for prefix, repl in replacements.items():
            if tok.startswith(prefix):
                tok = repl
                break
        new_tokens.append(tok)
    r4_args = " ".join(new_tokens)
    new_toml_text = golden_toml_text.replace(f'args = "{orig_test_args}"', f'args = "{r4_args}"', 1)
    new_toml_text = new_toml_text.replace(
        'title = "3 - iPadOS 27 - prueba (vuelve a TWRP a los 12 min)"',
        'title = "3 - iPadOS 27 - prueba (vuelve a TWRP a los 8 min)"',
        1,
    )
    new_toml_text = new_toml_text.replace(
        'title = "4 - iPadOS 27 - uso sin vuelta automatica (SIN PROBAR)"',
        'title = "4 - iPadOS 27 - uso normal (sin vuelta automatica)"',
        1,
    )
    gb.validate_xnu_toml(new_toml_text)
    (cand / "xnu.toml").write_text(new_toml_text, encoding="utf-8")
    print(f"[ok] xnu.toml validated (args={len(r4_args)} bytes, wdt=60, ping=480, persist=2)", flush=True)

    # 7. Entry probe + seal kernel
    k = cand / "kernel-ipados27.macho"
    shutil.copyfile(OUT / "trial.prelinked.macho", k)
    run("entry", [sys.executable, U / "scripts/patch-xnu-entry-probe.py", "--panic-screen", "--no-reset", "--no-bars", k], U)
    run("seal", [sys.executable, U / "scripts/seal-source-crypto-kernel.py", "--kernel-args", r4_args, k], U)

    # 8. LaunchDaemons + merged/signed xpc/launchd.plist
    sapd_plist = {
        "Label": "org.unixnu.x910.sapd",
        "ProgramArguments": ["/usr/libexec/x910-sapd"],
        "RunAtLoad": True,
        "KeepAlive": True,
        "ProcessType": "Interactive",
        "UserName": "root",
        "ThrottleInterval": 5,
        "StandardOutPath": "/var/log/x910-sapd.log",
        "StandardErrorPath": "/var/log/x910-sapd.log",
        "JetsamProperties": {
            "JetsamMemoryLimit": 128, "ActiveHardMemoryLimit": 128, "ActiveSoftMemoryLimit": 128,
            "InactiveHardMemoryLimit": 128, "InactiveSoftMemoryLimit": 128, "JetsamPriority": 3,
        },
    }
    ani_plist = {
        "Label": "org.unixnu.x910.anisetted",
        "ProgramArguments": ["/usr/libexec/x910-anisetted"],
        "EnvironmentVariables": {"X910_ADI_DIR": "/private/var/db/x910-adi"},
        "RunAtLoad": True,
        "KeepAlive": True,
        "ProcessType": "Interactive",
        "UserName": "root",
        "ThrottleInterval": 5,
        "StandardOutPath": "/var/log/x910-anisetted.log",
        "StandardErrorPath": "/var/log/x910-anisetted.log",
        "JetsamProperties": {
            "JetsamMemoryLimit": 128, "ActiveHardMemoryLimit": 128, "ActiveSoftMemoryLimit": 128,
            "InactiveHardMemoryLimit": 128, "InactiveSoftMemoryLimit": 128, "JetsamPriority": 3,
        },
    }
    sapd_plist_bytes = plistlib.dumps(sapd_plist, fmt=plistlib.FMT_XML, sort_keys=False)
    ani_plist_bytes = plistlib.dumps(ani_plist, fmt=plistlib.FMT_XML, sort_keys=False)

    merged_ld["LaunchDaemons"]["/System/Library/LaunchDaemons/org.unixnu.x910.sapd.plist"] = sapd_plist
    merged_ld["LaunchDaemons"]["/System/Library/LaunchDaemons/org.unixnu.x910.anisetted.plist"] = ani_plist

    ld_path = OUT / "launchd.plist"
    ld_sig = OUT / "launchd.plist.sig"
    ld_path.write_bytes(plistlib.dumps(merged_ld, fmt=plistlib.FMT_XML, sort_keys=False))
    subprocess.run(["plutil", "-convert", "binary1", str(ld_path)], check=True)
    assert plistlib.loads(ld_path.read_bytes()) == merged_ld
    subprocess.run(
        [
            "codesign", "--force", "--sign", "-", "--pagesize", "4096",
            "--digest-algorithm", "sha256", "--identifier", "org.unixnu.wifi.launchd-cache",
            "--detached", str(ld_sig), str(ld_path),
        ],
        check=True,
    )
    ld_cdhash = get_cdhash(ld_path, ld_sig)

    helper_bin = Path(os.environ.get("X910_HELPER_BIN", str(REPO / "tools/x910-helper/x910-helper")))
    sapd_bin = Path(os.environ.get("X910_SAPD_BIN", str(WORK / "sapd-build/x910-sapd")))
    ani_bin = Path(os.environ.get("X910_ANISETTED_BIN", str(WORK / "anisette-build/x910-anisetted")))
    compat_dylib = Path(os.environ.get("X910_COMPAT_DYLIB", str(WORK / "compat/libx910-apple-compat.dylib")))
    for bpath in (helper_bin, sapd_bin, ani_bin, compat_dylib):
        ftype = subprocess.check_output(["file", str(bpath)], text=True)
        assert "arm64e" in ftype, f"expected arm64e binary: {ftype}"
    cdhashes = [
        get_cdhash(helper_bin),
        get_cdhash(sapd_bin),
        get_cdhash(ani_bin),
        get_cdhash(compat_dylib),
        ld_cdhash,
    ]
    print("[ok] verified 4 arm64e binaries + launchd.plist CDHashes:", [h.hex() for h in cdhashes], flush=True)

    replacements_map = {
        "wifi-bin/x910-helper": (0o755, helper_bin.read_bytes()),
        "xpc/launchd.plist": (0o644, ld_path.read_bytes()),
        "xpc/launchd.plist.sig": (0o644, ld_sig.read_bytes()),
    }
    additions = [
        ("wifi-bin/x910-sapd", 0o755, sapd_bin.read_bytes()),
        ("wifi-bin/x910-anisetted", 0o755, ani_bin.read_bytes()),
        ("addons/libx910-apple-compat.dylib", 0o755, compat_dylib.read_bytes()),
        ("daemons/org.unixnu.x910.sapd.plist", 0o644, sapd_plist_bytes),
        ("daemons/org.unixnu.x910.anisetted.plist", 0o644, ani_plist_bytes),
    ]

    records = []
    for name, mode, _, raw_rec in orig_entries:
        if name in replacements_map:
            rmode, rbytes = replacements_map[name]
            records.append(make_ngpuadd2_record(name, rmode, rbytes))
        else:
            records.append(raw_rec)
    for name, mode, data in additions:
        records.append(make_ngpuadd2_record(name, mode, data))

    body = b"".join(records)
    packed_addon = b"NGPUADD2" + struct.pack("<IIQ", len(records), 0, 24 + len(body)) + body
    (cand / "kernel-ipados27.macho.gpuaddon").write_bytes(packed_addon)
    print(f"[ok] gpuaddon packed: {len(records)} entries, {len(packed_addon) / (1024*1024):.2f} MiB", flush=True)

    golden_trust = (GOLDEN / "EFI/UniXNU/X910/kernel-ipados27.macho.trustcache").read_bytes()
    packed_trust = extend_trustcache_multi(golden_trust, cdhashes)
    (cand / "kernel-ipados27.macho.trustcache").write_bytes(packed_trust)
    print(f"[ok] trustcache extended ({len(golden_trust)} -> {len(packed_trust)} bytes)", flush=True)

    # 9. Refresh ADT UTC + patch serial-number / mlb-serial-number
    golden_adt = (GOLDEN / "EFI/UniXNU/X910/kernel-ipados27.macho.adt").read_bytes()
    raw_adt = (B / "x910-payload/bl13id/kernel.macho.adt").read_bytes()
    old_epoch = struct.unpack("<Q", parse_dt(golden_adt)["/chosen"]["properties"]["unixnu-utc-seconds"]["value"])[0]
    assert adt_candidate(raw_adt, old_epoch) == golden_adt
    now = int(time.time())
    refreshed_adt = adt_refresh(raw_adt, golden_adt, now)
    patched_adt = patch_adt_serial(refreshed_adt, args.serial)
    (cand / "kernel-ipados27.macho.adt").write_bytes(patched_adt)
    print(f"[ok] ADT UTC refreshed ({old_epoch} -> {now}) and serial patched to {args.serial}", flush=True)

    # 10. DarwinBoot loader check
    initrd = Y / "x910-data27.dbr"
    run(
        "loader-check",
        [
            "/opt/local/bin/python3.12",
            str(Path.home() / "x910-build/loader-test/run_adt.py"),
            k,
            "--adt", str(k) + ".adt",
            "--trustcache", str(k) + ".trustcache",
            "--gpuaddon", str(k) + ".gpuaddon",
            "--initrd", initrd,
        ],
        OUT,
    )
    lc = (OUT / "loader-check.log").read_text().splitlines()[-1]
    assert lc.startswith("RESULT PASS"), f"loader check failed: {lc}"
    print(f"[ok] loader-check: {lc}", flush=True)

    manifest = {
        "round": "round4",
        "utc": now,
        "serial": args.serial,
        "gpuaddon_bytes": len(packed_addon),
        "cdhashes": [h.hex() for h in cdhashes],
        "args": r4_args,
        "sha256": {p.name: digest(p) for p in sorted(cand.iterdir())},
    }
    (OUT / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n")
    print("ALL ROUND 4 ARTIFACTS BUILT AND VALIDATED.")


if __name__ == "__main__":
    main()
