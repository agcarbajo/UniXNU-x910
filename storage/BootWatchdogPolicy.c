// SPDX-License-Identifier: MIT
// Explicit temporary bring-up policy for an unavailable watchdog backend.
// Runs after writable scratch Data mounts, before the unchanged launchd exec.
#include <sys/param.h>
#include <sys/systm.h>
#include <sys/proc.h>
#include <sys/sysproto.h>
#include <sys/fcntl.h>
#include <sys/stat.h>
#include <pexpert/pexpert.h>

static const char policy_head[] =
 "<?xml version=\"1.0\" encoding=\"UTF-8\"?>\n"
 "<!DOCTYPE plist PUBLIC \"-//Apple//DTD PLIST 1.0//EN\" \"http://www.apple.com/DTDs/PropertyList-1.0.dtd\">\n"
 "<plist version=\"1.0\"><dict>";
static const char policy_watchdogd[]="<key>com.apple.watchdogd</key><true/>";
// Bring-up isolation: hardware stacks show identityservicesd, contextstored and locationd in a
// cycle of synchronous XPC waits. A disabled job makes its Mach service lookups fail instead of hang.
// sheng-disable-jobs=<label>[,<label>...] (restricted label characters, bounded length).
static const char policy_tail[]="</dict></plist>\n";
// sheng-lite=1 limits startup work on a fresh Data volume. Keep the original
// media services available even before sign-in. A new Data volume has no
// previous launchd overrides to restore them after the policy runs.
static const char lite_jobs[]=
 "com.apple.identityservicesd,com.apple.CommCenter,com.apple.bluetoothd,"
 "com.apple.photoanalysisd,com.apple.mediaanalysisd,com.apple.mediastream.mstreamd,com.apple.icloud.searchpartyd,"
 "com.apple.findmy.findmybeaconingd,com.apple.familycircled,com.apple.financed,com.apple.softwareupdateservicesd,"
 "com.apple.ndoagent,com.apple.biomesyncd,com.apple.email.maild,com.apple.eyereliefd,"
 // Crash or respawn loops seen on hardware (int-176 + untagged-31535721): passd crashes,
 // obliteration is a data-wipe daemon, fskitd/aonsensed/prngseedd respawn every 3-10 s triggering
 // permanent DYLD shared-region unnests, airplayd/atc have no hardware targets here.
 "com.apple.passd,com.apple.mobile.obliteration,com.apple.coreduetd,"
 "com.apple.filesystems.fskitd,com.apple.aonsensed,com.apple.prngseedd,com.apple.airplayd,com.apple.atc,"
 // Advice, ML, speech, OTA asset and analytics services that thrash CPU/RAM after Apple ID sign-in
 // (untagged-31535721 memorystatus kills; none are required by App Store, Apple Music, AuthKit, or rotation).
 "com.apple.PerfPowerServices,com.apple.PerfPowerServicesExtended,com.apple.perfpowermetricd,com.apple.siriinferenced,"
 "com.apple.siriknowledged,com.apple.duetexpertd,com.apple.modelcatalogd,"
 "com.apple.dmd,com.apple.mobileassetd,com.apple.deviceaccessd,com.apple.aned,com.apple.modelmanagerd,"
 "com.apple.intelligenceflowd,com.apple.corespeechd,com.apple.voiced,com.apple.speechmaintenanced,"
 "com.apple.finhealthd,com.apple.ecosystemanalyticsd,com.apple.betaenrollmentd,"
 // Round 4B: top CPU hogs caught by XNU "burning CPU" (>50% over 180s) & top 5s in Round 4A
 "com.apple.ScreenTimeAgent,com.apple.ScreenTimeSettingsAgent,com.apple.asktod,com.apple.cloudpaird,"
 "com.apple.intelligenceplatformd,com.apple.knowledgeconstructiond,com.apple.translationd,com.apple.ctkd";
// Explicit migration entries (<false/>) so persistent Data roots clear stale disabled overrides
// for Rotation (locationd, verified deadlock-free with xclq=1), App Store, Apple Music, FairPlay,
// AuthKit, Accounts, and Push daemons (iDroid #1192/#1627).
static const char enable_jobs[]=
 "com.apple.locationd,com.apple.fairplayd.A2,com.apple.fairplaydeviceidentityd,com.apple.adid,"
 "com.apple.amsaccountsd,com.apple.amsengagementd,com.apple.appstored,"
 "com.apple.itunesstored,com.apple.itunescloudd,com.apple.storekitd,"
 "com.apple.jetpackassetd,com.apple.akd,com.apple.accountsd,"
 "com.apple.appleaccountd,com.apple.appleidsetupd,com.apple.apsd,"
 "com.apple.cdpd,com.apple.followupd";
