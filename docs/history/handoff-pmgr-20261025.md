Continúa el port de iPadOS 17 a la Galaxy Tab S9 Ultra SM-X910 (gts9uwifi). Trabaja sobre el proyecto existente; conserva los avances y lee sus documentos antes de cambiar nada.

OBJETIVO PRINCIPAL
Arrancar iPadOS 17 real (iPad7,1 / j120ap / 17.7.11 / 21H461) en la Tab S9 Ultra usando UniXNU, su menú nativo y DarwinBoot, siguiendo la metodología de la Xiaomi Pad 6S Pro (sheng, repo UniXNU-sheng): componentes Apple originales sin modificar su código, entradas reales (trust caches, ADT) y funcionalidad compilada en el kernel fuente en vez de parches binarios. Hito inmediato: que launchd se ejecute de verdad en EL0 en la tablet. Después: volúmenes reales OS/SystemOS del sistema principal, almacenamiento UFS, pantalla/GPU y SpringBoard.

ENTORNO
- Proyecto local: C:\Users\agcar\Desktop\Aplicaciones\Custom Roms\GALAXY TAB S9 ULTRA\iPad OS (WSL: /mnt/x910-ipados). No es repositorio git.
- Windows + PowerShell + WSL Ubuntu. Python WSL: /home/agcar/.local/bin/python3.12. LLVM 22 (clang-22, ld.lld-22, llvm-nm-22, llvm-objcopy-22), QEMU, gdb-multiarch, aarch64-linux-gnu-objdump.
- Tablet: SOLO a través de SSH a agcar@msi-arturo (Windows, shell cmd.exe; Tailscale) con ADB y serial <adb-serial>. Transporte: tools/x910_remote_adb.py (shell(), exec_out(), stage_gzip(), stage_gzip_chunks()). En esta sesión la clave de WSL había desaparecido: se copió C:\Users\agcar\.ssh\id_ed25519 a ~/.ssh de WSL (chmod 600) y se fijó la host key. Si falla, revisar eso. Los timeouts aislados de adb son transitorios: verificar, limpiar montajes y reintentar.
- La tablet está en TWRP. Ya está autorizado instalar candidatos en la ESP y reiniciar. No hacer más backups del boot. No tocar GPT, boot ni Ubuntu. Archivos persistentes solo en este PC.
- ESP UniXNU: /dev/block/by-name/unixnuesp -> sda36, 512 MiB, unos 135 MB libres. Boot UEFI v26 validado: SHA-256 4727f757a60837800889c8bff31da5cfa2b34afe6d43cb3c71dd73575f049c22. Identidad GPT: cc4da901bdd5d81a4bc8c62fd6ca599404c49f4558111850edb061dfc6622c5a. DarwinBootOwned.efi en la ESP = artifacts/darwinboot-owned (ac5637d6…); admite los sidecars <kernel>.adt, .trustcache y .gpuaddon. EFI/UniXNU/X910/restore-apfs.img (aadb59ed…) ya está en la ESP: reutilízala.
- Kernels compilados en el CI de GitHub agcarbajo/UniXNU-q2q (workflow "q2q source XNU", macos-15/Xcode 16.4). Ese repo se usa SOLO como runner macOS (xcodebuild/xcrun/iig); el objetivo es la X910 y todo el hardware q2q/Qualcomm va apagado. Rama de trabajo: sheng-security-trustcache (ci/configs/q2q_ci_defconfig modificado). Main queda intacta.

DOCUMENTOS (leer primero)
README.md; docs/xnu-source-build-20261024.md; docs/apfs-module-load-20261025.md; docs/apfs-mount-20261025.md; docs/apfs-exec-amfi-20261025.md; docs/apfs-trustcache-20261025.md (estado más reciente, salvo las correcciones de abajo).