// X910 cc1: siriactionsd stays enabled. It serves com.apple.siri.VoiceShortcuts.xpc, which INAppIntent needs to serialize a control's
// App Intent; without it the Timer, Camera and Calculator controls crashed in WidgetKit at every boot ("Can't create CHSIntentReference",
// 30 .ips each in Data) and Control Center showed them without icons.
// The board's always-on switches (pexpert/gen/bootargs.c reads them after the command line, which wins), so the boot loader's line,
// at most 1000 bytes, carries only what changes between images: the staged system apps' view over /Applications (their icons), the
// data-protection class kept on the unencrypted Data volume (PosterBoard's wallpaper store), and the camera daemon off (no camera:
// it held a GPU client and wrote denied trace files every 5 s). The scheduler hygiene checks of a development kernel trace instead
// of panicking, as a shipping (release) kernel has none: an interrupts-off window of 786 us in a work queue thread's priority change
// panicked the board (untagged-203fd45bf).
char PE_builtin_boot_args[]="owner-staged-apps=1 owner-dataprotect=1 sheng-disable-jobs=com.apple.cameracaptured sched_preemption_disable_debug_mode=1 interrupt-masked-debug-mode=1";
static char policy[4096],jobs[200];
volatile int sheng_watchdog_policy_status=-1;

// sheng-setup=1 or sheng-data-reset=2 (the install entry's "show Hello" choice): remove Setup's completion flags once, so this boot shows the Hello page.
// iPadOS writes them again when Setup finishes, so later boots do not show it. Absent files are fine.
static int sheng_boot_setup_reset(proc_t p,uint64_t scratch) {
 static const char *const files[]={
  "/private/var/mobile/Library/Preferences/com.apple.purplebuddy.plist",
  "/private/var/mobile/Library/Preferences/com.apple.purplebuddy.notbackedup.plist"};
 for(unsigned i=0;i<sizeof(files)/sizeof(files[0]);++i) {
  int32_t result=0;
  int error=copyout(files[i],scratch,strlen(files[i])+1);
  if(error)return error;
  struct unlink_args rm={.path=scratch};
  error=unlink(p,&rm,&result);
  if(error && error!=ENOENT)return error;
 }
 return 0;
}

// One comma-separated label at *c into the policy with value tag ("<true/>" or "<false/>"); advances *c past it.
static int append_job_val(const char **cursor, const char *val) {
 const char *c=*cursor,*e=c;while(*e && *e!=',')++e;
 if(e>c) {
  if(strlcat(policy,"<key>",sizeof(policy))>=sizeof(policy))return EINVAL;
  size_t at=strlen(policy);if(at+(size_t)(e-c)+1>=sizeof(policy))return EINVAL;
  memcpy(policy+at,c,(size_t)(e-c));policy[at+(size_t)(e-c)]=0;
  if(strlcat(policy,"</key>",sizeof(policy))>=sizeof(policy))return EINVAL;
  if(strlcat(policy,val,sizeof(policy))>=sizeof(policy))return EINVAL;
 }
 *cursor=*e?e+1:e;return 0;
}
static int append_job(const char **cursor) { return append_job_val(cursor,"<true/>"); }

#include <sys/sysctl.h>
#include "X910SeedOwners.h"

int sheng_boot_watchdog_policy(void *process, uint64_t scratch) {
 proc_t p=process;
 x910_seed_owners(p,scratch);
 int enabled=0,error=0,fd=-1;int32_t result=0;
 PE_parse_boot_argn("sheng-disable-watchdogd",&enabled,sizeof(enabled));
 if(!PE_parse_boot_argn("sheng-disable-jobs",jobs,sizeof(jobs)))jobs[0]=0;jobs[sizeof(jobs)-1]=0;
 int lite=0;PE_parse_boot_argn("sheng-lite",&lite,sizeof(lite));if(lite!=1)lite=0;
 if(enabled!=1)enabled=0;
 for(const char *c=jobs;*c;++c)if(!((*c>='a'&&*c<='z')||(*c>='A'&&*c<='Z')||(*c>='0'&&*c<='9')||*c=='.'||*c=='-'||*c==','))return EINVAL;
 int setup=0,reset=0;
 PE_parse_boot_argn("sheng-setup",&setup,sizeof(setup));
 PE_parse_boot_argn("sheng-data-reset",&reset,sizeof(reset));   // 2 = erase Data and show the Hello page; 1 = erase Data, Setup stays skipped
 if(reset==2)setup=1;
 if(setup==1 && (error=sheng_boot_setup_reset(p,scratch))) {
  sheng_watchdog_policy_status=error;
  printf("sheng setup flags reset failed: %d\n",error);
  return error;
 }
 if(setup==1)printf("sheng setup flags reset: Hello page on this boot\n");
 if(!enabled && !jobs[0] && !lite)return 0;
 policy[0]=0;strlcat(policy,policy_head,sizeof(policy));
 if(enabled)strlcat(policy,policy_watchdogd,sizeof(policy));
 if(lite) {
  for(const char *c=lite_jobs;*c;) {if((error=append_job(&c)))return error;}
  for(const char *c=enable_jobs;*c;) {if((error=append_job_val(&c,"<false/>")))return error;}
 }
 for(const char *c=jobs;*c;) {if((error=append_job(&c)))return error;}
 strlcat(policy,policy_tail,sizeof(policy));
 const char *directory="/private/var/db/com.apple.xpc.launchd";
 const char *path="/private/var/db/com.apple.xpc.launchd/disabled.plist";
 if((error=copyout(directory,scratch,strlen(directory)+1)))goto done;
 struct mkdir_args md={.path=scratch,.mode=0755};
 error=mkdir(p,&md,&result);
 if(error && error!=EEXIST)goto done;
 if((error=copyout(path,scratch,strlen(path)+1)))goto done;
 // Clear any prior UF_IMMUTABLE flag (e.g. from older x910-helper gest27) so persistent Data policy updates never fail with EPERM.
 {struct chflags_args cf={.path=scratch,.flags=0};
  int cf_err=chflags(p,&cf,&result);
  (void)cf_err;}
 // With persistent Data the previous boot's file is there: this policy is rewritten in place on every boot (it must follow the
 // boot arguments). Symlinks are still refused (O_NOFOLLOW) and the fstat check below insists on a root-owned regular file.
 struct open_args op={.path=scratch,.flags=O_WRONLY|O_CREAT|O_TRUNC|O_NOFOLLOW,.mode=0644};
 if((error=open(p,&op,&result)))goto done;
 fd=result;
 // The scratch page keeps the cache-mount environment slots at +0x400, so the policy (the lite list makes it longer than 0x200 bytes) goes
 // out in pieces through the 0x200 bytes at +0x200.
 for(size_t sent=0,total=strlen(policy);sent<total;) {
  size_t piece=total-sent<0x1f0?total-sent:0x1f0;
  if((error=copyout(policy+sent,scratch+0x200,piece)))goto done;
  struct write_args wr={.fd=fd,.cbuf=scratch+0x200,.nbyte=piece};
  user_ssize_t written=0;
  if((error=write(p,&wr,&written)))goto done;
  if(written!=(user_ssize_t)piece){error=EIO;goto done;}
  sent+=piece;
 }
 // X910 cc1: cut the tail explicitly; O_TRUNC through this path did not shorten files here (addon-truncate), and the policy shrinks.
 {struct ftruncate_args cut={.fd=fd,.length=(off_t)strlen(policy)};
  if((error=ftruncate(p,&cut,&result)))goto done;}
 struct fchown_args owner={.fd=fd,.uid=0,.gid=0};
 if((error=fchown(p,&owner,&result)))goto done;
 struct fchmod_args mode={.fd=fd,.mode=0644};
 if((error=fchmod(p,&mode,&result)))goto done;
 struct fsync_args sync={.fd=fd};
 if((error=fsync(p,&sync,&result)))goto done;
 // Preserve the cache-mount environment slots at +0x400, +0x500, +0x600.
 struct fstat64_args sa={.fd=fd,.ub=scratch+0x800};struct stat64 st={0};
 if((error=sys_fstat64(p,&sa,&result)) || (error=copyin(sa.ub,&st,sizeof(st))))goto done;
 if(st.st_uid!=0 || st.st_gid!=0 || !S_ISREG(st.st_mode) || (st.st_mode&0777)!=0644 || st.st_size!=(off_t)(strlen(policy)))error=EINVAL;
 done:
 if(fd>=0){struct close_args cl={.fd=fd};int e=sys_close(p,&cl,&result);if(!error)error=e;}
 // A real empty migration marker selects the qualified modern override loader.
 if(!error) {
  const char *marker="/private/var/db/com.apple.xpc.launchd/disabled.migrated";
  error=copyout(marker,scratch,strlen(marker)+1);
  if(!error) {
   struct open_args mark={.path=scratch,.flags=O_WRONLY|O_CREAT|O_EXCL|O_NOFOLLOW,.mode=0644};
   error=open(p,&mark,&result);
   if(!error){struct close_args cl={.fd=result};error=sys_close(p,&cl,&result);}
   else if(error==EEXIST)error=0;
  }
 }
 sheng_watchdog_policy_status=error;
 printf("sheng bring-up watchdogd launch policy: %d (hardware watchdog not implemented)\n",error);
 return error;
}