ESTADO CONFIRMADO
1. Kernel sheng-security (run CI 40147577495, artefacto artifacts/xnu-macos/download-sheng-security/q2q-xnu-source-7, SHA 1fbc44d822dd7e7069b11225b53d2742fcf2a3e7b776863b06b228546444857d). Defconfig base q2q más CONFIG_XNU_TRUST_CACHE_RUNTIME=y, CONFIG_XNU_NATIVE_CS_HASH_CACHE=y y CONFIG_XNU_DT_PANIC_REGION=y. Copia base: artifacts/xnu-source-sheng-security/. Versión con barra de entrada y render de pánico legible: artifacts/xnu-source-sheng-panicscreen/kernel.macho (5b72a26d…), generada con `tools/prepare_source_xnu_test.py --artifact <descarga CI> --mode console`. patch-xnu-entry-probe.py recalcula sus direcciones con los símbolos del kernel.
2. Trust cache real entregado como en sheng: tools/build_trustcache_sidecar.py empaqueta la StaticTrustCache v2 (044-76040, 2478 entradas) en el bundle que valida DarwinBoot y la escribe en /chosen/memory-map/TrustCache. La RestoreTrustCache (044-75545) es v1 (entradas de 22 B) y DarwinBoot no la acepta. No se debe falsear su versión.
3. ADT físico: el owned-dram ADT más RAMDisk, TrustCache y /chosen/amfi-only-platform-code = uint32 1 (contrato del DT j120ap; política de solo código de plataforma, sin desactivar ninguna firma). Helpers en tools/prepare_ramdisk_root_adt.py: add_memory_map_placeholder y set_chosen_property.
4. Generadores y observadores:
   - tools/prepare_apfs_trustcache_candidate.py --native <kernel> --out <dir nuevo>. Prelink con raíces APFS, zlib, kec.Compression y AMFI; early-security-init de AMFI en 0xfffffff005ab4ae0; slide -0x1000000; RET en _source_corecrypto14_bootstrap para usar el corecrypto original de Apple; resellado HMAC. emit_prelink NO sobrescribe: usar siempre un directorio nuevo.
   - tools/observe_apfs_trustcache_exec_qemu.py [--candidate] [--no-vmm-present] [--timeout]. Breakpoints por nombre de símbolo, snapshot si se queda colgado. Usar timeout de herramienta de 240 s o más.
   - tools/prepare_apfs_trustcache_gated_candidate.py y tools/verify_trustcache_gate_qemu.py: gate de reinicio de 6 s en `bl _load_init_program`.
   - Desplegadores: tools/deploy_apfs_trustcache_gated.py y tools/deploy_apfs_trustcache_panic.py --candidate <dir>. Este último solo reenvía los archivos que han cambiado y escribe el config al final.
5. QEMU con --qemu-vmm-present: launchd llega a EL0. El backtrace muestra fleh_dispatch64_common → sleh_synchronous → mach_syscall → __kernelrpc_mach_vm_allocate_trap. Sin VM: panic "AMFI: No PMGR?".
6. HARDWARE (fotos del propietario, candidato artifacts/xnu-apfs-tc-panic-v2, kernel aa985c97…, ADT 3e87ae20…):
   - Sin amfi-only-platform-code salía "AMFI: no amfi-only-platform-code device tree node!" @AppleMobileFileIntegrity.cpp:5026. Esa también era la causa de que el candidato gated (artifacts/xnu-apfs-trustcache-gated, desplegado antes y sin la propiedad) se quedara congelado. Su registro de despliegue sigue sin corregir.
   - Con la propiedad: "AMFI: No PMGR?\n" @ConfigurationSettings.cpp:235. La tablet se comporta igual que QEMU sin VM: carga el trust cache, monta APFS e inicia el exec de launchd. El ÚNICO bloqueo es que AMFI no encuentra el servicio ApplePMGRNub. Es el latch de developer mode: nameMatching("ApplePMGRNub") + waitForMatchingService de 30 s, después lee el registro AON, aplica OR 0x4 y lo escribe.
   - Menú actual en la ESP: config/x910-apfs-trustcache-panic.toml (f6a533e7…), con default "apfs-tc-panic". Conserva las entradas de control.

SIGUIENTE PASO CONCRETO: PMGR al estilo sheng
Integrar CONFIG_XNU_SHENG_PMGR=y y libShengPlatformPower.a en el build CI (rama sheng-security-trustcache), arrancar con el boot-arg sheng-pmgr=2 y añadir com.apple.driver.ApplePMGR como raíz de prelink. sheng_pmgr_run() se ejecuta en bsd_init (patches/xnu/sheng-platform-power.patch, antes del calendario). Carga el ApplePMGR original, crea el ApplePMGRNub ORIGINAL con un proveedor ShengPlatformPower (lectura 0xffffffff y escritura no-op en AON, como el AppleT8011PMGR real del objetivo; las demás operaciones de energía hacen panic controlado) y lo registra antes de que venza la espera de AMFI.
Datos del builder UniXNU-sheng/scripts/build-sheng-platform-power.py:
- Necesita macOS/xcrun, el compile record build/xnu/ios-obj/DEVELOPMENT_ARM64_BCM2837/iokit/DEVELOPMENT/IOPlatformExpert.cpo.json (existe en el árbol del CI tras la pasada XNU), kits/sheng/ShengPlatformPower.cpp (en este repo local está en UniXNU-sheng/package/) y kits/NativePrelink.
- Al empezar ejecuta scripts/audit-amfi-pmgr-contract.py y compara con un candidato prelinkado de referencia, build/native-prelink/*.macho. El audit necesita también el kernelcache en .cache/firmware. Nada de eso existe en el CI. Opción recomendada: en ci-source-kernel.py (como ya se hace con build-arm-driver.py) copiar el .cpp a kits/sheng, generar una copia del builder sin audit ni referencia, construir el archivo y repetir después, en local, el audit y las comprobaciones de slots y bindings contra el candidato propio. Documentar ese reparto.
- Bindings absolutos post-slide: ApplePMGR ctor 0xfffffff0049f003c, dtor 0xfffffff0049f019c, gMetaClass 0xfffffff006adf490; slots AON 320/321 desde el vtable 0xfffffff005ce26d8; nub_create 0xfffffff004a22568, nub_read 0xfffffff004a24adc, nub_write 0xfffffff004a230ec. Son válidos porque se usa el mismo kernelcache f18b4df8… con slide -0x1000000 (las VAs de módulos Apple no dependen del kernel fuente). Verificarlos en el candidato propio tras el prelink, con ApplePMGR incluido como raíz.
- sheng_pmgr_run comprueba el tamaño de clase de ApplePMGR (0x4b8a8) y de ApplePMGRNub (0x740).
- build-xnu-4k-baseline.sh enlaza $ROOT/build/sheng-platform-power/libShengPlatformPower.a con -force_load cuando XNU_SHENG_PMGR=1 y exige XNU_SOURCE_CORECRYPTO14=1. Revisar cómo ci/board.toml lista los archives (ya se construyen corecrypto, pthread y arm-driver) y añadir el de PMGR.
- Mientras se itera, mantener CONFIG_XNU_TRUST_CACHE_RUNTIME, NATIVE_CS_HASH_CACHE y DT_PANIC_REGION. No activar ningún hardware Qualcomm.
Después:
1. Descargar el artefacto a un directorio nuevo y verificar el SHA contra source-build-report.json.
2. Pasar prepare_source_xnu_test --mode console (render de pánico).
3. Prelink añadiendo la raíz ApplePMGR.
4. ADT con amfi-only-platform-code y TrustCache; args con sheng-pmgr=2.
5. QEMU sin vmm-present: launchd debe llegar a EL0 sin "No PMGR?".
6. Desplegar, primero con render de pánico y después con un gate de reinicio en un hito EL0. El propietario fotografía la pantalla.
Si launchd del ramdisk de restore es rechazado por firma o trust cache, recordar que su cdhash (1d52c697…) solo está en la RestoreTrustCache v1. En sheng se arranca el SystemOS real, cuyos binarios están en la StaticTrustCache v2. Valorar descargar los volúmenes OS/SystemOS (todavía no están descargados) o una carga legacy fiel, pero nunca relajar firmas.

REGLAS
- Distinguir siempre: montaje APFS, preparación de exec, exec exitoso y ejecución real EL0/launchd. observation_completed o un timeout NO significan éxito; mirar gdb.log, result.json y el backtrace simbolizado.
- No quitar asserts, no falsear resultados y no desactivar comprobaciones de firma. Los QEMU/ADT sintéticos no acreditan hardware Samsung. En QEMU secure=off, PSCI va por HVC: un `smc` aparece como "Undefined kernel instruction" (en la tablet sí reinicia).
- Antes de cada prueba física: cualificar en QEMU sin vmm-present, verificar SHA en la ESP tras escribir y escribir el config al final. Mantener entradas de control. Evitar reinicios sin diagnóstico: usar render de pánico legible o gates.
- Comunicar en español, de forma breve y precisa.
