# Contenido UFS y ruta hacia iPadOS/macOS

22 de octubre de 2026. La UEFI es la primera etapa; los drivers XNU y el userland son etapas adicionales.

**Actualización del 23 de octubre:** interfaces nativas y Power confirmados. La [auditoría real y el siguiente paso de iPadOS 17](ipados17-siguiente-etapa.md) incluyen las seis GPT validadas, LBA exactos, ausencia de ESP dedicada y la limitación de compilación con solo Windows/WSL. Ese informe sustituye las incertidumbres del mapa antiguo indicadas abajo; no se ha particionado ni instalado Apple userland.

## Destinos

| Destino | Contenido | Estado |
|---|---|---|
| Samsung `boot` | BootShim+UEFI+DTB, contenedor v4 | Preparado localmente |
| ESP FAT en UFS | UniXNU, configuración, kernel y ADT | Payload mínimo listo; destino físico sin asignar |
| OS/Data | OS/SystemOS y Data persistente | Pendiente del kernel/políticas/geometría X910 |

El mapa anterior contiene `userdata -> sda34` y **`linuxroot -> sda35`**, de aproximadamente 375,5 y 563,3 GiB respectivamente. Es un diseño particular distinto de sheng. Los logs dan tamaños pero no bastan para fijar LBA de comienzo/fin. Hay que leer ambas GPT antes de decidir qué espacio se dedica al port. No se han copiado los LBA de la Pad 6S Pro.

La partición Samsung **`uefi`** contiene firmware original: no es la ESP. Este payload tampoco necesita sustituir `uefisecapp`, `xbl`, `abl`, `persist` ni calibración.

## Primera prueba UEFI → UFS → UniXNU

Archivos listos en `artifacts/esp/files/`:

```text
EFI/BOOT/BOOTAA64.EFI
EFI/UniXNU/unixnu.toml
```

El filesystem equivalente es `artifacts/esp/X910-UFS-test-ESP-FAT32.img`, FAT32 de 512 MiB con sectores de 4096 bytes. No tiene GPT ni destino de escritura definido. Puede copiarse el contenido a una ESP ya creada, o usarse la imagen de filesystem cuando exista una partición identificada de tamaño suficiente.

Se seleccionará `X910 UFS diagnostic and boot` en Mu. Lee cabeceras y carga la EFI exclusivamente de un filesystem UFS. El título `Galaxy Tab S9 Ultra - UFS boot test` identifica la configuración del payload. No incluye XNU ni archivos de Apple: prueba transporte, GPT/FAT y carga EFI con una entrada pequeña.

## Payload posterior

La [guía UniXNU](https://unixnu.com/guide/boot) y [DarwinBoot](https://github.com/UniXNU/DarwinBoot) describen:

```text
EFI/UniXNU/unixnu.toml
Payloads/kernel.macho
Payloads/kernel.macho.adt
Payloads/kernel.macho.trustcache   # según política
Payloads/data-seed.dbr            # según entrada
```

DarwinBoot ya está en el FV. El kernel debe enlazarse con soporte de placa X910 y el ADT debe describir su memoria y periféricos. El ADT Apple es diferente del DTB Android entregado a Mu.

También se necesita la raíz OS/SystemOS generada del IPSW elegido, con ventanas y políticas verificadas, y Data persistente. NativeUfs localiza `userdata` por nombre y valida la imagen/manifiesto; el board file fija su geometría al construirla. Copiar un IPSW a FAT o flashear solo boot.img no prepara esa raíz.

Primer kernel: CPU/GIC/timer, GOP heredado y lectura UFS; después stack A740 y táctil. Antes de reservar una gran ventana DarwinBoot se auditan los carveouts Samsung. No se reutiliza `owned_memory_size` de sheng sin comprobarlo.

## Referencias por hardware

| X910 | Referencia | Adaptación |
|---|---|---|
| SM8550-AC | UniXNU ArmCpu/ArmDTPlatform, DT X910 | MPIDR, PSCI, timer y carveouts reales |
| UFS `0x01d84000`, stream `0x60` | NativeUfs SM8550; UFSDxe exacto en firmware | DMA/SMMU, enlace, GPIO210, rails Samsung y GPT propia |
| Adreno 740 | NativeAdreno/NativeMetal/sheng | Firmware propio, GMU/RPMh, SMMU, scanout y buffers X910 |
| ANA38407/AMSA46AS02, 2960×1848 | GOP ABL inicial, Linux X910 después | No usar timings Xiaomi 3048×2032 |
| Goodix GT9916 | Protocolo HackiOS, GENI I²C Linux/ios-sweet | I²C4 `0x5d`, IRQ25/reset24, L14B/L12B, ejes |
| WCN7850 PCIe / ath12k | Linux X910, red/QMI HackiOS | Backend ath12k/PCIe/MHI; WCN6750 no es intercambiable |
| USB-C | SM5714/PTN3222/PS5169, pruebas X910 previas | Separar rol host/dispositivo y handoff al kernel |
| Audio | Linux X910, contratos HackiOS | DSP SM8550 y cuatro CS35L45; tablas redwood no aplican |
| Batería/carga | Linux X910 SM5714/SM5440/PMIC | Lecturas reales y política térmica antes de DVFS/suspend |

## macOS

Dos rutas de investigación:

1. **UniXNU y kernel fuente adaptado:** IPSW macOS fijado, kernel/prelink/ABI compatibles, drivers X910, ADT y raíz coherentes. La guía contempla esta ruta; todavía no hay arranque macOS probado aquí.
2. **Snapintosh/q1n1:** kernelcache Apple con monitor EL2, contratos SPTM/TXM, shadow paging y modelos de dispositivos Apple. El port actual es X2 Elite/NVMe/A8xx. Se necesita demostrar EL2 tras la cadena Samsung, backend UFS y GPU A740, más el perfil de placa.

Se conserva UniXNU/sheng como base inicial iPadOS por SM8550/A740 y la prioridad de rendimiento. Snapintosh aporta una referencia concreta para macOS moderno y shaders directos; su monitor no pasa a ser requisito de la UEFI actual. Véase [comparativa](proyectos-xnu-2026-10-22.md).

## 25 de octubre: partición ipadosroot y raíz al estilo sheng

Creada la entrada GPT 37 `ipadosroot` (LBA 216293376..249716479, 127,5 GiB, tipo 5849504f-5344-4f52-8f4f-543930313058) en el hueco de LU0 tras unixnuesp, con [tools/deploy_x910_ipados_partition.py](../tools/deploy_x910_ipados_partition.py) (plan/commit, preimagen y allowlist de bytes; registro en artifacts/storage-ipados-root/). Ambas GPT validan; nueva identidad del array primario 69c0b69f…; los desplegadores anteriores que comprobaban cc4da901 deben actualizarse. No se toca Android userdata.

Mismo diseño que sheng: una partición con manifiesto SHNGROOT, ventanas OS y SystemOS sin modificar, y Data/log al final. NativeUfs se compila con selector `ipadosroot` en lugar de `userdata`. Imágenes: SystemOS 044-76034 (raw APFS, SHA b4908cde…, volumen 8846FE78-2910-4297-AF97-D59BB6F8FC16 «DawnUpdate21H461…SystemCryptex»); OS 044-76040 expandido desde UDIF con [tools/udif_to_raw.py](../tools/udif_to_raw.py), 6077580800 bytes, SHA e5634d04… idéntico al valor independiente de sheng. Clave de propietario RSA-3072 local (artifacts/ipados-root/owner-keys, nunca en CI) y manifiesto SystemOS firmado.

Revisado github.com/zc47796741-pixel/UniXNU-gts9uwifi: renombrado mecánico de sheng (22-oct, sin CI ni evidencia de arranque), LBA de userdata, táctil, RAM y compatible de sheng, plataforma UEFI inexistente, verificación de propietario desactivada y flujo que sobrescribiría Android userdata. No se reutiliza.

### Imagen raíz escrita

[tools/write_ipados_root.py](../tools/write_ipados_root.py) escribe en ipadosroot el manifiesto SHNGROOT (SHA bc908a6c…) y las ventanas OS (offset 0x100000, 6077580800 bytes) y SystemOS (offset 0x16a600000, 3303014400 bytes), 9382658048 bytes en total, en trozos de 64 MiB por adb push con SHA en RAM, dd con offset absoluto acotado por la entrada GPT 37 y SHA de relectura; el manifiesto se escribe el último. Resultado: PASS, registro artifacts/ipados-root/root-write-record.json. Manifiesto OS firmado: 1483785 bloques, imagen e5634d04…, volumen 04769D26-2CA0-4825-B443-E2E5F88300F2.

### Kernel con NativeUfs (CI agcarbajo/UniXNU-q2q, rama sheng-security-trustcache)

Fase 1 (run 40235096750): NativeUfs compilado con selector ipadosroot (`-Werror`), VerifiedRoot real y portador de políticas vacío (`X910VRPL`, recuento 0); exporta las importaciones del objeto. [tools/audit_x910_storage_bindings.py](../tools/audit_x910_storage_bindings.py) localiza en el kernelcache f18b4df8 (slide -0x1000000) la única vtable original de IOBlockStorageDevice (0xfffffff005cb44c0, 160 slots heredados coincidentes), su constructor, destructor base y metaclase: 11 alias, solo direcciones, en ci/x910-storage-bindings.json. Fase 2 enlaza NativeUfs y el portador. La clave del propietario y los manifiestos se escriben localmente con [tools/fill_x910_policy_carrier.py](../tools/fill_x910_policy_carrier.py); nunca entran en el CI público.

### Primer candidato con NativeUfs en hardware

CI run 40236852335 (kernel fuente 94,5 MB con NativeUfs y portador). Para enlazar sin BootProgress se suministra un observador `_boot_progress_poll` vacío (equivale a su ausencia, era weak). Candidato artifacts/xnu-ufs-root: panic screen, prelink APFS/AMFI/PMGR/Sandbox, alias de almacenamiento recomprobados idénticos en el candidato final, portador rellenado localmente (clave dbae4972…, manifiestos OS 75ee03c6… y SystemOS 6182c3f8…, recuento 2), kernel 7cd4b4a6…. ADT sin RAMDisk ([tools/prepare_ufs_root_adt.py](../tools/prepare_ufs_root_adt.py)) y trust cache static+system 7416ca4f…, idéntico byte a byte al primer valor de sheng. Sin QEMU: no hay controlador UFS emulado.

Despliegue [tools/deploy_ufs_root.py](../tools/deploy_ufs_root.py): retira kernel-apfs-load, kernel-ramdisk-root, kernel-apfs-mount(+adt) y ramdisk-root-probe.img tras comprobar en la ESP sus hashes contra copias locales idénticas; instala kernel-ufs-root.macho(+adt, +trustcache) y config/x910-ufs-root.toml. Entrada por defecto `native-ufs-probe=12`: NativeUfs toma el controlador, lee GPT → ipadosroot → SHNGROOT, autentica cada ventana con la firma del propietario y publica las dos como IOMedia de solo lectura; la pantalla de panic "NATIVE_UFS media report" lista los medios. Segunda entrada `native-ufs-probe=11`: comprobación de solo lectura de manifiesto y ventanas. Ninguna escribe almacenamiento. Resultado físico pendiente.

### Resultado 1 y adopción del mapeo SMMU del firmware

Foto: bandas verde/azul y panic `NATIVE_UFS smmu: conflicting UFS stream mapping slot=8 smr=80000060 s2cr=8 @NativeUfs.cpp:297`. El kernel con raíz UFS arranca en hardware y llega a NativeUfs. El firmware Samsung/Qualcomm deja el stream UFS 0x60 mapeado en exclusiva (SMR8 → banco 8, SCTLR.M=0, ya observado en UEFI v14/v15); el planificador de sheng solo acepta un banco propio en la parte alta porque en sheng no existe ese mapeo.

[ci/x910-native-ufs-firmware-bypass.py] (repo CI) añade, solo tras ese rechazo, la adopción sin escrituras de un mapeo exclusivo, sin máscara, TYPE=TRANSLATE, banco no compartido, SCTLR.M=0 y DMA dentro del ancho de entrada; cualquier otro caso conserva el comportamiento de sheng. Siete pruebas de host pasan (adopción con 0 escrituras; rechazo con traducción, banco compartido, duplicado y DMA >4 GiB en banco de 32 bits; sin mapeo vuelve a la ruta sheng). CI run 40240324052; alias de almacenamiento comprobados ahora por slot de vtable e idénticos en el candidato. Candidato artifacts/xnu-ufs-root-v2 (kernel 76001e65…), instalado con [tools/update_ufs_root.py](../tools/update_ufs_root.py) sobre el anterior verificado; menú sin cambios. Candidatos reproducibles con [tools/build_ufs_root_candidate.sh](../tools/build_ufs_root_candidate.sh). Resultado físico pendiente.

### Resultado 2

Foto: `NATIVE_UFS media report: root start failed (blocks=0) @NativeUfs.cpp:1818`. La adopción del mapeo SMMU del firmware supera el panic anterior; startRoot falla de forma controlada sin indicar la etapa. Se añade `native-ufs-diagnostics=1` (informe propio de sheng: etapa, controlador, comandos, SMMU, GPT/manifiesto, verificación de ventanas) a ambas entradas, cambiando solo unixnu.toml ([tools/update_ufs_config.py](../tools/update_ufs_config.py)). Resultado pendiente.

### Resultado 3 y estado del enlace

Foto: `UFS ROOT FAILURE: NOP OUT`. SMMU adoptado sin fallos nuevos (slot 8, cbar 1f000, sctlr a9f00e0, GFSR 0, FSR 400 sin cambio); controlador listo (cap 3587031f, hcs 10f = UPMCRS PWR_LOCAL, hce 1, rsr 1), DMA 0x894a68000 (64AS soportado, CBA2R VA64=1); el NOP OUT nunca completa (ocs f, db 1, is 0, 11040 sondeos) y los registros de error UIC son 0. La UEFI ya encontró este enlace en Hibern8 (TX_FSM 0x41 lane 0 = 1, docs/ufs-v4-resultados-v5-refclk.md) y NativeUfs de sheng no tiene ruta UIC.

ci/x910-native-ufs-link.py (repo CI, run 40241644407): `native-ufs-probe=20` informe de solo lectura por DME_GET (TX_FSM l0/l1, RX_FSM, PA_PWRMode, carriles) y ramas GCC UFS; `x910-ufs-h8-exit=1` envía DME_HIBERNATE_EXIT estándar solo si TX_FSM l0 = 1 y exige UCCS, UHXS y UPMCRS = PWR_LOCAL (criterio de Linux), añadiendo el resultado al informe. Candidato xnu-ufs-root-v3 (af2b3fd2…). Menú: por defecto informe de enlace; segunda entrada salida de Hibern8 + informe de medios. Resultado pendiente.

### Resultado 4: enlace activo; DMA por debajo de 4 GiB

Informe de enlace (solo lectura): TX_FSM l0/l1 = 5, RX_FSM = 5, PA_PWRMode 0x11 (FAST/FAST), 2+2 carriles, UIC operativo, errores UIC 0, GDSC UFS encendido. La entrada de salida de Hibern8 informa correctamente `tx_fsm=5: no hibern8 exit sent` y el NOP OUT sigue sin completarse. Se descarta Hibern8. Diferencia con el DMA UFS que funcionó en UEFI (UTRL 0x0bda63000): en XNU las listas estaban en 0x894a69000 porque toda su RAM es la ventana de 512 MiB por encima de 4 GiB (no hay 512 MiB contiguos por debajo).

- DarwinBoot UFS-DMA ([tools/build_darwinboot_ufs_dma.py](../tools/build_darwinboot_ufs_dma.py), ef349c1e…): desde el cargador owned-trace exacto, si el ADT contiene `/chosen/memory-map/X910UfsDma` reserva 256 KiB con AllocateMaxAddress 0xffffffff como EfiLoaderData y rellena {dirección, tamaño}. QEMU ([tools/verify_ufs_dma_loader_qemu.py](../tools/verify_ufs_dma_loader_qemu.py)): reserva 0xA9D8B000 y el kernel sin cambios llega a la pantalla launchd verificada, sin panic.
- NativeUfs ([ci/x910-native-ufs-low-dma.py], run 40243475262): si existe la propiedad, mapea ese bloque write-back y lo usa para listas y descriptores; sin ella, asignación de sheng.
- Candidato xnu-ufs-root-v4 (kernel 47e31974…, ADT 415d88af… con el marcador), cargador DarwinBootUfsDma.efi en la ESP, menú con ese driver y entrada por defecto informe de medios con diagnóstico. Resultado pendiente.

### Resultado 5: DMA bajo sin efecto

Con DarwinBootUfsDma el informe muestra `DMA=bb04c000 UTRL=bb04c000` (bloque por debajo de 4 GiB adoptado) y el NOP OUT sigue sin completarse (ocs f, db 1, is 0, sin fallos SMMU ni UIC). La dirección alta no era la causa (o no la única); se mantiene el bloque bajo porque coincide con la UEFI. Siguiente lectura: `native-ufs-probe=6` (sheng) vuelca la lista UTRL que dejó la UEFI y su primer UCD, descriptores que sí funcionaron en esta tablet, para comparar su cabecera con el NOP de sheng. Entrada por defecto "X910 - UFS firmware request list dump (read-only)". Resultado pendiente.

### Resultado 6: lista de la UEFI

`native-ufs-probe=6`: lista UTRL de la UEFI en 0xbda78000, hcs 10f, db 0, rsr 1. UTRD 0 completado (OCS 0): DW0 0x01000000 (CT 0, bit de interrupción), UCD 0xbda78400, DW6 0x00080010 (respuesta a 8 dwords, 16 dwords), DW7 0x00180000 (PRDT a 0x18 dwords, sin entradas); UPIU COMMAND a W-LUN 0xd0, etiqueta 0xe9. sheng escribe DW0 0x10000000 (CT 1, sin I). Es la diferencia de formato observable con un comando que sí completó en este controlador (UFSHCI 4.0).

ci/x910-native-ufs-utrd.py (run 40244936682): `x910-ufs-dw0=1` usa la cabecera del firmware (0x01000000), `=2` CT 1 con interrupción (0x11000000), por defecto la de sheng; `native-ufs-probe=22` vuelca el UTRD, el UPIU de comando con CDB y la respuesta del último comando de la UEFI. Candidato xnu-ufs-root-v5 (ca1a2187…). Menú: 1 volcado, 2 cabecera del firmware + informe de medios, 3 CT1+I + informe. Resultado pendiente.

### Resultado 7: la UEFI deja el dispositivo en UFS-PowerDown

`native-ufs-probe=22`: último comando de la UEFI (etiqueta 0xd9) = COMMAND a W-LUN 0xd0, CDB `1b 00 00 00 30 00` (START STOP UNIT, POWER CONDITION 3, UFS-PowerDown), RESPONSE 0x21 correcto. Las dos cabeceras alternativas (CT0+I del firmware, CT1+I) dan el mismo NOP OUT sin completar: el formato no era la causa. Con el enlace y el controlador activos, el dispositivo está apagado; sheng envía NOP OUT antes de su START STOP UNIT de despertar y aquí el NOP no responde.

ci/x910-native-ufs-wake.py (run 40246116638): `x910-ufs-wake-first=1` envía START STOP UNIT ACTIVE a W-LUN 0xd0 justo tras iniciar la lista, registra el resultado (`X910 WAKE …`) y continúa con la secuencia de sheng sin cambios. Candidato xnu-ufs-root-v6 (20699a64…). Menú: 1 despertar + informe de medios, 2 igual con la cabecera del firmware. Resultado pendiente.

### Resultado 8: el despertar no llega al dispositivo; UEFI v27

`x910-ufs-wake-first=1`: START STOP UNIT ACTIVE a 0xd0 no completa (ocs f), pero ahora IS=0x4 (UIC error) y UECDL=0x80008002 (TCx replay timer): el host transmite y el dispositivo no reconoce las tramas de enlace. Tras el SSU POWERDOWN de la UEFI el extremo del dispositivo no responde; reactivarlo desde XNU exigiría la inicialización completa (raíles, reset, link startup).

Causa en UFSDxe (v19, embebido en v26): manejador ExitBootServices (evento de grupo 27abf055…, notify RVA 0x46b0) → sync cache de cada LUN → `OsTypeString` (= PcdPlatformType "LA") comparado con "WP" (AsciiStrCmp 0x8044) → si no es WP: ufs_set_device_mode(POWERDOWN), cierre y apagado. `UEFIExitUfsSSURequired=0` no afecta a esta ruta.

v27 ([tools/patch_v27_keep_ufs_awake.py](../tools/patch_v27_keep_ufs_awake.py)): única instrucción RVA 0x4754 `cbz x0,0x4784` → `b 0x4784` (siempre la ruta WP ya existente: sync y retorno, sin POWERDOWN). UFSDxe dccd229a…; PcdPlatformType y demás drivers sin cambios. Imagen SM-X910-UEFI-UFS-UniXNU-DEBUG-20261026-v27-keep-ufs-awake-boot.img SHA 358e8a72…, AVB/gzip/DTB/tar verificados; FV descomprimido idéntico a v26 salvo los 5 bytes de UFSDxe (instrucción + checksum PE). Pendiente de autorización del propietario para flashear boot.

Flasheo autorizado por el propietario: v26 verificada como copia exacta del boot instalado (4727f757…), solo `boot` escrito con tools/flash_from_twrp.py (X910_FLASH_SOURCE/X910_FLASH_SHA), relectura completa 358e8a72… correcta; registro artifacts/flashes/sm-x910-20261026T000841Z/record.json. Los desplegadores que exigían el hash de boot v26 deben actualizarse a v27. Reinicio con la entrada por defecto "1 - X910 UFS root: wake device + media report". Resultado pendiente.

### Resultado 9: raíz iPadOS leída desde UFS en hardware

Con UEFI v27 (sin POWERDOWN al salir), DarwinBootUfsDma, kernel xnu-ufs-root-v6 y `x910-ufs-wake-first=1`: `NATIVE_UFS media report: published=2 reads=142 failures=0 media=7`. Ventanas OS (GPT, disk2/disk2s1 7C3457EF APFS 0x16a400000) y SystemOS publicadas con verificación de firma del propietario por bloque; APFS original de Apple publica los contenedores (EF57347C) y volúmenes (41504653): **04769D26-2CA0-4825-B443-E2E5F88300F2 (OS)** y **8846FE78-2910-4297-AF97-D59BB6F8FC16 (SystemOS)**. Primera lectura verificada del sistema principal iPadOS 17.7.11 desde la partición ipadosroot de la X910. Siguiente etapa: arrancar con esa raíz (root por UUID del volumen OS, SystemOS cryptex y Data), siguiendo la cadena owner-root de sheng.

## Arranque desde la raíz UFS

Cadena owner-root de sheng por etapas: A raíz OS, B SystemOS en unión + manifiesto de arranque, C Data.

Etapa A (CI run 40249686991): `CONFIG_XNU_OWNER_ROOT_AUDIT/TRUST=y` activan el parche offline-owner-root-binding-audit (la raíz solo se acepta si su dispositivo es una ventana NativeUfs autenticada con la firma del propietario). Las consultas `native_verified_block_root_authorized/_manifest_sha384/_volume_device`, que en sheng están en NativeVirtioBlock y delegan en NativeUfs para UFS, se portan a ci/X910RootAuthority.cpp (solo la ruta UFS, mismas decisiones). Las comprobaciones del script de sheng que exigen virtio y la sonda criptográfica se aceptan solo con `XNU_X910_UFS_ROOT=1` y NativeUfs. ADT ([tools/prepare_ufs_root_adt.py](../tools/prepare_ufs_root_adt.py)): `/chosen/root-matching` por UUID 04769D26-2CA0-4825-B443-E2E5F88300F2 y `darwinboot-memory-size` 4 GiB. Candidato xnu-ufs-root-a1 (630cc0e1…). Entrada por defecto `native-ufs-root=1` sin sondas. Se espera montar la raíz y fallar después (sin SystemOS/Data) con un panic que indique el punto. Resultado pendiente.

### Resultado A y etapas B/C

Etapa A en hardware: `initproc failed to start … Library not loaded: /usr/lib/libSystem.B.dylib … /sbin/launchd (no such file, no dyld cache)`, launchd UUID 4B525992…: la raíz OS 04769D26 se monta con la autorización del propietario y se ejecuta el launchd del sistema principal; la ventana de 4 GiB funciona (pages 0xf3961). Falta SystemOS, como se esperaba.

Etapa B (run 40250744204): `OWNER_CACHE_MOUNT/CACHE_STARTUP/BOOT_MANIFEST/UNION_SYSTEMOS` (parche offline-owner-systemos-mount: SystemOS 8846FE78 autenticado y montado en unión sobre `/`, manifiesto de arranque SHA-384 de ambos manifiestos firmados en /chosen/boot-manifest-hash, bit dyld de arranque con la caché montada). Candidato xnu-ufs-root-b1 (6ff617ea…), no probado por separado.

Etapa C: semilla Data generada en el runner macOS con las herramientas de sheng ([ci/x910-data-seed.py] del repo CI, solicitada por ci/x910-data-seed.request; run 40251681766): miembro OS fijado del IPSW, prepare-owner-data-fixture (private/var original sin staged_system_apps), DBRDISK1, seed-data-skip-setup (Setup marcado como hecho), seed-data-grow a 100 GiB disperso. Publicada solo cifrada (AES-256-CTR, clave envuelta RSA-OAEP con la clave pública del propietario); descifrada localmente con artifacts/data-seed/decrypt-seed.sh: x910-data.dbr SHA 64fe3592…, volumen **6EED8C16-8482-4D36-B95D-6261DB3B2C3E**. Kernel (run 40252246468): `NATIVE_RAM_BLOCK=y`, `OWNER_DATA_MOUNT=y`, UUID anterior; las importaciones IOBlockStorageDevice de NativeRamBlock están cubiertas por los alias auditados de NativeUfs. ADT con PackedRAMDisk. Candidato xnu-ufs-root-c1 (8effbe6f…). Entrada "1 - X910 iPadOS 17: UFS root + SystemOS + Data" con initrd x910-data.dbr y `sheng-data-persist=2` (primeras escrituras del almacén Data al final de ipadosroot). Pendiente de instalación: la tablet no está en TWRP.

Instalado: kernel xnu-ufs-root-c1 (8effbe6f…, ADT 03282a66…), semilla EFI/UniXNU/X910/x910-data.dbr (64fe3592…) y menú (fe595f21…). Reinicio con la entrada por defecto. Resultado pendiente.

### Resultado C1: SystemOS montado; Data no encontrado

Foto: `offline scratch Data mount failed: 2 @kern_exec.c:7487` (ENOENT de native_ram_block_volume_seed). El montaje de Data se ejecuta después del de SystemOS, así que la raíz OS, la unión con SystemOS y el manifiesto de arranque han pasado en hardware. La búsqueda del volumen Data de sheng se hace una sola vez, sin esperar a la publicación asíncrona del disco RAM, su contenedor APFS y el volumen. ci/x910-native-ram-block-wait.py (repo CI, run 40281264679): reintenta la misma selección cada 100 ms hasta 30 s y, si no aparece, muestra `X910 DATA SEED` con el estado de NativeRamBlock (arranque, bytes lógicos/residentes, estado de persistencia) y la lista de IOMedia. Resultado pendiente.

Candidato xnu-ufs-root-c2 (e3f678d4…) instalado (solo kernel; ADT, trust cache, semilla y menú sin cambios). Las herramientas de preparación usan TMPDIR en el volumen Windows porque el disco de WSL está lleno.

### Resultado C2: NativeRamBlock no arranca

`X910 DATA SEED: volume 6EED8C16… not found after 30 s` con `ram ready=0 bytes=0 sparse=0 resident=0 persist state=0`: NativeRamBlock nunca completó start (no hay IOMedia del disco RAM; solo las ventanas UFS y sus APFS). Hipótesis principal: con la semilla de 100 GiB lógicos, start reserva `IOMallocZero((logical/4096)*8)` ≈ 200 MiB para la tabla de páginas dispersas y falla en una ventana de 4 GiB (sheng tenía 4,75 GiB). Otras a descartar: PackedRAMDisk no relleno por DarwinBoot, rangos gPhysBase/gPhysSize, ramPackedLayout, personalidad IOResources/IOBSD no presente. Copia del repo CI en ci-repo-snapshot/ (ci/ y scripts/ de la rama sheng-security-trustcache). Traspaso: docs/handoff-20261026.md.

### Continuación C3: diagnóstico de start y límite real del formato

Clon de trabajo recuperado en `ci-worktree/`, rama `sheng-security-trustcache`. ADB local confirma <adb-serial> en recovery/TWRP. Sin escrituras a boot, Android ni Ubuntu.

Hallazgo de fuente, todavía pendiente de confirmación física: el submódulo **NativeRamBlock ae25c0ab180ebfdb6b730eabc55b089f83b8c7ab**, fijado por UniXNU 0597c81b…, usa `SparseDisk.h` con `ramPackedLayout` limitado a **0x80000000 bytes lógicos (2 GiB)**. La semilla instalada declara 107374182400 bytes (100 GiB), aunque ocupa solo 1237120 bytes empaquetados. Esa validación ocurre **antes** de reservar la tabla de páginas; por tanto el exceso de memoria no es la primera causa que predice esta fuente. Una semilla de 8–16 GiB también requiere ampliar el límite en el driver fuente. Además `start` calcula SHA-256 sobre todo el tamaño lógico antes de publicar el disco: el diagnóstico debe distinguir fallo de una importación/hash aún en progreso.

Prueba de host con el `SparseDisk.h` exacto: rechaza la semilla instalada; acepta el límite de 2 GiB y rechaza 4 y 16 GiB. Fuentes/resultados: `artifacts/native-ram-block-diagnostic/{layout_probe.cpp,layout-probe.txt,source-audit.json}`. La personalidad **NativeRamBlock / IOMatchCategory NativeRamBlock / IOResources / IOBSD / score 1000** está presente en el kernel fuente c2, cadena en offset 0x1278d0. Esto confirma su inclusión, no su ejecución física.

CI diagnóstico: commit `d3d011d`, run **40414628241**. `ci/x910-native-ram-block-wait.py` conserva las validaciones y registra etapa, razón de salida, rango físico, bytes empaquetados/lógicos, tamaño de tabla y bytes de hash procesados. Etapas: 0 sin entrada, 1 superclass, 2 mapa, 3 rango, 4 layout, 5 tabla, 6 importación, 7 SHA-256, 8 publicación, 9 retorno. Razones: 1 superclass; 2 mapa ausente; 3 PackedRAMDisk y RAMDisk simultáneos; 4 ambas propiedades ausentes; 5 longitud distinta de 16; 6 rango/tamaño/alineación; 7 traducción física; 8 lock; **9 ramPackedLayout**; **10 IOMallocZero de tabla**; 11 ramSparseImport. Razón 0 con etapa no final significa que no se ha observado salida de error. Se espera etapa 4/razón 9 si la hipótesis del límite se reproduce.

Preparación independiente: commit `371e6fe`, run **40414751993**, solicita semilla Data de **16 GiB**, cifrada para el propietario. Solo prepara el futuro artefacto: no sustituye la semilla instalada ni confirma montaje. El UUID resultante deberá incorporarse a la configuración, quitarse el `.request` y ajustarse el límite del driver fuente antes del siguiente kernel funcional. Pendientes de ambos runs y de la prueba física C3.

El run de semilla 40414751993 se canceló antes de ejecutar por un problema localizado en el generador: `run()` imprimía el argumento `-K` de OpenSSL en el log público. Commits `edbe6ef` y `1347a32` ocultan ese argumento y evitan que un `CalledProcessError` vuelva a mostrarlo en caso de fallo. Verificado con proceso simulado: éxito y error no revelan la clave ficticia, mientras el proceso recibe el argumento correcto. Run intermedio 40414910864 también cancelado; **run de semilla vigente 40414951205**, commit **1347a32**. La clave privada del propietario permanece local.

ESP inspeccionada en solo lectura: kernel e3f678d4…, ADT 03282a66…, semilla 64fe3592…, menú fe595f21…, todos coinciden con el estado indicado por el propietario. Preparado localmente `ci-worktree/ci/x910-native-ram-block-size.py` (aún no aplicado a C3): cambia exclusivamente el máximo lógico a 16 GiB; conserva el máximo empaquetado de 256 MiB y las comprobaciones de extensiones. Prueba de host `artifacts/native-ram-block-diagnostic/size16/Test/boundary.cpp`: importa y lee una extensión al final de los 16 GiB, lee huecos como ceros y rechaza tamaños mayores, desalineación y extensiones inválidas; tabla de 32 MiB. No acredita montaje en la tablet.

### C3 instalado; resultado físico pendiente

Run **40414628241**, artefacto `artifacts/xnu-macos/ufs-rootC3/q2q-xnu-source-30`, terminó correctamente. La preparación local necesitó recuperar dos ADT base que faltaban: `artifacts/xnu-bootstrap/kernel.macho.adt` se copió del ADT fuente c2 comprobando el hash fijado **202fe434…**; `add_owned_dram` reconstruyó `artifacts/xnu-owned-dram/kernel.macho.adt` con hash **1546e5b6…**, idéntico al fijado en `prepare_ramdisk_root_adt.py`. Ningún valor de hardware se inventó ni cambió.

`tools/build_ufs_root_candidate.sh` completó prelink, comprobación de bytes ejecutables Apple intactos, PAN/AES, auditoría de alias y relleno local de las dos políticas del propietario. Candidato **artifacts/xnu-ufs-root-c3**, kernel **868fb569bc3b0817e65f505e83e42756b5649bee5f4e27df8c0e1621a0027cc4**. ADT **03282a66…** y trust cache **7416ca4f…** idénticos byte a byte a c2. Personalidad y nuevo mensaje de diagnóstico presentes en el kernel final.

Instalado mediante `tools/update_ufs_root.py` con preimagen c2 y verificación en RAM y relectura de ESP. Registro: **artifacts/xnu-ufs-root-c3/deploy-20261026T225401Z/record.json**. Único archivo sustituido: kernel; semilla 100 GiB y menú fe595f21… conservados para aislar el diagnóstico. `adb -s <adb-serial> shell reboot` aceptado. **No se ha observado aún la pantalla ni se confirma ejecución de C3, causa física o montaje Data. Se necesita foto del panic completo.** No se escribió boot ni GPT, Android ni Ubuntu.

### Semilla de 16 GiB y preparación C4

Run seguro de semilla **40414951205** completado: artefacto `artifacts/data-seed16/ci/q2q-xnu-source-33/x910-data-seed`. Descifrado solo en local con **tools/decrypt_x910_data_seed.sh**, que lee IV/hash del JSON, rechaza sobrescrituras y usa temporales en Windows; se verificaron SHA-256, tamaño y cabecera DBRDISK1. Salida **artifacts/data-seed16/x910-data.dbr**, **1212544 bytes**, lógicos **17179869184**; SHA-256 **f0c7c3809196078d3248dbd7ffd2c8a9b3f9f9564d185d06cff3e72e9270702e**; UUID **B3A302CD-24A9-4E93-9F5F-51E9056E2490**. No está instalada.

Preparación del siguiente kernel, commit **85028fc**, run **40415995851**: eliminado `.request`, configurado el UUID anterior y aplicada `ci/x910-native-ram-block-size.py` a la copia de `SparseDisk.h` (límite 16 GiB; tabla máxima 32 MiB). Mantiene el diagnóstico y la espera de 30 s. **CI lanzado; compilación y prueba física C4 pendientes**. Antes de instalar C4, leer el resultado físico C3: si difiere de etapa 4/razón 9, revisar la causa real; si se instala C4, habrá que sustituir también la semilla de ESP con preimagen/verificación 64fe3592… → f0c7c380… y usar como preimagen del kernel el registro C3 anterior. Si C4 alcanza etapa 7 y el hash sigue avanzando al expirar 30 s, ajustar la espera de forma acotada antes de concluir fallo de memoria. No se ha declarado éxito en hardware.

### Restauración de UEFI v27 antes de probar C3

El propietario aclara que había sustituido `boot` para usar la tablet y autoriza explícitamente volver a flashear la UEFI; deja la tablet en TWRP. Por tanto el reinicio anterior **no acredita ejecución de UEFI ni de C3**. Boot actual leído: **d94fd612…**, idéntico byte a byte al backup ya existente `backups/sm-x910-boot-before-uefi-20261022T181202Z/boot-before.img`; registrado sin duplicar el backup. TWRP 3.7.1_12-0, firmware X910XXS5CYG1, batería 77 %.

Reinstalada **UEFI v27 358e8a7224ad1c5fa9c20d796455c981a6ad22e8235cbbe3194a963f016d99ab** mediante `tools/flash_from_twrp.py`, destino exclusivo `/dev/block/by-name/boot` → `/dev/block/sda21`, 100663296 bytes. Hash del candidato local, transferencia a RAM y relectura completa de boot correctos. Registro: **artifacts/flashes/sm-x910-20261026T225629Z/record.json**. ESP comprobada en solo lectura: kernel C3 868fb569…, semilla anterior 64fe3592… y menú fe595f21… correctos. Reinicio solicitado después de desmontar ESP. **Resultado visible de C3 pendiente de foto del propietario**; no se confirma montaje Data. No se escribió GPT, Android userdata ni Ubuntu.

### Resultado C3: rechazo de ramPackedLayout confirmado físicamente

Foto del propietario `codex-clipboard-490d8d98-f926-4ff5-a8c7-1c6ceb60fe0a.png`: `start stage=4 reason=9`, `packed=12e080 logical=1900000000`, `physbase=8c007c000 physsize=100000000 table=0 hash=0`, `ram ready=0` y únicamente medios de OS/SystemOS. C3 ejecuta en la tablet. PackedRAMDisk se encuentra y supera el rango físico; falla `ramPackedLayout` **antes de reservar la tabla o calcular el hash**. La semilla declara 100 GiB, por encima del límite de 2 GiB de la fuente fijada, tal como reprodujo la prueba de host. No es un fallo observado de IOMallocZero ni un simple retraso de publicación. No se ha montado Data.

El propietario devuelve la tablet a TWRP mientras se prepara C4 con el límite de fuente de 16 GiB y su semilla nueva. CI C4 aún en curso al recibir la foto.

### 27 de octubre: C4 con Data de 16 GiB instalado

CI **40415995851** completado correctamente, artefacto `artifacts/xnu-macos/ufs-rootC4/q2q-xnu-source-34`; el log confirma el parche del máximo lógico de 16 GiB. Prueba adicional con la **semilla real** y el mismo `SparseDisk.h` adaptado: `ramPackedLayout` y `ramSparseImport` pasan, tabla **33554432 bytes**, páginas residentes **1212416 bytes**; resultado `artifacts/native-ram-block-diagnostic/size16/seed-import.txt`. Es verificación de host, no montaje APFS físico.

Candidato **artifacts/xnu-ufs-root-c4**, kernel **404ea07f5c6cb0c86ee6fdcc5c81148d60eba6043aae00001508386749ce4201**. Preparación con el flujo habitual: prelink Apple intacto, PAN/AES, alias idénticos y políticas rellenadas localmente. ADT **03282a66…** y trust cache **7416ca4f…**, sin cambios respecto de C3. UUID Data compilado **B3A302CD-24A9-4E93-9F5F-51E9056E2490**.

`tools/update_ufs_root.py` admite ahora sustitución conjunta del kernel y semilla con `--data-seed`, `--data-seed-report` y `--previous-data-seed-sha256`: verifica hash/tamaño/cabecera del artefacto, límite lógico de 16 GiB, presencia del UUID nuevo en el kernel y preimagen de la semilla en ESP, además de las comprobaciones anteriores de GPT/kernel/ADT/trustcache. Prueba negativa: C3 + semilla nueva rechazados por UUID **antes de cualquier acceso ADB**.

TWRP detectado y boot **358e8a72…** (UEFI v27) comprobado antes del despliegue. Instalación completada: **solo kernel C3 → C4 y semilla 64fe3592… → f0c7c380…**, con hashes en RAM y relectura de ESP correctos. El registro `artifacts/xnu-ufs-root-c4/deploy-*/record.json` incluye hash y UUID de Data; el menú sigue siendo fe595f21… y la primera entrada sigue siendo UFS root + SystemOS + Data. Reinicio enviado por ADB. **Resultado físico C4 pendiente de foto; todavía no se confirma que NativeRamBlock publique el disco ni que Data monte.** Si aparece etapa 7 sin razón de error y hash parcial, investigar el tiempo del SHA-256 antes de atribuirlo a memoria. No se escribió boot, GPT, Android userdata ni Ubuntu en este despliegue.

### Resultado C4: NativeRamBlock publicado; segundo límite de 2 GiB

Foto `artifacts/native-ram-block-diagnostic/c4-hardware.png`: **`offline scratch Data mount failed: 22 @kern_exec.c:7487`**. El código del CI usa el parche de **UniXNU 0597c81b…**, mientras que la copia de consulta `sources/UniXNU` está en **82dd277f…**: esta última ya tiene un límite mayor en el montaje, pero no es la fuente del kernel. Inspeccionado el parche exacto con `git show 0597c81b…:patches/xnu/offline-owner-systemos-mount.patch`.

La función `native_owner_data_prepare` comienza con error EINVAL (22), llama primero a `native_ram_block_volume_seed` y luego rechaza `size > 0x80000000` en la rama del proveedor tipado. Si la búsqueda fallase devolvería ENOENT (2) o el panic detallado de espera, no este error 22. La semilla autenticada por su artefacto tiene 16 GiB. Por tanto C4 **sí ha completado start/importación/hash/publicación de NativeRamBlock y el descubrimiento del UUID APFS Data**, y la preparación se detiene en este segundo límite antes de llamar a mount. **Data todavía no está montado**. No se acredita aún persistencia correcta: el proveedor puede conservar el disco volátil si el almacén rehúsa.

C5: commit **32de727**, run **40417491987**. `ci/x910-owner-data-size.py` modifica solo la copia del parche fijado: acepta hasta 16 GiB en la rama NativeRamBlock y mantiene los 2 GiB/rango de la rama densa mdev. Añade `X910 DATA MOUNT` con error, etapa, readonly, dispositivo, tamaño de semilla y ruta si el siguiente paso falla. Etapas del montaje: 0 búsqueda/guardas, 1 identidad lista, 2 llamada mount, 3 consulta/comprobación del montaje, 4 montaje validado. Prueba local: exactamente una guarda tipada de 16 GiB y una densa de 2 GiB, formato del parche válido (`git apply --numstat`). CI y hardware C5 pendientes; tablet detectada de nuevo en TWRP al recibir la foto.

El primer run C5 **40417491987 falló en la aplicación de parches**, sin producir candidato: el parche posterior `zzz-boot-progress.patch` conserva la antigua línea de panic como contexto aunque BOOT_PROGRESS esté desactivado. Commit **ed42f22** actualiza exclusivamente ese contexto en la copia del parche; run vigente **40417643092**. Validada en host la cadena completa de los **4 parches que afectan a kern_exec.c**, en orden sobre el archivo XNU original d8b80295…: todos aplican y el resultado conserva la guarda tipada de 16 GiB y el diagnóstico nuevo. Evidencia: `artifacts/native-ram-block-diagnostic/c5-patch-chain/result.txt`. En Windows se normalizaron a LF las copias de prueba para reproducir la escritura del runner macOS. CI vigente y hardware C5 pendientes.

Comprobación adicional de persistencia C4 en TWRP, **solo lectura**: del código NativeUfs fijado 04b748e6… se obtiene una ventana de 4194433 bloques, primer LBA **245448319**, dentro de ipadosroot y separada de la imagen raíz y de log/export. GPT primaria verificada antes de leer una única cabecera de 4096 bytes. Se encuentra **SHNGDATA v1, pages=4194304, generation=1, CRC válido**. Su SHA-256 de identidad de semilla **c2e94b3659c22f46937234dc86e6a1a28500fd1f9e9cffedd276eeb758c8136a** coincide con el cálculo local sobre los **16 GiB lógicos completos**, incluidos los huecos cero. Registro: `artifacts/native-ram-block-diagnostic/c4-store-header.json`. Acredita inicialización del almacén e identidad de semilla en hardware; no acredita aún montaje Data ni reanudación/escrituras del filesystem.

### C5 instalado; montaje Data pendiente de observación

Run **40417643092** completado correctamente, artefacto `artifacts/xnu-macos/ufs-rootC5/q2q-xnu-source-36`, commit **ed42f22**. Log confirma la guarda tipada de 16 GiB y el diagnóstico. Candidato **artifacts/xnu-ufs-root-c5**, kernel **a547285bb653617a737f7332bb1a6848771a790924f9e68ea2b9bdb9aaadc3f5**; prelink original Apple intacto, PAN/AES, auditoría de alias idéntica y dos políticas del propietario rellenadas localmente. Mensaje `X910 DATA MOUNT` y UUID Data B3A302CD… presentes en el kernel final.

Boot leído antes de instalar: **358e8a72…**, UEFI v27 conservada. `tools/update_ufs_root.py` reemplazó **solo kernel C4 → C5**, con preimagen, hash en RAM y relectura de ESP; para actualizaciones sin cambio de semilla comprueba ahora también el hash de la semilla guardado en el registro anterior. Semilla **f0c7c380…** verificada en la ESP; ADT **03282a66…** y trust cache **7416ca4f…** idénticos byte a byte a C4. Registro `artifacts/xnu-ufs-root-c5/deploy-*/record.json`. Reinicio enviado por ADB. Primera entrada del menú sin cambios. **Pendiente de foto del resultado C5; no se confirma montaje Data.** No se escribió boot, GPT, Android userdata ni Ubuntu durante este despliegue.

### Resultado C5: Data montado; primer fallo posterior en userland

Foto conservada en **artifacts/native-ram-block-diagnostic/c5-hardware.png**: **`watchdogd[129] exited -- exit reason namespace 2 subcode 0x5 description: none`**. El kernel original solo llega a ejecutar launchd y sus procesos después de que `native_owner_data_prepare` retorne sin error; esta función verifica montaje APFS, dispositivo esperado y ausencia de MNT_RDONLY. Por tanto **C5 confirma en hardware el montaje Data de 16 GiB en /private/var, de lectura/escritura**, junto con la raíz OS autorizada y la unión SystemOS. NativeRamBlock y el montaje Data ya superan el objetivo de la etapa C. No acredita SpringBoard ni soporte de pantalla/táctil.

La foto muestra `free=0x6726` páginas (aproximadamente 103 MiB con páginas de 4 KiB), con la ventana de 4 GiB actual. Registrar presión de memoria para la siguiente fase; esto por sí solo no explica la trampa SIGTRAP. No se ha cambiado la ventana de RAM en C6.

Los encabezados XNU fijados d8b80295… (`bsd/sys/reason.h`, `bsd/sys/signal.h`) definen OS_REASON_SIGNAL=2 y SIGTRAP=5. `kern_exit.c` conserva el panic por salida del proceso crítico; la foto no incluye causa de la trampa ni PC. Sheng aporta un diagnóstico de breakpoint/critical-exit (BootFaultProbe.c) y una política temporal de launchd para watchdogd cuando no existe backend; **todavía no se ha atribuido la trampa a ese backend ni deshabilitado el daemon**. Siguiente paso: capturar el contexto real antes de decidir la corrección. Tablet de nuevo detectada en TWRP al recibir la foto.

### Preparación C6: contexto de la trampa de watchdogd

Commit **14e5803**, run **40419833210**. `ci/x910-user-fault.patch` añade únicamente instrumentación al kernel fuente, sin habilitar el conjunto BOOT_PROGRESS ni declarar hardware virtual. Deriva de **BootFaultProbe.c, sheng d92e7996b9d407a83b8db486b7f633c651d8683c (MIT)**, más reciente que el builder fijado; copia solo captura de excepción y descripción de salida crítica, excluyendo el escaneo de heap y el formateador de salidas ordinarias. Nombres propios `x910_fault_*` para evitar colisiones.

Captura un anillo de ocho contextos EL0 (PC/LR/SP/FP/ESR/FAR/slide/registros) antes de entregar breakpoint/abort; sin asignaciones ni lecturas de memoria de usuario en la trampa. En la salida crítica original, antes de coredump/sync, añade al prefijo del panic la instrucción, hasta tres marcos, cadena x0 y primer ejecutable de dyld si es el mismo proceso. El panic y el daemon originales se conservan. `tools/generate_x910_user_fault_patch.py` genera y comprueba la aplicación sobre la cadena C5 exacta.

Prueba de host sobre el cuerpo real derivado, basada en el test sheng: snapshot inmutable, correlación PID, lecturas fallidas, anillo, truncado con guardas y ausencia de lecturas de usuario en la captura; **ASan/UBSan pasan**. Ruta `artifacts/native-ram-block-diagnostic/c6-patch-chain/host-test.txt`. En Linux se excluyó únicamente el aviso de formato por uint64_t=unsigned long, frente a unsigned long long en Darwin; el runner compila la ABI real. CI C6 y prueba física pendientes.

Primer CI C6 **40419833210** falló en compilación de la integración: incluir el diagnóstico al final de `kern_exec.c` mezcla la declaración BSD histórica `get_user_regs(struct savearea *)` con la ARM64 real y carece de `kern/misc_protos.h` privado. No produjo candidato ni se instaló. Commit **29a60b9**, run vigente **40420495978**, traslada la misma captura a la unidad **osfmk/arm64/sleh.c**, que ya usa las cabeceras privadas ARM64; la llamada de salida crítica permanece en BSD mediante prototipo explícito. Patch completo aplicado/comprobado de nuevo en host. La copia del cuerpo conserva las pruebas ASan/UBSan anteriores. C5 y Data siguen siendo el estado probado.

Referencia posterior a la foto: `sources/UniXNU/scripts/check-watchdogd-branches.py` cualifica el watchdogd original SHA ded4c688… y reproduce con APIs sustituidas el BRK 0x10000ab0c en la rama física sin IOWatchdog. Es solo una predicción de referencia para comparar con PC/instrucción de C6; no se ha ejecutado esa prueba aquí ni se ha probado aún que la tablet tome esa rama. No se ha activado `vmm-present`, deshabilitado watchdogd ni alterado ejecutables Apple.

Segundo CI C6 **40420495978**: la captura **compila y enlaza en el kernel bootstrap**, pero la segunda pasada falla al reaplicar los parches sobre `bsd_init.c`. Causa: el bucle de retirada de parches tardíos conoce `zzz`/`zzy`, pero no el nuevo `zzzz-x910-user-fault.patch`, que impide retirar correctamente el observador precedente. Se añade el nuevo parche al principio del orden inverso. Prueba en host de las dos pasadas sobre **11 parches relevantes** y archivos kern_exec/kern_exit/bsd_init/sleh: retirada C6 → zzz → zzy y reaplicación ordenada pasan; evidencia `artifacts/native-ram-block-diagnostic/c6-patch-chain/second-pass-test.txt`. No se instaló ninguno de los runs fallidos.

CI C6 vigente: **40421416492**, commit **63bc379**. Estado físico conservado hasta instalarlo: **C5 a547285b… / Data de 16 GiB f0c7c380… / UEFI v27 358e8a72…**; montaje Data confirmado y fallo SIGTRAP de watchdogd pendiente de causa. Los registros de un candidato nuevo no heredan ya las marcas de observación física del anterior.

### C6 instalado: traza de watchdogd pendiente

Run **40421416492** completado correctamente en ambas pasadas; artefacto `artifacts/xnu-macos/ufs-rootC6/q2q-xnu-source-39`. Candidato **artifacts/xnu-ufs-root-c6**, kernel **b1c3ac531b12c9503d4f8d8556ccfedcd4c9d672b98b967edcab4c26c6f7bed0**. Preparación local completada con originales Apple intactos, PAN/AES, alias idénticos y las dos políticas del propietario. Las tres funciones `x910_fault_user_breakpoint/_user_abort/_critical_exit`, el formato EL0 y el UUID Data correcto están presentes en el kernel final.

Boot leído **358e8a72…** antes de instalar; tablet en TWRP. Solo se sustituyó kernel C5 → C6 con preimagen, hash en RAM y relectura completa del archivo ESP correctos; semilla **f0c7c380…** comprobada, ADT **03282a66…** y trust cache **7416ca4f…** idénticos byte a byte a C5. Registro `artifacts/xnu-ufs-root-c6/deploy-*/record.json`. Reinicio enviado por ADB; primera opción del menú sin cambios. **Resultado C6 pendiente de foto**, especialmente PC/LR/ESR/INSN/frames/x0str/image0 o el mensaje de registro ausente. No se ha probado aún la causa de SIGTRAP, ni modificado watchdogd o su política de lanzamiento. Último hito físico confirmado: Data montado en C5. No se escribió boot, GPT, Android userdata ni Ubuntu en este despliegue.

### Resultado C6: BRK capturado y presión de memoria extrema

Foto **artifacts/native-ram-block-diagnostic/c6-hardware.png**: `watchdogd[159]`, **PC=0x100ce2b0c, LR igual, ESR=0xf2000001, INSN=0xd4200020, err=0**. Captura e instrucción leída en hardware; tres marcos visibles, primer retorno **0x100cde830**, `x0str err=14`. `image0` corresponde a **IOKit.framework** (primera imagen de la lista dyld, no el ejecutable principal), por lo que su base no debe usarse como slide de watchdogd. Slide de caché mostrado **0x6bdc000**.

Comparación con la referencia sheng: al restar al PC el BRK cualificado 0x10000ab0c se obtiene un **slide inferido 0xcd8000**; el primer retorno queda **0x100006830**, compatible con la ruta de conexión IOWatchdog descrita en sus pruebas. Es una correlación con la referencia: todavía no se dispone aquí del hash/binario extraído de watchdogd ni de un mensaje explícito de servicio ausente. No se declara prueba definitiva de esa causa.

Memoria: **free=0x13b = 315 páginas = 1290240 bytes (1,23 MiB)** al llegar al panic. Es necesario comprobar más RAM antes de seguir atribuyendo fallos a servicios. En TWRP se recuperó de la ESP el informe EFI histórico `kernel-preflight-v2.txt`, guardado en `artifacts/native-ram-block-diagnostic/uefi-memory-report.txt`: mayor región EfiConventionalMemory **0x9ff400000 / 0x1e74a0000 bytes (7,61 GiB)**; la región donde cabían 4 GiB tiene 4,5 GiB. Una petición de 8 GiB no cabe en ninguna región de ese informe; se eligen **6 GiB** con margen. El mapa es histórico: DarwinBoot debe volver a comprobar y reservar la ventana real en cada arranque. Análisis: `artifacts/native-ram-block-diagnostic/c6-analysis.json`.

### C6 con ventana de 6 GiB instalado; prueba pendiente

Variante **artifacts/xnu-ufs-root-c6-6g**: kernel C6 **b1c3ac53…**, trust cache y políticas idénticos. Cambia exclusivamente `/chosen/darwinboot-memory-size`, **0x100000000 → 0x180000000**, verificado decodificando/comparando ambos ADT y normalizando solo esa propiedad. ADT nuevo **ded2a31dbf6d2c9227ef8954f805bbc764cdfb0c103a958f255d913ace5d87d6**; registro de preparación `memory-experiment.json`. Semilla y volumen persistente sin cambios.

Boot v27 **358e8a72…** comprobado antes de instalar. Desplegador verificó preimagen C6, semilla de ESP y nuevo hash tras escritura: **único archivo escrito, ADT**. Registro `artifacts/xnu-ufs-root-c6-6g/deploy-*/record.json`. Reinicio solicitado por ADB; usar la primera entrada. **Pendiente de foto que confirme reserva/arranque con 6 GiB y nuevo estado de memoria/fallo**. Si el cargador informa NO WINDOW, conservar el error visible y volver a TWRP para ajustar la petición; no se ha confirmado aún disponibilidad actual de esa ventana. No se escribió boot, GPT, Android userdata ni Ubuntu.

### Resultado C6 / 6 GiB: RAM confirmada, mismo BRK con 2 GiB libres

Foto **artifacts/native-ram-block-diagnostic/c6-6g-hardware.png**: `pages=0x171646`, **free=0x817d4 = 530388 páginas = 2172469248 bytes (2,02 GiB)**. La reserva/arranque XNU con ventana de **6 GiB queda confirmada físicamente**. Se conserva OS/SystemOS/Data montados. `watchdogd[133]` vuelve a detenerse con **PC=0x100f1fb0c, INSN=0xd4200020, ESR=0xf2000001**. Slide inferido respecto al mismo PC de referencia: **0xf15000**; primer retorno normalizado otra vez **0x100006830**. Por tanto la trampa persiste con memoria abundante; la presión extrema anterior no basta para explicar este fallo. `hardware-result.json` en `artifacts/native-ram-block-diagnostic/c7-patch-chain/` contiene los valores.

### Preparación C7: política temporal explícita de watchdogd

Commit **193f6b7**, run **40424167262**. Se sigue la estrategia de bring-up de sheng para aislar la ausencia de backend watchdog: `ci/x910-watchdog-policy.patch`, derivado del **BootWatchdogPolicy.c MIT de sheng d92e7996…**, compila la escritura de una política estándar launchd en el kernel fuente, después de montar Data y antes de ejecutar launchd. C7 no implementa el hardware watchdog ni declara un IOWatchdog ficticio. Es un experimento para continuar hacia el siguiente servicio; la correlación PC/retorno apunta a la ruta de conexión de referencia, sin mensaje textual de servicio ausente.

Activación explícita **sheng-disable-watchdogd=1** en la primera entrada: escribe `com.apple.watchdogd=true` en `/private/var/db/com.apple.xpc.launchd/disabled.plist` y el marcador estándar `disabled.migrated`. Esto modifica solamente la política mutable Data; los binarios y plists Apple en OS/SystemOS siguen intactos. La política persiste en Data: se añadió a la rutina derivada el tratamiento explícito de **sheng-disable-watchdogd=0**, que escribe un override vacío para restaurar el comportamiento original; quitar simplemente el argumento no borra un override ya persistido. El código conserva las opciones upstream, pero el menú X910 solo activa watchdogd, sin lite, jobs adicionales ni reset de Setup/Data.

`tools/generate_x910_watchdog_policy_patch.py` reproduce la derivación; se usa la unidad BSD para las APIs de fichero y se prefijan los identificadores para evitar colisiones. El orden de retirada del constructor incluye C7 → C6 → zzz → zzy. Pruebas: **dos ciclos completos** de retirada/reaplicación pasan; pruebas del cuerpo derivado con syscalls sustituidas cubren contenido, modos/propietario, escrituras parciales y fallos, límites de scratch y restauración con valor 0. Ejecución normal y ASan/UBSan pasan. Un primer arranque del binario ASan produjo segfault sin diagnóstico; la ejecución posterior con log de inicialización completó todas las aserciones. Evidencias en `artifacts/native-ram-block-diagnostic/c7-patch-chain/`. CI y prueba física pendientes. Tablet detectada en TWRP; no se ha cambiado todavía su kernel ni su política Data para C7.

### 27 de octubre: vuelta desde boot Ubuntu, sin backup; C7 instalado

El propietario pide continuar, avisa de que volvió a usar el boot de Ubuntu y solicita **no hacer backup**. TWRP confirmado; preimagen de boot leída **d94fd612…**, firmware X910XXS5CYG1, destino `/dev/block/by-name/boot` → sda21, 100663296 bytes. `tools/flash_from_twrp.py` añade la acción explícita `register-without-backup`: registra SHA de preimagen y renuncia del propietario, mantiene identidad/tamaño/firmware y doble comprobación del hash antes de escribir; los modos con backup conservan sus guardas. **No se creó ni copió ningún backup**.

UEFI v27 **358e8a7224ad1c5fa9c20d796455c981a6ad22e8235cbbe3194a963f016d99ab** reinstalada y relectura completa correcta. Registro **artifacts/flashes/sm-x910-20261027T140045Z/record.json** (`backup=null`, `backup_created=false`, `backup_waived_by_owner=true`). Solo boot escrito en esa operación autorizada; no Android userdata ni Ubuntu root.

CI C7 **40424167262** completado correctamente, commit **193f6b7**, artefacto `artifacts/xnu-macos/ufs-rootC7/q2q-xnu-source-40`. Tras reiniciar WSL faltaba el bind de `/mnt/x910-ipados`: comprobado que el origen Windows contenía el proyecto y el alias no estaba montado, se restableció el bind sin borrar datos. Preparación usando TMPDIR Windows completada: originales Apple intactos, PAN/AES, alias idénticos, dos políticas del propietario locales.

Candidato **artifacts/xnu-ufs-root-c7**, kernel **336635aa1fac317cdaf9e4a7bfb77e837668c2f67f62bb3029dbbbc72308d89d**. Función de política X910, diagnóstico de errores, captura C6 y UUID Data comprobados en el kernel final. ADT **ded2a31d…** (6 GiB) y trust cache **7416ca4f…** idénticos byte a byte a C6/6G. Desplegador verificó kernel/ADT/trustcache/semilla previos y relectura tras instalar; **solo kernel** sustituido en la ESP.

Menú sustituido con preimagen conocida **fe595f21… → 9b00bbec00dd9609796cfde2ef856174cd4603f5a77b87b4b182599681c7003f**, transferencia y relectura correctas. Comparación TOML: único cambio, `sheng-disable-watchdogd=1` añadido a los argumentos de la primera entrada. Copia local anterior `config/x910-ufs-root-before-c7.toml`. Semilla **f0c7c380…** y Data persistente conservados; la política mutable la escribirá C7 al arrancar, no el instalador.

Registro **artifacts/xnu-ufs-root-c7/deploy-*/record.json**; reinicio enviado por ADB. **Resultado físico C7 pendiente**: no se afirma todavía que launchd haya aceptado el override ni que se haya superado watchdogd. Seleccionar la primera entrada y observar el siguiente resultado. Últimos hitos físicos: Data lectura/escritura y 6 GiB, mismo BRK con 2,02 GiB libres. El sistema sigue sin GPU/pantalla/táctil nativos ni SpringBoard confirmado. Para restaurar watchdogd tras un override persistido, usar explícitamente `sheng-disable-watchdogd=0` con C7 o posterior que contenga la rutina; eliminar solo el argumento no borra la política Data.

### Resultado C7: barras y menú retenidos, avance de userland desconocido

Foto **artifacts/native-ram-block-diagnostic/c7-hardware.png**: menú retenido, bandas verde/azul/magenta y texto de entrega del cargador, sin panic visible. El propietario indica que permanece así. **Esto no acredita que launchd haya aceptado la política ni que SpringBoard esté ejecutándose**. No se interpreta la imagen estática como éxito de userland o bloqueo localizado. Se solicita TWRP y el propietario lo deja disponible.

Lectura del almacén Data existente, sin escrituras: SHNGDATA/CRC/identidad de semilla comprobados, bitmap con **54433 páginas presentes**, escaneadas todas (aprox. 212,6 MiB) en lecturas acotadas dentro de ipadosroot. No se encuentra la secuencia XML exacta `<key>com.apple.watchdogd</key><true/>`; tampoco existe en la semilla base. Registro **artifacts/native-ram-block-diagnostic/c7-overlay-scan.json**. Esta búsqueda de bytes no es extracción del archivo APFS y no excluye reescritura/conversión por userland: **no prueba que la política fallara ni que se ejecutara**. La llamada real a `x910_boot_watchdog_policy` está comprobada en el kernel C7 a **0xfffffff00bcbef10**, dentro de load_init_program; evidencia `c7-init-disasm.txt`. Argumentos C7 de 209 bytes y C8 de 232, dentro del buffer de 1024 de DarwinBoot.

### Preparación C8: informe temporal del estado real

Commit **e4b7f4e**, run **40530475511**. `ci/X910UserlandProbe.inc` y `ci/x910-userland-probe.patch` añaden observación opt-in, sin habilitar BOOT_PROGRESS completo ni interfaces virtuales. **x910-userland-probe=60** crea un hilo antes de entrar al montaje Data; a los 60 s provoca deliberadamente el panic **X910 USERLAND REPORT**. Lee los indicadores vivos de Data por punteros a sus globals del kernel: etapa, retorno y readonly. Política: **-2 sin entrar, -1 dentro de la rutina, 0 retorno correcto, otros valores error**. Así cubre también un atasco durante selección/restauración/mount o durante la escritura de política, no solo después.

Registra comprobaciones reales de firma/MAC y salidas de procesos, con contadores por nombre para launchd, watchdogd, backboardd, SpringBoard, runningboardd y logd, más los últimos doce eventos. **Una firma aceptada no equivale a interfaz ejecutándose**. El informe muestra también páginas libres y eventos descartados si la captura coincide con otra. El temporizador no está activo sin el argumento; la creación del hilo fallida y la captura ocupada se informan explícitamente.

Pruebas de host del cuerpo real con APIs sustituidas: estado Data vivo, opt-in, deadline, contadores, truncado/anillo, busy y fallo de hilo; **ASan/UBSan pasan** con binario host sin PIE (el arranque ASan PIE de WSL falló sin diagnóstico). También pasan **dos ciclos completos de retirada/reaplicación C8 → C7 → C6 → zzz → zzy**. Evidencia `artifacts/native-ram-block-diagnostic/c8-patch-chain/`. APIs verificadas contra cabeceras XNU d8b80295…; la captura reside en la unidad privada ARM64 y no importa globals opcionales del driver en el enlace bootstrap.

Menú C8 preparado localmente, **no instalado**: hash **97c57ea8f6853cca26d39fade1741e4cdd0da7794bbd53829c382b7182d3ceb2**, añade solo el argumento de prueba de 60 s a la primera entrada C7. Copia anterior `config/x910-ufs-root-before-c8.toml`. **CI C8 en cola en GitHub, aún sin pasos ejecutados al preparar esta nota**. Estado físico instalado conservado: C7 kernel **336635aa…**, ADT 6 GiB **ded2a31d…**, menú ESP **9b00bbec…**, semilla **f0c7c380…**, UEFI v27. C8 no se ha instalado ni probado en hardware.

### C8 instalado; pendiente del informe visible

Run **40530475511**, commit **e4b7f4e**, completado correctamente tras la cola de runners; artefacto `artifacts/xnu-macos/ufs-rootC8/q2q-xnu-source-41`. Candidato **artifacts/xnu-ufs-root-c8**, kernel **d066b6613abe7d681ab10f7a88071e1b958f5cb3a662f982c345368d2cfac254**. Preparación local con originales Apple intactos, PAN/AES, alias idénticos y dos políticas locales del propietario. Formato del informe, cuatro funciones del probe, política C7 y UUID Data comprobados en el kernel final.

Tablet en TWRP; boot leído **358e8a72…**, UEFI v27 conservada. Preimagen C7 verificada, nuevo kernel comprobado en RAM y tras relectura de ESP. ADT **ded2a31d…** y trust cache **7416ca4f…** idénticos a C7; semilla **f0c7c380…** comprobada sin sustituirla. Menú ESP actualizado con preimagen **9b00bbec… → 97c57ea8…**, solo el argumento `x910-userland-probe=60` en la primera entrada. Registro `artifacts/xnu-ufs-root-c8/deploy-*/record.json`; reinicio enviado por ADB.

**Resultado físico C8 pendiente**. Elegir la primera entrada y esperar el informe deliberado; los 60 segundos cuentan desde la entrada a la preparación Data, no desde la pulsación del menú. Permitir unos 90 segundos desde seleccionar; si sigue sin informe, documentar esa ausencia sin declarar éxito. Un panic original anterior al plazo mantiene prioridad y también debe fotografiarse. El informe distingue estado real del montaje, política y comprobaciones/salidas; no equivale a prueba de interfaz gráfica. No se escribió boot, GPT, Android userdata ni Ubuntu durante este despliegue.

### Resultado C8: Data operativo y cinco salidas observadas de SpringBoard

Foto del propietario conservada como **artifacts/native-ram-block-diagnostic/c8-hardware.png**. Informe deliberado de 60 s: **Data stage=4 status=0 readonly=0 policy=0**, **free_pages=0x7cd98**. Firma/MAC: **246 comprobaciones, 0 denegadas**, **143 salidas**, **0 eventos descartados**. launchd: sig_ok=1/exits=1/pid=6; watchdogd: 0/0/0; backboardd: 1/0/56; **SpringBoard: 5/5/138**; runningboardd: 1/0/27; logd: 1/0/25. Las entradas finales del anillo corresponden a xpcproxy y servicios Siri/analytics, por lo que ya no conservan el motivo de las salidas de SpringBoard.

Esto acredita el montaje Data en lectura/escritura y que la rutina de política retornó correctamente; el informe observa comprobaciones aceptadas de SpringBoard y sus cinco salidas, **no una interfaz gráfica funcionando**. Los ceros de watchdogd son coherentes con la política temporal, sin demostrar por sí solos cómo la interpretó launchd. No hay denegaciones de firma/MAC capturadas que justifiquen alterar las verificaciones. El checkpoint de 60 s es intencional y no es la causa de las salidas previas.

### C9: captura inmediata de la primera salida de la interfaz

Commit **be6c5f8**, run **40536068848**. Se amplía el último parche de observación ya existente (mismo orden de aplicación/retirada), incluyendo **X910UIExitProbe.inc** dentro de kern_exit.c antes de proc_prepareexit. Argumento explícito **x910-ui-exit=1**: detiene intencionalmente la primera salida de SpringBoard antes de desmontar su tarea, conserva rv/namespace/código/descripción original y solicita los registros EL0 de C6. Valor 2 permite también backboardd, pero el menú de esta prueba usará 1. Sin argumento o con valores inválidos no se detiene ninguna salida; se conservan intactos los ejecutables Apple y las decisiones originales cuando no está activado.

Pruebas locales: dos ciclos de retirada/reaplicación de los parches C9/C7/C6/zzz/zzy sobre kern_exec/kern_exit/bsd_init/sleh, y ejecución del helper C real con ASan/UBSan: opt-in, filtrado de procesos, ambos modos, motivo ausente, valores de salida y descripción acotada. Evidencia **artifacts/native-ram-block-diagnostic/c9-patch-chain/**; reproducción con **tools/test_x910_ui_exit_probe.py**. La prueba de host sustituye APIs y no acredita ejecución en X910. CI iniciado; candidato aún no instalado al escribir esta nota.

Lectura adicional en TWRP: SHNGDATA validado por cabecera/CRC/identidad de semilla; escaneadas las **54592 páginas presentes** sin escribir bloques ni conservar una imagen Data. Los fragmentos relacionados con excepciones y terminación encontrados contienen principalmente formatos/plantillas; no se atribuye ninguno al cierre observado. Este escaneo no extrae archivos APFS ni garantiza actualidad. Herramienta **tools/scan_x910_ui_diagnostics.py**, resultado **artifacts/native-ram-block-diagnostic/c8-ui-overlay-scan.json** (fragmentos limitados a 30 por patrón). No sustituye la captura C9. Menú local C9 **0b86edab…**, añade únicamente `x910-ui-exit=1`; todavía no instalado.

Para el análisis de direcciones se extraen localmente tres archivos originales de OS con 7-Zip, sin modificarlos ni subirlos: **artifacts/ui-originals/**. SpringBoard **62929b2b…** tiene solo cuatro bytes de __text en 0x100003fa8: un salto al stub de `_SBSystemAppMain`, importado del framework SpringBoard; no debe asumirse que la futura PC pertenezca al ejecutable pequeño. watchdogd **ded4c688e1c2add74acf3e7f9eea5fe2c2c569180ce81492221877944d913a01** coincide exactamente con el hash de referencia sheng. Su desensamblado local confirma BRK en **0x10000ab0c**, precedido por `_os_crash` con el literal **connect_to_kext() unexpectedly failed - unable to lookup watchdog KEXT service**. Esto cualifica ahora el binario exacto, reforzando la correlación de C6; la foto de C6 sigue sin aportar su base de imagen principal ni ese mensaje textual. Desensamblados y cabeceras conservados localmente, sin alterar la política temporal ya instalada.

### C9 instalado: pendiente de la primera salida de SpringBoard

Run **40536068848**, commit **be6c5f8**, completado correctamente; artefacto **artifacts/xnu-macos/ufs-rootC9/q2q-xnu-source-42**. Preparación final correcta: políticas del propietario rellenas, originales Apple conservados y alias de almacenamiento comprobados. Candidato **artifacts/xnu-ufs-root-c9**, kernel **6eab7115b78cf11ef097e868fcacede4629b432e4c20cf3092a2a0054791f65d**. Cadenas opt-in/informe, funciones de observación/captura y UUID Data comprobados. ADT **ded2a31d…** y trust cache **7416ca4f…** idénticos byte a byte a C8.

Tablet en TWRP, boot v27 leído **358e8a72…**. Desplegador verificó preimagen de kernel/ADT/trust cache/semilla y releyó el kernel nuevo: solo kernel sustituido en la ESP. Menú instalado con preimagen **97c57ea8… → 0b86edabf20759cf490370aa3d2d940326da899d03b68eacded4df48bef5c7d8**, transferencia/relectura correctas; único cambio `x910-ui-exit=1` en la primera entrada. **Semilla/Data existentes conservados; no se escribió boot, GPT, Android userdata ni Ubuntu.** Registro **artifacts/xnu-ufs-root-c9/deploy-20261027T160911Z/record.json**. El actualizador elimina también `hardware_report` heredado para no atribuir una observación C8 al nuevo candidato.

Comando `adb -s <adb-serial> shell reboot` enviado; terminó con código 1 y el dispositivo desapareció inmediatamente de `adb devices`. Compatible con desconexión durante el reinicio, **sin confirmación visual del arranque**. Elegir la primera opción. Se espera **X910 UI EXIT (intentional checkpoint)** al primer cierre de SpringBoard, con rv/ns/code/reason y registro EL0 si existe; si no ocurre, permanece la alternativa de informe a 60 s, o el panic original anterior. Hace falta la nueva foto para identificar el fallo; no se afirma todavía una corrección de SpringBoard ni iPadOS usable.

### Resultado C9: SpringBoard no encuentra el CADisplay principal

Foto **artifacts/native-ram-block-diagnostic/c9-hardware.png**. Checkpoint en **SpringBoard[27] rv=5 ns=2 code=5 self=27**; descripción OSReason ausente, pero la captura del argumento x0 funciona (**x0str err=0**) y muestra **failed to find the main CADisplay**. Instrucción **0xd4200000**, ESR **0xf2000000**. Se trata de una trampa real de SpringBoard al no encontrar su pantalla principal; no acredita un problema de firma o táctil. La corrección siguiente se dirige a publicar una pantalla con un backend real.

### C10 en preparación: framebuffer GOP con la familia Apple original

Referencia local **artifacts/xnu-display-reference**: C9 fuente preenlazado con **com.apple.iokit.IOMobileGraphicsFamily** y sus dependencias; mismo kernelcache original **f18b4df8…**, slide **-0x1000000**, familia original __TEXT_EXEC **2e044ee68c1650397e1435234ca6459206262e4c7ed709cb7131c6f664f9bd9b**, idéntica a la cualificada por sheng. Ningún ejecutable Apple se modifica ni se publica en el repositorio CI.

**tools/prepare_x910_display_abi.py** ejecuta las comprobaciones estáticas de sheng: extensión exacta de 358 slots, nueve hojas abstractas, cadena de constructores, getters IOSurface, contrato de finalización y emisor de refresco. Genera un header propio opaco y JSON de direcciones/slots para compilar en CI sin imágenes Apple. No importa las antiguas acreditaciones de ejecución QEMU de sheng: **runtime_qualified_on_x910=false**.

Driver **UniXNU/NativeMobileDisplay c031d882b9721d943383d11f66dc4748252ce929**, fijado explícitamente porque el árbol CI base apunta a una revisión anterior. Integración derivada de **UniXNU-sheng d92e7996…/package/LegacyDisplayProbe.cpp**: se retiran las llamadas/externs específicos de táctil, HID, keystore, CPU/GPU power de Xiaomi; también se retira la interposición diagnóstica de vptr de los clientes Apple. Se conserva la publicación normal de la familia original sobre un recurso GOP real y la copia CPU de superficies completadas. GPU Adreno sigue desactivada; ningún controlador de panel o alimentación Samsung se improvisa.

Commit **d9fe131**, CI **40542103887**. Constructor **ci/build-x910-display-ci.py** compila con -Werror, comprueba los slots heredados y propios frente a la auditoría local, y difiere solo los inicializadores del código propio hasta cargar la familia original. Config **XNU_NATIVE_LEGACY_DISPLAY=y**. Pruebas de host del núcleo de validación/copia del driver (**Test/request-state.c**) pasan con ASan/UBSan y clang++; evidencias en **artifacts/native-ram-block-diagnostic/c10-display/**. Compilación y hardware pendientes al escribir esta nota; C9 sigue instalado.

Primer CI C10 **40542103887**: compilación -Werror y comprobaciones de slots/imports pasan. Falla posteriormente `llvm-objcopy --globalize-symbol`, operación no soportada para Mach-O en LLVM18. No se instala. Corrección **8dc6938**, run **40543271892**: retirada de __mod_init_func con objcopy y cambio del único bit N_EXT del inicializador propio, igual que el constructor PMGR existente. Prueba sobre **el objeto real descargado del CI** conserva __text y el original de entrada; rechaza un nombre de inicializador incorrecto. Evidencia **c10-display/late-init-test.json**, reproducción **tools/test_x910_display_object.py**. Segunda compilación en curso.

Menú C10 preparado localmente (**cc874e85…**, 491 bytes de argumentos, dentro del ABI boot_args de 1024): activa carga de la familia, registro GOP fase 4, escala UI 2, PM lógico, validación/copia CPU y refresco de temporizador 60 Hz. **No se anuncia sincronización física vblank ni potencia de panel**. `x910-userland-probe=0` desactiva el checkpoint intencional de 60 s para no tapar una posible interfaz; `x910-ui-exit=1` conserva la captura si SpringBoard vuelve a salir. ADT, trust cache y Data deben conservarse. Menú aún no instalado.

### 28 de octubre: corrección del enlace C10 sin BootProgress

Segundo intento **40543271892** falla al enlace final: ambos drivers compilan y la cualificación de slots/imports pasa, pero las cuatro referencias débiles a **boot_progress_prepare_scanout/cancel_scanout/pulse_anchor/stage** quedan sin resolver en el enlace estático del kernel, con BootProgress desactivado. No se instala. Se descarga evidencia a **artifacts/xnu-macos/ufs-rootC10-failed2/q2q-xnu-source-44**.

Commit **a31905d**, CI **40604663425**: el generador de integración retira esas llamadas opcionales y sus reportes no utilizados. La preparación de copia comprueba contexto de interrupción e interrupciones habilitadas; no inventa un servicio BootProgress ni un acuse de finalización. Se conserva la validación real de superficies, copia a GOP, barrera y retirada original del swap. La regeneración y auditoría estática pasan. Tablet reconectada por el propietario: TWRP 3.7.1_12-0, boot v27 SHA **358e8a72…**, batería 50 %. Último kernel físico instalado sigue siendo C9. Tercer intento C10 en curso, sin escrituras a la tablet.

El tercer intento se detuvo en compilación por `++` sobre un contador volatile, rechazado por C++23 con -Werror. **5833168**, CI **40605617342**, lo expresa como carga/suma/escritura, igual que los otros contadores upstream. El cuerpo real de la preparación de copia pasa compilación C++23 y ASan/UBSan en host, incluyendo los tres contextos normal/IRQ/interrupciones deshabilitadas y el contador. Herramienta **tools/test_x910_display_prepare.py**, evidencia **c10-display/prepare-test.txt**. No se instaló ninguno de los candidatos fallidos.

### C10 instalado: primer controlador gráfico; resultado físico pendiente

CI **40605617342 / 5833168** completado correctamente, ambas pasadas de XNU; drivers e integración compilados sin errores. Artefacto **artifacts/xnu-macos/ufs-rootC10/q2q-xnu-source-46**. Preparación con **X910_DISPLAY=1**, preenlace original de la familia y dependencias, políticas locales rellenas y auditorías de almacenamiento correctas. Candidato **artifacts/xnu-ufs-root-c10**, kernel **cff9ffc72a93a9b43e64f183d5646303e06161a135ced4a3fea2979a3b581457**. **tools/audit_x910_display_candidate.py** comprueba **193 alias**, 358 entradas virtuales, funciones de ciclo de vida, las dos políticas y todos los hashes de ejecutables originales en el kernel final; resultado **display-bindings-recheck.json**. ADT 6 GiB **ded2a31d…** y trust cache **7416ca4f…** idénticos byte a byte a C9.

Prueba **tools/test_x910_display_qemu.py** con ese mismo kernel, DT sintético/ramfb y ramdisk de restauración: hbreaks de solo lectura, sin alterar memoria/registros/retornos del invitado. Se alcanza **stage=10, started=1, registered=1, parent=1, surface=1, dt_attached=1, scale_status=0**, modo GOP **800×600**, metaclase y carga IOSurface con estado 0. Evidencia **artifacts/xnu-ufs-root-c10/qemu-display/{gdb.log,result.json}**. Esto acredita registro real de la familia/controlador en XNU bajo QEMU, **no dibujado de SpringBoard ni hardware Samsung**; la prueba termina antes del userland.

TWRP/boot v27 confirmados. Despliegue con preimagen de kernel C9/ADT/trust cache/semilla y relectura correctas: solo kernel sustituido en ESP. Menú **0b86edab… → cc874e85bb51cd9123fd305430d2ad6389a21cf791cd1454dae35a70c1b61f5a**, transferencia y relectura verificadas. Registro **artifacts/xnu-ufs-root-c10/deploy-20261028T000908Z/record.json**. Semilla **f0c7c380…** y Data existentes conservados; no se escribió boot, GPT, Android userdata ni Ubuntu. El registro C10 actualiza expresamente CI/config/expectativa/temporizador para no heredar la descripción de C9.

Reinicio solicitado por ADB: código 1 al cerrar el transporte, seguido de ausencia del dispositivo en `adb devices`. **Sin confirmación visual del arranque**. Primera entrada con ruta gráfica CPU y escala UI 2, sin parada intencional a 60 s. Dejar unos **tres minutos** para esta primera prueba física y fotografiar el resultado, incluida cualquier pantalla negra/barras sin cambio o panic. `x910-ui-exit=1` conserva la captura si SpringBoard vuelve a cerrarse. No se declara todavía que encuentre el CADisplay en Samsung ni que se dibuje la interfaz.

### Resultado C10: desbordamiento probable de pila del kernel

Foto **artifacts/native-ram-block-diagnostic/c10-hardware.png**: **Invalid kernel stack pointer (probable overflow)**, PC **0xfffffff00b9d70c4**, LR **0xfffffff00b873e20**, SP **0xfffffff384a33c30**, FP **0xfffffff384a34050**, ESR **0x96000047**, FAR **0xfffffff384a33c38**. PC corresponde al store del contexto de excepción en **el1_sp0_synchronous_vector_long+0xc4**; LR a **ledger_credit_thread+0x10c**. Es un fallo al guardar contexto sobre una pila agotada, no una PC que identifique por sí sola la llamada que consumió la pila. No se declara confirmado el registro de pantalla ni SpringBoard en hardware.

C10 compila pilas de hilo de **16 KiB**: dos restas de 0x4000 en las comprobaciones del vector, y la definición original de **osfmk/mach/arm/vm_param.h**. El header XNU pin **d8b80295…** ofrece expresamente **KERNEL_STACK_MULTIPLIER** para ampliarlas. Fuentes y análisis guardados en **artifacts/native-ram-block-diagnostic/c11-stack/**. La profundidad exacta de la llamada física aún no se conoce; ampliar no se declara solución definitiva.

### C11: prueba de pilas de hilo de 64 KiB, conservando guardas

Commit **2e7467a**, CI **40738957882**. Parche fuente **ci/x910-kernel-stack.patch** cambia el multiplicador por defecto **1 → 4** dentro del header compartido por C y ensamblador; no se limita a CFLAGS de C. Esto mantiene coherentes asignación, constantes y comprobaciones de pila. Las pilas de interrupción/excepción conservan sus tamaños originales. No se retiran guardas ni se alteran ejecutables Apple preenlazados.

La ruta original de panic por overflow añade **X910StackReport.inc**: mensaje estático, lectura nofault, límites de la pila y máximo de 12 retornos con comprobación de alineación/avance; conserva **panic_with_thread_kernel_state** y el contexto real. Si se repite, debe aportar una cadena más útil que el fallo secundario del vector. No afecta al camino de corrupción de pila ni a ejecución normal. Pruebas ASan/UBSan del cuerpo real: marcos válidos, FP desalineado, fallo de lectura, ciclo y captura ocupada; pasan. También pasan aplicación/retirada del parche de tamaño y dos ciclos de retirada/reaplicación de los parches tardíos. **tools/test_x910_stack_report.py**, resultados **c11-stack/{chain-test.txt,host-report-test.txt}**. CI y hardware pendientes al escribir esta nota.

El propietario indica que volvió a usar Ubuntu y pide omitir backup de boot. TWRP confirmado, preimagen **d94fd612…**. Se usa **register-without-backup**, sin copia del boot anterior; v27 **358e8a7224ad1c5fa9c20d796455c981a6ad22e8235cbbe3194a963f016d99ab** reinstalada y relectura completa correcta. Registro **artifacts/flashes/sm-x910-20261028T174715Z/record.json**, **backup=null / backup_created=false / backup_waived_by_owner=true**. Solo boot escrito en esta operación autorizada; tablet permanece en TWRP a la espera de C11.

### C11 instalado: pilas de 64 KiB y registro gráfico verificados en QEMU

CI **40738957882 / 2e7467a**, artefacto **artifacts/xnu-macos/ufs-rootC11/q2q-xnu-source-47**, completado correctamente. Kernel final **2c9a8ab0a198a21660db9717db3b131ece2110165920f846fda8f6212e617415** en **artifacts/xnu-ufs-root-c11**. Auditoría gráfica: los 193 alias, funciones de ciclo de vida, políticas y todos los ejecutables Apple conservados pasan igual que C10.

**tools/audit_x910_stack_candidate.py** cualifica el MOVZ/ADRP/STR de **stack_init** que asigna 65536 a **kernel_stack_size**, y el vector de excepciones con resta de 0x10000 para el hilo y 0x4000 para la interrupción. Nota de verificación: ese global **SECURITY_READ_ONLY_LATE** está a cero en el archivo y se inicializa durante el arranque; una primera comprobación que esperaba 65536 en el archivo se corrigió tras inspeccionar el stack.c y el desensamblado, sin cambiar ni recompilar el candidato.

Prueba QEMU del kernel final con `--stack-size 0x10000`: **stage=10 / started=1 / registered=1 / parent=1 / surface=1 / dt_attached=1 / scale_status=0**, GOP 800×600, estados de metaclase/IOSurface 0, **KERNEL_STACK_SIZE=65536** leído en ejecución. Se conservan los hbreaks de observación y la ausencia de mutaciones del invitado. Resultados **stack-size-recheck.json** y **qemu-display/{gdb.log,result.json}**. No reproduce el fallo físico UFS ni acredita SpringBoard en Samsung; es la cualificación del candidato para probar esa hipótesis en hardware.

Despliegue con preimagen C10/ADT/trust cache/semilla y relectura del kernel correctos; solo kernel escrito en la ESP. ADT 6 GiB **ded2a31d…**, trust cache **7416ca4f…**, semilla **f0c7c380…** idénticos a C10. Menú de ESP leído en montaje de solo lectura y comprobado **cc874e85…**, sin sustituirlo. Registro **artifacts/xnu-ufs-root-c11/deploy-20261028T180155Z/record.json**, con procedencia CI y tamaños actualizados; enlaza por separado la restauración autorizada del boot v27 sin backup. GPT, Android userdata, Ubuntu root y Data existentes no se escribieron en el despliegue del kernel.

Reinicio solicitado: comando ADB terminó con 1 al cerrarse el transporte y el dispositivo desapareció de la lista. **Resultado físico C11 pendiente**. Primera entrada, esperar unos tres minutos y fotografiar el resultado. Si se repite overflow, capturar también las líneas **X910 stack / returns**; la ampliación de pila aún es experimental y no se afirma que haya corregido el fallo ni que se dibuje SpringBoard.

### Resultado C11: alcanza SpringBoard; sigue faltando el CADisplay principal

Foto **artifacts/native-ram-block-diagnostic/c11-hardware.png**, resumen **c11-hardware-result.json**: SpringBoard[27], **rv=5 / ns=2 / code=5**, BRK y lectura x0 correctos; texto **failed to find the main CADisplay**. En esta prueba no se repite el overflow y se alcanza de nuevo el proceso original de interfaz. No se confirma aún que el controlador se haya iniciado o publicado en la Samsung: el informe C11 no contiene esas etapas. Tampoco se interpreta el registro QEMU anterior como registro en hardware.

### C12: estado gráfico real al salir SpringBoard

Commit **841b776**, CI **40742657017**. Añade un observador de diagnóstico registrado al entrar en **native_legacy_display_probe**, antes de comprobar vídeo o inicializar la metaclase. No requiere inicializar un objeto Apple para registrar el observador; setter definido siempre en kern_exit, sin referencias débiles opcionales. El informe de salida muestra siempre el **native_mobile_graphics_load_status** real y si se instaló el observador. Si está disponible, añade etapa/meta/init/probe/start/registro/parent/liberación, estado IOSurface/DT/escala/PM, valores actuales de **PE_current_console** (base, geometría, stride, profundidad, display y rotación), mapeo GOP, clientes y copias. Son contadores/estados reales; no crea un CADisplay ni altera respuestas de la familia.

Se conserva el tamaño de pila C11, las guardas, el código gráfico y las políticas. Pruebas del formatter C++ real con ASan/UBSan: valores de estado/vídeo, truncado y guardas de búfer; pasan (**tools/test_x910_display_snapshot.py**, **c12-display/snapshot-test.txt**). El helper real de UI exit pasa con observador presente/ausente y reportes acotados; dos ciclos de retirada/reaplicación de parches y las pruebas del informe de overflow siguen pasando. Los scripts de pruebas retiran solo sus ficheros generados de ejecuciones previas para poder repetirse sin eliminar evidencia ajena. CI en curso; tablet detectada en TWRP, C11 sigue instalado.

### C12 instalado: pendiente de captura de etapas gráficas en hardware

CI **40742657017 / 841b776**, artefacto **artifacts/xnu-macos/ufs-rootC12/q2q-xnu-source-48**, completado correctamente. Kernel final **fc049527115a8c495ba3379f177af1ef74733877748fbc21082f5382b4151464**, preparado con la misma familia original y políticas; las auditorías gráfica y de tamaño/guardas de pila pasan. ADT, trust cache y semilla conservados.

QEMU con **--stack-size 0x10000 --display-observer**: registro de pantalla completo (stage 10/start/registro/parent/IOSurface/DT), pila **65536**, y puntero del observador **0xfffffff00bf63d40**, comprobado igual al símbolo real del formatter. **display_observer_validated=true** en **artifacts/xnu-ufs-root-c12/qemu-display/result.json**. La prueba confirma el enlace/registro de la captura, sin forzar una salida de SpringBoard, presentar píxeles ni acreditar hardware Samsung.

TWRP conectado y boot leído **358e8a72…**, por lo que no se vuelve a flashear boot ni se crea backup. Despliegue verifica preimagen C11, ADT/trust cache/semilla y relectura del nuevo kernel. **Solo kernel** sustituido en ESP. Menú **cc874e85…** leído en montaje de solo lectura y verificado sin sustituirlo. Registro **artifacts/xnu-ufs-root-c12/deploy-20261028T182355Z/record.json**, procedencia y expectativa actualizadas y observaciones físicas anteriores retiradas.

Comando de reinicio enviado, código 1 al cierre del transporte y ausencia posterior en `adb devices`. **Resultado físico C12 pendiente**. Primera entrada, esperar el checkpoint de salida y fotografiar especialmente **DISPLAY / IOSurface / VIDEO / GOP**. Esto debe diferenciar carga de familia, inicialización, mapeo, selección de principal y publicación; no se afirma aún una corrección del CADisplay ni SpringBoard visible.

### Resultado C12: IOSurface carga, pero su servicio no aparece en la espera inicial

Foto **artifacts/native-ram-block-diagnostic/c12-hardware.png**, resumen **c12-hardware-result.json**. **family_load=0 / observer=1; stage=8 / meta=0 / init=1 / probe=0 / start=0 / reg=0 / parent=1 / released=1**. **IOSurface status=0 / found=0**, DT=0, scale_status=-1, PM sin entrar. Vídeo real válido: **base=0xb8000000, 2960×1848, stride=11840, depth=32, display=1, rotate=0**. Mapeo GOP/clientes/copias cero. SpringBoard vuelve a **failed to find the main CADisplay**.

La clase propia inicializó y fue liberada antes de intentar el probe/mapeo/arranque. El motivo observable es que **la consulta del servicio IOSurface agotó su espera inicial de cinco segundos**, aunque la carga del kext retornó 0. `found=0` es el resultado de esa consulta, no una consulta nueva en el instante del panic de SpringBoard. No se atribuye a formato/rotación del GOP ni a fallo del método start del controlador.

### C13: completar la pantalla después del montaje Data

Contrato extraído del kernelcache original (**tools/inspect_x910_iosurface.py**, **c13-iosurface/original-matching.json**): **IOClass=IOSurfaceRoot / IOProviderClass=IOResources / IOResourceMatch=IOBSD**. NativeRamBlock usa también **IOResources/IOBSD**, y su start calcula SHA256 sobre todos los 16 GiB lógicos antes de registrar el disco. El código XNU de **IOService::probeCandidates/startCandidate** arranca los candidatos secuencialmente. Esto ofrece una explicación concreta para que la consulta de cinco segundos falle en hardware con PackedRAMDisk y pase en la prueba QEMU de restauración sin ese Data. Sigue siendo una hipótesis de orden/tiempo: no se ha capturado aún cuándo se registra IOSurface en la tablet.

Commit **912a717**, CI **40746003122**. En la ruta **native-ufs-root=1**, la llamada temprana conserva el objeto pendiente sin consumirlo. Un hook fuente en **load_init_program**, tras comprobar éxito del montaje Data y antes de launchd, marca Data listo y completa el arranque gráfico. Compilación del hook condicionada a **XNU_NATIVE_LEGACY_DISPLAY**, también en bootstrap. El matcher usa la **clase original IOSurfaceRoot**, sin depender del nombre del servicio; espera acotada de 30 s y tiempo real registrado. El informe conserva **deferred / afterData / wait_ms**. No se crea una raíz IOSurface ficticia ni se alteran binarios Apple, Data o políticas de firma.

Pruebas del gate real (restauración/UFS y Data listo/no listo), conservación del objeto antes de Data y orden del hook: pasan con ASan/UBSan (**tools/test_x910_display_defer.py**, **c13-iosurface/gate-test.txt**). Formatter real y dos ciclos completos de retirada/reaplicación de parches también pasan. El registro QEMU normal seguirá siendo una prueba de regresión de la ruta de restauración; **no validará la ruta Data/UFS aplazada**. CI inicialmente en cola macOS; C12 sigue instalado, tablet TWRP, boot v27 verificado sin nuevas escrituras a boot.

### C13 instalado: primer intento de corregir el orden Data/IOSurface

CI **40746003122 / 912a717** completado correctamente tras obtener ejecutor macOS. Artefacto **artifacts/xnu-macos/ufs-rootC13/q2q-xnu-source-49**; kernel final **975dc6ffbd0d8b1e744b6ef24b6e85fc678e8528ef3e233330cf7721d3382fcd**, en **artifacts/xnu-ufs-root-c13**. Las auditorías conservan los 193 alias, familia Apple, todos los ejecutables originales, políticas y guardas de pila. Auditoría adicional **--after-data** verifica la llamada real desde **load_init_program** a **x910_display_after_data** en **0xfffffff00bcc3fc0**; el orden tras el éxito Data y antes de launchd también está comprobado en fuente.

QEMU de restauración sigue pasando con el nuevo matcher **IOSurfaceRoot**: registro completo de pantalla, 64 KiB de pila y observador conectado. Es una regresión de la ruta sin UFS/Data; la activación aplazada y la hipótesis de tiempo **siguen pendientes de hardware**. No se han modificado valores del invitado para simular esa ruta.

TWRP y boot v27 verificados. Despliegue con preimagen C12 y relectura correctas: solo kernel sustituido en ESP. ADT 6 GiB **ded2a31d…**, trust cache **7416ca4f…** y semilla **f0c7c380…** iguales a C12. Menú **cc874e85…** comprobado en montaje de solo lectura, sin cambio. Registro **artifacts/xnu-ufs-root-c13/deploy-20261028T184951Z/record.json** con origen y expectativa C13 actualizados. No se escribió boot/GPT/Android/Ubuntu root ni se reemplazó Data.

Reinicio solicitado; código 1 al cerrarse ADB y ausencia posterior del dispositivo. **Resultado físico C13 pendiente**. Elegir la primera entrada y esperar unos tres minutos; fotografiar cualquier interfaz o el siguiente error. Si vuelve a aparecer UI EXIT, incluir **DISPLAY / IOSurface** y los campos **deferred / afterData / wait_ms**. Aún no se declara IOSurface o SpringBoard gráfico confirmado en la Samsung.

### Resultado C13: IOSurface y pantalla registrados físicamente; falla la validación del modo

Foto **artifacts/native-ram-block-diagnostic/c13-hardware.png**, resumen **c13-hardware-result.json**. **stage=10 / meta=0 / init=1 / probe=1 / start=1 / reg=1 / parent=1 / released=0**. **IOSurface status=0 / found=1 / DT=1 / scale_status=0 / PM=4/0 / deferred=1 / afterData=1 / wait_ms=0**. GOP **0xb8000000 / 2960×1848 / escala elegida 2**, dos clientes conectados con estado 0; copias/píxeles presentados aún 0.

Esto confirma en hardware que se ejecutó la ruta aplazada y se encontró IOSurface; el objeto original-family tiene registro/arranque y clientes. La combinación de cambio de orden y matcher corrigió el bloqueo anterior en esta prueba; no se atribuye exclusivamente a una de las dos modificaciones. No es aún una interfaz dibujada.

SpringBoard avanza a **FBSDisplayMode cannot be configured as requested**, describiendo un modo **infxinf… (2960x1848/0) 60Hz sRGB SDR**. PC **0x1adc2c744**, cache slide **0x0e85c000**, normaliza a **0x19f3d0744**: coincide con el BRK final del validador original cualificado por sheng en **check-original-mode-validation.py**. Esa referencia capturó preferredScale=0 y scaleOverride=0; aquí el texto sugiere el mismo problema, pero todavía no se han leído los 80 bytes del objeto FBSDisplayMode físico y no se afirma que todas sus propiedades sean iguales a las de la referencia.

### Prueba C13 / escala 1: solo un argumento del menú

Control mínimo basado en la referencia **check-original-display-mode.py**, donde el inicializador original devuelve naturalmente un modo válido de escala 1 con la política GOP 1:1. Se cambia únicamente **offline-legacy-unit-scale=2 → 1** en la primera entrada; resolución física **2960×1848**, kernel y binarios Apple sin modificación. Esto prueba si el problema depende de la escala elegida; no se declara solución definitiva ni se sustituye la validación original.

TWRP/boot v27 comprobados. Menú con preimagen **cc874e85… → cfacfd9b05ec52f90fdb1c44788967d372b3c105150c04f73292ad848f66f5d5**, transferencia/relectura verificadas. Comparación byte a byte: único cambio, ese carácter del argumento. Kernel ESP releído por hash y comprobado exactamente **975dc6ff…**, sin sustituirlo. Copia local del menú anterior **config/x910-ufs-root-before-scale1.toml**. Registro **artifacts/xnu-ufs-root-c13-scale1/record.json**; no se crea backup ni se escribe boot/GPT/Data/Android/Ubuntu.

Reinicio solicitado, comando terminó en 1 al desconectar ADB y dispositivo ausente después. **Resultado físico escala 1 pendiente**. Primera entrada, esperar unos tres minutos y fotografiar cualquier interfaz o el error completo. Debe observarse `GOP ... scale=1` si llega al informe; no se ha confirmado todavía que desaparezca la validación fallida del modo.

### Resultado C13 / escala 1: mismo fallo, aunque chosen_scale sí cambia

Foto **artifacts/native-ram-block-diagnostic/c13-scale1-hardware.png**, resumen **c13-scale1-hardware-result.json**. **stage=10 / init=1 / probe=1 / start=1 / reg=1 / parent=1 / released=0**, IOSurface found=1, DT=1, scale_status=0, PM=4/0, deferred=1, afterData=1, wait_ms=0. GOP **2960×1848 / scale=1**, dos clientes con status=0, copies=0. SpringBoard[26] vuelve a **FBSDisplayMode cannot be configured as requested**, descripción **infxinf… (2960x1848/0) 60Hz sRGB SDR**. PC **0x1b8318744**, cache slide **0x18f48000**, normaliza otra vez a **0x19f3d0744**.

El cambio 2→1 del argumento y su publicación se confirman físicamente, pero **no corrigen el modo FBS**. No repetir ese control como si estuviera pendiente ni asumir que display-scale de /chosen se transmite a preferredScale del objeto de usuario. Falta capturar los 80 bytes reales del objeto FBSDisplayMode señalado por x19 y seguir el origen de preferredScale/scaleOverride; referencia **sources/UniXNU/scripts/check-original-mode-validation.py**. No hay interfaz dibujada confirmada.

El propietario pide prompt para traspasar, **sin continuar otra modificación** en este turno. Tablet comprobada en TWRP, UEFI v27 conservada. Estado instalado: kernel C13 **975dc6ff…**, menú escala 1 **cfacfd9b…**, registro **artifacts/xnu-ufs-root-c13-scale1/record.json**. Prompt de continuación en **docs/handoff-20261028-display-mode.md**.

### Origen de preferredScale: caché MobileGestalt obsoleta en Data (análisis 28 oct.)

Análisis **estático** del dyld cache original 21H461 extraído con 7-Zip del DMG Cryptex1,SystemOS **044-76034-038.dmg** (solo lectura, en `artifacts/.tmp/systemos-dyld`, no se sube) y lectura **física de solo lectura** del almacén Data persistente. Herramientas: **tools/inspect_x910_display_scale_chain.py** (con `tools/dsc/`) y **tools/scan_x910_mobilegestalt_cache.py**; resultado **artifacts/native-ram-block-diagnostic/mg-cache-scan-c13/display-scale-chain.json** (escaneo previo a C14 conservado en `mg-cache-scan-c13/`).

1. El inicializador **0x19f3d0500** extraído coincide con el SHA256 de referencia **ca4857e6…**. ABI verificado en sus instrucciones: isa +0, width +8, height +16, preferredScale +24, scaleOverride +32 (double), refreshRate +40, gamut +48, hdr +56, rotation +64, virtual +72 (byte): coincide con `<4Q2d3QB>`. Su validación rechaza preferredScale=0 con scaleOverride=0, que es lo que describe `infxinf@0x (2960x1848/0)`.
2. La primera dirección de retorno de la foto C13/escala 1, **0x1b8329f8c − 0x18f48000 = 0x19f3e1f8c**, cae en FrontBoardServices **0x19f3e1ebc**. Ese llamador original toma `width/height/preferredScale/refreshRate/colorGamut/hdrMode` de un **CADisplayMode** de QuartzCore (selectores resueltos desde los stubs) y valida con validityCheck=1, virtual=0.
3. QuartzCore **0x189570760**: si el modo no trae escala explícita y es de panel interno, devuelve `MGGetFloat32Answer("main-screen-scale", 2.0)` truncado a entero. El valor por defecto 2.0 solo se aplica si MobileGestalt no responde.
4. libMobileGestalt (`MGIOMFBSupport.c`): `main-screen-scale` (clave ofuscada **SNfDJgQFV2Xj7+WnozcJPw**) es el float en +12 de **MainScreenStaticInfo** (**oBbtJ8x+s1q0OkaiocPuog**, 24 bytes: ancho, alto, dot pitch, escala, rotación, clase). Esa escala se lee de **IODeviceTree:/chosen `display-scale` con valor por defecto 0**; la rotación de `display-rotation` (defecto −1); ancho/alto/pitch de IOMobileFramebuffer.
5. **Medición física (solo lectura, TWRP)**: el almacén SHNGDATA contiene 55 664 páginas persistidas. La única copia real de `com.apple.MobileGestalt.plist` (página lógica 65548, CacheVersion **21H461**, UUID **0DCB4121…**) guarda **MainScreenStaticInfo = −1, −1, −1, escala 0.0, rotación −1.0, clase −1**. Se generó en un arranque anterior en que `/chosen` aún no tenía `display-scale` (antes de C13 la pantalla no llegaba a publicarlo) e IOMobileFramebuffer no respondía. Como la versión de compilación no cambia, MobileGestalt la sigue sirviendo, ignorando el `display-scale=1/2` que C13 ya publica. Esto explica también por qué el control 2→1 no cambió nada.

Conclusión: la escala 0 no procede de los binarios Apple ni del GOP, sino de un **estado mutable obsoleto en Data**. Los 80 bytes del objeto físico todavía no se han leído; el texto `/0` y la cadena anterior lo predicen, pero queda por medir.

### C14 (preparación): invalidar esa caché y capturar x19

Commit CI **0d81db5** (rama sheng-security-trustcache), run **40763427542**: **falló en la aplicación de parches** (`git apply`, kern_exec.c:7482), porque la llamada nueva quedaba en el contexto final que usan `x910-userland-probe.patch` y `zzz-boot-progress.patch`. Corregido en **de9c233** (run **40764063440**): kern_exec.c queda igual que en C13 y el reset se ejecuta al inicio de la política Data X910 ya activa (`sheng-disable-watchdogd=1`). Validado con `git apply` en el orden de CI (user-fault, watchdog, userland-probe), reversión completa y comprobación clang `-Wformat=2 -Werror` de las funciones nuevas con stubs.

- `x910-mg-cache-reset=1` (nuevo, explícito): tras montar Data y antes del launchd original, `unlink` de `/private/var/containers/Shared/SystemGroup/systemgroup.com.apple.mobilegestaltcache/Library/Caches/com.apple.MobileGestalt.plist`; libMobileGestalt la regenera por sí mismo con el `/chosen` vigente. El resultado no detiene el arranque: queda en `mg=` del informe. Mismo mecanismo que la política Data de watchdogd/Setup. No toca OS/SystemOS ni binarios Apple, ni salta el assert.
- Informe UI EXIT ampliado: **x24..x28**, estado `mg=` del reset (−1 no pedido, 0 borrado, 2 ausente) y **copyin comprobado de 80 bytes en x19** (líneas `x19obj`), con su error si falla; nunca se desreferencia memoria de usuario directamente ni se alteran registros/retornos.
- Menú: copia previa **config/x910-ufs-root-before-c14.toml**; único cambio ` x910-mg-cache-reset=1` en la primera entrada (comparación byte a byte), SHA256 **a80218f4863d4b3d450946d057de4b5001b4312f3208d26392fa5aa916688480**.

### C14 instalado

CI **40764063440 / de9c233** correcta; artefacto **artifacts/xnu-macos/ufs-rootC14/q2q-xnu-source-51**. Candidato **artifacts/xnu-ufs-root-c14**, kernel **18e52c67832166542e72f7a156349959bba70d2044be355d9c91c7a4b370c618**; contiene las cadenas del reset MG y de `x19obj`. ADT **ded2a31d…** y trust cache **7416ca4f…** idénticos a C13. `audit_x910_display_candidate.py --after-data`: PASS (alias, ciclo de vida, políticas y hashes de todos los ejecutables Apple originales). `audit_x910_stack_candidate.py`: PASS (64 KiB, guardas). QEMU `test_x910_display_qemu.py --stack-size 0x10000 --display-observer`: **PASS solo de la ruta de restauración** (stage=10, registered=1); no prueba Data/UFS, MobileGestalt, SpringBoard ni presentación.

TWRP 3.7.1_12-0, SM-X910 / X910XXS5CYG1 comprobados. `update_ufs_root.py --previous artifacts/xnu-ufs-root-c13-scale1/record.json`: solo kernel sustituido, preimagen y relectura verificadas; relectura ESP independiente en solo lectura: kernel **18e52c67…**, semilla **f0c7c380…** sin cambio. `update_ufs_config.py` con preimagen **cfacfd9b…** → **a80218f4…**, releído. Registro **artifacts/xnu-ufs-root-c14/deploy-20261028T204747Z/record.json** (procedencia C14, sin observaciones físicas heredadas); es el `--previous` del próximo reemplazo. No se ha escrito boot/GPT/Android/Ubuntu root ni se ha sustituido la semilla Data; el único efecto previsto sobre Data es el borrado del fichero de caché MobileGestalt durante el arranque.

Reinicio solicitado por ADB (código 0) y dispositivo ausente después. **Resultado físico C14 pendiente**: elegir la primera entrada y esperar unos tres minutos. Si aparece UI EXIT, fotografiar todo el informe, en especial `mg=`, las líneas `x19obj` (preferredScale en el cuarto valor, +24) y `x24..x28`. No se declara SpringBoard gráfico hasta verlo en la pantalla.

### Resultado C14 a los 5 minutos: sin UI EXIT

Foto **artifacts/native-ram-block-diagnostic/c14-hardware-5min.webp**: menú retenido, bandas verde/azul/magenta y texto de entrega del cargador; **no aparece el informe UI EXIT** que en C13 salía a los ~3 min cuando SpringBoard moría por FBSDisplayMode. Es la misma imagen estática que C7 mientras el userland seguía ejecutando sin informe. Interpretación prudente: SpringBoard **no ha terminado** en ese plazo (sería compatible con superar la validación del modo), pero también es compatible con un bloqueo anterior. No hay interfaz visible y no se declara SpringBoard gráfico. Comprobación siguiente, sin escrituras: tras forzar el arranque en TWRP, leer del almacén Data si la caché MobileGestalt se ha regenerado y con qué escala (`tools/scan_x910_mobilegestalt_cache.py`).

### Resultado C14 tras más de 30 min (lectura física en TWRP, sin escrituras): FBSDisplayMode superado

El propietario indica que la pantalla siguió igual más de 30 minutos y deja la tablet en TWRP. Lecturas de solo lectura del almacén SHNGDATA (ahora **68 553 páginas presentes**, frente a 55 664 antes de C14):

- **Caché MobileGestalt regenerada** en la misma ubicación (página lógica 65548, `artifacts/native-ram-block-diagnostic/mg-cache-scan/`): **MainScreenStaticInfo = 1848 × 2960, pitch −1, escala 1.0, rotación 0.0, clase −1**. Antes: −1, −1, −1, 0.0, −1.0, −1. Confirma que el borrado C14 se ejecutó y que libMobileGestalt recalculó la respuesta, leyendo `display-scale=1` de `/chosen` y además ancho/alto reales a través de IOMobileFramebuffer (nuestro display de familia original). `main-screen-scale` pasa a 1.
- **Log de launchd de este arranque** (`c14-launchd-log-194186.bin`, `c14-springboard-backboardd-launchd.json`; páginas nuevas, no presentes en el escaneo anterior): `Successfully spawned SpringBoard[27]`, `job state = running`; `backboardd[57]` también `running`. **No hay ninguna línea de salida/crash de SpringBoard[27] ni de backboardd[57]**, ni informe .ips de ellos. En C13, SpringBoard[26] moría por el BRK de FBSDisplayMode.
- **Informes .ips** (`tools/scan_x910_crash_reports.py`, `c14-crash-report-scan.json`): solo **liveactivitiesd** (EXC_BREAKPOINT, relanzado y limitado por launchd), con uptime hasta **2700 s**; los pids 100/102/105 coinciden con el log de este arranque. El userland siguió vivo al menos ~45 min.

Conclusión física: **la validación original de FBSDisplayMode ya no aborta SpringBoard**; SpringBoard y backboardd permanecen ejecutándose. Por eso no aparece UI EXIT (solo se dispara al terminar SpringBoard). **Sigue sin haber imagen**: la pantalla conserva el contenido del cargador, lo que concuerda con que aún no haya copias/presentaciones al GOP (en C13 copies=0). Los 80 bytes de x19 no se capturaron, porque no hubo fallo. No se declara interfaz visible.

Siguiente punto: observar en vivo, sin matar SpringBoard, el camino de presentación (clientes, swaps aceptados/rechazados y motivo, transferencias/copias al GOP). El informe temporizado `x910-userland-probe=N` existe pero no incluye el estado de pantalla; ampliarlo con la instantánea del display es el siguiente candidato.

### C15 (preparación): instantánea de presentación con SpringBoard vivo

El propietario pide continuar sin pedir confirmación (anotado en la memoria del proyecto para futuras sesiones/agentes; las verificaciones de despliegue se mantienen). Commit CI **80bbc78**, run **40776030218**:

- El informe temporizado `x910-userland-probe=N` (panic intencional **X910 USERLAND REPORT** a los N s) añade ahora la instantánea completa del display antes de las listas de procesos, sin esperar a que SpringBoard termine. Buffer 1800 → 3600.
- La instantánea (también en UI EXIT) añade tres líneas: **SWAP** (validaciones, aceptados, rechazados, último veredicto/motivo, transferencias y estado, copias CPU, retiradas y generaciones completada/presentada, fotogramas observados), **REJ** (clase y tamaño de la última petición rechazada y su superficie: ancho, alto, formato, planos, stride, tamaño) y **VSYNC** (eventos del tick de refresco, Hz, fallbacks de GPU, preparación de scanout, tipo y clase del cliente). Son contadores que el driver ya registraba; solo se publican.
- Copias de referencia `ci/X910UIExitProbe.inc` y `ci/X910UserlandProbe.inc` sincronizadas con el parche. `git apply` en orden CI y reversión completa correctos; formato comprobado con clang `-Wformat=2 -Werror` sobre stubs con los mismos tipos.
- Menú: copia previa **config/x910-ufs-root-before-c15.toml**; único cambio `x910-userland-probe=0 → 300` en la primera entrada; se mantiene `x910-mg-cache-reset=1` (la caché se regenera con escala 1 en cada arranque). SHA256 **3a3b24429cd5ffe97323f9e8523c082483e7c5d72726b3c43472e47657640241**.

### C15 instalado

CI **40776030218 / 80bbc78** correcta; artefacto **artifacts/xnu-macos/ufs-rootC15/q2q-xnu-source-52**. Kernel **541d3f9bbfe2849130244cbf89acb550ab6caf9510ddd74b9b3cf034de4fe3cb** (contiene `SWAP calls=`, `VSYNC`, el reset MG y `x19obj`). ADT **ded2a31d…** y trust cache **7416ca4f…** idénticos. Auditorías de display (`--after-data`) y pila: PASS. QEMU de restauración: PASS (solo registro de pantalla). TWRP/SM-X910 comprobados; `update_ufs_root.py --previous artifacts/xnu-ufs-root-c14/deploy-20261028T204747Z/record.json` y `update_ufs_config.py` (preimagen **a80218f4…** → **3a3b2442…**) con relectura; relectura ESP independiente: kernel **541d3f9b…**, semilla **f0c7c380…**, menú **3a3b2442…**. Registro **artifacts/xnu-ufs-root-c15/deploy-20261028T220808Z/record.json**. Sin escrituras a boot/GPT/Android/Ubuntu root/semilla.

Reinicio solicitado (código 0), dispositivo ausente después. **Resultado pendiente**: primera entrada; a los ~5 min de iniciar el montaje Data debe aparecer el panic intencional **X910 USERLAND REPORT** con líneas DISPLAY/GOP/SWAP/REJ/VSYNC. Fotografiar el informe completo.

### Resultado C15: SpringBoard/backboardd vivos, ningún swap ni cliente vsync

Foto **artifacts/native-ram-block-diagnostic/c15-hardware.webp** (informe intencional a los 300 s):

- Data stage=4 status=0, política 0; 523 comprobaciones de firma/MAC sin rechazos; 353 salidas (fairplayd.A2, bluetoothd, PhotosFileProvider… en bucle).
- **SpringBoard pid 26, backboardd 57, runningboardd 27 y logd 25 con exits=0**: siguen vivos.
- DISPLAY/IOSurface/GOP iguales a C13; **clients=6**, último pid 86, clase **IOMobileFramebufferUserClient**, estado 0; copies=0.
- **SWAP calls=0 ok=0 rej=0**, xfer=0 (st=ffffffff = sin transferencia), retire=0, frames=0: **ningún cliente ha enviado nunca un swap** al validador.
- **VSYNC 0/0/0/0/1/0 hz=60**: el tick de 60 Hz se creó (start=1) pero **nunca se armó ni envió una notificación**, porque ningún cliente se registró para vsync (selector 72 → kickSwapQueue). GPU sin fallbacks, prepare 0.

Conclusión: el servidor de render abre el framebuffer pero se detiene **antes** de registrarse para vsync o presentar. No es un rechazo del validador ni un fallo de copia al GOP.

### C16 (preparación): selectores IOMFB y pilas vivas

Commit **0d55dcf**, run **40780827764**. En el mismo parche tardío `x910-userland-probe.patch`:

- `IOUserClient::callExternalMethod` (punto único de todas las variantes `io_connect_method`) llama tras el método original a un observador que, solo para **IOMobileFramebufferUserClient**, cuenta llamadas por selector, errores y último retorno, y guarda las 16 últimas (pid:selector:retorno, `a` si es asíncrona). No modifica argumentos ni resultado. Hunk generado contra el `IOUserClient.cpp` real del árbol XNU con los parches base.
- El informe temporizado añade, para SpringBoard y backboardd, hasta tres hilos con estado, wait_event, PC/LR de usuario y seis direcciones de retorno, leídas con `vm_map_read_user` sobre el mapa de esa tarea tras tomar referencias (proc_find/proc_rele desde el lado BSD); nunca escribe la tarea.
- Informe compactado para caber en pantalla (contadores de procesos en dos líneas, cuatro eventos).
- `git apply` en orden CI y reversión: correctos; observador IOMFB comprobado con clang `-Wall -Wextra -Wformat=2 -Wdeprecated-volatile -Werror` sobre stubs. Incidencia corregida: el heredoc de la shell convertía `\n` en salto real dentro del C; reparado con un script en fichero y verificado.
- El `.symbols` del dyld cache está comprimido con **LZBITMAP** (`ZBM-rsrc`), que 7-Zip no decodifica; las pilas se simbolizarán con metadatos ObjC y desensamblado del cache.

### C16 instalado

CI **40780827764 / 0d55dcf** correcta; artefacto **q2q-xnu-source-53**. Kernel **bc22f2e733c808381ed82090c1afcc0c43670bbd862d13f80161ba8ada9b5eec** (contiene `IOMFB calls=`, captura de hilos y formato compacto). ADT/trust cache idénticos; auditorías de display y pila PASS; QEMU de restauración PASS (solo registro). Despliegue con `--previous artifacts/xnu-ufs-root-c15/deploy-20261028T220808Z/record.json`, relectura ESP: kernel **bc22f2e7…**, semilla **f0c7c380…**, menú sin cambio **3a3b2442…** (`x910-userland-probe=300`). Registro **artifacts/xnu-ufs-root-c16/deploy-20261028T225709Z/record.json**. Reinicio solicitado (código 0), dispositivo ausente. **Resultado pendiente**: informe a los ~5 min con líneas `IOMFB` y pilas `SpringBoard[..]`/`backboardd[..]`.

### Resultado C16: SpringBoard bloqueado en una petición XPC síncrona

Foto **artifacts/native-ram-block-diagnostic/c16-hardware.webp** (300 s):

- **IOMFB calls=18**, todas de backboardd (57) y del pid 94. Selectores (n/err/ret): 6:1/0/0, 8:3/0/0, 12, 22, 27, 29, 33, 50, 57, 74, 84 → 1/1/**e00002c7** (kIOReturnUnsupported), 15 → **e00002bc** (kIOReturnError), 28 → **e00002f0** (kIOReturnNotFound), 79:2/2/e00002c7, 88:1/0/0. Después ya no hay más llamadas; **ningún registro de vsync (72) ni swap**.
- Pilas (slide del cache **0xf00000**, simbolizadas con el dyld cache original y el mapa ObjC propio `tools/dsc/objcmap.py`, base de selectores **0x181d6b32c**, verificada con `-[FBSDisplayMode _initWith…]+580`):
  - **SpringBoard T0 (hilo principal)**: `mach_msg` ← libdispatch (+0x35538/+0x358d4) ← **libxpc +0xddf0** (función +0xdcf0) ← **BoardServices +0x4498**, dentro del helper de envío de `BSXPCServiceConnectionMessage` (0x19f47c310) en su rama **síncrona**: el hilo principal espera la respuesta de un servicio que no contesta.
  - SpringBoard T1/T2: esperas de libdispatch (una desde KeyboardArbiter).
  - backboardd T0: runloop de CoreFoundation ocioso; T1 espera de dispatch desde el binario; T2 hilo de QuartzCore esperando mensajes.
- Conclusión: **CoreAnimation no presenta porque SpringBoard no termina de arrancar**; su hilo principal está bloqueado en XPC síncrono. Los selectores IOMFB no soportados de backboardd no lo detienen (su hilo principal sigue respondiendo).
- Nota: según la documentación de sheng, su escritorio compone por Metal sobre la Adreno 740 (misma GPU que el Snapdragon 8 Gen 2 de la X910) y el renderizador por software de CA no llegó a producir fotogramas en su análisis. Queda como siguiente bloqueo probable una vez SpringBoard avance.

### C17 (preparación): a quién espera cada hilo

Commit **0e7a9a1**, run **40785814178**. Para cada hilo capturado de SpringBoard/backboardd el informe añade la información de espera que usa stackshot: `block_hint`, receptor del puerto esperado (y marca `r` si es special-reply), heredero final del turnstile (**pid** si está bloqueado en una tarea) y **nombre del servicio launchd** del puerto (`kdp_mqueue_recv_find_owner`, `thread_get_waiting_turnstile`, `kdp_turnstile_fill_tsinfo`, `kdp_ipc_fill_splabel`), leídos con interrupciones deshabilitadas en el único CPU. No se imprimen las esperas ociosas en port set; se elimina la lista de eventos para caber en pantalla. `git apply` en orden CI y reversión correctos.

### C17 instalado

CI **40785814178 / 0e7a9a1**, artefacto **q2q-xnu-source-54**. Kernel **34b67297e7f690316f18c4271cb12a543341c8d99dfeb7b7d511fd30a0eba9a3** (contiene `hint=%u rcv=`). ADT/trust cache idénticos; auditorías de display y pila PASS; QEMU de restauración PASS (solo registro). Despliegue con `--previous artifacts/xnu-ufs-root-c16/deploy-20261028T225709Z/record.json`; relectura ESP: kernel **34b67297…**, semilla **f0c7c380…**, menú **3a3b2442…** sin cambio. Registro **artifacts/xnu-ufs-root-c17/deploy-20261028T232532Z/record.json**. Reinicio solicitado (código 0), dispositivo ausente. **Resultado pendiente**: informe a los ~5 min con líneas `hint=… rcv=… ts=pid/flags/hops servicio` bajo los hilos.

### Resultado C17: panic de mi propia captura (corregido en C18)

Foto **artifacts/native-ram-block-diagnostic/c17-hardware.webp**: `turnstile_is_send_turnstile() called outside of kernel debugger context @turnstile.c:218`. Lo provocó la captura C17: `kdp_turnstile_fill_tsinfo` recorre la cadena con funciones de stackshot que exigen contexto de depurador (`not_in_kdp == 0`) y hacen panic fuera de él. Mi revisión previa solo comprobó el primer nivel. No es un fallo de iOS ni del port. C18 (commit **68988c4**, run **40788331256**) ejecuta exactamente esas lecturas con `not_in_kdp=0`, interrupciones deshabilitadas en el único CPU, y lo restaura al terminar: el mismo patrón guardar/poner a 0/restaurar que usa XNU en `debug.c` y `arm/model_dep.c`. En contexto KDP esas funciones comprueban locks retenidos y devuelven indicadores en lugar de bloquear. Solo `turnstile.c` consulta `not_in_kdp` en esta ruta.

### C18 instalado

CI **40788331256 / 68988c4**, artefacto **q2q-xnu-source-55**. Kernel **1a67352a2c19cd4fa996cdbc622acc923c6df48797c4ad5bb4835adfd805627a**. ADT/trust cache idénticos; auditorías de display y pila PASS; QEMU de restauración PASS (solo registro). Despliegue con `--previous artifacts/xnu-ufs-root-c17/deploy-20261028T232532Z/record.json`; relectura ESP: kernel **1a67352a…**, semilla **f0c7c380…**, menú **3a3b2442…** sin cambio. Registro **artifacts/xnu-ufs-root-c18/deploy-20261028T234450Z/record.json**. Reinicio solicitado (código 0), dispositivo ausente. **Resultado pendiente.**

### Resultado C18: la espera síncrona de SpringBoard no tiene receptor enlazado

Foto **artifacts/native-ram-block-diagnostic/c18-hardware.webp** (300 s, sin panic propio). IOMFB: 20 llamadas, mismos selectores y retornos que C16 (28 ahora 2/2), clients=7, SWAP/VSYNC siguen a 0.

- **SpringBoard[27] T0** (hilo principal): `hint=2` (kThreadWaitPortReceive) sobre su **special reply port** (`rcv=1d03r`, nombre 0x1d03 en su espacio); turnstile `ts=0/1/1` = flag **UNKNOWN**, 1 salto, sin heredero ni etiqueta de servicio. El kernel no tiene enlazado ningún receptor de la petición (el `ip_pid` del reply port, que el kernel rellena al recibirla, debía ser 0 para dar UNKNOWN): lo más probable es que **la petición siga en una cola** que nadie atiende, o que el servidor no la haya enlazado.
- SpringBoard T1/T2 y backboardd T1: `hint=10` = **kThreadWaitUserLock** (ulock/os_unfair_lock/dispatch), sin turnstile resuelto.
- backboardd T0/T2: runloop/mensajes ociosos.

### C19 (preparación): quién debe la respuesta

Commit **a393790**, run **40790669185**: **falló la compilación** por un único error mío (`smr_unsafe_load()` devuelve un entero, no el puntero tipado de la tabla). Corregido con `smr_entered_load()` en **f465ea2**, run **40791321111**. En la misma ventana de contexto KDP: estado de enlace (`ip_sync_link_state`) e `ip_pid` del reply port; búsqueda en **todos los espacios IPC** (`tasks` → `itk_space` → tabla de entradas) del derecho **send-once** a ese puerto y, si no está, de la **petición encolada** (kmsg cuyo `msgh_local_port` es el reply port) en los puertos con derecho de recepción, con el pid receptor, el número de mensajes y el **nombre de servicio launchd** de esa cola. Para esperas UserLock se añade el hilo dueño (`kdp_ulock_find_owner`) y el tid de cada hilo. Luego se capturan las pilas del proceso que debe la respuesta. backboardd se reduce a su primer hilo para caber en pantalla. `git apply` en orden CI y reversión correctos.

### C19 instalado

CI **40791321111 / f465ea2**, artefacto **q2q-xnu-source-57**. Kernel **47ed6893bb3eac1b7cf926a554adedac66d68ece4545bec98029e929b31eb38c** (contiene `REPLY link=`). ADT/trust cache idénticos; auditorías de display y pila PASS; QEMU de restauración PASS (solo registro). Despliegue con `--previous artifacts/xnu-ufs-root-c18/deploy-20261028T234450Z/record.json`; relectura ESP: kernel **47ed6893…**, semilla **f0c7c380…**, menú **3a3b2442…** sin cambio. Registro **artifacts/xnu-ufs-root-c19/deploy-20261029T001448Z/record.json**. Reinicio solicitado (código 0), dispositivo ausente. **Resultado pendiente.**

### Resultado C19: SpringBoard → chronod → com.apple.sessionservices retenido en launchd

Foto **artifacts/native-ram-block-diagnostic/c19-hardware.webp** (300 s). Display/IOMFB como en C18 (SWAP/VSYNC 0).

- **SpringBoard[26] T0** (tid f6): `hint=2`, reply port especial; **`REPLY link=4 ip_pid=0 holder=98`**: enlace NO_LINKAGE y el **derecho send-once lo tiene chronod (pid 98)**. chronod recibió la petición síncrona de SpringBoard y no ha respondido.
- **chronod[98] T0**: misma pila que SpringBoard (BoardServices → libxpc → mach_msg), esperando su propia respuesta de **`com.apple.sessionservices`**, `ts=1/50/3`: flags 0x50 = BLOCKED_ON_TASK + puerto de envío, contexto **pid 1 (launchd)**, 3 saltos. El mensaje está en el puerto de servicio que retiene **launchd**: el servicio no está en ejecución y launchd no lo ha lanzado (o lo retiene a la espera de una condición).
- SpringBoard T1 espera además `com.apple.telephonyutilities.callservicesdaemon.callcapabilities` (ts=2c9/48/3: heredero hilo 0x2c9); T2 en ulock.
- 15 307 entradas IPC recorridas sin incidentes; el método de captura es estable.

Cadena de bloqueo física: **SpringBoard (hilo principal) ⟶ chronod ⟶ com.apple.sessionservices (no lanzado por launchd)**. CoreAnimation no recibe escena porque SpringBoard no completa el arranque.

### Causa del bloqueo de chronod: liveactivitiesd sin AppleKeyStore (análisis estático)

- `com.apple.sessionservices` lo ofrece **com.apple.liveactivitiesd** (`/System/Library/PrivateFrameworks/SessionCore.framework/Support/liveactivitiesd`, OS 044-76040-038, `KeepAlive.Crashed`, `ThrottleInterval 3`, sin `RunAtLoad`). Es el daemon que C14 mostró muriendo en bucle por EXC_BREAKPOINT y que launchd limita ("exceeded successive crash limit"). Por eso la petición de chronod queda retenida en launchd.
- PCs de trap de los informes .ips: **0x1c27524f8** y **0x1d0f3a4f8** (dos arranques). Misma instrucción con distinto slide; candidatos coherentes con slides plausibles (`tools/dsc/find_trap.py`): **SessionSyncEngine +0x1d4f8** y **SessionPushNotifications +0x154f8** (marcos de SessionCore usados por liveactivitiesd).
- En SessionSyncEngine el `brk #1` es un *force unwrap* del resultado de **MobileKeyBag +0x194dc = `MKBEventsRegister`** (`tools/dsc/stub.py`). Ese código original hace `IOServiceMatching("AppleKeyStore")` + `IOServiceGetMatchingService` y, si no existe, registra "failed to find %s service" y devuelve NULL. **Este port no tiene SEP ni AppleKeyStore**, así que liveactivitiesd muere siempre.
- Cadena completa: **SpringBoard ⟶ chronod ⟶ com.apple.sessionservices ⟶ liveactivitiesd (trap por falta de AppleKeyStore)**.

### C20 (preparación): servicio AppleKeyStore de estado (NativeKeyStoreEvents)

Sheng resolvió esto mismo con **NativeKeyStoreEvents** (`sheng-aks=1`). Commit **ec77a2b**, run **40794291176**:

- `ci/NativeKeyStoreEvents.cpp`: copia **idéntica** del submódulo fijado de UniXNU (árbol e59bac4a, blob **233d433f**, SHA256 **273b030a…**), verificada al copiarla al árbol de compilación. Publica la clase `AppleKeyStore` (la que busca MKBEventsRegister) y un user client que responde con verdad para este sistema: sin keybag, sin código, desbloqueado desde el arranque (selectores 0/4/5/9/12/13/26/27/55/101/102 sin salida, 7 lock state, 14 system handle 0, 17/35 estado DER). **Rechaza todo selector de claves, keybag o protección de datos; no protege nada**.
- `X910LegacyDisplayProbe.cpp`: con **`x910-aks=1`**, y solo si no existe ninguna clase AppleKeyStore, registra el servicio tras montar Data y antes de launchd (en `x910_display_after_data`, antes de la espera de IOSurface). La instantánea añade `AKS stage/st/opens/calls/refused` y selectores usados.
- `build-x910-display-ci.py`: compila y prepara NativeKeyStoreEvents como los demás drivers propios (inicializador propio exportado, instrucciones verificadas).
- Menú preparado (copia previa **config/x910-ufs-root-before-c20.toml**), SHA256 **55970afb06230da497d826fc4f26f6d19a8bb42707cbd77b72be239d9e11a642**: entrada 1 con `x910-aks=1` y **sin** informe temporizado (`x910-userland-probe=0`, UI EXIT activo) para no interrumpir una posible interfaz; nueva entrada **1b** idéntica con `x910-userland-probe=300` para diagnóstico.

### C20 instalado (29 oct.)

El propietario devolvió la tablet a TWRP con otro boot instalado (preimagen **d94fd612…**, el boot Ubuntu) y pidió volver a poner el que toca **sin backup**. Flasheado **UEFI v27** `SM-X910-UEFI-UFS-UniXNU-DEBUG-20261026-v27-keep-ufs-awake-boot.img` (**358e8a72…**) con las mismas comprobaciones que el 28 (TWRP, SM-X910, X910XXS5CYG1, sda21, 100 663 296 bytes, preimagen, candidato en tmpfs) y relectura completa **358e8a72…**. Registro **artifacts/flashes/sm-x910-20261029T133407Z/record.json**.

CI **40794291176 / ec77a2b**, artefacto **q2q-xnu-source-58**. Kernel **a250e1f437dd43740b8868387a722644f26cf96efba8af2f48c025c57919b4e0** (contiene el servicio, `x910-aks` y la línea AKS). ADT/trust cache idénticos; auditorías de display y pila PASS; QEMU de restauración PASS (solo registro de pantalla; no ejecuta keybag ni userland). Tras un reinicio de WSL se restableció el bind `/mnt/x910-ipados` sin borrar datos. Despliegue con `--previous artifacts/xnu-ufs-root-c19/deploy-20261029T001448Z/record.json` y menú **3a3b2442… → 55970afb…**; relectura ESP: kernel **a250e1f4…**, semilla **f0c7c380…**, menú con `x910-aks=1` en las entradas 1 y 1b. Registro **artifacts/xnu-ufs-root-c20/deploy-20261029T133425Z/record.json**. Reinicio solicitado (código 0), dispositivo ausente. **Resultado pendiente**: entrada 1, esperar unos 5 min; si la pantalla no cambia, reiniciar y probar la 1b para el informe a 300 s (línea AKS y REPLY).

### Resultado C20

Entrada 1 (sin informe): pantalla sin cambios tras casi 10 min. Entrada **1b**, foto **artifacts/native-ram-block-diagnostic/c20-hardware-1b.webp** (300 s):

- **AKS stage=3 st=0 opens=85 calls=478 refused=0**: el servicio AppleKeyStore propio se registró y lo usan los daemons. Selectores: 0:85, 7:85, 14:3, 17:160, 26:1, 27:1, 35:83 correctos; **10:51e, 31:7e, 43:2e** fallan como se diseñó (operaciones de keybag no ofrecidas).
- SpringBoard[27] T0 sigue esperando: `REPLY link=4 holder=97` = **chronod[97]**. chronod T0 espera `com.apple.sessionservices`, pero ahora `ts=1b3/48/3`: flag THREAD (0x08) + SENDPORT (0x40), **heredero el hilo tid 0x1b3**. En C19 era launchd (servicio no lanzado). Interpretación: **liveactivitiesd ya arranca y recibió la petición**, pero el hilo que la atiende no contesta: está bloqueado en otra cosa. `REPLY link=1` (enlazado a puerto), sin titular en ningún espacio ni mensaje encolado. Coherente con un mensaje ya extraído por el hilo receptor.
- Display/IOMFB sin cambios (SWAP/VSYNC 0); 505 comprobaciones de firma sin rechazos.

Siguiente: localizar el proceso del hilo 0x1b3 y su pila.

Lectura de solo lectura del log de launchd en Data (`tools/scan_x910_launchd_jobs.py`, `c20-launchd-jobs.json`; varios arranques mezclados, separados por pid y página): en el arranque C19 (`chronod[98]`), liveactivitiesd moría por **SIGTRAP a los ~80 ms** en bucle con *throttling* exponencial. En los dos arranques C20 (`chronod[97]` con `liveactivitiesd[96]`, y `chronod[96]` con `liveactivitiesd[98]`), **liveactivitiesd arranca y no vuelve a registrar salida**. Confirmado: el servicio AppleKeyStore eliminó ese fallo. Queda que el hilo que atiende `com.apple.sessionservices` no responde.

### C21 (preparación): seguir la cadena de esperas entre procesos

Commit **8f19247**, run **40886245683**. En la ventana KDP, cada espera añade a una lista de seguimiento (hasta 4 procesos): titular del derecho de respuesta, tarea en la que está bloqueada y **proceso del hilo heredero del turnstile** (tid buscado en todas las tareas). El informe imprime SpringBoard (hilo principal) y después cada proceso de la cadena, empezando por el hilo que bloquea al anterior. Se quitan backboardd y los contadores por proceso para caber en pantalla. `git apply` en orden CI y reversión correctos.

### C21 instalado

CI **40886245683 / 8f19247**, artefacto **q2q-xnu-source-59**. Kernel **98945719afee0cfca0bd0543dcfc3995765600ef4bd7fbc6e42ba2c8a95efce9**. ADT/trust cache idénticos; auditorías de display y pila PASS; QEMU de restauración PASS (solo registro). Boot comprobado **358e8a72…** (v27). Despliegue con `--previous artifacts/xnu-ufs-root-c20/deploy-20261029T133425Z/record.json`; relectura ESP: kernel **98945719…**, semilla **f0c7c380…**, menú **55970afb…** sin cambio. Registro **artifacts/xnu-ufs-root-c21/deploy-20261029T140516Z/record.json**. Reinicio solicitado (código 0), dispositivo ausente. **Resultado pendiente**: entrada 2 (1b), informe a los 300 s.

### Resultado C21: ciclo de esperas XPC liveactivitiesd → contextstored → locationd

Foto **artifacts/native-ram-block-diagnostic/c21-hardware.webp** (entrada 1b, 300 s). AKS stage=3, 85 aperturas, 488 llamadas. Cadena seguida por el kernel:

- **SpringBoard[27] T0** → `REPLY holder=97` (**chronod**).
- **chronod[97] T0** → `com.apple.sessionservices`, `ts=1ce/48/3`: heredero el hilo 0x1ce, que es **liveactivitiesd[96] T0**. chronod T1 espera otra respuesta (ts=61/10/2).
- **liveactivitiesd[96] T0** (tid 1ce, el hilo principal ya no se estrella) → **`com.apple.coreduetd.context`**, `ts=1fc/48/3`: heredero el hilo 0x1fc de **contextstored[56]**. T1 en espera de tipo 0x10 (workloop).
- **contextstored[56] T0** (tid 1fc) → **`com.apple.locationd.registration`**, `ts=39a/48/4` (hilo 0x39a, locationd).

Es exactamente el ciclo de esperas XPC síncronas que sheng documentó en hardware ("identityservicesd, contextstored and locationd in a cycle of synchronous XPC waits"). Sheng lo resolvió con **`sheng-lite=1`**: deshabilita en launchd identityservicesd, locationd, CommCenter, bluetoothd y otros daemons de red/iCloud/fotos sin uso en esta tablet (y fairplayd.A2, passd, obliteration por bucles de fallo). Las búsquedas de esos servicios fallan en vez de colgarse. Esa política ya está en el kernel X910 (`X910WatchdogPolicy.inc`, mismo `lite_jobs` que sheng) y escribe solo `/private/var/db/com.apple.xpc.launchd/disabled.plist` en Data. Etiquetas comprobadas en las LaunchDaemons originales (`com.apple.locationd` ofrece `com.apple.locationd.registration`).

### C22: menú con sheng-lite=1 (kernel C21)

Sin recompilar. Menú (copia previa **config/x910-ufs-root-before-c22.toml**), único cambio ` sheng-lite=1` en las entradas 1 y 1b: **55970afb… → 54b913a40e51ff951f8a3b5138ded8a11d8d1ca5d91c1e58a9bae81733b9725b**, desplegado con preimagen y relectura; kernel ESP **98945719…**, semilla **f0c7c380…**, boot **358e8a72…** comprobados. Registro **artifacts/xnu-ufs-root-c21/menu-c22-20261029/record.json**. Reinicio solicitado (código 0). **Resultado pendiente**: entrada 1 (sin informe) para ver si aparece la interfaz; si no cambia, entrada 2 (1b).

## HITO 29 oct. 2026: SpringBoard original dibujado en la Galaxy Tab S9 Ultra

Resultado físico C22 (kernel C21 **98945719…** + menú **54b913a4…** con `sheng-lite=1`, entrada 1): foto **artifacts/native-ram-block-diagnostic/c22-hardware-springboard.webp**. El propietario confirma la **interfaz original de iPadOS 17.7.11 dibujada en el panel**: pantalla de bienvenida del asistente («dobar dan» animado, «Pritisnite Home za otvaranje» = «Pulse Inicio para abrir», en croata), barra de estado arriba e icono de información abajo a la derecha. Todo es código Apple sin modificar, compuesto por CoreAnimation por CPU y copiado al GOP por NativeLegacyDisplay. Sin táctil.

Lo que lo desbloqueó, en orden: escala MobileGestalt (C14), servicio AppleKeyStore de estado (C20) y política `sheng-lite=1` contra el ciclo XPC liveactivitiesd → contextstored → locationd (C22).

Observaciones del propietario: **muy lento (<1 fps)**; la barra de estado muestra **«iPod»** en vez de iPad; aparece el asistente de configuración (Setup) a pesar de que la semilla lo marcaba como completado.

## Tras el hito: Setup, identidad, rendimiento y táctil (29 oct., trabajo autónomo)

Orden acordado con el propietario: 1) saltar Setup, 2) «iPod» → iPad, 3) rendimiento, 4) táctil.

### 1. Por qué aparece Setup

`BYSetupAssistantNeedsToRun` (SetupAssistant.framework, analizado con `tools/dsc/annotate.py`): lee `ForceNoBuddy` solo en builds internas (dominio creado únicamente si `os_variant_has_internal_content`), después SetupDone, TVSetupVersion, multiusuario, ManagedConfiguration, SetupVersion (> 10) y los indicadores de mini-buddy de `purplebuddy.notbackedup`. La semilla Data **ya contiene** todas las preferencias de ios-sweet v14 (SetupDone, SetupFinishedAllSteps, SetupVersion 11, mini-buddy false, MCForceShowCloudConfigurationUI false, LockdownActivationIndicatesCloudConfigurationAvailable false, LastSystemVersion). Lo que falta, comparado con ios-sweet y sheng, es la **activación**: ios-sweet no salta Setup hasta que `mobileactivationd` da el dispositivo por activado, y lo consigue (igual que sheng) con la tupla de seguridad de `/chosen` (`certificate-production-status 0`, `effective-production-status-ap 0`, `certificate-security-mode 1`, `effective-security-mode-sep 1`), que lleva a la rama nativa «Hactivation» sin registro de activación.

### 2. «iPod»

El ADT X910 tenía la raíz `model = "SM-X910-bootstrap"`. `hw.product` sale de ahí y MobileGestalt compara su prefijo con iPhone/iPod/iPad: cae en iPod. Sheng usa `model = "iPad7,1"`, `target-type = "J120"` y un `/product` con artwork de iPad Pro 12,9″. Para la petición del propietario (**iPad grande sin botón de inicio**): sheng publica `/buttons` **sin `menu`** y `home-button-type = 2` (no mecánico), con el mismo iPadOS de iPad7,1. Es la forma ya probada en su hardware de tener la interfaz sin botón de inicio sin cambiar de firmware.

`tools/prepare_ufs_root_adt.py` gana `--ipad-identity`, `--unique-chip-id/--chip-id` (semilla de software para IOPlatformUUID; aquí `0x<unique-chip-id>`/`0x8011`) y `--cpu-regs/--psci-method`, con los mismos valores que `make-sheng-adt.py`. Sin opciones reproduce exactamente el ADT anterior (**ded2a31d…**, comprobado).

### 3. Rendimiento

Sheng es la **Xiaomi Pad 6S Pro, mismo SoC SM8550**. Nuestro kernel ya incluye **ArmCpu** (versión fijada `1951cc8`, la misma que tiene `sheng-smp`), así que el SMP necesita `/cpus` con los 8 núcleos (MPIDR 0x000–0x700; A510 ×3, A715 ×4, X3), `/psci` con `smc` (confirmado en `sm8550.dtsi`), `sheng-smp=1`, `armcpu-spi-ipi=1` y quitar `cpus=1`. Frecuencias: **CpuFreqProbe.cpp** fijado de sheng (dominios EPSS 0x17d91000/92000/93000 y L3 0x17d90000, mismas direcciones en `sm8550.dtsi`) con `sheng-cpufreq=3`, reintentado cada segundo durante 2 min para votar cada clúster en cuanto arranque.

### C23 (preparación)

Commit **4a66062**, run **40898102146**: cpufreq de sheng compilado en el archivo del display; informe con líneas **SMP** (pasos y códigos PSCI de ArmCpu) y **CPUFREQ**; `x910-skip-setup=1` reescribe antes de launchd `com.apple.purplebuddy.plist` y `.notbackedup.plist` del usuario mobile con los valores de ios-sweet. ADT con `--ipad-identity --unique-chip-id <unique-chip-id> --chip-id 8011 --cpu-regs 0,0x100,…,0x700`. Menú (previo **config/x910-ufs-root-before-c23.toml**) **1e0bdcaf…**: entrada 1 iPad + 8 CPU + cpufreq, sin informe; 1b igual con informe a 300 s; 1c identidad iPad con 1 CPU como respaldo. Las tres con escala 2 (aspecto de iPad Pro 12,9″) y `x910-skip-setup=1`.

### 4. Táctil

Datos y plan en **docs/touch-x910-plan.md**: Goodix GT9916 en I2C4 (SE4 de `qupv3_id_0`, 0xa90000, **solo GPI**, GPI_DMA1 0xa00000), IRQ GPIO 25, reset GPIO 24, LDO14B/LDO12B, eventos Samsung de 16 bytes, y reutilizar la parte HID de sheng. La etapa 1 (sonda de solo lectura `x910-touch-probe=1`: relojes GCC, GPIO 24/25 y, solo con relojes encendidos, firmware y modo del SE4) queda preparada para el siguiente candidato.

### C24 instalado (C23 + sonda táctil)

C23 (**4a66062**, run **40898102146**, kernel **2cc6b4b6…**) compiló y pasó auditorías, pero se instaló directamente C24, que lo incluye: commit **2768983**, run **40899974932**, artefacto **q2q-xnu-source-61**, kernel **fcd447435ca04c9d384a9c3fddef1d9f523ed669b4485f8eafc2ad843af8ebaa**, ADT nuevo **5a6e9bb681e616a15f5e6a508d6ca5b8d7ab2675a55f3196896fb291a8130411** (identidad iPad sin botón, activación, 8 CPU + PSCI, `kern.maxvnodes`), trust cache **7416ca4f…** sin cambio. Auditorías de display y pila PASS; QEMU de restauración PASS (no cubre SMP, identidad ni Setup). Boot **358e8a72…** (v27) comprobado. `update_ufs_root.py --previous artifacts/xnu-ufs-root-c21/menu-c22-20261029/record.json` (kernel y ADT sustituidos, relectura correcta) y menú **54b913a4… → 5c30ac787120b9356e22df85a87f5c2f58b291bb4aa81350a10d3d357f3de730** (1b con `x910-touch-probe=1`). Relectura ESP independiente: kernel **fcd44743…**, ADT **5a6e9bb6…**, trust cache **7416ca4f…**, semilla **f0c7c380…**, menú **5c30ac78…**. Registro **artifacts/xnu-ufs-root-c24/deploy-20261029T152840Z/record.json**. Reinicio solicitado (código 0); el menú espera la elección del propietario.

**Pruebas pendientes del propietario**:
1. **Entrada 1** (iPad, 8 CPU, cpufreq, sin informe): esperar 3–5 min. Esperado: pantalla de bloqueo/escritorio en vez de Setup, barra de estado «iPad», indicador de inicio en lugar de «pulsa Inicio», más fluidez.
2. Si no arranca o se cuelga sin interfaz: **entrada 2 (1b)**, informe a 300 s con líneas **SMP**, **CPUFREQ**, **TOUCH** y AKS. Fotografiar.
3. Si la 1 falla antes de la interfaz: **entrada 3 (1c)**, misma identidad con 1 CPU, para separar SMP del resto.

### C24, resultado en hardware: pantalla de bloqueo (29 oct. 2026)

**Hardware real, entrada 1** (iPad, 8 CPU, cpufreq, sin informe): SpringBoard muestra la **pantalla de bloqueo** («Wednesday, December 31», 5:56) en lugar del asistente Hello, con el **indicador de inicio** inferior (interfaz sin botón de inicio, `home-button-type 2`) e icono de batería en la barra de estado. Conclusiones:
- **Setup saltado**: la tupla de activación de `/chosen` y `x910-skip-setup=1` bastan; Setup ya no aparece.
- **Identidad iPad sin botón**: confirmada por el indicador de inicio (antes «pulsa Inicio» / «iPod»).
- **SMP**: la entrada 1 arranca hasta la interfaz con `sheng-smp=1` y sin `cpus=1`, así que el arranque con 8 CPU no rompe nada; la ganancia de fluidez no se puede medir en una pantalla estática.
- La fecha (31 dic.) indica que no hay RTC: el reloj parte de la época. La batería aparece en rojo porque no hay medidor de carga (sin valor real).

Siguiente: **entrada 2 (1b)** para el informe a 300 s con líneas SMP, CPUFREQ y TOUCH (datos de la etapa 1 del táctil).

### C24, entrada 2 (1b): congelado en la manzana

**Hardware real**: tras el texto de arranque aparece la manzana (estirada en horizontal) y sigue igual pasados más de 6 min; no llega el informe de 300 s. Lectura de solo lectura del log de launchd en Data (`tools/scan_x910_boot_window.py`, nuevo; `c24-1b-window.json`, `c24-all-window.json`): solo constan tres arranques con `boot-mode set` (16:01:26, 16:01:35 y 17:43:28). El de 17:43 dura hasta 18:00:28 e incluye la hora de la foto de la entrada 1 (5:56 p. m.; timed restaura la última hora guardada, no hay RTC). **El arranque 1b no escribió ninguna línea**: se detuvo antes de launchd. Las escrituras de Data persisten casi al instante (la entrada 1 conserva líneas hasta su reinicio manual), así que no es pérdida de caché. Lo único que 1b ejecuta antes de launchd y la entrada 1 no es **`x910_touch_probe`** (en `x910_display_after_data`): una de sus lecturas MMIO colgó el bus sin pánico visible.

### C25 instalado: sonda táctil diferida y por niveles

Commit **4b1e485**, run **40924374559**, artefacto **q2q-xnu-source-62**, kernel **8a5812421bd9c37aff14b01352fe803bdcdd182337785058dd00886352bb9da1**; ADT **5a6e9bb6…** y trust cache **7416ca4f…** sin cambio. Auditorías de display y pila PASS; QEMU PASS (no ejecuta la sonda). La sonda se programa con un thread call **120 s después de Data** (interfaz ya visible; si se cuelga, queda congelada la pantalla de bloqueo) y por niveles: `x910-touch-probe=1` solo CBCR de GCC y TLMM 24/25; `=2` añade las palabras del SE4. La línea es `TOUCH lv= st=`, con el contador avanzando por lectura completada (2–6 relojes, 7–8 GPIO, 9–10 SE4). Despliegue con preimagen y relectura; menú **5c30ac78… → ff09c18402173d19b09e846c09c2d28538ff64d5160026613647572aac8562da** (copia previa `config/x910-ufs-root-before-c25.toml`): 1 sin cambio; **1b** informe 300 s sin sonda (SMP/CPUFREQ); 1c 1 CPU; **1d** informe + `x910-touch-probe=1`. Registro `artifacts/xnu-ufs-root-c25/deploy-20261029T175842Z/record.json`. Boot v27 **358e8a72…** y semilla **f0c7c380…** sin cambio.

**Pruebas pendientes**: entrada 2 (1b) → foto del informe a los 300 s; después entrada 4 (1d) → si a los ~2 min la pantalla se congela, lo indica; si no, foto del informe a 300 s (línea TOUCH).

### C25 en hardware y C26 instalado: informe a archivo en Data

**Hardware real, C25**: con las entradas 2 (1b) y 4 (1d) la tablet llega a la pantalla de bloqueo, igual que la entrada 1, pero **no aparece ningún informe**. El informe temporizado se presentaba con un `panic()`; con 8 CPU y SpringBoard dibujando, esa pantalla no llega a verse. En la 1d la sonda táctil diferida tampoco congeló la interfaz visible (sin datos aún).

C26: commit **e93aae6**, run **40928540006**, artefacto **q2q-xnu-source-63**, kernel **9256f0df0353711b8b985808526d8913be2d6e7c355912adbcff9ddd89ce4a8c**; ADT **5a6e9bb6…** y trust cache **7416ca4f…** sin cambio; auditorías y QEMU PASS. Con `x910-userland-probe-file=1` el hilo del informe escribe, en lugar de entrar en pánico, `/private/var/db/x910-report.txt` (vnode_open/vn_rdwr con IO_SYNC, contexto del kernel), 15 rondas a un minuto, sin captura de pilas (su ventana de depurador no es segura con otras CPU activas). Bloques `X910REPORT-BEGIN … X910REPORT-END` con líneas de display, SMP, CPUFREQ, TOUCH y AKS. Lectura en TWRP: **tools/scan_x910_report_file.py** (escaneo de bytes del almacén SHNGDATA). Menú **ff09c184… → 738f8baaa1b385ec7d7ecd80066c62b1c779c6e637d9248458bfe770120f9033** (previo `config/x910-ufs-root-before-c26.toml`): 1b y 1d con `x910-userland-probe=150 x910-userland-probe-file=1`. Registro `artifacts/xnu-ufs-root-c26/deploy-20261029T183012Z/record.json`.

**Prueba pendiente**: entrada 4 (1d), esperar ~5 min en la pantalla de bloqueo y volver a TWRP para leer el archivo.

### C26 en hardware: primer informe desde Data (SMP y cpufreq confirmados)

**Hardware real, entrada 4 (1d)**: la manzana sigue más de 8 min. Lectura en TWRP (`scan_x910_report_file.py`, **c26-report-file.json**): bloque `round=5` (escrito al menos cinco veces; `uptime` se calcula con mach_absolute_time, que no empieza en 0 en este arranque):
- **SMP req=1 run=7 conduit=1 step=07777777 rc=0 ×7**: **los 7 núcleos secundarios arrancan por PSCI**; 8 CPU en marcha. Confirmado en hardware.
- **CPUFREQ**: d0 **2016 MHz**, d1 **2707 MHz** (voto 2803), d2 **2956 MHz**, L3 **1804 MHz** (stage 2). Frecuencias máximas sin turbo en los tres clústeres. Confirmado.
- **AKS** stage 3, 100 aperturas, 765 llamadas, sin rechazos.
- **TOUCH lv=1 st=8** (lecturas completas, sin cuelgue a los 120 s): CBCR `wrap1_s4` **0x80004000 (CLK_OFF)**, `m_ahb` 0, `s_ahb` **0x80000002 (CLK_OFF)**, `core` 0x4000, `core_2x` 0x4000; GPIO 24 CFG 1 / IN 0 y GPIO 25 CFG 1 / IN 0 (función GPIO, entrada con pull-down, nivel bajo). **El cargador deja el SE4 sin reloj y el GT9916 sin configurar, con reset en bajo.** La etapa 2 tiene que encender el reloj del SE4 y el AHB esclavo, alimentar las líneas y sacar el reset; no se lee el SE4 hasta entonces. Esto explica el cuelgue de C24: leer el SE4 con su reloj apagado bloquea el bus.
- **Display**: SWAP calls=1 frames=1. SpringBoard no llega a presentar.

Log de launchd de este arranque (18:58:04–19:05:04, `c26-all-window.json`): SpringBoard[26] y backboardd[56] arrancan y no salen nunca; `nfcd` busca `com.apple.accessibility.AXSpringBoardServer` cada ~5 s durante los 7 min, y nunca lo encuentra: **SpringBoard no termina de inicializarse**. En el arranque bueno de C24 (17:43) esas búsquedas paran a los ~45 s (SpringBoard listo). Antes de los 45 s, C26 no ejecuta nada nuevo respecto a C25 (informe a 150 s y sonda a 120 s). Hipótesis: **carrera no determinista con 8 CPU** en el arranque de SpringBoard. Hay que repetir para medir la frecuencia.

### C26, repetición de la entrada 4: pantalla de bloqueo

**Hardware real**: misma versión, sin cambios; esta vez llega a la pantalla de bloqueo. Informe (`c26b-report-file.json`, round 3, uptime 434 s): **SWAP 11/11 frames=11** (SpringBoard presenta; un fotograma por cambio, el reloj cambia cada minuto), SMP 7/7, CPUFREQ igual que antes, TOUCH idéntico (`s4` y `s_ahb` apagados, GPIO 24/25 en bajo), AKS con 958 llamadas e incluye los selectores 8 y 32 (no implementados; error esperado), que el arranque fallido nunca llegó a pedir. Log de launchd (`c26b-all-window.json`; arranque desde 16:03:09, timed no restauró la hora): las búsquedas de `AXSpringBoardServer` paran hacia **16:06 (~3 min)**, frente a ~45 s en el arranque bueno de C24 y más de 7 min sin terminar en el fallido. **Conclusión**: el fallo de la manzana es intermitente con la misma versión. El tiempo de arranque de SpringBoard con 8 CPU varía mucho (45 s, ~3 min, >7 min). Sin causa determinada todavía; candidatos: carrera con SMP o espera lenta de algún servicio.

### C27 instalado: etapa 2 del táctil

Commit **6014bba**, run **40961488243**, artefacto **q2q-xnu-source-64**, kernel **5086d640a9ac4406c1ee57002352ac768bc8ab33e9a9d20dd559a44a5b9224d6**; ADT **5a6e9bb6…** y trust cache **7416ca4f…** sin cambio; auditorías y QEMU PASS. Diseño en `docs/touch-x910-plan.md` (Resultados): con `x910-touch-probe=2`, a los 120 s se lee el voto GCC y el RCG del SE4, se libera el reset (GPIO 24 a 1) y se muestrea la IRQ (GPIO 25) durante 3 s. Después se votan los relojes `wrap1_s4` y `wrap_1_s_ahb` y, solo si arrancan, se leen las palabras del SE4. Cada paso se guarda en el archivo de informe (`round=0 … touch`, línea `TOUCH2`). Menú **738f8baa… → a0301c2df8724da2f75619d50d9ff07d72178b87a29b6c9f705df001e01008e8** (previo `config/x910-ufs-root-before-c27.toml`; solo 1d pasa a `x910-touch-probe=2`). Registro `artifacts/xnu-ufs-root-c27/deploy-20261029T220518Z/record.json`.

**Prueba pendiente**: entrada 4 (1d), ~5 min en la pantalla de bloqueo, TWRP y `scan_x910_report_file.py`.

### C27 en hardware: reloj del SE4 sí, táctil sin alimentación

**Hardware real, entrada 4**: pantalla de bloqueo ~10 min, sin cuelgue. Informe (`c27-report-file.json`, round 8): `TOUCH2 st=28 vote=44200380 rcg=80000000/100000 clk=4000/80000002 irq=-1/0/0/0/3`.
- Votos **bit 26 y bit 21** puestos en `0x152008`. El reloj **`wrap1_s4` arranca** (CBCR 0x80004000 → 0x4000).
- `wrap_1_s_ahb` sigue leyendo 0x80000002: bit 1 = HW_CTL. Es una rama con **gating por hardware** (`hwcg` en gcc-sm8550.c, cuya comprobación de parada se salta Linux), así que CLK_OFF en reposo es normal. Por eso st=28 y no se leyó el SE4.
- RCG del SE4: CMD 0x80000000 (raíz apagada antes del voto), CFG 0x100000 (fuente XO, sin divisor: 19,2 MHz).
- **GPIO 24 = 3** (salida a 1, leída 1): reset liberado. **GPIO 25 nunca sube en 3 s** (0 muestras altas, 0 flancos): el GT9916 **no está alimentado**. El cargador no vota LDO14B/LDO12B.

### C28 (preparado): etapa 3, alimentación por RPMh

Commit **fd606ed**, run **40965314991**. Con `x910-touch-probe=3`: búsqueda de `ldob12`/`ldob14` en cmd-db (0x81c60000, fuera de la RAM de XNU, que está por encima de 4 GiB). Peticiones RPMh solo activas por el TCS 0 del DRV2 de apps (0x17a20000 + 0xd00): tensión 1800/3200 mV, modo HPM (7) y habilitación, con respuesta y espera a completarse. Formatos de cmd-db.c, rpmh-rsc.c (v2.7/v3.0 según `RSC_DRV_ID`) y qcom-rpmh-regulator.c. Después: reset a 0 durante 10 ms y a 1, muestreo de IRQ 3 s, votos de relojes (s_ahb válido con voto y HW_CTL) y lectura del SE4. Línea nueva `RPMH rsc= ldo14= ldo12= cmd=`. Menú: la 1d pasa a `x910-touch-probe=3` (previo `config/x910-ufs-root-before-c28.toml`).

C28 instalado: artefacto **q2q-xnu-source-65**, kernel **e0b2157e9caaec6ec779105788b9de205542ae0d5c2b4cf55366b08d0b617e63**; ADT y trust cache sin cambio; auditorías y QEMU PASS (QEMU no ejecuta la sonda). Menú **a0301c2d… → bead80fb310c1e4c9e6c79f43b6d6d0afe5a38e0c5177f79119794612a31f510**. Registro `artifacts/xnu-ufs-root-c28/deploy-20261029T223342Z/record.json`. **Prueba pendiente**: entrada 4, ~5 min, TWRP.

### C28 en hardware: GT9916 alimentado y vivo

**Hardware real, entrada 4** (pantalla de bloqueo, `c28-report-file.json` round 4):
`RPMH rsc=30000/1/0 ldo14=41a00 ldo12=40b00 cmd=10101 ×6` · `TOUCH2 st=23 irq=0/57/1/0/3 se=303/1/0/20102864`.
- **RSC v3.0** (`RSC_DRV_ID` 0x30000). TCS 0 libre (status 1, enable 0). cmd-db válido: **ldob14 = 0x41a00**, **ldob12 = 0x40b00**. Los seis comandos RPMh (tensión, modo HPM, enable × 2) **completados** (0x10101 = emitido + completado). **Primera escritura RPMh propia desde XNU, sin efectos visibles en el resto del sistema.**
- **GPIO 25 alto desde la primera muestra** tras soltar el reset y, a los ~28 ms (57 muestras), **baja y se queda en bajo** (1 flanco): el GT9916 arranca, deja la línea en reposo alto y después **afirma la interrupción**, en nivel bajo hasta que se atienda por I2C. **El controlador está vivo.**
- SE4 con relojes en marcha (s_ahb con HW_CTL y voto): **GENI_FW_REVISION 0x303** (protocolo 3 = I2C, versión 3); **GENI_IF_DISABLE 1**: FIFO deshabilitado, solo GSI/GPI, como decía el DTS. STATUS 0. HW_PARAM_0 0x20102864.
- Etapas 1–3 completas. Siguiente: **etapa 4, transporte I2C con GPI** (anillos GPI en GPI_DMA1 0xa00000, SE4 en modo GSI, pines 44/45 en función 1 `qup1_se4`) para leer IC_INFO.

### C29 instalado: etapa 4, primera lectura I2C por GPI

Commits **30b33e5** + **c78672f** (el primero no compiló: `-Wdeprecated-anon-enum-enum-conversion` al combinar `kIODirectionInOut|kIOMemoryPhysicallyContiguous`, corregido con conversión a `IOOptionBits`), run **40970909506**, artefacto **q2q-xnu-source-67**, kernel **ac74f9029c1de19a4b444c2786ab39b7f8d5baa63de056a1e30cd8213cb2f563**; ADT y trust cache sin cambio; auditorías y QEMU PASS. Con `x910-touch-probe=4`, tras la etapa 3:
1. GPIO 44/45 en función 1 (`qup1_se4`) con pull-up.
2. SE4 en modo GPI (`SE_GENI_DMA_MODE_EN` y `SE_GSI_EVENT_EN`).
3. Primer GPII libre de 1–4 en GPI_DMA1 (bloque − 0x10000), con anillo de eventos (256 × 16 B) y canales TX/RX (64 TRE) emparejados al SE 4, protocolo I2C (3), asignados y arrancados por sondeo del estado.
4. Escritura de la dirección big-endian `0x00010014` (CONFIG0 400 kHz / GO write con stretch / DMA, IEOT) y lectura enlazada de 32 bytes (GO read con LINK + DMA RX).

Búfer físicamente contiguo, con limpieza de caché en cada entrega; dirección física sin IOMapper. Línea `TOUCH4` con GPII, estados, registro de error, eventos y bytes leídos. Menú **bead80fb… → eb66290055af8a500f6e8d920a44c50e93b8f00a9745a6cf9b4dcaf38f3c6d07** (previo `config/x910-ufs-root-before-c29.toml`). Registro `artifacts/xnu-ufs-root-c29/deploy-20261029T231752Z/record.json`. Riesgo conocido: el SMMU de apps (SID 0xb6 del GPI) puede bloquear el DMA; se vería como evento de error o sin eventos.

### C29 en hardware: reinicio al lanzar el primer DMA

**Hardware real, entrada 4**: manzana un rato y **reinicio espontáneo**. Informe (`c29-report-file.json`, `round=0 … touch` a 183 s): etapas 2–3 iguales que en C28 (RPMh correcto, IRQ viva, SE4 0x303/FIFO off). `TOUCH4 gpii=1 step=3 phys=a0def2000`: pines, modo GPI del SE4, GPII 1 con anillo de eventos y ambos canales **asignados y arrancados**. No hay ningún guardado posterior: el sistema murió **al tocar el doorbell TX**, cuando el GPI empezó a leer los TRE de memoria. Hipótesis principal: el GPI accede a través del **SMMU de apps (stream 0xb6)** y, sin entrada para ese stream, el fallo de stream sin coincidencia lleva a un reinicio del sistema.

### C30 (preparado): bypass del SMMU para el stream del GPI

Commit **e2526fe**, run **40973070600**. Con `x910-touch-probe=5`, antes de la etapa 4: lectura de `sCR0`/`IDR0`/`IDR1` y de cualquier grupo que ya coincida con 0xb6. Después, **solo en un grupo libre** (nunca se modifica uno existente), S2CR BYPASS con relectura. Si el firmware tiene la peculiaridad de convertir BYPASS en FAULT, se usa traducción por el último banco de contexto con SCTLR 0 y CBAR S1-trans/S2-bypass (como `arm-smmu-qcom`). Por último, SMR VALID|0xb6. El DMA solo se lanza con el bypass confirmado. Línea `SMMU` en el informe. Menú: 1d con `x910-touch-probe=5` (previo `config/x910-ufs-root-before-c30.toml`).

C30 instalado: artefacto **q2q-xnu-source-68**, kernel **a2289f22be381649fdcab79f05afea2f9e55ef682e37df42c5c3af0fdbf89c46**; ADT y trust cache sin cambio; auditorías y QEMU PASS. Menú **eb662900… → 60126511a23636d473b6d57127323dc4d4008abfd31b5e8e89cb7debf35b51da**. Registro `artifacts/xnu-ufs-root-c30/deploy-20261029T233637Z/record.json`.

### C30 en hardware: bypass del SMMU sin reinicio; canal TX en error

**Hardware real, entrada 4** (manzana; tablet a TWRP tras ~3 min). Informe `c30-report-file.json` (round 4, 376 s):
- `SMMU scr0=250406 id0=4c017e69 id1=60000046 match=-1 slot=10 s2cr=45 quirk=1 cbar=0 step=3 smr=800000b6`.
  - sCR0 con **USFCFG** (bit 10): los streams sin grupo **fallan**; esto explica el reinicio de C29.
  - 105 grupos (0x69), páginas de 4 KiB, 128 páginas globales, 70 bancos de contexto.
  - Ningún grupo existente para 0xb6. Firmware **con la peculiaridad BYPASS→FAULT**, así que se usa el banco 69 (CBAR antes 0) con traducción desactivada. Grupo libre 10: S2CR 0x45 (TRANS → CB 69), SMR 0x800000b6.
  - **Sin reinicio**, el sistema sigue vivo (round 4).
- `TOUCH4 gpii=1 st=10f0001a/10200112/10110012 step=98 err=4006010`:
  - Canal **TX en estado 0xf (error)**; RX iniciado (2); anillo de eventos asignado (1).
  - Ningún evento recibido.
  - Registro de error 0x04006010: con el formato GSI (ARG3/ARG2/ARG1/CODE/VIRT_IDX/TYPE/EE), **código 6 = NON_ALLOCATED_EVT_ACCESS**, ARG2 1, tipo 4, EE 0, índice virtual 0.
- Hipótesis: el canal procesa los TRE y falla al publicar su evento de fin (IEOT) por un anillo que no reconoce.

C31 (commit **4d31156**, run **40976744705**) guarda tras la etapa 4 el estado completo para el informe (líneas `GPIDUMP`):
- contextos de ambos canales y del anillo de eventos (0x00–0x34);
- estados de interrupción del GPII;
- registros GENI/DMA/GSI del SE4;
- las primeras entradas del anillo TX.

C31 instalado: artefacto **q2q-xnu-source-69**, kernel **7a020b786e9dbc0dedb1f07fba096f6a1b43926c427ed07a1c7d8580fb69d9c6**; menú sin cambio (**60126511…**); auditorías y QEMU PASS. Registro `artifacts/xnu-ufs-root-c31/deploy-20261030T001015Z/record.json`.

### C31 en hardware: volcado del GPI

**Hardware real, entrada 4** (`c31-report-file.json`, round 1, 201 s; la interfaz presenta 9 fotogramas). Mismo resultado que C30: `step=98 err=4006010`, TX en estado 0xf, sin reinicio. Volcado `GPIDUMP`:
- TX: base 0xa_0def2000, longitud 0x400, **RP = base**, WP = base + 0x30 (3 TRE). **El canal entra en error al sonar el doorbell sin leer ningún TRE.**
- RX: iniciado, RP = WP = base.
- Anillo de eventos: estado 1, base 0xa_0def1000, longitud 0x1000, RP = base, WP = base + 0xff0, INTVEC 0xecbaac9f (Linux tampoco lo escribe).
- GPII: TYPE_IRQ 7 (control de canal, de eventos y global), SRC_CH_IRQ 3, SRC_EV_IRQ 1, GLOB_IRQ_STTS 1 (error), ERROR_LOG 0x04006010.
- SE4: STATUS 0, M/S_IRQ 0, DMA_MODE_EN 1, GSI_EVENT_EN 0xf, IRQ_EN 0, FW 0x303, IF_DISABLE 1, M_CLK_CFG 0x11.
- TRE en memoria correctos: CONFIG0 0x0318050c/…/2/0x220001 y GO 0x04005d01.

Todo lo programado coincide con el driver Linux. Hipótesis: el **GPII 1 pertenece a otro entorno de ejecución** (táctil seguro de Samsung u otro EE del firmware), que rechaza el anillo de eventos del EE de apps.

C32 (commit **596e64f**, run **40978770879**): la etapa 4 repite toda la secuencia en el siguiente GPII libre (2, 3, 4), con búfer nuevo, hasta que uno funcione. Línea `GPITRY` con GPII/paso/error/estado TX por intento.

### C32 (preparado, sin instalar): bypass del SMMU de sheng y varios GPII

El build intermedio 596e64f (solo varios GPII) se canceló y lo sustituyó **b09f9af**: run **40979630555**, artefacto **q2q-xnu-source-71**, kernel **96f4236cb675927ecc4820e26ba9b66fb6ee3ae63de0baed32252e07cb9df970**; ADT **5a6e9bb6…** y trust cache **7416ca4f…** sin cambio; auditorías de display y pila PASS; QEMU PASS (no ejecuta la sonda).

Causa probable del error de C30/C31: el banco de bypass (69) quedó con **CBA2R.VA64 a 0**. El GPI no podía llegar a las direcciones de 40 bits del búfer (0xa_0def…) y el canal TX fallaba en el primer acceso (RP sin moverse). Sheng resuelve lo mismo en el mismo SoC con `package/SmmuBypass.h`:
- CBA2R.VA64 a 1 en el banco;
- comprobación del rango DMA contra los anchos de IDR2;
- S2CR TRANSLATE antes que SMR;
- relectura de cada escritura.

Ahora se usa esa cabecera **idéntica byte a byte** (árbol sheng fijado d92e7996, SHA-256 450f59f9…, verificada por `ci-source-kernel.py`). El mapeo se planifica en cada intento con el búfer de ese intento. Si un GPII falla, la etapa 4 sigue probando GPII libres (2–4) y deja una línea `GPITRY` por intento.

**Instalación pendiente** de que vuelva la tablet: `update_ufs_root.py ../artifacts/xnu-ufs-root-c32 --previous ../artifacts/xnu-ufs-root-c31/deploy-20261030T001015Z/record.json`, con el menú sin cambio (**60126511…**, 1d con `x910-touch-probe=5`). Prueba: entrada 4, ≥3 min, TWRP.

Análisis de GPU a partir de sheng en **docs/gpu-x910-plan.md**. Incluye dos decisiones que necesitan al propietario:
- trust cache propia para el plugin Metal;
- las correcciones de texto de sheng sobre código Apple. Entre ellas está el bloqueo ABBA de SpringBoard (AWAttentionAwareness ↔ Siri), probable causa de la manzana intermitente.

### C33 (preparado, sin instalar): C32 + etapa de kernel de la GPU (sheng)

El propietario aprobó la **trust cache propia** para la GPU (decisión 1). Las correcciones de texto de sheng siguen **sin aplicar**. Plan y detalle en **docs/gpu-x910-plan.md**.

**Build:**
- Commits: 08090ec (primer intento, run 41034327273, falló al enlazar: faltaban el acelerador, `boot_log_export_put` y el zap), **312be99** (acelerador, hueco del zap y respuesta a `boot_log_export_put`).
- Run **41035846172**, artefacto **q2q-xnu-source-74**.
- Kernel de CI **841d53a4…**.
- Candidato **artifacts/xnu-ufs-root-c33**: kernel final **40239f47a06c6a23265c7051458fc1d04c11e461b8ccf4a454376767db70edea**. Es el de CI con el zap de Samsung en su hueco (164142db…) y después las políticas del propietario.
- ADT **5a6e9bb6…** y trust cache **7416ca4f…** sin cambio respecto a C32.
- Auditorías de display y pila: PASS. QEMU: PASS (`ORIGINAL FAMILY GOP DISPLAY REGISTERED`, igual que C32; no ejecuta la sonda GPU).

**Contenido:**
- **Táctil.** Todo lo de C32, idéntico: bypass SMMU de sheng con VA64 y varios GPII.
- **Driver GPU.** NativeAdreno 5cf11357 con su kit GMU; acelerador `AGXAccelerator` por etapas; firmware GMU y SQE de sheng (el GMU es idéntico al de la partición vendor de la X910).
- **Sonda GPU.** `GpuPowerProbe.cpp` de sheng sin cambios, con `sheng-gpu-power=<n>`. Arranca a los 60 s de montar Data y sus filas van al informe de Data cada 2 s.
- **Zap.** `a740_zap.mbn` de Samsung (803d0f79…), rellenado localmente con `tools/fill_x910_zap_carrier.py`; nunca se sube al repo público.
- **Acelerador.** Se enlaza contra la ABI registrada de `IOAcceleratorES`. Se comprobó byte a byte en un prelink local con IOGPUFamily (artifacts/gpu-inputs/prelink-c32-gpu). El candidato principal **no** prelinka IOGPUFamily: el conjunto de kexts es el mismo de C32.

**Menú nuevo:** **9fa9e153d5d381562cc40150bef2fe2fc11b4b476c3aa3e1a1497bcbc040e5e3**, sustituye a 60126511… (copia en `config/x910-ufs-root-before-c33.toml`). Las entradas 1 a 4 no cambian. Añade:

| Pos. | Entrada | Qué prueba |
| --- | --- | --- |
| 5 | 1e | Cadena GPU completa sin zap (`sheng-gpu-power=9 sheng-gpu-zap=0`) |
| 6 | 1f | Solo CX y SMMU de la GPU (`sheng-gpu-power=3`) |
| 7 | 1g | Como 1e, con el zap de Samsung y salida del modo seguro del CP |

**Instalación** (C32 nunca se instaló, así que el registro previo es el de C31):

```
python tools/update_ufs_root.py artifacts/xnu-ufs-root-c33 --previous artifacts/xnu-ufs-root-c31/deploy-20261030T001015Z/record.json
python tools/update_ufs_config.py 60126511a23636d473b6d57127323dc4d4008abfd31b5e8e89cb7debf35b51da
```

`update_ufs_root.py` comprueba ahora además que no haya `kernel-ufs-root.macho.gpuaddon` en la ESP; se probó en seco con C32.

**Orden de prueba indicado por el propietario:** primero el táctil (**entrada 4**, ≥3 min, TWRP, `scan_x910_report_file.py`) y después la GPU (**entrada 5**; la 6 si la 5 se cuelga pronto; la 7 si la 5 llega a `C10 ok`). En el informe GPU hay que buscar `GPU mode=9 stage=…` y las filas `GPU4`…`GPU7`.

### Etapa Metal (preparada, sin instalar)

Userland Metal del propietario compilado en CI: run **41039828837**, rama `x910-metal-userland`, `ci/x910-metal-userland.py`. Incluye Turnip iOS, el puente metal2vulkan, `NativeAdrenoMetal.bundle` y `adrenoprobed`, todos con firma ad hoc de 4 KiB.

Productos en `artifacts/gpu-userland-c1`:
- addon **02f2a5df…**;
- trust cache propia **1cd9853d…**, que contiene los módulos originales 7416ca4f… byte a byte.

Candidato **artifacts/xnu-ufs-root-c33-gpu**: kernel 39775bbb… con IOGPUFamily e IOSurface prelinkados y ADT bac83e43… con marcador `GpuAddon`. Auditorías PASS. La ABI del acelerador se comprobó sobre el kernel final. Menú Metal `config/x910-ufs-root-metal.toml` **69b0b185…** (entrada 8). Comandos y orden de pruebas en docs/gpu-x910-plan.md. Se instala solo después de probar el táctil y la GPU en el kernel con C33.

### C33 instalado (30 oct.)

El propietario devolvió la tablet a TWRP con el boot Ubuntu (preimagen **d94fd612…**) y pidió poner el que toca **sin backup**. `flash_from_twrp.py register-without-backup` + `flash` con UEFI v27 (**358e8a72…**): relectura completa correcta. Registro **artifacts/flashes/sm-x910-20261030T154106Z/record.json** (backup=null, waiver del propietario). Batería 21 %, cargando.

`update_ufs_root.py artifacts/xnu-ufs-root-c33 --previous artifacts/xnu-ufs-root-c31/deploy-20261030T001015Z/record.json`: preimagen C31 verificada; kernel **40239f47…** escrito; ADT **5a6e9bb6…** y trust cache **7416ca4f…** sin cambio; semilla **f0c7c380…**. Registro **artifacts/xnu-ufs-root-c33/deploy-20261030T154116Z/record.json**. El registro heredaba de C31 campos que el actualizador no reescribe (`esp_kernel_readback_sha256` antiguo **fcd44743…**, `ci_run`/`ci_commit`); se corrigieron a mano con la relectura real y el CI de C33 (41035846172 / 312be99). Menú **60126511… → 9fa9e153…** (entradas 5–7 de GPU). Relectura independiente en montaje vfat de solo lectura: menú **9fa9e153…**, kernel **40239f47…**, boot **358e8a72…**. No se escribió GPT, Android, Ubuntu root ni Data. Sin addon ni trust cache propia (etapa Metal no instalada).

**Pendiente en hardware:** entrada **4 (1d)** táctil, ≥3 min y TWRP para el informe; después entrada **5 (1e)** GPU.

### C33 en hardware: entrada 4 (táctil)

**Hardware real, entrada 4 (1d)**: manzana (la interfaz no llegó a presentarse: `SWAP frames=2`, frente a 9 en C31; es el bloqueo intermitente de SpringBoard, no la sonda). El propietario tocó la pantalla varias veces y esperó más de 3 min; el informe (`artifacts/native-ram-block-diagnostic/c33-touch-1d.json`, round 2, **1896 s**) muestra el sistema vivo durante más de media hora.
- `SMMU … slot=10 bank=69 reuse=1 ready=1 err=0 s2cr=45 smr=800000b6 cba2r=1`: el bypass de sheng (`SmmuBypass.h`) queda aplicado y confirmado, **con VA64**. Sin reinicio.
- `GPITRY`: los **cuatro GPII (1–4)** fallan igual: paso 98 (sin evento tras el doorbell TX), ERROR_LOG **0x0N006010** (código 6 = NON_ALLOCATED_EVT_ACCESS; el campo alto es el número de GPII), canal TX en estado 0xf.
- `GPIDUMP` (GPII 4): TX RP = base, WP = base + 0x30; anillo de eventos asignado (estado 1, ERINDEX 0 en los canales). TRE correctos. El GPI **no lee ningún TRE**.
- Conclusión: **VA64 no era la causa**. La secuencia de registros es la de `gpi.c` de Linux paso a paso (asignación de anillo de eventos, contexto, doorbell del anillo, canales, SCRATCH, QOS, start; máscaras de `gpi_config_interrupts`). El DT del port Ubuntu de esta misma tablet usa el mismo GPI (`dmas = <&gpi_dma1 0/1 4 3>`) y **el táctil funciona en Ubuntu**, así que el hardware y la asignación de GPII al EE de apps no lo impiden.
- Diferencias que quedan respecto a Linux: Linux traduce por el SMMU (dominio IOMMU con IOVA), no por bypass; vota los interconnects `qup-memory`/`qup-core` y el power-domain; y atiende las IRQ de finalización de comandos (aquí quedan pendientes: `SRC_CH_IRQ 3`, `SRC_EV_IRQ 1`).
- Siguiente paso propuesto: volcado diferencial desde Ubuntu con el táctil funcionando (contextos del GPII, SMR/S2CR/CB del stream 0xb6 y votos ICC), para comparar con el volcado de C33.

### C33 en hardware: entrada 5 (GPU), panic propio

**Hardware real, entrada 5 (1e)**: panic en pantalla `NULL call in thread_call_enter1_delayed @thread_call.c:1223`. Informe `c33-gpu-1e.json`: una ronda `GPU mode=9 stage=1 t=1`. **Fallo nuestro, no de la GPU**: `x910_gpu_tick` tomaba la llamada del primer parámetro, que es el `nullptr` de `thread_call_allocate`; el valor pasado por `enter1` llega en el segundo. La sonda solo llegó a lanzar su hilo: no hay resultado de GPU. Otra observación: el `uptime` del informe (3520 s en el primer tick, 1896 s en el táctil) no encaja con el tiempo real; posiblemente el contador no se reinicia en un reinicio en caliente (sin comprobar).

### C34 (en CI): corrección y táctil

- GPU: la llamada se guarda en una variable estática (como `cpufreqCall`).
- Táctil, nuevos datos del estudio: sheng usa DMA del SE sin GPI (no sirve aquí: `GENI_IF_DISABLE=1`) y no vota interconnects, así que el voto de memoria es poco probable como causa. DT original de Samsung: `qcom,gpii-mask 0x1e`, `qcom,gpi-ee-offset 0x10000`, igual que lo usado.
- Cambios de la etapa 4: cada comando GPI espera y limpia su interrupción de fin, como `gpi.c`; los intentos impares usan anillos por debajo de 4 GiB; nueva línea `GPISTEP` con ERROR_LOG/GLOB_IRQ después de cada paso, para ver si el error aparece antes o después del doorbell.

C34 instalado: commit **333005b** (el primer intento c09f774 no compiló: salto de línea roto por el parche e incremento de volatile), run **41099991065**, artefacto **q2q-xnu-source-81**, kernel **bfc1ed01292a60ad6072751f7789d01ad46444bdc403f77146ebf19755bad851**; ADT **5a6e9bb6…** y trust cache **7416ca4f…** sin cambio; auditorías de display y pila PASS; QEMU PASS (no ejecuta las sondas). Boot **358e8a72…**. Registro `artifacts/xnu-ufs-root-c34/deploy-20261030T180349Z/record.json`. Relectura ESP en montaje de solo lectura: kernel **bfc1ed01…**, menú **9fa9e153…** sin cambio. **Pendiente en hardware:** entrada 4 (táctil), informe con `GPITRY`/`GPISTEP`; después entrada 5 (GPU).

### C34 en hardware: entrada 4 (táctil)

**Hardware real, entrada 4** (manzana más de 5 min; `c34-touch-1d.json`, round 8, 620 s, sistema vivo). `GPISTEP 0 df93000 0/0 0/0 0/0 0/0 4006010/1`: ningún comando sin confirmar y **ERROR_LOG a 0 en todos los pasos hasta justo antes del doorbell**; el error aparece con el doorbell TX. Confirmar los comandos como Linux no cambia nada. El segundo intento (anillos bajo 4 GiB) **no se ejecutó**: la reserva falla (`step=91`), probablemente porque XNU no dispone de memoria física baja, y además cortó el bucle.

Diferencia que queda: Linux enseña al GPI IOVA bajas, no direcciones de 36 bits (dma-iommu; en el DT de Samsung, pool en 0x100000).

### C35 (en CI): anillos en IOVA bajas por el SMMU

Commit **971b752**, run **41109813771**. Con `x910-touch-probe=5`, el banco 69 traduce: granulado 4 KiB, entrada de 36 bits (IDR2 IAS/UBS/OAS = 36), tres niveles, IOVA desde 0x100000, normal no cacheable con limpieza manual. Dos intentos (GPII 1 y 2). La línea `SMMU` añade `pages`, `fsr`, `far` y `sctlr`. Riesgo: un fallo de traducción podría reiniciar el equipo, como en C29; se vería por la ausencia de informe posterior.

C35 instalado: artefacto **q2q-xnu-source-82**, kernel **53e7e9245e66a81524e44e64f20091f2e2b35cf1d1633d43a525827f9491d6fa**; ADT **5a6e9bb6…** y trust cache **7416ca4f…** sin cambio; auditorías de display y pila PASS; QEMU PASS (no ejecuta las sondas). Boot **358e8a72…**. Registro `artifacts/xnu-ufs-root-c35/deploy-20261030T185653Z/record.json`. Relectura ESP de solo lectura: kernel **53e7e924…**, menú **9fa9e153…** sin cambio. **Pendiente en hardware:** entrada 4 (táctil).

### C35 en hardware: entrada 4 (táctil)

**Hardware real, entrada 4** (el sistema arrancó según el propietario; `c35-touch-1d.json`, round 2, 383 s, `frames=8`). Mismo `step=98` y código 6 en los GPII 1 y 2, pero la línea SMMU da el dato nuevo: `fsr=480 far=101000 sctlr=7`.
- FSR 0x480 = FORMAT AArch64 + **ASF (fallo de tamaño de dirección)**. FAR 0x101000 es el anillo TX del primer intento: **el GPI sí intenta leer los TRE** al sonar el doorbell.
- Con esta entrada y estas tablas no debería haber ASF, salvo que el SMMU lea otra cosa. Hipótesis (sin comprobar): la limpieza de caché `kIOMemoryIncoherentIOFlush` no alcanza la RAM alta. Sheng anota que la ruta de atributos de caché trunca el número de página por encima de 4 GiB y mantiene sus búferes con `dc civac` por VA. Explicaría todos los fallos desde C30: el GPI leería memoria antigua en lugar de los anillos.

### C36 (en CI): limpieza de caché por VA

`dc civac` por VA en anillos y tablas, como `TouchProbe.cpp` de sheng. Primer intento por el banco de paso directo (el camino de sheng); si falla, segundo intento por IOVA baja. FSR se limpia tras leerlo.

C36 instalado: commit **037f162**, run **41112635559**, artefacto **q2q-xnu-source-83**, kernel **011e26a3a0de6068cfd1c5b1b5cd45d92ee2047e01b6db1c145be92e3f30f01e**; ADT **5a6e9bb6…** y trust cache **7416ca4f…** sin cambio; auditorías de display y pila PASS; QEMU PASS (no ejecuta las sondas). Boot **358e8a72…**. Registro `artifacts/xnu-ufs-root-c36/deploy-20261030T192126Z/record.json`. Relectura ESP de solo lectura: kernel **011e26a3…**, menú **9fa9e153…** sin cambio. **Pendiente en hardware:** entrada 4 (táctil).

### C36 en hardware: entrada 4 (táctil)

**Hardware real, entrada 4**: pantalla de bloqueo y **reinicio espontáneo** a los 2 min aproximadamente. Solo queda la línea guardada por la etapa 4 (`c36-touch-1d.json`, 589 s; el `uptime` no parte de cero en reinicios en caliente, sin comprobar):
`TOUCH4 gpii=2 st=10f0001a/10200112/10110012 step=3 err=0 m_irq=0 geni=41`, `SMMU … fsr=400 far=990ab242 sctlr=7`.
- `step=3` y `gpii=2` son del segundo intento (IOVA baja), guardados justo antes de su doorbell. No hay ningún guardado posterior: **el reinicio coincide con ese doorbell**, con el mismo aspecto que C29.
- `st`, `err` y `geni` quedaron del **primer intento (paso directo, GPII 1)**:
  - `SE_GENI_STATUS` **0x41**: comando M activo en el SE. **Es la primera vez**; hasta C35 siempre fue 0. El GO llegó al SE, luego el GPI leyó los TRE.
  - `ERROR_LOG` **0**: ya no aparece el código 6.
  - TX en estado 0xf y sin evento: el canal sigue parado en un error que el registro no explica, y el comando no termina.
- `fsr=400` sin bits de fallo. `far` no es significativo.
- Conclusión provisional: **la causa de los fallos desde C30 era la caché**, resuelta con `dc civac` por VA. Falta el volcado completo del primer intento, que se perdió con el reinicio.

### C37 (en CI): un solo intento

Solo el paso directo. El camino de IOVA baja queda en el código pero no se ejecuta. Objetivo: ver `GPISTEP`/`GPIDUMP` del primer intento sin reinicio.

C37 instalado: commit **bbf92c3**, run **41118992313**, artefacto **q2q-xnu-source-84**, kernel **32ede44369e704a9ab25c8e113b683ca160c574b51f341f4c526830d03eae909**; ADT **5a6e9bb6…** y trust cache **7416ca4f…** sin cambio; auditorías de display y pila PASS; QEMU PASS (no ejecuta las sondas). Boot **358e8a72…**. Registro `artifacts/xnu-ufs-root-c37/deploy-20261030T200900Z/record.json`. Relectura ESP de solo lectura: kernel **32ede443…**, menú **9fa9e153…** sin cambio. **Pendiente en hardware:** entrada 4 (táctil), informe completo con `GPISTEP`/`GPIDUMP`.

### C37 en hardware: entrada 4 (táctil), primer evento del GPI

**Hardware real, entrada 4**: **reinicio espontáneo** a los 2 min aproximadamente. Último guardado (`c37-touch-1d.json`, 181 s):
`TOUCH4 gpii=1 st=10f0001a/10200112/10110012 step=88 err=0 m_irq=0 geni=41 ev=10000000/220004/…`, `SMMU … fsr=400 sctlr=0`.
- **Primer evento recibido del GPI**. Según `xfer_compl_event` de `gpi.c`: tipo 0x22 (transferencia completa), canal 0, longitud 0, **código 0x10 = MSM_GPI_TCE_UNEXP_ERR**, estado 4 (significado sin identificar). El anillo TX se procesa: **el transporte GPI ya funciona de extremo a extremo**. La limpieza de caché por VA era la causa de los fallos anteriores.
- La transacción I2C falla (`step=88`, esperábamos código 2, EOT) y el comando del SE queda activo (`geni=41`). Comparados con `gpi_create_i2c_tre`, los TRE, la función de los pines 44/45 y la dirección 0x5d coinciden.
- **Corrección de lo escrito sobre C36**: el reinicio no se debía al segundo intento (IOVA baja), que aquí ya no existe. Se reinicia igual. La causa sigue sin identificar; llega tras el primer intento, antes de la ronda periódica siguiente, con el comando del SE activo y los canales sin parar.

### C38 (en CI): volcado inmediato y parada de la transferencia

- `GPIDUMP` se guarda en el fichero nada más fallar el intento, con las 4 palabras del primer evento.
- Después se para todo: CH STOP y RESET de ambos canales (`gpi_terminate_all`), `M_GENI_CMD_CANCEL` y, si no se confirma, `ABORT`. Línea `GPIDOWN` guardada antes de cada paso: la última indica qué precedió a un reinicio.

C38 instalado: commit **15e47e2**, run **41121851781**, artefacto **q2q-xnu-source-85**, kernel **b87d0fec8451c4e4830a1d2b2c585a647ef8e8e36e1fefbf97305524486e1153**; ADT **5a6e9bb6…** y trust cache **7416ca4f…** sin cambio; auditorías de display y pila PASS; QEMU PASS (no ejecuta las sondas). Boot **358e8a72…**. Registro `artifacts/xnu-ufs-root-c38/deploy-20261030T202817Z/record.json`. Relectura ESP de solo lectura: kernel **b87d0fec…**, menú **9fa9e153…** sin cambio. **Pendiente en hardware:** entrada 4 (táctil), líneas `GPIDOWN`/`GPIDUMP`.

### C38 en hardware: entrada 4 (táctil), causa del error y del reinicio

**Hardware real, entrada 4**: reinicio de nuevo. Último guardado (`c38-touch-1d.json`, 182 s): `GPIDOWN 1`, es decir, el reinicio llega antes de guardar el paso 2 de la parada.
- `GPIDUMP`: TX RP = WP = base + 0x30 (**los 3 TRE consumidos**). `M_CLK_CFG` pasó de 0x11 a **0x21**: el CONFIG0 se aplicó (clk_div 2). Evento: puntero a base + 0x20 (**el TRE de DMA**), código 0x10, estado 4.
- Estado 4 = `TX_SBE` en `geni-se.h` (lectura propia; `gpi.c` no documenta el campo): **error de bus del DMA del SE**.
- Causa probable: el dato no lo mueve el GPI (stream 0xb6) sino el maestro DMA del SE, **stream 0xa3** del wrapper QUP (`sm8550.dtsi`; DT de Samsung `iommus = <… 0xa3 0>`; Linux mapea los búferes en el dispositivo padre; sheng usa `TB_QUP_SMMU_SID 0xa3`). Ese stream no tenía grupo y `sCR0.USFCFG` hace fallar los streams sin grupo. Explica también el **reinicio**, igual que C29 con 0xb6.

### C39 (en CI): bypass también del stream 0xa3

Ambos streams, 0xb6 y 0xa3, comparten el banco de paso directo de `SmmuBypass.h` antes del doorbell. La línea `SMMU` muestra el último grupo programado. Si funciona, `TOUCH4` debe llegar a `step=5` con los 32 bytes de IC_INFO en `rx=`.

C39 instalado: commit **3f4c39c**, run **41124354613**, artefacto **q2q-xnu-source-86**, kernel **d4810cacb13191f7443eeda49a000076a15d5b32e05770ba88302cdbe3533449**; ADT **5a6e9bb6…** y trust cache **7416ca4f…** sin cambio; auditorías de display y pila PASS; QEMU PASS (no ejecuta las sondas). Boot **358e8a72…**. Registro `artifacts/xnu-ufs-root-c39/deploy-20261030T204441Z/record.json`. Relectura ESP de solo lectura: kernel **d4810cac…**, menú **9fa9e153…** sin cambio. **Pendiente en hardware:** entrada 4 (táctil), `step=5` y `rx=`.

### C39 en hardware: entrada 4, primera lectura del GT9916

**Hardware real, entrada 4**: sin reinicio en unos 5 min (`c39-touch-1d.json`, round 2, 258 s, `frames=8`). **El transporte I2C por GPI funciona.**
- `TOUCH4 gpii=1 step=5 err=0 geni=0 m_irq=c000081`.
- Eventos: TX longitud 4, código 2 (EOT), estado 3 (`DMA_DONE|EOT`); RX canal 1, longitud 32, código 2.
- `rx=` en 0x10014: **`BERLIN`**, versión `01 00 05 00`, PID de parche **`6936`** (el mismo de las notas del port Ubuntu), sensor y checksum en sus posiciones.
- `SMMU slot=11 smr=800000a3`: el grupo del stream 0xa3. Confirmado: la causa del error `TX_SBE` y del reinicio era ese stream sin grupo.

Causas resueltas desde C30: limpieza de caché por VA (C36) y stream 0xa3 (C39). VA64 y la asignación de GPII no eran el problema; GPII 1 funciona.

### C40 (en CI): lectura de toques en bruto

Sin cambio de menú: con `x910-touch-probe=5`, tras la primera lectura se conserva el bus y se sondea GPIO 25 cada 5 ms con un thread call. Implementación propia sobre hechos del protocolo.
- IC_INFO (0x10070, en lecturas de 32 bytes) da la dirección de datos, cabecera y tamaño de punto. Con PID 6936 se usan registros de 16 bytes de Samsung.
- Por evento: lectura de 26 bytes, ampliada según el número de contactos, checksums y escritura de limpieza. Anillos con vuelta y avance del WP de eventos.
- Línea `TOUCH6` en cada ronda y en guardados propios cada 5 s si hay contactos: `st` (3 = sondeando, 91–97 = fallo), `addr`, `ok`, `bad`, `down`, última posición y extensiones. **Aún no publica en HID.**

C40 instalado: commit **1b3e647**, run **41126953818**, artefacto **q2q-xnu-source-87**, kernel **b9e737d8810f868d5f524c52b4fcdc158bb8d32d44165593c92fb46f24f34fe7**; ADT **5a6e9bb6…** y trust cache **7416ca4f…** sin cambio; auditorías de display y pila PASS; QEMU PASS (no ejecuta las sondas). Boot **358e8a72…**. Menú **9fa9e153…** sin cambio. **Pendiente en hardware:** entrada 4 tocando la pantalla, línea `TOUCH6`.

### C40 en hardware: entrada 4, contactos reales del GT9916

**Hardware real, entrada 4** (manzana todo el rato; `c40-touch-1d.json`, 382 s, último guardado de `TOUCH6`):
`TOUCH6 st=3 addr=10274 head=8 pt=16 info=181 ok=5536 bad=0 code=2 polls=5536 down=3 last=1663,2674 id=1 ext=2-1825,21-2959`.
- **5536 eventos leídos, 0 errores de checksum**, sin reinicio. IC_INFO válido: datos de toque en **0x10274**, cabecera 8, registros de 16 bytes forzados por PID 6936.
- **Dos dedos**: `down=3` (ids 0 y 1), como la última acción del propietario.
- Extensiones `x 2-1825`, `y 21-2959`: encajan con el panel de 1848 × 2960 del DT del port Ubuntu.

**Orientación** (por defecto, horizontal, cámara arriba, carga a la derecha). Dedos arriba a la derecha: `x=1663, y=2674`, es decir x bruta y y bruta altas. Da `pantalla X = y bruta`, `pantalla Y = 1847 − x bruta`, igual que `touchscreen-swapped-x-y` + `touchscreen-inverted-x` del DT. Es una sola muestra más las extensiones: el informe no conserva las posiciones de la esquina ni del deslizamiento. Se confirmará al probar la interfaz.

El sistema se quedó en la manzana en ese arranque. Sigue siendo el bloqueo intermitente de SpringBoard; hasta que no aparezca la interfaz no se podrá probar el toque en iOS.

### C41 (en CI): contactos hacia iOS por HID

El IOHIDFamily de nuestro kernelcache tiene el mismo hash de texto que sheng cualificó (**7e4c5104…**). `tools/record_x910_hid_abi.py` ejecuta sin cambios las comprobaciones de `build-native-hid-input.py` de UniXNU sobre un prelink local con IOHIDFamily e IOHIDEventDriver (`artifacts/gpu-inputs/prelink-c40-hid`): **PASS**. La tabla de slots aceptada queda en `ci/x910-hid-abi.json`, porque el runner público no ve binarios de Apple.

- `ci/build-x910-hid-ci.py`: `NativeHidInput` en el pin del árbol base (d16d2192, por temporizador) con la misma cabecera de ABI. `HidInputProbe.cpp` de sheng sin cambios.
- Prelink: `X910_HID=1` añade IOHIDFamily e IOHIDEventDriver. Ningún binario de Apple se modifica.
- `X910LegacyDisplayProbe.cpp`: publica los dedos en el seqlock `native_touch_*` en las unidades de NativeHidInput (30480 × 20320), con `pantalla X = y bruta`, `pantalla Y = 1847 − x bruta`. `TOUCH6` añade `hid=<etapa>/<informes>`.
- Menú: nueva entrada **1h** (posición 8), igual que 1d más `offline-hid-input=1 offline-hid-home=1 sheng-touch-hid=1`, valores del `board.toml` de sheng. Copia previa `config/x910-ufs-root-before-c41.toml`. Las entradas 1–7 no cambian.
- Sin probar en hardware. La sonda sigue arrancando 120 s después de Data: el táctil no responde hasta entonces.
- Dependencia: hace falta que aparezca la interfaz, y el bloqueo intermitente en la manzana sigue sin resolver.

C41 instalado: commit **631d4ba**, run **41137632415**, artefacto **q2q-xnu-source-88**, kernel **e577df5d0d2ee295529e8788f6b866d9d4e8401133a17eb58fe819f6397a9beb**, con IOHIDFamily e IOHIDEventDriver prelinkados (`X910_HID=1`); ADT **5a6e9bb6…** y trust cache **7416ca4f…** sin cambio. Comprobaciones: `record_x910_hid_abi.py` PASS sobre `kernel.unfilled.macho` (el plan describe el kernel sin rellenar; el slot 180 es `__cxa_pure_virtual`, propio de cada kernel, no enlazado); auditorías de display y pila PASS; QEMU PASS (no ejecuta las sondas ni HID). Boot **358e8a72…**. Menú **9fa9e153… → a8f6d33f…**. Registro `artifacts/xnu-ufs-root-c41/deploy-20261030T223438Z/record.json`. Relectura ESP de solo lectura: kernel **e577df5d…**, menú **a8f6d33f…**, sin addon. **Pendiente en hardware:** entrada 8 (1h), línea `TOUCH6 … hid=`.

### C41 en hardware: entrada 8 (1h)

**Hardware real, entrada 8, 4 arranques**: los 4 en la manzana, según el propietario. Último informe (`c41-hid-1h.json`, 312 s): `TOUCH6 st=3 ok=888 bad=0 down=1 last=1393,94 ext=909-1655,15-1063 hid=3/765`.
- El táctil sigue leyendo sin errores con HID activo. `hid=3`: `native_hid_input_probe` terminó. **765 informes** enviados a `handleReport`, lo que requiere que el `IOHIDEventDriver` esté enganchado. El resultado de cada `handleReport` no se guarda en esta línea.
- **Sin comprobar si la interfaz recibe los toques**: no ha aparecido.
- **Sin saber si HID causa la manzana**: 4 de 4 con HID; sin HID, C35, C36 y C39 llegaron a la interfaz y C33, C34 y C40 no. Los guardados de `TOUCH6` sobrescriben el informe completo, así que este informe no muestra el estado de SpringBoard. Falta prueba A/B: entrada 4 frente a entrada 8 con el mismo kernel.
- `text_fixups` de sheng siguen sin aplicar: modifican código de Apple y requieren decisión del propietario.

### C42 (en CI): corrección de SpringBoard de sheng, aprobada por el propietario

El propietario aprobó (31 oct.) **solo** esta corrección de `text_fixups` de sheng: `+[AWAttentionAwarenessConfiguration initialize]` retorna de inmediato para evitar el interbloqueo ABBA con `SASMyriadController` de Siri. Las demás de esa lista (PosterBoard, BTAudioHALPlugin…) no se aplican. Excepción expresa a la norma de no tocar código de Apple.
- **Nada cambia en disco**: ni el sistema, ni las firmas, ni la trust cache. `native-text-fixup.patch` (UniXNU 82dd277, c4dabb43…, sin cambios) escribe en la **página en memoria**, tras validar la firma, solo si el fichero y los bytes originales coinciden.
- Entrada: `dyld_shared_cache_arm64.15,421e8bc,28ad1bb0008544f9,c0035fd6008544f9`. Bytes originales **comprobados** en la copia local del dyld cache 21H461 (`artifacts/.tmp/systemos-dyld`).
- Solo en la entrada **8 (1h)**, por argumento `text-fixup0`. Las demás entradas arrancan sin corrección, así que la 4 sirve de comparación. Copia previa `config/x910-ufs-root-before-c42.toml`.
- `TOUCH6` añade `fix=<leídas>/<aplicadas>`. Sin guardados periódicos propios de `TOUCH6`: en C41 sustituían el informe completo.
- No está comprobado que este interbloqueo sea el de nuestra manzana.

C42 instalado: commit **9d3b679**, run **41141989588**, artefacto **q2q-xnu-source-89**, kernel **73a046e556ad099bdd24ce3d8da91021f3cfa93a508a718a99655be68f03d9a7**; ADT **5a6e9bb6…** y trust cache **7416ca4f…** sin cambio; `record_x910_hid_abi.py`, auditorías de display y pila PASS; QEMU PASS (no ejecuta sondas, HID ni la corrección). Boot **358e8a72…**. Menú **a8f6d33f… → d0a47592…**. **Pendiente en hardware:** entrada 8, `TOUCH6 … fix=`; entrada 4 como comparación.

### C42 en hardware: entrada 8, **el táctil funciona en iPadOS**

**Hardware real, entrada 8**: un arranque en la manzana y el siguiente hasta la interfaz. El propietario manejó Ajustes con el dedo, a partir de los 2 min, a unos **2 fps** (estimación del propietario). `TOUCH6 … bad=0 hid=3/1121 fix=1/1`: corrección aplicada en ese arranque.

- **Parada**: pantalla `X910 UI EXIT`, `SpringBoard rv=9 reason: backboardd respawn`. Es **nuestro** diagnóstico `x910-ui-exit=1`, que hace `panic` a propósito al salir SpringBoard: por eso el reinicio de SpringBoard no terminó.
- **Causa de la salida**: launchd registra `com.apple.backboardd [55] exited due to SIGBUS`, tras 384,658 s, a las 16:07:45, la hora de la foto. Origen del SIGBUS sin identificar.
- **Arranque**: 1 de 2 en la manzana con la corrección. No resuelve del todo la inconsistencia. Sin datos aún del arranque bloqueado con informe completo.
- **Fluidez**: el propio `NativeLegacyDisplay` advierte que la scanout es memoria de dispositivo lenta (sheng midió 143-285 ms por swap en un panel menor) y aquí se copian 21,9 MB por swap.

### C43 (en CI)

- `x910-fb-wc=1`: scanout con `kIOMapWriteCombineCache` en lugar de `kIOMapInhibitCache`. Cambio de una línea en el driver propio, aplicado desde `ci-source-kernel.py`. Sin el argumento, igual que antes.
- `x910-touch-delay=<s>` (por defecto 120).
- Línea `COPY n/last/max/avg` en ms para medir la copia.
- Entrada 8: `x910-touch-delay=5 x910-fb-wc=1` y **sin** `x910-ui-exit=1`. Copia previa `config/x910-ufs-root-before-c43.toml`.

C43 instalado: commit **2b38189**, run **41146049363**, artefacto **q2q-xnu-source-90**, kernel **eec9e39886e20591b2eef698411d9db6d359284c515b9f534301d77c9bfb3400**; ADT **5a6e9bb6…** y trust cache **7416ca4f…** sin cambio; `record_x910_hid_abi.py`, auditorías de display y pila PASS; QEMU PASS (no ejecuta sondas, HID ni la corrección; tampoco valida write-combining en el panel real). Boot **358e8a72…**. Menú **d0a47592… → a7edde8a…**. **Pendiente en hardware:** entrada 8 (`COPY`, fluidez, táctil desde el inicio, estabilidad); después entrada 5 (GPU).

### C43 en hardware: entrada 8, interfaz congelada con el táctil vivo

**Hardware real, entrada 8** (retardo 5 s + write-combining, sin `x910-ui-exit`): arrancó a la primera hasta la pantalla de bloqueo, pero la imagen quedó congelada (la hora no avanza) y los toques no hacían nada. Informe `c43-hid-1h.json`, round 2, 273 s:
- `TOUCH6 ok=689 bad=0 hid=3/535 fix=1/1`: **el táctil y HID siguen funcionando en el kernel**. El bloqueo está por encima: backboardd, SpringBoard o la presentación.
- `SWAP … frames=5`, `COPY n=5 last=278ms max=278ms avg=131ms`. Con write-combining la copia sigue siendo lenta (unos 80 MB/s en la última). Falta la referencia con memoria de dispositivo. Hipótesis sin medir: lectura lenta de la superficie origen.
- El kernel sigue vivo (rondas del informe). Sin salida de backboardd registrada en este arranque. La captura de hilos no está disponible en modo fichero porque no es segura con 8 CPU.
- Observación: `scanBudget=32` en `NativeLegacyDisplay` lee toda la superficie dos veces por swap durante los 32 primeros fotogramas. Candidato a eliminar para mejorar la fluidez inicial.

### Prueba A/B sin recompilar (kernel C43)

Respecto a C42, cada entrada cambia un solo factor:
- **Entrada 8 (1h)**: táctil a 5 s, memoria de dispositivo.
- **Entrada 9 (1i)**: táctil a 120 s, write-combining.

Ambas sin `x910-ui-exit`. Copia previa `config/x910-ufs-root-before-ab.toml`. Las entradas siguientes bajan una posición. La línea `COPY` de la entrada 8 da la referencia de memoria de dispositivo.

### Prueba A/B en hardware (kernel C43)

Según el propietario: arranque **inconsistente** en ambas. Entrada 8: una vez pantalla de bloqueo congelada y otra vez funcionando, con táctil, con el mismo retardo visual de antes. Entrada 9: no llegó a arrancar en sus intentos. Muestra pequeña: no permite culpar a un factor. El retardo de 5 s funciona (al menos un arranque correcto).

Informe de la entrada 8 (`c43-ab8.json`, round 6, 513 s): `COPY n=85 last=103ms max=294ms avg=156ms`. Con write-combining fue `n=5 last=278ms avg=131ms`: **sin mejora apreciable** (n pequeña). La copia limita a unos 6 fps de media y el propietario ve unos 2, así que la mayor parte del tiempo está fuera de la copia; lo más probable, sin medir, es el dibujo por CPU a 2960x1848. La GPU es la vía principal. `TOUCH6 ok=1328 bad=0 hid=3/1045`. backboardd volvió a morir y SpringBoard se reinició solo (pid 290 y 292): sin `x910-ui-exit` el sistema se recupera.

### C43 en hardware: entrada 5 (1e), **la Adreno 740 ejecuta comandos**

**Hardware real, entrada 5**, sin zap (`sheng-gpu-power=9 sheng-gpu-zap=0`): sin reinicio; según el propietario, la hora parecía avanzar. Informe `c43-gpu-1e.json`, 380 s: `GPU mode=9 stage=97 t=120`, con filas `GPU4 H226 R1 I0 F0 r4e/4e …`, `GPU5 P published (rounds skipped)`, `GPU6 S irq`, `GPU7 C10ok R1 I100000 F0 r1c/1c m1c/2 s400`.
- `C10ok` en la fila 7 era el objetivo de esta etapa: escritura de prueba del CP completada. Secuencia GMU, GX y CP de sheng funcionando **sin cambios** en la X910. Primer comando ejecutado por la GPU bajo XNU en esta tablet.
- Siguiente: entrada 7 (zap de Samsung, salida del modo seguro del CP) y después la etapa Metal.

### C43 en hardware: entrada 7 (1g)

**Hardware real, entrada 7**: manzana, sin reinicio (informe `c43-gpu-1g.json`, round 15, 1062 s; `frames=2`; esta entrada no lleva la corrección de SpringBoard). `GPU mode=9 stage=97 … GPU7 C10ok`, heartbeat `H900`, `R1 I0 F0`: GPU estable unos 17 min. **Resultado del zap desconocido**: la fila 2 (`Z…`) la pisa `ipiSelfTest` (`IPI k…`) también en la entrada 5, donde debería decir `Z off`. Hace falta leer `native_gpu_zap` directamente.

### Limpieza del menú (petición del propietario)

Menú reducido a 6 entradas, pendiente de instalar con C44: 1 táctil + corrección (`ipados-touch-hid`, predeterminada), 2 táctil + GPU + Metal (`ipados-metal`), 3 GPU sin zap, 4 GPU con zap, 5 respaldo de 1 CPU, y volver al firmware. Solo cambian títulos, predeterminada y lista; los argumentos no. Retiradas las entradas `ipados`, `ipados-report`, `ipados-touch`, `ipados-gpu-read`, `ipados-touch-wc` (write-combining sin mejora y sin arrancar en las pruebas), los diagnósticos UFS y los arranques antiguos. Copia completa en `config/x910-ufs-root-before-cleanup.toml`. Los kernels antiguos siguen en la ESP, sin borrar.

C44 instalado: commit **fe0d78e**, run **41154201198**, artefacto **q2q-xnu-source-91**, kernel **336f24b39696b5f0796ef5b1b9a5451411022c0b48d79df10ce42a128a9d4c3e**, con IOGPUFamily, IOSurface, IOHIDFamily e IOHIDEventDriver prelinkados; ADT **bac83e43…** (marcador `GpuAddon`); addon **02f2a5df…** (sin `--publish`); trust cache del propietario **1cd9853d…** (3 CDHash más los dos módulos originales de 7416ca4f…). `record_x910_hid_abi.py`, auditorías de display y pila PASS; hash de texto de IOGPUFamily igual al del candidato c33-gpu. **Sin QEMU**: el ADT exige el addon. Boot **358e8a72…**. Menú **1f5e6e97… → 068a41ab…** (6 entradas). Registro `artifacts/xnu-ufs-root-c44/deploy-20261031T013438Z/record.json`. Relectura ESP de solo lectura correcta para los cinco ficheros. **Pendiente en hardware:** entrada 1 (regresión con este kernel) y entrada 2 (Metal), línea `GPUZ`.

### C44 en hardware: entrada 1

**Hardware real, entrada 1**: arrancó; el propietario la nota algo mejor. Dos parones: el primero se recuperó tras mucho rato cargando; en el segundo forzó el apagado. Informe `c44-opt1.json`, round 5, 452 s: `SWAP calls=754`, `COPY n=754 last=292ms max=296ms avg=155ms`, `TOUCH6 ok=2755 bad=0 hid=3/2172 fix=1/1`.
- Quitar los escaneos no cambia el tiempo de copia (no estaba medido dentro), pero sí elimina dos lecturas completas por swap en los 32 primeros. La mejora percibida no está cuantificada: 754 swaps frente a 85 dependen también del uso.
- launchd: `backboardd [56] exited due to SIGBUS`, tras **177,185 s**, y SpringBoard detrás. Antes fueron 384 s y 403 s: **no es un tiempo fijo**, se descarta esa pista. Encaja con el primer parón (coincidencia no comprobada). Del segundo no hay registro: el apagado forzado pudo perder el log.

### C45 (en CI): registro de salidas sin detener el sistema

`x910-exit-log=1` (entradas 1 y 2): al salir backboardd o SpringBoard se escribe `/private/var/db/x910-exit-<n>.txt` con PC, LR, ESR, instrucción y registros del último fallo EL0 de ese proceso, con el formato del informe (`round=900+n`), legible con `scan_x910_report_file.py`. Copia previa del menú `config/x910-ufs-root-before-c45.toml`.

### C44 en hardware: entrada 2 (Metal)

**Hardware real, entrada 2**: arrancó, táctil correcto, sin artefactos, fluidez parecida según el propietario. Informe `c44-opt2.json`, round 11, 915 s:
- `GPUZ 9 0 0 0 0 0 0 0`: **TrustZone autenticó el zap de Samsung y el CP salió del modo seguro** (etapa 9; init, mem_setup, auth y fence a 0).
- `GPU6 M a1.2/1.2 k0 s5/0 r1 o0/0/0 n18 d00:0/231`: IOGPUFamily cargada, **acelerador publicado (s5)**, `MetalPluginName` leído 18 veces, pero ambos montajes del addon en etapa 1 con estado 2 (ENOENT), 0 aperturas del plugin y `adrenoprobed` nunca visto.
- `COPY n=393 avg=199ms` y `gpu=0/0`: la copia sigue por CPU; el plugin no está disponible. Por eso no hay mejora.
- **Causa**: el kernel no contiene `NGPUADD2` ni `GpuAddon`. El `zzy-native-gpu-addon-mount.patch` del árbol base 0597c81b solo monta; el que desempaqueta el addon a `/private/var/ngpu` es el de UniXNU 82dd277. El addon instalado en la ESP nunca se escribió en Data.

C45 instalado: commit **137a926**, run **41157114006**, artefacto **q2q-xnu-source-92**, kernel **290392a5…**; ADT **bac83e43…**, addon **02f2a5df…**, trust cache **1cd9853d…**; `record_x910_hid_abi.py`, auditorías PASS; sin QEMU. Menú **068a41ab… → 1543aa58…**. Registro `artifacts/xnu-ufs-root-c45/deploy-20261031T020611Z/record.json`. Relectura ESP correcta.

### C46 (en CI)

`ci/zzy-native-gpu-addon-mount.patch`: copia sin cambios del parche de UniXNU 82dd277, que sustituye al del árbol base. Objetivo: `M a5…/5…`, plugin abierto y `adrenoprobed` vivo.

Primer intento de C46 (8d26639, run 41158511869): no compila, `BINDM_FORCE_ROOT` sin declarar: el parche de 82dd277 ya no trae las partes de bindfs. Además el kernel necesita `native_ram_block_gpu_addon`, ausente en nuestro NativeRamBlock. Solución: `kern_exec.c` del parche de 82dd277, bindfs y startup del parche base, y solo esa función de NativeRamBlock d4d22d98 (`ci/x910-native-ram-block-gpu-addon.py`); el almacenamiento de Data no cambia.

C46 compilado y sin instalar: commit **0c4f44a**, run **41159190611**, artefacto **q2q-xnu-source-94**, kernel **fc51ce65e608358328be8d8dac7b6f24d06278eccfce3d275e227d96e9e822bc**; ADT **bac83e43…**; contiene `NGPUADD2` y `GpuAddon`. `record_x910_hid_abi.py`, auditorías de display y pila PASS; sin QEMU (el ADT exige el addon). Se instala cuando la tablet vuelva a TWRP, después de leer el informe de la entrada 1 con C45.

C46 instalado: registro `artifacts/xnu-ufs-root-c46/deploy-20261031T024918Z/record.json`, menú **1543aa58…** sin cambio, relectura ESP correcta (kernel **fc51ce65…**, addon **02f2a5df…**, trust cache **1cd9853d…**).

### C45 en hardware: causa del SIGBUS de backboardd

**Hardware real, entrada 1**: arrancó, fluidez igual; según el propietario, abrir cualquier app que no sea Ajustes se queda pillado y acaba cayendo SpringBoard. Registro `x910-exit-0` (`c45-opt1.json`, round 900, 351 s):
`backboardd[56] rv=a` (SIGBUS), `PC=1fcbe1bc4`, `ESR=92000061`, `INSN=d50b7423`, `x0=11cc20000 x2=54f400 x3=11cc20040`, `x19obj … 73800000b90`.
- `d50b7423` = **`dc zva, x3`**. ESR: abort de datos desde EL0, DFSC 0x21, **fallo de alineación**. x0/x2 parecen un borrado de 5,5 MiB (lectura mía de los registros, sin símbolos). El objeto en x19 lleva 0x738 × 0xb90 = 1848 × 2960, el tamaño de la pantalla.
- Arquitectura: `DC ZVA` da fallo de alineación sobre memoria Device. Hipótesis (sin comprobar): esa superficie se mapea en backboardd como Device. Encaja con el síntoma: solo un borrado grande usa `dc zva`, y abrir una app crea una capa grande. Dibujar sobre memoria Device también podría explicar parte del lag.
- SpringBoard (`rv=9`) es consecuencia: lo mata RunningBoard por el reinicio de backboardd.

### C47 (en CI): emulación de DC ZVA

`handle_alignment_fault_from_user` de XNU es un hook vacío. Ahora llama a `x910_fault_zva` (`X910UserFault.inc`): si la instrucción es `dc zva`, pone el bloque a cero con `copyout` y avanza el PC. Cualquier otro fallo de alineación sigue siendo fatal. Línea `ZVA n/va/pc/wimg` con el primer caso y los atributos de la página, para decidir si conviene cambiar el mapeo de fondo. Coste: una excepción cada 64 bytes durante esos borrados. Ningún binario de Apple cambia.

### C46 en hardware: entrada 2

**Hardware real, entrada 2** (`c46-opt2.json`, 453 s): `GPU6 M a1.2/1.2 k0 s5/0 r1 o0/0/0 n0 d00:0/216`, `GPUZ 9 …`. El addon **sigue sin aparecer** en Data (ENOENT en `/private/var/ngpu/addons`), aunque el kernel ya contiene el instalador. Faltan los contadores `native_gpu_addon_*`, que no se mostraban. El registro round 900 de ese escaneo es el mismo de C45 (mismos valores): el fichero sigue en Data de un arranque anterior.

### C48 (en CI)

Línea `GPUA` con ficheros, escritos, iguales, fallos, error, rango del cargador y memoria física. Incluye la emulación de DC ZVA de C47.

C48 compilado, sin instalar (el propietario se llevó la tablet a cargar): commit **bfccac4**, run **41162512170**, artefacto **q2q-xnu-source-97**, kernel **823c7a7d36d070dd81dd37319d2bf2b5c88431eadcc226fd7c98323c4a8757de**; ADT **bac83e43…**; contiene `ZVA`, `GPUA` y `NGPUADD2`. `record_x910_hid_abi.py`, auditorías de display y pila PASS; sin QEMU. C47 (kernel **977b9082…**, q2q-xnu-source-96) compilado y descartado por pedir el propietario probarlo todo junto. Instalado en la tablet: C46. Comandos, rendimiento y siguiente hardware en `docs/next-steps-x910.md`.

C48 instalado: boot **358e8a72…** comprobado; registro `artifacts/xnu-ufs-root-c48/deploy-20261031T101713Z/record.json`; relectura ESP de solo lectura: kernel **823c7a7d…**, ADT **bac83e43…**, addon **02f2a5df…**, trust cache **1cd9853d…**, menú **1543aa58…** sin cambio. **Pendiente en hardware:** entrada 2 abriendo apps; líneas `ZVA` y `GPUA`.

### C48 en hardware: entrada 2

**Hardware real, entrada 2**: las apps abren y el sistema no cae; rendimiento igual según el propietario; Ajustes a veces se queda en negro sin tumbar el sistema (sin causa identificada). Informe `c48-opt2.json`, round 7, 559 s. Los registros round 900/901 son los antiguos de C45, sin salidas nuevas de este arranque.
- `ZVA n=86992 va=116a13040 pc=1fd1b1bc4 wimg=17`: **la emulación funciona**. 86992 × 64 = 0x54f400 bytes: exactamente un borrado de 5,5 MiB hasta ese momento.
- **`wimg=0x17` = `VM_WIMG_RT`** (`osfmk/arm/memory_types.h`, `VM_WIMG_IO | VM_MEM_RT`): memoria de tiempo real, sin caché y de tipo dispositivo aquí. Explica `dc zva` y hace probable que el dibujo por CPU y la lectura de la copia vayan sin caché. Lo demás es hipótesis hasta medir.
- `COPY n=433 last=308ms avg=206ms`.
- `GPUA files=8 written=0 same=0 failed=8 err=2 range=a07fc0000+b8bc00 phys=9ff47c000+180000000`: **el addon llega al kernel** y el rango es válido. Falla al escribir: `native_gpu_addon_parents` solo crea carpetas por debajo de `/private/var/ngpu/`, y esa carpeta venía de la semilla de Data de sheng.
- GPU sana: `GPUZ 9`, `H420 R1 I0 F0`, `s5/0`, `n17`.

### C49 (en CI)

- `ci/x910-pmap-rt.patch`: `x910-rt-wimg` en `wimg_to_pte`. 1 = write-combining, 2 = caché, solo para `VM_WIMG_RT` en DRAM. Sin el argumento, comportamiento original.
- Addon: `native_gpu_addon_parents` empieza en `/private/var/`, así crea también `ngpu`.
- Menú: entrada 1 con `x910-rt-wimg=2`, entrada 2 con `x910-rt-wimg=1` (la GPU leerá esas superficies, y el modo con caché exigiría limpieza). Copia previa `config/x910-ufs-root-before-c49.toml`.

C49 instalado: commit **f17166f**, run **41193295664**, artefacto **q2q-xnu-source-98**, kernel **af989090785517c79cbdfcbe1b4040c24d0de6d9d126500eb97e63694c962937**; ADT **bac83e43…**, addon **02f2a5df…**, trust cache **1cd9853d…**; `record_x910_hid_abi.py`, auditorías de display y pila PASS; sin QEMU. Boot **358e8a72…**. Menú **1543aa58… → 5b9bdd21…**. **Pendiente en hardware:** entrada 1 (`COPY`, fluidez) y entrada 2 (`GPUA`, `GPU6`, `gpu=`).

### C49 en hardware: entradas 1 y 2

Según el propietario: entrada 1 con fluidez parecida; entrada 2 sin artefactos y parecida a la 1. Último informe (`c49-opt.json`, round 12, 855 s): `GPUA files=8 written=8 failed=0`, `GPU6 M a5.0/5.0 k0 s5/0 r1 o0/0/0 n0 d00:0/223`: **el addon se instala y ambos montajes funcionan**. `ZVA n=0`: con el mapeo cambiado ya no falla `dc zva`. Sin aperturas del plugin ni `adrenoprobed`, y el addon va sin `--publish`.
- `COPY n=21 last=305ms avg=201ms`: la copia **no mejora** con el origen en write-combining. Los valores son bimodales entre arranques (82-103 ms y 278-308 ms), sin explicar.
- Salvedad: `TOUCH6 ok=0 polls=0 hid=3/0` y `free_pages=47e`: este informe no registra toques y tiene poca memoria libre. Puede no ser el arranque que el propietario usó; no se puede atribuir la sensación de fluidez a estos números. El informe de la entrada 1 se sobrescribió.

### Composición por GPU preparada (sin recompilar, kernel C49)

Addon con `--publish` en `artifacts/gpu-userland-c2`: **3d2e1acc…**; mismos binarios y CDHash, trust cache **1cd9853d…** sin cambio. `zzw-native-adreno-sandbox-grant` ya está en el kernel. Entrada 2: añade `sheng-gpu-perf=8 -no_slto_panic ml-timeout-lock-panic-scale=40`, valores de sheng. Menú **5b9bdd21… → c1f0fa73…**; copia previa `config/x910-ufs-root-before-publish.toml`. La entrada 1 no cambia. Registro `artifacts/xnu-ufs-root-c49/deploy-20261031T111158Z/record.json`. Relectura ESP de solo lectura correcta. **Sin probar en hardware.** Riesgo conocido: sheng avisa de compilación de shaders lenta y aquí no hay caché de pipelines exportada; el primer arranque puede tardar. Esperado en el informe: `GPU6 o>0`, `GPU5` con actividad y `gpu=` distinto de 0/0.

### Addon con --publish en hardware: entrada 2

**Hardware real, entrada 2**: lag parecido según el propietario. Informe `c49-pub.json`, round 5, 471 s:
- `GPUA files=9 written=1 same=8`: la marca de publicación se escribió. `GPU6 M a5.0/5.0 k0 s5/0 r1 o0/0/0 n17`: montajes bien, `MetalPluginName` leído 17 veces, **cero aperturas**.
- `GPU7 K0`: **ningún marcador del plugin ha llegado al kernel**. `deviceForPort` marca 0x6800 en cuanto corre en backboardd, y la fila 5 no lista ningún `IOServiceOpen`. Lectura: el código del plugin no llega a ejecutarse o no llega a esa ruta. La composición por GPU **no está activa**: `gpu=0/0`, `COPY n=246 avg=166ms`, sigue por CPU.
- `GPU3 L … b195/0 B153 Report`: el binario y el bundle se consultan (195 y 153 veces); el último proceso es ReportCrash. `p0/0/0` y `a0`: launchd no consulta las plists de `adrenoprobed` y el daemon no arranca.
- Búsqueda de solo lectura en Data (`tools/scan_x910_data_text.py`): sin informes de fallo que mencionen el plugin, solo copias de binarios.
- Hipótesis sin comprobar: dyld o AMFI rechazan cargar el bundle en backboardd. Falta evidencia: AMFI lo avisaría en el buffer de mensajes del kernel, que no se guarda.

### C50 (en CI): buffer de mensajes del kernel en Data

`x910-msgbuf-file=1` (entradas 1 y 2): en cada ronda del informe, los últimos 60 KiB del buffer en 16 ficheros de una página (`round=1000+n`). Sirve para el plugin y para los arranques bloqueados. Menú **c1f0fa73… → ver registro**; copia previa `config/x910-ufs-root-before-c50.toml`.

C50 instalado: commit **9dc42c8**, run **41197078556**, artefacto **q2q-xnu-source-99**, kernel **29e8b7a36d0aa2f991d808428aef0ee0a04901411e04efcc348d444d59feca29**; ADT **bac83e43…**, addon con `--publish` **3d2e1acc…**, trust cache **1cd9853d…**; `record_x910_hid_abi.py`, auditorías de display y pila PASS; sin QEMU. Boot **358e8a72…**. Menú **c1f0fa73… → 237e3060…**. Registro `artifacts/xnu-ufs-root-c50/deploy-20261031T114110Z/record.json`. Relectura ESP de solo lectura correcta. **Pendiente en hardware:** entrada 2, unos 5 min; leer los registros `round=1000+n`.

### C50 en hardware: entrada 2, primeros mensajes del kernel

**Hardware real, entrada 2**: igual de fluidez. Informe `c50-opt2.json` (557 s) y `c50-msgbuf.txt` (de 83 s a 525 s): `gpu=0/0`, `COPY avg=170ms`, `K0`, `o0/0/0`, `b186/0 B144 Report`.
- **`iconservicesagent` en bucle**: launchd registra `exited due to SIGSEGV` cada 10 s aproximadamente, con ReportCrash detrÃ¡s. Ese proceso estÃ¡ en `NativeSandboxGrantProcess`. Es probable (sin comprobar) que cargue el plugin y caiga; explicarÃ­a que ReportCrash toque el binario. Falta saber si tambiÃ©n pasa sin addon. El bucle consume CPU de forma continua y puede pesar en el lag.
- Ninguna menciÃ³n de AMFI, backboardd ni del plugin en esa ventana; empieza a 83 s, asÃ­ que la carga en backboardd pudo quedar fuera.
- `audiomxd` muere por lÃ­mite de memoria de 50 MB a 455 s. Otro consumo sin relaciÃ³n con la GPU, sin analizar.

### C51 (en CI)

- Registro de salida tambiÃ©n para `iconservicesagent`, sus 2 primeras (`round=910+n`).
- Primera ronda de mensajes conservada aparte (`round=1100+n`).

C51 instalado: commit **88d3d15**, run **41199089237**, kernel **19d50539cd208909c90e0342a85ccd86880d76e103bcc712f6b2f918733042af**; addon **3d2e1acc…**, menú **237e3060…** sin cambio; registro `artifacts/xnu-ufs-root-c51/deploy-20261031T120931Z/record.json`. **Pendiente en hardware:** entrada 2 y, por separado, entrada 1.

### C51 en hardware: entrada 2

`c51-opt2.json`: `iconservicesagent` cae con `PC=0`, `ESR=82000005` (salto a dirección nula), `LR=1ab8a6ac4`, `cache+=141ac000`; dos caídas con la misma dirección. Sigue `K0`, `o0/0/0`, `gpu=0/0`, `COPY avg=167ms`. La ventana temprana del buffer cubre solo 52 s (4596–4648 según el contador, que no parte de cero) y no menciona plugin, AMFI ni backboardd. La corrección se aplicó (`text-fixup … applied`). Pendiente: entrada 1 para saber si la caída ocurre sin addon.

### C51 en hardware: entrada 1 frente a entrada 2

**Hardware real, entrada 1** (`c51-opt1.json`, round 3, 323 s): **ninguna caída de `iconservicesagent`** y ningún registro de salida nuevo. `COPY n=58 last=100ms avg=122ms`, `TOUCH6 ok=249 bad=0`. El bucle de la entrada 2 viene de la parte de GPU.
- Caída de la entrada 2: `CoreImage + 0x1b0ac4`, tras `ldr x8,[sp,#0xe8]; ldr x0,[sp,#8]; mov w1,#0xb71; blr x8`, con x8 nulo. 0xb71 es `GL_DEPTH_TEST`: un puntero de función de OpenGL ES (lectura mía del desensamblado). Encaja con el plugin: un proceso que no esté en `NativeAdrenoMetal.clients` recibe nil y, con el acelerador publicado, CoreImage parece caer en la ruta GL.
- Argumentos solo en sheng, aún sin usar: `offline-mobile-graphics-client=1`, `offline-key-events=1`, `sheng-staged-apps=1`, `sheng-vsync=144`.

### Addon con --clients (sin recompilar, kernel C51)

`artifacts/gpu-userland-c3`: `--publish --clients iconservicesagent,WidgetRenderer_Default,PosterBoard`, la lista de `NativeSandboxGrantProcess`. Mismos binarios y trust cache. Un cliente listado crea su propio dispositivo o envía su motivo de fallo por los marcadores, así que `K` debería dejar de ser 0 si el plugin se ejecuta. **Sin probar en hardware.**

### C51 en hardware: entrada 2 con `--clients`

**Hardware real, entrada 2** (`c51-clients.json`, GPU a 280 s): `GPU6 o9/4/9`, por primera vez hay aperturas del plugin; `K0`, `gpu` sin composición.
- El buffer de mensajes muestra la causa: `Sandbox: iconservicesagent deny(1) iokit-open-user-client AGXDeviceUserClient` y `IOUC AGXDeviceUserClient failed MACF`, también en PosterBoard y MobileSlideShow.
- CI compila sheng `ae61b4d` (`sources.lock.json`), no `d92e7996`. Ese pin pone `NativeSandboxGrantProcess` solo a `backboardd`; la lista ampliada es de `d92e7996`. Mi referencia a `d92e7996` como pin del probe estaba equivocada.
- `iconservicesagent` sigue en bucle (PC=0 desde CoreImage con `0xb71`), coherente con recibir un dispositivo nulo tras la denegación, sin comprobar.
- Sin dato: si `backboardd` abre el driver; ningún mensaje lo nombra.

### C52 (instalado, sin probar)

- Lista de concesión del kernel igual a la de sheng `d92e7996`: `backboardd,iconservicesagent,WidgetRenderer_Default,PosterBoard`.
- Filas `GPUC` en el informe: aperturas, rechazos y cierres por proceso.
- Kernel c90fad2a, ADT bac83e43, trust 1cd9853d, addon e2ad70e2, menú 237e3060 sin cambios; lectura independiente del ESP correcta. Auditorías HID, display y stack en PASS. Registro `artifacts/xnu-ufs-root-c52/deploy-20261031T142418Z/record.json`.

### C52 en hardware: entrada 2

**Hardware real, entrada 2** (`c52-opt2.json`, 1006 s): sin artefactos, misma fluidez según el propietario. `gpu=0/0`, `COPY avg=165ms`, `K0`, `o8/7/8`.
- `GPUC iconservicesagen o8 r7 c8 e2d5`: es el único proceso que abre, hasta el tope de 8. **`backboardd` no abre el driver.**
- Sigue `IOUC AGXDeviceUserClient failed MACF`. Error mío: el parche del pin base compara la propiedad con un solo nombre, así que la lista con comas no coincide con ningún proceso, tampoco con `backboardd`.

### C53

- Parche de concesión de UniXNU 82dd277, que lee la lista.
- Filas `GPUN`: procesos que leen `MetalPluginName`. Sirve para saber si `backboardd` llega a buscar el dispositivo; el acelerador se publica más de 60 s después de Data y `backboardd` arranca antes (hipótesis sin comprobar).
- Kernel 0d100183, ADT bac83e43, trust 1cd9853d, addon e2ad70e2, menú 237e3060 sin cambios; lectura independiente del ESP correcta. Auditorías HID, display y stack en PASS. Registro `artifacts/xnu-ufs-root-c53/deploy-20261031T145806Z/record.json`.

### C53 en hardware: entrada 2

**Hardware real, entrada 2** (`c53-opt2.json`, 2235 s de uptime, timestamps de userland desde unos 1450 s; ese retraso no está explicado):
- La concesión funciona: desaparece `failed MACF` en las primeras aperturas y `iconservicesagent` usa el driver: `GPU5 x404 c396 f0 g34 u24`, `GPUC o8 r10 c8 m1664`.
- `iconservicesagent` ya no muere por PC=0 en sus dos primeras salidas, sino con SIGABRT (`rv=6`), sin causa capturada. Agota el tope de 8 aperturas y luego sigue en bucle. También aparece `vm_page_find_contiguous(num=16384…) found 0`, sin relación comprobada.
- `GPUN`: leen `MetalPluginName` iconservicesagent (14), Preferences (1) y MobileSlideShow (1). **Ni backboardd ni SpringBoard.** La composición sigue por CPU: `gpu=0/0`, `COPY avg=170ms`.
- Hipótesis sin comprobar: `backboardd` busca Metal antes de que exista el acelerador.

### C54

- `x910-gpu-delay=<s>` (por defecto 60); entrada 2 con 0. Fila `GPUT published=` con el segundo de publicación. Menú anterior en `config/x910-ufs-root-before-c54.toml`.
- Primer CI fallido por `strstr`, inexistente en el kernel; corregido con `strnstr`. Kernel aadcc349, ADT bac83e43, trust 1cd9853d, addon e2ad70e2, menú bb9d825e; lectura independiente del ESP correcta. Auditorías HID, display y stack en PASS. Registro `artifacts/xnu-ufs-root-c54/deploy-20261031T195036Z/record.json`.

### C54 en hardware: entrada 2, primera composición por GPU

**Hardware real, entrada 2** (`c54-opt2.json`, 855 s): el propietario confirma aceleración, "bastante mejor" aunque lejos de perfecto.
- Se confirma la hipótesis: con `x910-gpu-delay=0` el acelerador se publica a 78 s (`GPUT`) y `backboardd` y SpringBoard leen `MetalPluginName` (`GPUN`). `GPUC backboardd o2 c1 s0 m1354`.
- La copia por CPU desaparece: `COPY n=0`. Presentados `copies=2930`, `GPUW0 R PF 2926/0`. La fila `gpu=0/0` no refleja este camino y no sirve para medirlo.
- GPU: `GPU5 x68855 c61089 f0`, sin fallos en esa fila. `GPU3 p2/3/3`: ahora launchd sí consulta las plists de `adrenoprobed`.
- Pendiente:
  - `iconservicesagent` y `WidgetRenderer_Default` siguen cayendo; las salidas registradas son SIGABRT (`rv=6`), sin causa capturada. Agotan el tope de 8 aperturas (`o8 r13`, `o8 r1`).
  - `SWAP calls=3880 ok=2930 rej=950`: 950 rechazos sin analizar.
  - `GPUW1 ST4 BinaryArchive(InvalidFile…)`: falla la carga de un archivo binario de pipelines; el mensaje está truncado. Sin comprobar cuánto pesa en los tirones.
  - No hay medida de tiempo por fotograma; la mejora de fluidez es solo apreciación del propietario.
  - Un solo arranque con este retardo: la consistencia del arranque está sin evaluar.

### Causa de los abortos y plan de C55

Informes de fallo en Data (`c54-crash.json`, lectura por bytes):
- `iconservicesagent`: `-[… sharedMemorySize]: unrecognized selector`, lanzado desde `CIMetalDeviceGetLimits`. El plugin en el pin `ff0c70d7` no tiene ese método; NativeMetal upstream sí. Falta comprobar si WidgetRenderer cae por lo mismo.
- PosterBoard: sheng documenta que su almacén de datos nunca es viable en un Data sin protección de datos ("Failed to migrate to Version 61 from 59"), por lo que no se crea ningún póster ni fondo. No se ha confirmado aquí en un registro de ejecución.

Cambios de C55:
- Plugin con `sharedMemorySize`, igual que upstream. Nuevo userland en CI, rama `x910-metal-userland`.
- **Aprobación:** el propietario pide que PosterBoard funcione y el fondo aparezca ("arregla que funcione postboard"); lo aplico como aprobación de los 2 fixups de sheng para PosterBoardServices: `dyld_shared_cache_arm64.13,1b05bec,44008052,24008052` y `…,1b05b08,…`. Bytes originales comprobados en la copia local 21H461. En memoria, tras validar la firma. El fixup de BTAudioHALPlugin sigue sin aprobar y sin aplicar.
- Se añaden en `/chosen/text-fixups` del ADT, porque la línea de argumentos está cerca del límite. Por eso afectan a todas las entradas.
- Fondo: overlay PNG de `7570.iPadOS_17_Flat` (`tools/make_x910_wallpaper.py`, equivalente a `make-wallpaper-overlay.py` sin sips), porque no hay decodificador HEVC.
- Filas `GPUF` (fotogramas por ventana de 2 s) y `GPUX` (último fallo del plugin por proceso).

### C55

Kernel 862f5d67, ADT 7fd9b6c6, trust 2febae42, addon `artifacts/gpu-userland-c4` 994ff756 (`--publish --clients iconservicesagent,WidgetRenderer_Default,PosterBoard --wallpaper`, 20,4 MB), menú bb9d825e sin cambios. Userland CI run 41238348763, kernel CI run 41238350864. Lectura independiente del ESP correcta. Auditorías HID, display y stack en PASS. ESP al 97 %, quedan unos 17 MB. Registro `artifacts/xnu-ufs-root-c55/deploy-20261031T203211Z/record.json`.

### C55 en hardware: entrada 2

**Hardware real, entrada 2**: el fondo ya aparece; rendimiento igual según el propietario. `GPUN` incluye PosterBoard y sus extensiones, `GPUC PosterBoard o2 c1 s1 m1690`.
- Informe `c55-opt2.json`: la última página legible es del segundo 172; los mensajes llegan a 843 s. Error mío: las filas nuevas desbordan el buffer de la ronda y esta no llega a `X910REPORT-END`. Corregido para C56.
- `GPUF` hasta 172 s: `idle=36 lt5=5 lt15=10 lt30=3 ge30=0 peak=44` (máximo unos 22 fps en una ventana). Es arranque, no uso.
- Abortos (`c55-crash.json`): `iconservicesagent` por `dedicatedMemorySize` (el siguiente tras `sharedMemorySize`), `WidgetRenderer_Default` por `getGPUPriority` desde RenderBox. Por eso `GPUX … no-device … Vulkan(-3)`, sin relación comprobada con el tope de aperturas.

ESP: borrados por petición del propietario `kernel-apfs-tc-panic.*`, `kernel-pmgr-el0.*`, `kernel-pmgr-pan.*`, `kernel-source-owned.macho` y `handoff-probe.*`, ninguno referenciado por el menú. Del 97 % al 63 %, 196 MB libres; hashes de lo que arranca comprobados después.

### Upstream por delante de los pines (hallazgo)

Comparado con GitHub el 2026-10-31:
- NativeMetal +41 sobre `ff0c70d`: rendimiento de presentación, parches de dibujo 0009-0016 del puente, priming de shaders, render en memoria de sistema.
- NativeAdreno +21 sobre `5cf1135`: deja de vaciar la TLB de GPU en cada envío, índice de handles, mapeo sin escaneo de alias, un fotograma de hasta 128 IB en un envío.
- NativeMobileDisplay +4 sobre `c031d88`: scanout directo de la superficie del compositor.
- UniXNU-sheng +158 sobre `ae61b4d`: incluye `ButtonProbe`, `AudioProbe`, `BatteryProbe`, `BacklightProbe`, `AdspProbe`, `DisplayTimingProbe` y `drivers/Ath12kWifi`, para el mismo SoC.

Actualizarlos juntos es la vía con más potencial de rendimiento y hardware, pero toca ABI de kernel, plugin y traductor. Sin probar.

### C56

- Plugin con las entradas de upstream que usan Core Image y RenderBox: memoria, prioridad de cola, `presentDrawable`, creación asíncrona de pipelines, `newPipelineLibraryWithFilePath`.
- La ronda solo lleva las filas breves, y vuelve a ser legible.
- Kernel c11c7e1d, ADT 7fd9b6c6, trust d0c14479, addon `artifacts/gpu-userland-c5` 5473226c, menú bb9d825e sin cambios. Userland CI run 41240976560, kernel CI run 41240979160. Lectura independiente del ESP correcta. Auditorías HID, display y stack en PASS. Registro `artifacts/xnu-ufs-root-c56/deploy-20261031T210556Z/record.json`.

### C56 en hardware: entrada 2

**Hardware real, entrada 2** (`c56-opt2.json`): según el propietario los widgets siguen sin verse y Ajustes casi siempre se queda medio colgado o tarda mucho en cargar.
- Sin fallos nuevos de otro tipo en Data; `GPUC WidgetRenderer_D o2 r0 c1 s1`, se mantiene conectado. La causa de que los widgets no se vean está sin averiguar.
- La medida de fps tampoco es válida: la ronda completa ocupa varias páginas y el escáner no las encuentra juntas (la hipótesis de C55 sobre el buffer no bastaba). Solo hay `GPUF` a 133 s: `peak=81` (unos 40 fps en una ventana). Hay otra copia en Data con `idle=237 lt5=10 peak=6` y sin toques, de boot sin identificar.

### U1: drivers de upstream

Trabajo hecho con la tablet en TWRP y sin reiniciarla. Ramas `x910-upstream-gpu` (kernel) y `x910-upstream-userland`; `sheng-security-trustcache` no cambia.
- Kernel: NativeAdreno `a9a2cbb`, kits `AdrenoPM4 282606b`, `AdrenoFirmware 20ad3d7`, `ArmSmmu4K 83969cd`, `GpuPowerProbe` de sheng `28b3028`, GMU de `UniXNU-sm8550-common a9f45dc`. Run 41284430385, kernel 83acd238, ADT 7fd9b6c6. Auditorías HID, display y stack en PASS.
- Userland sobre UniXNU `6790e7c`: NativeMetal `a0f0287`, traductor `624bab3`, 24 parches del puente. Run 41289432042. Addon `artifacts/gpu-userland-u1` a24c4fa2 (`--publish --wallpaper`), trust 37d5c944.
- **Display sigue en `c031d88`**: la versión nueva necesita otra ABI. Sin el scanout directo ni el retiro temprano. El cliente del plugin (GopFramebuffer `19ef3a7`) es más nuevo que el kernel; compatibilidad sin comprobar.
- Ajustes propios: `task_get_gpu_role` no existe en xnu-10063, todo proceso cuenta como primer plano; `native_pmap_user_mappings` responde 0; concesión con `*` (como sheng), por lo que **cualquier proceso abre este driver sin el veredicto del sandbox**, solo para este cliente.
- **Sin validación en simulador:** el simulador del proyecto no arranca el dispositivo en el runner y sus pruebas no se ejecutan. Tampoco el replay opcional.
- `GPUF` y compañía se escriben en una página propia cada 30 s durante todo el arranque.

Menú 163def03 (anterior en `config/x910-ufs-root-before-u1.toml`): entrada 2 con drivers nuevos; **entrada 3 con C56 intacto** (`kernel-c56.*`, hashes comprobados) como vuelta atrás. Lectura independiente del ESP correcta, ESP al 91 %. Registro `artifacts/xnu-ufs-root-u1/deploy-20261101T085538Z/record.json`. No reiniciada.

### U1 en hardware: entrada 2

**Hardware real, entrada 2** (`u1-opt2.json`, 497 s): el propietario solo ve la pantalla del cargador con el menú y las bandas, sin manzana. El sistema **sí arrancó**: `GPUA files=14`, `TOUCH6 ok=1947`, `GPU5 x4708 c3634 f0`, y `GPUC` con backboardd, SpringBoard, mediaserverd, PosterBoard y otros.
- Causa de la pantalla fija: `SWAP calls=23385 ok=0 rej=23385`, `REJ fmt=62336138 ('b3a8') planes=2`. `GPUF idle=216 peak=0`. El driver de pantalla `c031d88` solo acepta BGRA. Sospecha confirmada de la mezcla display antiguo y plugin nuevo.
- Sin comprobar por qué el servidor de render elige ese formato con el plugin nuevo; `supportsExtendedXR10Formats` sigue a 0 para backboardd.

### U2

Solo userland: el plugin pone `CAEnableDeepFramebuffer=false` en backboardd, sin tocar binarios de Apple. Puede no bastar si QuartzCore lee el ajuste antes de cargar el plugin.

Userland CI run 41315498158. Addon `artifacts/gpu-userland-u2` cb49684a, trust bf0f4213; kernel 83acd238, ADT 7fd9b6c6 y menú 163def03 sin cambios. Lectura independiente del ESP correcta. Registro `artifacts/xnu-ufs-root-u1/deploy-20261101T144315Z/record.json`.

### U2 en hardware: entrada 2

**Hardware real, entrada 2** (`u2-opt2.json`, 756 s): el propietario ve el menú en un intento y pantalla negra en otro. El ajuste de framebuffer profundo **funciona**: ya no hay rechazos que impidan presentar, `GPUW0 R PF 21/0`. Pero muy lento:
- `t8513 a2218`: última copia a pantalla 8,5 s, media 2,2 s. `GPUF idle=323 lt5=23 peak=3`. En C55 eran `t30 a42`.
- `v4/1600`: la comprobación por lectura ve 1600 filas distintas entre superficie y scanout (`v4/0` en C54 y C55). Podría explicar la pantalla negra. Sin causa comprobada.
- Último fallo del plugin: `mediaserverd problem1 Values:pipelineLibrary:error: (answered nil)`.

### U2b: entrada 4 con `sheng-fb-bgra=1`

Solo menú. `TU_DEBUG=sysmem,nocb`, que el comentario del plugin da como medido mejor que memoria de tiles. El parche de `framebuffer_pixel_format` que lleva ese argumento está en una rama `__arm64e__` para otra compilación, así que aquí no toca QuartzCore; comprobar en el marcador. Menú anterior en `config/x910-ufs-root-before-u2b.toml`.

### U2b en hardware: entrada 4

**Hardware real, entrada 4** (`sheng-fb-bgra=1`): pantalla negra. Informe a 287 s: `PF 6/0 v4/1600 t782 a2120`, igual que U2. El modo de render no es la causa.
- Pista: `GPU2 C1 m1 c70108000 uc440fe61 v70108000`: una muestra con la vista cacheada y la no cacheada distintas; en C54-C56 era `m0`. Quien la escribe, `coherenceProbe` del `GpuPowerProbe` nuevo, activa la coherencia IO si pasa su prueba. Esa fila de resultado no se guarda en nuestro informe, así que no sé si quedó activa.

### U2c: entrada 4 con `sheng-gpu-coherent=0`

Solo menú: desactiva la coherencia IO y vuelve al mantenimiento de caché por envío.

**Hardware real, U2c**: igual, en negro. Informe a 475 s: `PF 6/0 v4/1600 t552 a2208`, `GPUF idle=184 lt5=12 peak=2`, y sigue `GPU2 C1 m1`. La coherencia IO queda descartada como causa. Hay muy pocos fotogramas y el sistema pasa casi todas las ventanas sin presentar.

### U3: diagnóstico en el kernel y menú limpio

- Filas `GPUD` (coherencia, IB por envío, stalls, fence, auditoría WC) y `GPUS` (swaps), en la página propia de cada 30 s.
- Menú a petición del propietario: solo prueba y C56, con arranque automático de la prueba a los 5 s. Anterior en `config/x910-ufs-root-before-u3.toml`.

Kernel 90a35f3a, ADT 7fd9b6c6, addon u2 cb49684a, menú 5975564e. Kernel CI run 41322411435. Registro artifacts/xnu-ufs-root-u3/deploy-20261101T155416Z/record.json.

### U3 en hardware: entrada 1

**Hardware real** (`u3-opt.json`, 578 s): otra vez negro. `GPUS calls=16 ok=16 rej=0 xfer=16`, `PF 11/0 v4/1600 t714 a1655`, `GPUF idle=241 lt5=15 peak=2`.
- `GPUD io=1 … -> on`: la coherencia IO pasa su prueba. Con U2c ya se vio que apagarla no cambia nada.
- `GPUD ib=43/199/23/3`: solo 43 envíos a la GPU en 10 minutos. `fw=567/4ce/…/88/0`: 1230 de 1383 esperas expiran, pero son sondeos de 100 us como máximo, no atascos (comentario en `NativeAdrenoSubmit.cpp`); `fp=9/1/0/0`, `un=1a` son 26 esperas de más de 50 ms. **Corrección de lo que dije al propietario:** no es un atasco masivo de la GPU; casi no le llega trabajo.
- Sospecha: el presentador nuevo copia por el kernel de cómputo `scanout_opaque`, hecho para la pantalla de sheng; pondría alfa 0xff, coherente con `v4/1600`. Sin comprobar que sea la causa de los segundos por copia.

### U4

Solo userland: copia a pantalla por blit, como C56. Kernel U3 sin cambios.

Userland CI run 41324827941. Addon \rtifacts/gpu-userland-u4\ d33ca22f, trust f081e950; kernel 90a35f3a, ADT 7fd9b6c6 y menú 5975564e sin cambios. Lectura independiente del ESP correcta.

### U4 en hardware

**Hardware real** (`u4-opt.json`, 1667 s): sigue en negro. `PF 26/0 r0 v4/0 t609 a1078`, `GPUF idle=765 lt5=31 peak=2`, `GPUS calls=33`, `GPUD ib=76/386`.
- `v4/0`: el scanout coincide con la superficie. Las 1600 filas eran el alfa del kernel `scanout_opaque`. Por tanto, **la superficie que entrega el compositor es la que sale negra**, o la pantalla negra tiene otra causa; no se ha leído el contenido.
- Copia aún lenta (0,6 a 1 s) y casi sin fotogramas. Sin causa.
- Sin fallos nuevos en Data en la búsqueda de aborts; los de `getGPUPriority` y `sharedMemorySize` son de arranques anteriores.
- Decisión: dejo de mezclar pines. Menú con C56 por defecto (5 s) y busco una revisión de upstream cuyo driver de pantalla sea compatible.

### V1: conjunto de upstream de 2026-10-22

Commit de UniXNU `dc21175`, el último hallado con `NativeMobileDisplay c031d88` (nuestro driver de pantalla). NativeAdreno `cedcaa29`, ABI 1; NativeMetal `dce1bdc4`, `TU_DEBUG=nobin,nocb`; kits de ese árbol. Kernel: rama `x910-v1` desde `sheng-security-trustcache`, con `GpuPowerProbe` de `ae61b4d`. Userland: rama `x910-v1-userland`. No trae las mejoras posteriores de NativeAdreno (TLB, mapeo, 128 IB): llegaron con ABI 2 y display posterior.

Kernel 58fecd05 (run 41329912304), ADT 7fd9b6c6, addon \rtifacts/gpu-userland-v1\ cd6af283 (run 41331009006), trust b60988fa, menú e454fb11 con V1 por defecto a 5 s y C56 como segunda entrada. Auditorías HID, display y stack en PASS. Sin pruebas del simulador. Lectura independiente del ESP correcta. Registro artifacts/xnu-ufs-root-v1/deploy-20261101T173442Z/record.json.

### V1 en hardware

**Hardware real** (`v1-opt.json`, 1362 s): arranca y se usa; iconos de Ajustes visibles; los widgets no; "Acerca de" y otras acciones tardan o fallan, según el propietario.
- Primera medida válida: `PF 2316/0 r0 v4/0 t3 a10`, copia a pantalla de 10 ms de media. `GPUF idle=573 lt5=30 lt15=5 lt30=23 ge30=15 peak=92` (46 fps de máximo en una ventana). Sobre las ventanas con actividad, 38 de 73 van a 15 fps o más.
- Cuelgue de GPU al final: `GPU4 H1274 Rc30427 r1c1a/1d6b`, `GPU2 Q br 12b … bv 1cf …`, `GPU5 f7`: ring sin vaciar. Momento de inicio desconocido.
- Widgets: `WidgetRenderer_Default` cae cuatro veces seguidas a los 127-131 s (pids 219, 224, 225, 226), sin informe de fallo legible, y agota el tope de 8 aperturas: `o8 r1 e2d5`. `GPUX … no-device Vulkan(-3)`, probablemente consecuencia.
- `Preferences` despertó la CPU 2349 veces/s durante unos 19 s a los 289 s. No comprobado que sea "Acerca de".
- `iconservicesagent`: mata memoria con límite 6 MB (`InactiveHard`), no el aborto de antes.

### V2

Kernel solo, rama `x910-v1`, plugin V1 sin cambios: NativeAdreno `8ad15b6` (ABI 1; IFPC off, reinicio de contexto al cambiar de cliente, imports escritos por GPU no coherentes, recuperación de stalls) más `5313bd7`, `25abaa4`, `1c4065c`, `5c8c145` aplicados limpios en `ci/x910-adreno-v2.patch`. `f53000c` da conflicto y queda fuera. Registro de salida también para WidgetRenderer (`round=920+`). Riesgo: sin vaciar TLB en cada envío, no probado aquí.

Nota V2: `GpuPowerProbe` de `ae61b4d` no rellena el campo opcional `fence_status` del ring, así que la comprobación de WPTR de `5313bd7` queda inactiva. Kit `ArmSmmu4K` en `3ba9245`.

Kernel 3c2df379 (run 41336825786), candidato `artifacts/xnu-ufs-root-gpu-v2`, porque `xnu-ufs-root-v2` es de 2026-10-25 (la primera ejecución sobrescribió allí `kernel.native-gated.macho`). Addon V1, menú b0e12b1c. Lectura del ESP correcta para V2. Registro `artifacts/xnu-ufs-root-gpu-v2/deploy-20261101T184632Z/record.json`.

**Incidente, error mío:** al guardar V1 como copia de seguridad en el ESP, el `cp` se quedó sin espacio (unos 51 MB libres, kernel de 128 MB): `kernel-v1.macho` quedó truncado (07f49026) y sus tres archivos auxiliares vacíos. El mismo comando borró `kernel-c56.*` sin comprobar la copia. La entrada 2 del menú no sirve hasta restaurarla desde TWRP con `artifacts/xnu-ufs-root-v1/kernel.macho` (58fecd05), su ADT y `artifacts/gpu-userland-v1` (addon cd6af283, trust b60988fa). C56 sigue en local (`artifacts/xnu-ufs-root-c56`, `artifacts/gpu-userland-c5`). No afecta a Data, Android, Ubuntu ni GPT.

### V2 en hardware

**Hardware real** (`v2-opt.json`, 2049 s): sin artefactos; "parece que va algo mejor lo que tardaba antes en cargar" según el propietario; los widgets siguen sin ir. Vaciar menos la TLB no causó problemas visibles.
- `PF 5876/0 v4/0 t3 a11`. `GPUF idle=851 lt5=39 lt15=14 lt30=43 ge30=44 peak=115` (57 fps de máximo). 62 % de las ventanas activas a 15 fps o más, frente al 52 % de V1. La comparación depende del uso, no es una prueba repetible.
- Sin cuelgue al final: `GPU4 rfaf/faf`, `GPU5 f0`.
- Causa de los widgets, confirmada: `round=920`: `WidgetRenderer_Default PC=0`, LR en `RenderBox+0x14bb4`, x0=0, x1=`setDepthStencilState:`. El encoder de render es nil porque un pase no se pudo codificar; RenderBox guarda el IMP y salta a 0. Es el fallo que corrige NativeMetal `ce5e19e`, cuyo mensaje describe el mismo síntoma. Queda el motivo del pase rechazado, posiblemente `GPUW1 … texture over surface: OutOfMemory(Device)`.
- Entrada 2 restaurada con `tools/restore_x910_fallback_kernel.py`, hashes comprobados.

### V3: árbol de upstream de 2026-10-30

UniXNU `f0721e97`: Adreno740 `5c8c1453` (ABI 2), AdrenoMetal `ce5e19e3`, kits de ese árbol, kernel con display `c031d88`. `NativeGOPWire.h` idéntico entre `c031d88` y el `33e941a8` de ese árbol; sin `scanout_opaque`; XR10 a 0. Sin simulador.

Kernel 6489d141 (run 41341873619), ADT 7fd9b6c6, addon `artifacts/gpu-userland-v3` b18044f7 (run 41341870800), trust 3eaef64c, menú 800eebae: V3 por defecto a 5 s, V2 como respaldo en `kernel-stable.*` (hashes comprobados). Auditorías HID, display y stack en PASS. Registro `artifacts/xnu-ufs-root-gpu-v3/deploy-20261101T194224Z/record.json`.

### V3 en hardware

**Hardware real** (`v3-opt.json`, 586 s): widgets sin verse; Ajustes e "Información" tardan algo menos; tirón fuerte al abrir apps y lagazos a veces, según el propietario. Sin artefactos mencionados.
- `WidgetRenderer_Default` **ya no cae**: `GPUC o2 r0 c1 s1 m1669`. Los `round=920/921` son copias antiguas de V2. Sus pases se rechazan: `GPUX … command buffer refused: renderCo` (cortado).
- `PF 1646/0 t7 a6`, `GPUF idle=210 lt5=14 lt15=12 lt30=6 ge30=14 peak=105`. Medido poco tiempo, no comparable con V2 todavía.
- `pipelines.log` del plugin legible en Data: pipelines de 50 a 450 ms en hilos auxiliares (muestra parcial), y `plane_color` en hilo principal rechazado: `Unsupported Format at Color(0)`, `c0=542`. Sin comprobar que expliquen los tirones.
- Ventanas: `backboardd m1529` llena casi su GiB (512 a 1536 MiB) en V2; `WidgetRenderer m1669`, en su ventana de 170 MiB. El propio upstream subió la apertura por eso.

### V4

Sobre V3: apertura de 4 GiB de NativeAdreno `9d1f212` (2,5 GiB y 341 MiB), con su parte en `GpuPowerProbe` (32 bits). `GPUX` con el motivo sin prefijos, para leer por qué se rechazan los pases.

Kernel d57df7ea (run 41345031883), addon `artifacts/gpu-userland-v4` 9d3e779c (run 41345029191), trust 40aa0be4, menú 673a6805, V2 como respaldo. Auditorías en PASS; lectura del ESP correcta. Registro `artifacts/xnu-ufs-root-gpu-v4/deploy-20261101T201840Z/record.json`.

### V4 en hardware

**Hardware real** (`v4-opt.json`, 458 s): "prácticamente igual" según el propietario; widgets sin verse; sin artefactos.
- `PF 4436/0 t11 a8`, `GPUF idle=114 lt5=14 lt15=11 lt30=17 ge30=40 peak=116`: 58 fps de máximo, 69 % de ventanas activas a 15 fps o más. No es una prueba repetible, y la apreciación no acompaña.
- **Mi hipótesis de memoria era falsa para los widgets:** `WidgetRenderer m3272`, con ventana de sobra, sigue rechazado. `backboardd m1572`.
- **Causa real de los widgets:** `renderCommandEncoder: … Unsupported { feature: Format … symbol: MTLPixelFormat…RGB8_444_2P }` (542). Formato de dos planos en el que `WidgetRenderer` dibuja sobre superficies `_RB4`. El parche `0007` de nuestra versión solo acepta esas superficies; dibujar en ellas se rechaza. En el HEAD de NativeMetal ese parche ya no existe, tras rebasar el traductor sobre `0dfdbcd` (4599584, 2026-11-01); sin comprobar que allí funcione.
- Por tanto, arreglar widgets por la vía de upstream exige el traductor y plugin actuales, que esperan el display nuevo (`RGhA`, `b3a8`, `format` por frame). Ver U1 a U4. Sin portar: `NATIVE_LEGACY_LEAVES`, `kLegacyVsyncClients`.
- Sin dato de si la segunda apertura de una app es más suave: la pregunta queda para la próxima prueba.

Estado: V4 es la entrada por defecto, V2 la de respaldo.

### N1 (instalado, sin probar): driver de pantalla nuevo

Rama `x910-upstream-gpu`: display `19ef3a7`, con NativeAdreno `a9a2cbb`, kits actuales y probe de sheng `28b3028`. Lo que el driver nuevo toma de la ABI generada de upstream se añade a mano en `ci/OriginalLegacyFramebufferABI.h`: `kLegacyVsyncClients=5592` (el literal de `c031d88`) y `NATIVE_LEGACY_LEAVES` (su lista de 7 ranuras). Scanout directo apagado, porque `native_ufs_dpu_map` no existe aquí y responde 0.

Añadidos a la ABI manual: `kRequest*` (2624, 792, 17, 81, 804, 816, literales de `c031d88`) y `applyStateRequest` (virtual 354). Kernel e0a78a96 (run 41349393364), ADT 7fd9b6c6. Userland: el de U4 sin cambios (run 41324827941), addon d33ca22f (`--publish --wallpaper`), trust f081e950: con `CAEnableDeepFramebuffer=false` y copia por blit. Menú 1e01992b, respaldo V4 en `kernel-stable.*`, hashes comprobados. Auditorías HID, display y stack en PASS. Sin simulador. Registro `artifacts/xnu-ufs-root-n1/deploy-20261101T210857Z/record.json`.

### N1 en hardware

**Hardware real** (`n1.json`, 1544 s): negro, como U2 a U4. `GPUS calls=32 ok=32 rej=0 xfer=3`, `PF 0/1 r1 v0/0`, `GPUF idle=735 lt5=1 peak=3`, `GPUD ib=77/535 stall=291`. backboardd muere a 346 s y SpringBoard a 374 s (`SBRestartManager`); el sistema sigue vivo.
- **El driver de pantalla no era la causa.** Ni un rechazo, y U4 con el display antiguo tampoco tenía (`rej=0`). Mi hipótesis para portarlo era falsa. La lentitud de la línea U es de los drivers o el plugin nuevos; sin causa localizada.
- Línea U/N aparcada. Se vuelve sobre V4.

### V5: widgets sobre V4

Causa exacta del rechazo: `ycbcr_renders` del traductor `720ef1ce` excluye los formatos de códigos (540 a 545) y `render_pass.rs` lo refuta para `RGB8_444_2P`. El traductor upstream lo resolvió en `815e96f8` (2026-10-23).
- Parche propio `0017-store-passes-into-code-formats.patch` (`ci/x910-code-format-store.patch`, rama `x910-v5-userland`): esa corrección aplicada sobre los 16 parches de V4. Sin subir `SEMANTICS_VERSION` y compañía: la caché de shaders ya depende del id de los parches.
- Pruebas del traductor en WSL con Rust 1.98: pasa `the_store_reference_and_kernel_store_metal_s_codes_of_the_code_formats_passes`, que compara con los resúmenes de bytes medidos en un M3 Max. Otros 10 fallan **igual sin el parche** (`llvm-as` y `spirv-val` viejos de la máquina), por lo que la validez SPIR-V del kernel de almacenamiento queda sin comprobar aquí. Para compilar las pruebas añadí, solo en local, una rama `_` en `tests/fast_paths.rs`.
- Límite conocido: en esta versión el traductor rechaza mezcla y máscara parcial en estos formatos. El pipeline observado (`plane_color c0=542:15:0`) parece no pedirlos, pero otros podrían.
Userland CI run 41356617059 (commit 70b6e43). Kernel V4 d57df7ea y ADT 7fd9b6c6 sin cambios; addon `artifacts/gpu-userland-v5` d57bf3cc (`--publish --wallpaper`), trust c176f5e7, menú 709ac52b (anterior en `config/x910-ufs-root-before-v5.toml`); entrada 2 sigue siendo V4 con addon 9d3e779c. Lectura independiente del ESP correcta. Registro `artifacts/xnu-ufs-root-gpu-v4/deploy-20261101T223506Z/record.json`. Sin probar en hardware ni simulador.

### V5 en hardware y V5b

**Hardware real, V5** (`v5.json`, 199 s): arranca igual que V4, `PF 1411/0 t5 a6`, `peak=111`, widgets sin verse. `plane_color c0=542` ya da `ok=1`. `WidgetRenderer_Default` cae a 111 s con PC=0 en `RenderBox+0x14bb4` (encoder nil). El rechazo con nombre de `RGB8_444_2P` en Data es el de la línea 1252 de `render_pass.rs`, o eso sugiere: load, mezcla y máscara siguen refutados en esta versión; la lectura por bytes mezcla arranques y no lo demuestra.

**V5b:** parche 0017 ampliado con `a836b228` (cargas, máscaras, mezcla y pases sin almacenar) además de `815e96f8`. Adaptación a mano, sin parte de upstream: sin `PassReach::Every` (el ajuste de `loaded` no tiene equivalente en esta versión), `image.view` en vez de `own_view`, sin notas de documentación. Compila; las pruebas del módulo fallan en las mismas 10 de antes más `a_pass_renders_only_the_ycbcr_formats_whose_store_is_matched`, que aún exige refutar la mezcla, lo que el parche quita. **No se ha ejecutado en GPU** la carga nueva. Sin comprobar que Turnip mezcle `R32G32B32A32_SFLOAT`.

Userland CI run 41360271987 (commit 5242137). Kernel V4 d57df7ea y menú 709ac52b sin cambios; addon `artifacts/gpu-userland-v5b` f80bf95f, trust 2eab535f. Lectura del ESP correcta. Registro `artifacts/xnu-ufs-root-gpu-v4/deploy-20261101T231727Z/record.json`.

### V5b en hardware

**Hardware real** (`v5b.json`, 708 s): un widget blanco y el resto negros; el propietario nota el rendimiento algo peor en V5 y V5b.
- `GPUX` ya no lista a `WidgetRenderer_D` (`c1 s1 m3272`, sin problema). El rechazo de formato ha desaparecido de este arranque.
- **Corrección:** las filas de salida 900, 901, 920 y 921 son **restos de arranques anteriores**: pid, tiempos y SP idénticos entre N1, V5 y V5b (ASLR haría variar el SP). Por tanto no consta que `WidgetRenderer` cayera a 111 s en V5 ni que backboardd y SpringBoard murieran a 346 y 374 s en N1 ni aquí. Esas filas no sirven sin comprobar que cambian.
- El único pipeline con `c0=542` que aparece en Data es `plane_color` (más `resolve_sample_fragment`): relleno plano. Encaja con fondos sin contenido. Hipótesis sin comprobar: la extensión no entrega contenido. En el buffer del kernel (115 a 535 s) no consta el lanzamiento de ninguna extensión de widget, aunque ese buffer tiene huecos.
- Rendimiento: `PF 631/0 t2 a4` (V4 `t11 a8`), `GPUF idle=292 lt5=14 lt15=1 lt30=4 ge30=5 peak=120`. Solo 24 ventanas activas, sin prueba repetible: ni confirma ni descarta el empeoramiento.
- `frames.trace`: el hilo de traza del plugin reintenta abrirlo cada 400 ms; desde `WidgetRenderer` el sandbox lo deniega. 22 denegaciones visibles en el buffer, más otras en duplicados. Coste sin medir. El muestreador de CPU está compilado fuera (`NB_SAMPLER`).

### V6: apps del sistema en Data

El propietario apunta que faltan las apps del sistema, y es cierto: la raíz solo trae marcadores en `System/Library/AppPlaceholders` (MobileCal, MobileNotes, Weather...); las reales están en `private/var/staged_system_apps`, que la semilla Data excluye. El parche de UniXNU `82dd277` `zzy-staged-system-apps.patch` dice literalmente que sin ellas los widgets de esas apps quedan en blanco. Rama `x910-v6` (kernel), sobre V4.
- Parche tal cual: copia una vez, antes de launchd, a Data con `sheng-staged-apps=1` y marca `/private/var/db/.sheng-staged-apps`.
- **Añadido mío:** la semilla lleva `LastSystemVersion` para evitar la migración; tras una copia completa se reescribe `com.apple.migration.plist` vacío en `x910_boot_skip_setup`, para que `datamigrator` ejecute `SystemAppMigrator`. Sin comprobar. Sube una sola vez: el arranque siguiente da stage 3. La ADT no lleva `ephemeral-storage`, condición que upstream señala. Datos: solo se añaden y Data es compartido con V4; si la migración falla, también afecta a la opción 2.
- Filas de arranque: `x910 staged apps: stage=... dirs files mib failed err` y `x910 migration requested`.

Kernel 1fd609b0 (run 41365060277), ADT 7fd9b6c6, addon V5b f80bf95f, trust 2eab535f, menú b5ff89b0 con `sheng-staged-apps=1` solo en la entrada 1 (anterior en `config/x910-ufs-root-before-v6.toml`); entrada 2 V4 sin cambios. Auditorías HID, display y stack en PASS. Lectura del ESP correcta. Registro `artifacts/xnu-ufs-root-gpu-v6/deploy-20261102T001230Z/record.json`. Sin probar.

Aviso de compilación: la primera pasada del kernel en CI no enlazó (`native_staged_apps_*` sin definir, con esa pasada sin el código de Data); la pasada final sí, y su kernel contiene las cadenas nuevas y pasa las auditorías. En V4 la primera pasada no falló: diferencia conocida, sin efecto observado.

### V6 en hardware, primer intento

**Hardware real:** manzana con barra de progreso y luego panic `pmap_assert_free` en pantalla, según el propietario, sin foto. El informe no aporta: sin página GPU de este arranque; las rondas 4 y 900+ son restos anteriores. Data pasó de 527836 a 607754 páginas presentes (unos 312 MiB), compatible con la copia, sin confirmar que terminara. Causa sin localizar. Conocido en upstream: ese panic salta si se liberan páginas de un BO con mapeo de usuario vivo (`NativeAdrenoPublish.cpp`); no consta que sea este caso. Se reintenta el arranque para ver si se repite y obtener el texto completo.

### V6 en hardware, segundo intento

**Hardware real** (`v6b.json`): el propietario desbloquea y ve **todas las apps**; justo después, negro. Consta instalación real: `Music.app` en `/private/var/containers/Bundle/Application/...` y `MobileCal` entre los que piden GPU (`GPUN`). El arranque anterior o este consumió la migración; la fila `x910 staged apps` no se ve porque el buffer guardado empieza a 116 s.
- Última página GPU a 166 s: `PF 6/0`, `GPUF lt5=4 peak=5`, `GPUC backboardd m846`, `WidgetRenderer_D m3203`. No hay página a 196 s ni mensajes tras 169 s: **el sistema entero se detuvo entre 169 y 196 s**, no solo la pantalla. Sin texto de panic esta vez.
- `GPUW1 ST4 no answer for supportsConditionalLoadStore`: selector sin respuesta del plugin; sin relación demostrada.
- Sospecha sin comprobar: mismo fallo que el `pmap_assert_free` del primer intento, por un cliente GPU que termina con BOs mapeados. V5b sin apps aguantó 708 s. El código de cierre de `5c8c1453` desmonta las vistas antes de liberar; no veo el fallo leyéndolo.
- Siguiente prueba, sin compilar: opción 2 (V4, sin los parches de V5b) con las apps ya en Data, para separar apps de parche de widgets.

### V6 en hardware, tercer intento: apps y widgets funcionan

**Hardware real** (`v7.json`, 761 s): el propietario ve **apps y widgets funcionando**, con bastante lag. No preguntado qué entrada eligió; el tamaño del addon (`range +13798d0`, el de V5b; V4 da `+13796c0`) indica la entrada 1. Aguantó 761 s, sin la detención del intento anterior, cuya causa sigue sin saberse.
- `PF 2636/0 t26 a51` (V4 `a8`), `GPUF idle=204 lt5=41 lt15=68 lt30=33 ge30=0 peak=49`: ninguna ventana a 15 fps sostenidos o más. Hay más carga: tercer cliente GPU `iconservicesagent m3542` y `WidgetRenderer`.
- Búsquedas contiguas fallidas: 22 visibles (21 de 64 MiB), 1,5 millones de páginas recorridas cada una, 30 `zone_gc`, `wired count` unos 4 GiB. Es lo que corrige `9e21f6a1` de NativeAdreno.
- `GPUX iconservicesagent metallib Unsupported` y `WidgetRenderer render pipeline Unsupported`: quedan pipelines rechazados, sin detallar. El sandbox sigue denegando `frames.trace` a `WidgetRenderer`.

### V7

Solo kernel: en `allocBoInner`, con pool no se pide un tramo contiguo a XNU para cada BO grande (`9e21f6a1`). El coste de esas búsquedas en la lentitud total no está medido. Kernel 593d6872 (run 41371235545), ADT 7fd9b6c6, addon V5b f80bf95f, trust 2eab535f, menú 30a74fee con `sheng-staged-apps=1` (ya no copia: la marca existe, si la copia terminó). Respaldo V4. Auditorías en PASS; lectura del ESP correcta. Registro `artifacts/xnu-ufs-root-gpu-v7/deploy-20261102T012212Z/record.json`.

### V7 en hardware y V8

**Hardware real, V7** (`v8r.json`, 1011 s): el propietario nota algo de mejora; teclado, apertura de apps e Información siguen lentos. `PF 14426/0 t4 a6` (antes `a51`), `GPUF idle=158 lt5=22 lt15=78 lt30=108 ge30=100 peak=120`; búsquedas contiguas visibles: 0. El arreglo funcionó.

**Vuelta a TWRP.** TWRP completo no cabe en `boot` (104,5 frente a 96 MiB), pero sin relleno son 93,18 MiB. Flasheado en `boot` truncado, se quedó en el logo de Samsung: el propietario lo devolvió a TWRP con las teclas y se restauró el UEFI 358e8a72, verificado. No avisé antes de esa prueba. Un primer intento con `misc` no escribió nada por la conversión de rutas de Git Bash. Bien hecho: `boot-recovery` en los primeros bytes de `misc` (`sda10`) y `adb reboot` llevan a TWRP sin tocar `boot`; TWRP borra el mensaje y `misc` queda con su hash original e1449a54.

**V8:** `x910-return-twrp=300` solo en la entrada 1: `ci/x910-native-ufs-return.py` busca `misc` por nombre en la GPT, exige 1 MiB y 2048 bytes a cero, escribe un bloque, lo relee y hace PSCI SYSTEM_RESET. Fila `GPUU` con lecturas de raíz y estado de la vuelta. Plugin: el hilo de traza termina a la primera denegación. Mejora de rendimiento modesta y sin medir.

Kernel 33241b8c (run 41375583685), ADT 7fd9b6c6, addon 197a8a91, trust 3a6e583f (run 41375586667), menú 306e252f (anterior en `config/x910-ufs-root-before-v8.toml`), respaldo V4. Auditorías en PASS; lectura del ESP correcta. Registro `artifacts/xnu-ufs-root-gpu-v8/deploy-20261102T021644Z/record.json`.

**Hardware real, V8:** vuelve sola a TWRP a los 340 s desde `adb reboot`, sin intervención; `misc` queda con su hash original. Ciclo autónomo disponible: instalar desde TWRP, `adb reboot`, esperar a recovery con `adb wait-for-recovery`, leer el informe.

**V9, primer intento:** `DARWINBOOT: boot args rejected at 1023`, se queda en el menú: los argumentos superaron el límite del cargador. Quitado `sheng-staged-apps=1` de la entrada 1 (las apps ya están en Data). Comprobar siempre la longitud al tocar el menú.

### V9: lectura anticipada de la raíz

`x910-ufs-ahead=1` (`ci/x910-native-ufs-ahead.py`): lecturas pequeñas traen los 128 KiB alineados y se guardan 32 tramos; cada bloque se sigue verificando en cada uso. Kernel 66aaa019, addon 197a8a91, menú bf0a2f49 (argumentos entrada 1: 1020 caracteres; el cargador rechazó 1040).

**Hardware real, sin intervención, unos 5 minutos sin tocar** (`v9a.json`): `GPUU reads=386101 rd=14219ms vb=1200221 ver=4215ms ahead=315971/44030`, frente a V8 `reads=470228 rd=41496ms vb=1314464 ver=5100ms`: tiempo de lectura de raíz 66 % menor, 88 % de aciertos. `GPUT published=97 s` (V8 90): el arranque no acorta. Los accesos a Data no pasan por aquí. Sin uso real no hay dato de teclado ni apps. `GPUF` no es comparable: V8 tuvo más actividad de pantalla.

**Geometry Dash, sin instalar.** IPA 2.208, `cryptid 0`, solo arm64, enlaza OpenGL ES; descomprimido 169 MB, ESP con 51 MB libres. No debe pasar por el CI: el repositorio es público. Falta: firma ad hoc de 4 KiB local, sus CDHash en la trust cache, una vía de copia a Data y registrarlo; sin comprobar que `SystemAppMigrator` acepte una app no firmada por Apple. OpenGL ES no tiene driver aquí.

### V9 en uso y V10

V9 en uso (`v9b.json`): el propietario lo nota algo mejor; Información sigue colgándose. Lookups fallidos de `Preferences` en Data: `commcenter.coretelephony.xpc` 46, `commcenter.xpc` 30, `financed` 12, `passd.payment` 10. `sheng-lite` deshabilita `com.apple.CommCenter`. Hipótesis sin pila que la demuestre: Información espera respuestas de telefonía. V10: solo quita CommCenter de la lista. Riesgo: upstream la deshabilitó por ciclos de esperas XPC al arrancar.

### Noche del 2026-11-02: V10 a V15

- **V10** (`v10a.json`), CommCenter activo: `PF 21/0`, `GPUF peak=18`, negro tras el logo. Revertido. Hipótesis de Información por CommCenter descartada en esa forma.
- **V11**: la vuelta se arma antes de publicar la raíz, escribiendo `misc`; un panic reinicia y guarda el texto en el bloque 128 de `misc`. Vuelta por tiempo comprobada (356 s, `ret=1`); el camino de panic no.
- **V12**: botones de sheng (`ButtonProbe.cpp` de upstream) sobre `NativeHidInput` parcheado. Hardware real sin pulsar: `GPUB st=3 irq=0 rep=0 pon=560 gpio=583 pdc=30000`, armado. Sin comprobar una pulsación ni qué hace Apple con ella. Muestreo del hilo principal de Ajustes: líneas `x910smp` en el buffer.
- **V13**: CI falló por un error de red; su ronda volvió por tiempo y no prueba nada.
- **V14**: panic de prueba a 3 min (`x910-return-twrp=301`) más lectura del medidor SM5714 por I2C hub SE8 en FIFO (`ci/X910FuelProbe.cpp`). **No volvió a TWRP en más de 7,5 min: primer fallo de la vuelta.** Sin datos sobre cuál de los dos lo colgó. Un bus colgado por tocar el SE, o el camino de panic, puede detener todo el kernel, y un hilo no sirve de red para eso: **la promesa de volver siempre no se cumple ante un cuelgue total.** Haría falta el watchdog hardware, con riesgo de caer en el modo upload de Samsung.
- **V15**: lectura del medidor apagada por defecto (`x910-fg=1`). CI correcta (run 41391153336), **sin instalar ni probar**: la tablet no volvió a TWRP hasta las 07:10 (`adb` sin dispositivo). La ESP sigue con el kernel V14 `cb04c5196661ba26` y la entrada 1 con `x910-return-twrp=301`; no arrancarla sin instalar antes V15. Falta leer el bloque 128 de `misc` para saber si V14 llegó a su panic.

### 2026-11-02, mañana: por qué no volvía tras un panic, y el panic del apagado

- El propietario encontró la tablet encendida y con los botones funcionando (`GPUB irq=26 rep=24`). Al apagarla desde iPadOS: panic `pmap_assert_free: Found at least one mapping to ... User CPU mapping @pmap.c:2907`, y la tablet se quedó en esa pantalla (foto del propietario).
- **Causa de que no vuelva tras un panic:** la pantalla de panic del candidato (`xnu-panic-screen.c` de sheng, que mete `tools/prepare_source_xnu_test.py`) sustituye `panic()` y `panic_trap_to_debugger` en su primera instrucción y se queda parada para siempre. El gancho `native_ufs_panic_note` de V11 nunca se ejecutó. Así se explica también V14: su panic de prueba a los 3 min se quedó en pantalla. El bloque 128 de `misc` estaba vacío.
- **Arreglo (V16):** una copia adaptada de la pantalla de panic muestra el texto 30 s y después pide `SYSTEM_RESET` por PSCI. El hueco sale de la sonda magenta de antes de la MMU, igual que en los modos de punto de control. Además, con `misc` armado, se arma el watchdog del hipervisor Gunyah (SMCCC 0x86000005..8, como upstream sheng `d637499`): 60 s, refrescado cada 10 s. Así un cuelgue total también reinicia. Fila `GPUU ... wdt=estado/tiempo/activado/pings`.
- **Causa del panic del apagado:** `NativeAdrenoPublish.cpp` `dropViews` llama a `removeMappingForDescriptor`, que devuelve el mapa con una referencia retenida (`IOUserClient.cpp` de xnu-10063), y nunca la suelta. El mapa y sus PTE de usuario sobreviven al BO. Al apagar mueren todos los clientes con mapeos, `releaseAll` libera las páginas y la comprobación de `vm_page_free` salta. El fallo sigue en la cabeza de upstream NativeAdreno. **Arreglo (V16):** soltar el mapa, que desmapea el rango como pretendía el comentario. No es saltarse el assert: el mapeo desaparece de verdad.

- **V16 en hardware:** el panic de prueba (`x910-return-twrp=301`) volvió solo a TWRP en 258 s: panic a los 3 min, 30 s en pantalla y reinicio. Watchdog armado: `wdt=0/0/0/21`. El arreglo del apagado está incluido, pero **sin probar**: necesita que alguien apague desde iPadOS.
- **V17:** vuelta normal en 352 s. Watchdog `wdt=0/0/0/30`.

### Batería (V17 a V21)

- Medidor SM5714: dirección 0x71, cargador 0x49, en el SE 0x9a0000 (en TWRP, bus `i2c-39`, padre `9c0000.qcom,qupv3_i2c_geni_se`). Los pines 206/207 llegan como `0x1807` (función 1, pull-up y eGPIO activado).
- Tres fallos, en orden: (1) V14 sobrescribía los pines con `0x44` (arbitration lost); (2) V17 contaba `M_RX_IRQ` (bit 7) como error; (3) V14 a V20 empaquetaban el FIFO sin `msb_to_lsb`, así que cada byte viajaba con los bits invertidos. El índice 0x8c salía como 0x31, y todo lo leído hasta V20 era de otros registros y estaba invertido. Efecto secundario: V19 y V20 escribieron en el registro 0x31 del medidor (no figura en el mapa de Samsung). Después, Linux en TWRP siguió leyendo normal.
- **V21 en hardware:** `x910fg 24% 3707 mV -1201 mA ext=1 chg=1`, frente a TWRP justo después: 23 %, 3735 mV. Se publica como `IOPMPowerSource` del kernel colgado de la plataforma (`GPUB fg st=4`), con los setters protegidos llamados por puntero a miembro, sin clase propia. Se refresca cada 30 s. Conversiones del driver del propietario (`sm5714_battery.c`, `capacity_max` 990). **Falta que el propietario confirme si iPadOS lo muestra** (barra de estado, Ajustes > Batería). La carga la sigue haciendo el cargador por su cuenta; no se escribe nada en él.
- Menú: 1 V21 uso normal (sin vuelta), 2 V21 prueba (vuelve a TWRP, por defecto para las rondas), 3 V4 estable.

### Pilas de los panics (V22, V23)

- V22 sustituye TCR/SCTLR en la pantalla de panic por `at=` (dónde corre esa pantalla) y la cadena de marcos. En hardware `at=0xfffffff00ba0b838` coincide con la dirección enlazada: **sin desplazamiento**, así que las direcciones se buscan directamente en los símbolos del candidato.
- El propietario confirmó en V21 que **iPadOS muestra la batería (22 %)**.
- Panic durante el uso: `vm_map_remove_and_unlock → vm_map_zap_dispose → vm_object_deallocate → vm_object_terminate → vm_object_reap → vm_page_free_list → pmap_assert_free`. Las páginas de un objeto de VM se liberan con un PTE de usuario aún puesto. Upstream NativeAdreno `2c3df1e` (1 de noviembre) solo cuenta ese caso para los BO. **V23:** antes de liberar el descriptor de un BO, quita con `pmap_disconnect` cualquier mapeo que quede en sus páginas, las cuenta y lo anota (`x910bo`). En la ronda autónoma de V23 (sin uso), arranque y vuelta normales y ningún `x910bo`. Falta que el propietario la use.
- Panic al apagar: `vfs_iterate → unmount_callback → dounmount → vflush → vnode_reclaim_internal → vclean → vnode_update_identity` (la rama de `old_parentvp`, `vnode_rele_internal(padre, 0, 0, 1)`) `→ vnode_rele_internal`. Al recuperarse un vnode se suelta la referencia a su padre, que ya estaba a cero y en VBAD. **Sin arreglar.** Sospecha sin demostrar: los tres bindfs de arranque (`zzy-native-gpu-addon-mount.patch`), que se desmontan al apagar. Siguiente paso: sacar en el panic el volumen que se estaba desmontando.

**Sin hacer:** wifi no funciona. Wifi: WCN con `cnss-qca-converged` en PCIe0; requiere `WifiProbe`/`WifiNet`/`Ath12kWifi` de sheng, ventana DMA de UFS que nuestro NativeUfs no tiene y nodo `/arm-io/wlan`. No se usó la red del propietario ni se guardó su contraseña. Batería: Samsung, SM5714 por I2C, no el `ShengBattmgr` de la DSP de sheng; TWRP muestra capacidad 31, 3792 mV; `data_sram` 0x01 parece el porcentaje en 1/256.
Geometry Dash sin instalar. `sources/hackios-xnu-userland/userland/src/eagl.c` implementa EAGL sobre OSMesa, posible vía para OpenGL ES.
Plan de iPadOS 26/27 en `docs/ipados-26-27-plan.md`.

### Relevo de Safari y WiFi: V24 a V35 (reconstruido el 3 de noviembre de 2026)

La tabla se obtiene de los artefactos y registros de despliegue locales, y de los commits del CI. Que exista un despliegue no demuestra que su función esté resuelta. Los campos heredados `ci_run`, `ci_commit` y `config_sha256` de `record.json` pueden corresponder a versiones anteriores: para identificar una versión se usa el hash del kernel y el número del directorio `q2q-xnu-source-*`.

| Versión | CI | Kernel instalado, prefijo SHA-256 | Cambio de código |
| --- | --- | --- | --- |
| V24 | 169 | `49ef02e5d20388d7` | Texto del panic, cadena de llamadas y montajes; prueba del apagado. |
| V25 | 171 | `a7850b86f3aa9c63` | Marca previa al reinicio en misc. |
| V26 | 172 | `1204e4b3f936ffb3` | Espera del bloqueo de UFS al guardar el panic. |
| V27 | 173 | `529ece2a8cf41d89` | Marca tras desmontar en `reboot_kernel`. |
| V28 | 175 | `b98a7b139fa2b36b` | Modo 303: desmontaje previo de los bindfs de arranque. |
| V29 | 177 | `96fc2a0d2c2e0121` | Corrección del texto de diagnóstico de los desmontajes. |
| V30 | 182 | `9a50491d354f7890` | WifiProbe/WifiNet/Ath12kWifi compilados; acceso de lectura a particiones desde NativeUfs. |
| V31 | 183 | `dae50a1e254d1848` | Ventana DMA WiFi y contenedor de firmware en la ESP. Según el relevo, compartir el banco SMMU rompía el táctil. |
| V32 | 184 | `ba11edb6742c214b` | Banco de contexto propio para WiFi y hasta 64 segmentos. |
| V33 | 185 | `6bfbe1626bac0e1a` | Estado de descarga MHI y dos últimas líneas del módulo en GPUJ. |
| V34 | 187 | `9881aab465af003a` | Apertura de la interfaz por wifid/configd y registro de salidas de Safari/WebKit. |
| V35 | 188 | `b4999ed6dd818fad` | Conservación de salidas de Safari y páginas del log del módulo WiFi. |

La fuente del kernel es `ci-worktree`, rama `x910-v6`; V35 corresponde a `4e8d91e`. Ath12kWifi está fijado en `f6bf561f92cc42761bdd417fce1d53fe1db9477c`. No se modifican binarios Apple para resolver Safari ni se desactivan sus comprobaciones.

**Base comprobada en esta sesión:** tablet `<adb-serial>` en TWRP, batería 100 %, identificador de arranque `androidboot.em.model=SM-X910` (el modelo genérico que anuncia recovery es SM-X710). La lectura de la ESP confirmó el kernel V35 completo `b4999ed6dd818fad3158f3b6a5a36a7e402f1d00454f9c047ccf5b8b5b263b85` y el menú `9b34f553b2766275b56e7534f75e5564f62a44359f202aa42d180fe2a2cf3872`. El menú arranca por defecto en `ipados-normal`, sin retorno; las rondas autónomas deben seleccionar `ipados-metal`.

**Safari:** el relevo identifica un SIGABRT al cargar la lista integrada de `WBSRemotelyUpdatableDataController`, por una URL nil. Se comprobó de forma independiente con 7-Zip sobre las imágenes originales: OS contiene el enlace relativo `../../../System/Cryptexes/OS/System/Library/PrivateFrameworks/SafariShared.framework`, y SystemOS contiene el directorio real y sus recursos. En iOS estos recursos están directamente dentro del framework, por ejemplo `SitesAllowedToAutoplay.plist`, `UserAgentQuirks.plist` y `WBSDuckDuckGoTDS.json`; no debe darse por válida una prueba que espere un subdirectorio `Resources`. Falta comprobar la resolución real durante el arranque antes de escoger el montaje adicional.

**WiFi:** los informes anteriores muestran enlace PCIe `17cb:1107` y `mhi=21`, pero contienen datos de varios arranques. `artifacts/.tmp/pre-v36.json` es una lectura nueva de las 754650 páginas presentes del almacén Data: no contiene informes 1300+. Las filas GPUJ breves no permiten determinar quién origina el RESET. La ausencia de páginas no demuestra por sí sola que el firmware o el hilo se hayan detenido. El informe periódico y los ticks GPU escribían concurrentemente en `/private/var/db/x910-report.txt`; además, el volcado WiFi iba después de todas las escrituras del message buffer.

### V36: diagnóstico de rutas y persistencia del historial WiFi

Commit `1f84f63`, CI [41727947156](https://github.com/agcarbajo/UniXNU-q2q/actions/runs/41727947156), artefacto 189: `BUILT`, CI success. Kernel final `0974fc58a0999eadcbfbe10a0788d0fe80a65cb22f26ae38845aea4cb91080bd`. Auditorías HID, pantalla (incluidos todos los hashes ejecutables originales) y pila en PASS; ADT idéntico a V35 (`7fd9b6c6`). Instalado mediante `update_ufs_root.py --previous` sobre V35 y comprobado de nuevo en una montura independiente de solo lectura. Menú de diagnóstico `973f01b995b9da26d5929ef840ee9adcb53f8dad092fc2c4169f31214bdca488`, entrada por defecto `ipados-metal`. Reiniciado para la primera ronda; todavía sin resultado del informe de hardware.

- Separa los ticks GPU en `x910-gpu.txt`, conservando el informe periódico en `x910-report.txt`.
- Registra la fase del informe en `GPUU report=v36/ronda/fase msg=fase`, para identificar una espera sin deducirla únicamente de la ausencia de archivos.
- Guarda primero hasta 512 líneas del módulo WiFi y 128 avisos; después el message buffer. Las cabeceras incluyen tiempo real de funcionamiento, versión y ronda. Las cabeceras anteriores usaban el número de ronda como si fuera tiempo.
- Añade comprobaciones `vnode_lookup`/`vn_getpath` y lista de montajes con flags, en rondas 1400+.
- `config/x910-ufs-root-diagnostic.toml` selecciona la entrada de prueba con `x910-return-twrp=300`. Longitudes de argumentos: 1012/1017/982, dentro del límite ya observado.

No se ha declarado resuelto ninguno de los dos frentes. La red y su contraseña las introduce el propietario desde Ajustes; no se guardan credenciales en el repositorio ni en archivos de diagnóstico.

#### V36 en hardware

Retorno autónomo confirmado en **338,7 s**, recovery con **6,58 s** de funcionamiento y batería **96 %, cargando** (`artifacts/.tmp/v36-return.json`). Lectura `artifacts/.tmp/v36.json`: 754671 páginas presentes y 71 informes completos. El lector prepara ahora una sola vez su script binario en RAM de recovery, manteniendo los límites de lectura y la comprobación CRC; no escribe bloques del dispositivo.

- Las rutas `/private/preboot/Cryptexes/OS` y `/System/Cryptexes/OS` devuelven **ENOENT (2)**. La vista directa `/System/Library/PrivateFrameworks/SafariShared.framework` sí existe. Se observan OS y SystemOS montados en `/`, el segundo con flags `14809021`, además de Data y los tres bindfs anteriores. Falta publicar la vista canónica del Cryptex; esto confirma la ruta ausente, no todavía la apertura de Safari.
- El hilo periódico llega a **la ronda 3 a los 303 s**. Las páginas WiFi 1300–1322 y el message buffer se guardan completos con esa hora; por tanto, la hipótesis de que el hilo necesariamente se paraba tras la ronda 2 no queda sostenida. El escaneo de bytes sigue pudiendo perder informes grandes divididos entre páginas APFS no contiguas.
- **Fallo WiFi primario:** firmware operativo hasta registrar el hardware y **101 canales**; inicia un escaneo de **41 canales** a `1075 ms` del log. Crea vdev 0 y envía parámetros 48=2 y 91=2 a `1077 ms`; a **1404 ms** recibe `MHI_CB_EE_RDDM`. El diagnóstico conserva `cmnos_thread_patch.c:1239:0x8` y `Asserted in:0x17943f0:0x1915930, line#12629`. Varias otras frases de assert son cadenas encontradas en la imagen de RAM y no deben confundirse con el motivo activo.
- **Recuperación posterior:** a 1777 ms empieza otro arranque MHI; a 92142 ms falla el borrado de RESET; a 182457 ms falla entrar en READY (`-110`). Solo después aparece `en0` y recibe peticiones de wifid. El RESET de 92 s no es el primer fallo: la caída del firmware es anterior al escaneo efectivo y debe resolverse primero.
- **Sonda SMMU incompleta:** `native_ufs_extra_fault` era una función vacía que devolvía 0, sin llenar el buffer. Sus ceros en V36 **no demuestran ausencia de fallos SMMU**. La comprobación ATOS notificó 12288 traducciones a otro destino, PAR=0; tampoco puede darse por validada esa comprobación sin revisar sus registros.
- El contenedor instalado contiene exclusivamente `amss.bin`, `m3.bin`, `board.bin`, `regdb.bin`, sin `join.txt`. Copia de análisis en `artifacts/wifi-inputs`, sin publicar: `amss.bin` SHA-256 `26dd51c912e51362cc6d8f00002959106928a51411db439ef7afb068797d18f1`, versión observada `WLAN.HMT.2.0.c3-00424.1-QCAHMTSWPL_V1.0_V2.0_SILICONZ-1.958`.

### V37: vista canónica del Cryptex y contexto del primer fallo WiFi

Commit `524cf3c`, CI [41732119062](https://github.com/agcarbajo/UniXNU-q2q/actions/runs/41732119062), artefacto 190: `BUILT`, CI success. Kernel `18e1e2073466f1869533c83ea29a6fc2d36e69419b128f87dcdfd41a2787fb1e`, ADT `7fd9b6c6` sin cambios. Auditorías HID, pantalla/componentes originales y pila en PASS. Instalado sobre V36 por `update_ufs_root.py`; menú `cbff9e3d8132b7739f864438fe4a0b58d16ef7220fb0005f2dff3b87c811e69e`. Ronda iniciada con `tools/run_x910_timed_boot.py v37`: la herramienta comprueba por separado los hashes del kernel y menú instalados, el modelo de arranque, la batería, la entrada por defecto y el argumento de retorno antes de reiniciar. Confirmada la desconexión; pendiente de retorno e informe.

- Crea únicamente un esqueleto de directorios bajo `/private/var/ngpu/preboot`, lo presenta en `/private/preboot` mediante bindfs de solo lectura, y presenta la raíz SystemOS autenticada en `/private/preboot/Cryptexes/OS` con otro bindfs de solo lectura. Comprueba antes el dispositivo, APFS, el flag de solo lectura y la autorización del volumen. Mantiene la unión original sobre `/` y no modifica ningún archivo sellado ni ejecutable Apple.
- Comprueba recursos reales: `SitesAllowedToAutoplay.plist`, `UserAgentQuirks.plist`, `WBSDuckDuckGoTDS.json` y el `Info.plist` de WebKit mediante la ruta canónica.
- Conserva las primeras 256 líneas WiFi aparte del anillo de las últimas 512: V36 tenía 701 líneas y ya había perdido el principio del arranque.
- Sustituye la sonda SMMU vacía por lectura de GFSR/FSR/FAR/FSYNR0/SCTLR y TTBCR/TTBR del banco asignado a WiFi. Añade indicador explícito de validez y conserva más bytes del registro RDDM. Son lecturas de diagnóstico; no cambia aún el protocolo de escaneo ni el firmware.
- Menú preparado: la entrada de prueba conserva el retorno automático y añade `x910-exit-log=1`. Para respetar el límite retira de esa entrada `native-ufs-diagnostics=1`, que solo recopila registros UFS y amplía el mensaje de fallo; no controla la inicialización de almacenamiento. Longitudes 1012/1008/982. No se retira `sheng-vsync=60`: su ausencia desactiva el reloj de pantalla.

### V38: selección del banco SMMU y diagnóstico de paginación

Commit `57fe38a`, CI [41733282496](https://github.com/agcarbajo/UniXNU-q2q/actions/runs/41733282496), en compilación tras terminar V37. Aún sin probar en hardware.

El código X910 obtenía el número de grupos desde `read32(smmuBase, 0x0)`, que corresponde al control global, en vez de IDR0 (`0x20`). Se corrige y se limita la inspección a los 128 grupos que el planificador de bypass de referencia considera accesibles. El banco reservado de bypass sigue excluido; no se modifica el del táctil ni el de UFS.

La transformación `ci/wifi/x910-ath12k-diagnostics.py` añade al primer callback RDDM los registros PCI, la MAC de la estación y la comparación de las páginas de firmware que ya implementa `ddr_check`. Antes esa comparación solo se ejecutaba tras un timeout WMI, demasiado tarde para este fallo. La transformación se comprobó sobre una copia local del checkout fijado; no altera el firmware ni oculta la caída. Que el error IDR0 contribuya al RDDM sigue siendo una hipótesis pendiente de prueba.

#### Resultado V37 y prueba V38

V37 volvió automáticamente en348,7s, recovery6,27s, batería94% cargando. `artifacts/.tmp/v37.json` confirma resolución correcta de ambas rutas Cryptex, SitesAllowedToAutoplay.plist por ambas vistas, UserAgentQuirks.plist, WBSDuckDuckGoTDS.json y el Info.plist de WebKit canónico. Montajes nuevos de solo lectura presentes. Safari todavía no se ha abierto como prueba.

WiFi vuelve a caer a1391ms: esta vez la sonda válida sí lee FSR=`0x400`, FAR=`0x000157b594efcbff`, FSYNR0=`0x00780853`, SCTLR=`0x61`, IDR1=`0x60000046`. Estos datos requieren interpretación; no es correcto afirmar ausencia de fallo SMMU. El inicio conservado muestra memoria QMI tipo1=7536640bytes y tipo4=8454144bytes, capability host-memory-on-demand0, seguido de firmware-ready antes del escaneo.

V38 CI success y BUILT, artefacto191, kernel `fd00f025b35b7a4806efcc27ea642ba5ecd4003b6364d42e14baa3a8534d1e5b`; auditorías HID/display/componentes originales/pila PASS. Instalado sobreV37 por desplegador verificado. Menú `63bc6aaf9f53e9b26944025d76976665ab08ede1ac06b3bee7564509959349ac`. Ronda iniciada: cámara virtual OBS capturada directamente con ffmpeg confirma pantalla de bloqueo. Pendiente de retorno y lectura.

V38 retornó en348,6s, recovery6,92s y92% cargando. Informe `artifacts/.tmp/v38.json`: el cambio de IDR0 **no resuelve** la caída. Escaneo a1079ms, RDDM a1409ms con el mismo assert12629. SMMU FSR400, FAR000147b594cbcbdf; registros PCI/AER sin errores AER notificados. La comprobación anterior a la recuperación lee región QMI tipo1 enIOVA11000000, tamaño730000; las714 páginas comparadas desdee9000 están a cero y difieren del firmware. Región tipo4 en12000000, tamaño810000. Esto orienta a investigar la preparación/paginación de memoria; no demuestra todavía que copiar el firmware allí sea una solución correcta.

Corrección de interpretación: las definiciones primarias de Linux `drivers/iommu/arm/arm-smmu/arm-smmu.h` identifican FSR bits10:9 como FORMAT y los bits de FAULT por separado. `0x400` no activa FAULT: no se ha demostrado un fallo de traducción con esa lectura. FAR/FSYNR no deben interpretarse como dirección de fallo vigente sin el bit correspondiente. Copia de referencia en `artifacts/.tmp/arm-smmu.h` (Linuxv6.12).

### V39: desbloqueo y apertura autónoma de Safari

Commit `df13f57`, CI [41736916902](https://github.com/agcarbajo/UniXNU-q2q/actions/runs/41736916902). Añade `X910UITest.inc`, opt-in con bit1 de `x910-test`. A los210s efectúa un gesto desde el borde inferior al centro superior y, seis segundos después, un toque en la posición observada de Safari en el dock. Se integra en el mismo hilo de sondeo táctil para evitar escritores concurrentes del seqlock y cancela la prueba ante contacto físico. No escribe registros de hardware ni cambia ejecutables Apple.

Prueba local con ASan/UBSan PASS: movimiento, liberación, toque/liberación y cancelación. Aún no es resultado de hardware. El usuario confirma que antes de abrir una app hay que deslizar para desbloquear. Se ha pasado a capturar directamente `OBS Virtual Camera` con ffmpeg; no hace falta operar la ventana OBS para observar la tablet.

V39 hardware: CI success, artefacto193; kernel `a07528ec050c87763a4b7f110985c896f2b5fee1dff95a54caef5e9d716b784c`, menú `c790ae9f4031b13bb0d32140985b629ecff50bff33357da09cdace00c48816d5`. Auditorías PASS y despliegue/relectura verificados. Retorno355,5s; recovery6,35s; batería91% cargando. `artifacts/.tmp/v39.json` confirma ui=4: swipe210s, toque216,616s, reportes HID148->219, MobileSafari[270] ejecutado216,818s y salida SIGABRT a218s (round930). Las rutas Cryptex/recursos siguen resueltas. **Safari no está arreglado**: la corrección de rutas por sí sola no resuelve el cierre. El round931 a125s pertenece a otro arranque; no mezclarlo con esta secuencia. Búsqueda IPS en curso, salida prevista `artifacts/.tmp/v39-safari-crashes.json`.

### V40 preparada, todavía sin instalar

La búsqueda IPS de V39 terminó: `artifacts/.tmp/v39-safari-crashes.json`, 759380 páginas y20cabeceras MobileSafari. Las porciones recuperadas muestran `NSData initWithContentsOfURL:options:maxLength:error:` -> bloque del inicializador `WBSRemotelyUpdatableDataController` -> `_loadBuiltInSnapshotIfNeeded`, también para PID270 con uptime redondeado210. No asumir que todos los fragmentos son de la última ronda: el lector incluye arranques anteriores y datos binarios después del JSON. Próxima investigación: identificar el recurso exacto solicitado y comprobar URL/bundle/lectura, no solo existencia de directorios y tres recursos de muestra. La hipótesis inicial de rutas no ha bastado para resolver Safari.

Commit definitivo `49663ec`, CI [41740472573](https://github.com/agcarbajo/UniXNU-q2q/actions/runs/41740472573). Si Safari/WebKit sale sin registro de breakpoint y el proceso actual coincide con el PID observado, copia únicamente los registros de usuario del hilo actual para el formatter de salida ya existente. Mantiene los límites y copyin comprobados, no lee memoria de otro proceso ni modifica decisiones de abort/signature. Se identifica explícitamente como estado de syscall, no como excepción. Falta compilación y prueba. El primer run41740403450 se canceló por recuentos de contexto incorrectos en el patch; corregido preservando los hunk headers originales y validado con `git apply --numstat` antes del segundo run. La tablet sigue con V39 en TWRP.

Actualización: V40 CI success/BUILT artefacto195; ensamblado y auditorías HID/display/Apple originales/pila PASS. Kernel `9c355745f77b07c40a4bc2fc7a2f357c2ee3eb92166e4b8aa055e5a5c950b050`, menú `91f4c05c39c2cab2b78ba31979553c1ac610412c3754c25432b78f75e6bb1b39`. Instalado con desplegador sobreV39 y arrancado con `run_x910_timed_boot.py v40`; desconexión observada. Registro activo `artifacts/.tmp/v40-boot.log`; pendiente retorno, captura y escaneo. Investigaciones paralelas activas: recursoSafari, raízWiFi y preparación27. Nota WiFi: `ddr_check` utiliza offsets fijos del firmware de referencia; validar primero que sean aplicables al firmware Samsung antes de atribuir el fallo a páginas vacías.

V40 primera ronda retornó345,9s, recovery6,74s y90% cargando. `artifacts/.tmp/v40.json` tiene `ui=9`: contacto físico canceló la secuencia, sin nueva apertura demostrada de Safari. No atribuir round930/218s a V40: es el registro anterior de V39. Se inició repetición del mismo candidato con `run_x910_timed_boot.py v40 --label safari-repeat1`; el argumento label conserva ambos registros en vez de sobrescribir el primero. Log `artifacts/.tmp/v40-safari-repeat1-boot.log`.

Repetición V40: retorno355,8s, recovery6,55s y87% cargando. `v40-safari-repeat1.json` confirma ui4 y MobileSafari[268] SIGABRT218s; ahora contiene el estado de syscall nuevo: PC1e0782f74, LR1f261cfa4, cache-slide14ff8000, FP16f483780 y tres marcos. No es una excepción de breakpoint. La identificación image0 apunta al plugin de Metal cargado, no demuestra que ese plugin cause el cierre. Captura actual disponible para simbolizar y contrastar con IPS. Lector modificado usa hasta8192páginas por llamada conservando bounds de la misma ventana; una lectura32MiB se comparó byte a byte contra ocho lecturas4MiB antes de usarlo.

### V41: experimento de negociación de memoria WiFi

Resultado de análisis estático Safari: clase WBSRemotelyUpdatableDataController en SafariCore.framework, no SafariShared. Herramientas de solo lectura `tools/safari/cache_reader.py` e `inspect_resources.py`; `artifacts/.tmp/safari-resource-callers.txt` contiene los dos callsites del inicializador con builtInListURL. El de0x1b3790a94 recibe la URL obtenida en0x1b379097c mediante `safari_safariCoreBundle` y `URLForResource:withExtension:` para `WBSPasswordWarningTopFraudTargets.plist`. El archivo y el Info.plist de SafariCore figuran en el SystemOS original. Falta demostrar que esa ruta sea la instancia exacta del último crash, y verificar lectura/bundle en vivo.

V42 commit `d3c59f1`, CI [41754946993](https://github.com/agcarbajo/UniXNU-q2q/actions/runs/41754946993), en cola. Añade ambas vistas de SafariCore Info.plist y lista de fraude al diagnóstico; para archivos regulares registra apertura, lectura de16bytes con residuo y cabecera. No modifica recursos ni ejecutables. El informe de montajes pasa a round1450 para no colisionar con la lista ampliada de paths. V41 CI permanece fijado eneb866e7 y V42 no está instalado.

Commit `eb866e7`, CI [41754592772](https://github.com/agcarbajo/UniXNU-q2q/actions/runs/41754592772), todavía sin instalar. Transformador `ci/wifi/x910-hostcap.py`, aplicado al módulo fijado y a la copia de WifiProbe del build: callback C devuelve IOVA/tamaño reales; anuncia rango en TLV1f con descriptor anidado start/size u64, ausente en la tabla Linux que antes no activaba el campo. Anuncia TLV33 adicional únicamente si PHY reporta soporte. Se conserva el límite de32bits y los contextos de fuente están comprobados. No copia amss al heap ni altera firmware. Se basa en CNSS2 Samsung SM8550 (checkout aislado `experiments/wifi-fix/samsung-modules`, commit a1fdd086), que anuncia ddr_range al usar SMMU. Preparación del texto generado validada localmente, incluido escape del string C; falta resultado CI y hardware. No declarar causa probada ni WiFi resuelto.

Actualización V41: CI success, artefacto196 BUILT; auditorías HID/display/componentes originales/pila PASS. Kernel final `84470cda7e4b25b66c1ae8e309e78c34697755654efc9f40d9a39ee9e971dfd9`, menú `e3eec212479646087cccb034a50f3f24849efb6dd5fe163ec05220f77856a01b`. Desplegado por update_ufs_root sobreV40, menú verificado y prueba iniciada mediante `run_x910_timed_boot.py v41`. Log `artifacts/.tmp/v41-boot.log`, proceso de ronda iniciado; pendientes retorno y escaneo. V42 está compilándose por separado y no está instalado. Mantener objetivo activo: Safari y WiFi siguen sin prueba de funcionamiento completo.

V41 hardware: retorno356s, recovery6,77s,86% cargando. `artifacts/.tmp/v41-wifi.txt`: a852ms anuncia `10000000+3000000`, on-demand valid0/value0; RDDM1000ms, assert diferente `0x185efc4:0x1a2a414 line#3264`, antes del escaneo. Experimento negativo; no resuelto. Cambió dos variables y requiere aislamiento.

V42 CI success/BUILT artefacto197, auditorías PASS; kernel `9d6a6e724d4d92163f76be74a932acd3e46c56c866c519a73b654a671f8aac31`, menú `5c682f5f04654bd162ac55cb85ca2f5eaf6245eef5b6912832522e4d3d2b73dd`. Instalado sobreV41 por desplegador y arrancado con herramienta verificada. Log activo `artifacts/.tmp/v42-boot.log`, pendiente retorno e informe de lecturas SafariCore.

V43 commit `ced396f`, CI41757696800: sonda PAC opt-in x910-test bit0, sin nuevos valores de claves; hook exacto de PCs de la sonda, exclusión EL0/kernel arm64e activo; difusión por CPU. Integración generada en `artifacts/ipados27-pac/integration-v43`, headers/contextos verificados contra referencia XNU y patches con `git apply --numstat`. Todavía sin resultado CI ni hardware. EL0 y escrituras de claves nuevas siguen UNTESTED. Menu actual mantiene bit1 solamente, sin activar PAC.

V44 commit `7029f62`, CI41757799219: conserva anuncio DDR y vuelve a ofrecer capability0x33 como antes deV41 para aislar el cambio. No instalado; resultado pendiente. Incluye sondaPAC deV43 pero esta sigue opt-in. No declarar la configuración válida hasta comparar el escaneo real.

### 2026-11-04: restauración de UEFI, resultado V42 y V45

Boot restaurado sin backup por orden del propietario (`register-without-backup`): preimagen Ubuntu `d94fd6125cbfc428a6dfc7060208d8121d57f33f03f612bc8f5330e9ead271e9` registrada solo por hash, UEFI v27 `358e8a72…` escrita en `/dev/block/sda21` y relectura completa verificada; registro `artifacts/flashes/sm-x910-20261104T150324Z/record.json`. ESP sin cambios: kernel V42 `9d6a6e72…`, menú `5c682f5f…`. Ninguna otra partición escrita.

Informe V42 (`artifacts/.tmp/v42-report.json`, filas 1400-1412 a207s): desde el kernel, SafariCore `Info.plist` y `WBSPasswordWarningTopFraudTargets.plist` se abren y leen por ruta normal y canónica Cryptex (`open=0 read=0 resid=0`, cabecera `bplist00`). Los `open=-1` de directorios no son fallos: la sonda solo abre archivos regulares. **Conclusión: la existencia y la lectura en contexto kernel no explican el cierre de Safari.**

Análisis estático adicional: `safari_safariCoreBundle` es `bundleForClass:` cacheado (0x1b373a354). `NSData dataWithContentsOfURL:options:error:` solo lanza excepción con URL nil, luego `URLForResource:withExtension:` devuelve nil en el proceso. CFBundle resuelve recursos enumerando el directorio del bundle; el fallo debe buscarse en el contexto de MobileSafari (sandbox, enumeración en bindfs, ruta de imagen dyld).

V45 (commit `45c0ab1`, CI [41855792029](https://github.com/agcarbajo/UniXNU-q2q/actions/runs/41855792029)):
- Repara el fallo de aplicación de V43/V44: el parche userland ancla su hunk final en `#include "X910UserFault.inc"` como última línea de `sleh.c`; el include PAC posterior lo rompía. Se mueve antes. Reproducido el error exacto (`sleh.c:2405`) y validada la aplicación y reversión con la copia de cadena real de `artifacts/native-ram-block-diagnostic/c11-stack/chain`.
- Sonda Safari (bit2 de `x910-test`): en `unix_syscall`, tras `AUDIT_SYSCALL_EXIT`, registra las syscalls con error de MobileSafari con su ruta (y las que tienen éxito si la ruta contiene SafariCore); volcado al salir en filas 1460+, `/private/var/db/x910-sc-N.txt`. Solo observación. Hunk validado contra `bsd/dev/arm/systemcalls.c` de xnu-10063.141.1 (d8b80295); ningún parche base toca ese archivo.
- WiFi: contenido V44 (rango DDR + TLV33 ofrecido de nuevo) para aislar la variable de V41. PAC sigue opt-in y desactivado.
- Menú `config/x910-ufs-root-v45-test.toml` = V42 con `x910-test=6`, longitud 1017, SHA `18808b5d035012ad688bf0f5e80409924002d5fa8513d932970042b077ce5e0e`.

### 2026-11-04: traslado a macOS (Sequoia 15.7.9) y V45

Espacio de trabajo nuevo: `/Volumes/DATA/Proyectos/x910/iPad OS` (disco F: de Windows, Seagate ST1000DM003, NTFS montado en escritura con ntfs-3g 2026.9.28 + macFUSE 5.4.0 de MacPorts; script `~/Proyectos/x910-setup/montar-data-rw.sh`, hay que repetirlo tras cada arranque). Homebrew ya no admite Intel: herramientas de MacPorts (adb 36.0.2, gh, cmake, ninja, Python 3.12, LLVM/clang/lld 22.1.8, ffmpeg). Alias con nombres de Ubuntu (`llvm-nm-22`, `ld.lld-22`, …) en `~/x910-build/bin`. Copia verificada desde el proyecto de Windows (solo lectura): 13678 ficheros, 7,86 GB, cada uno releído con SHA-256 igual (`../copia-manifiesto.json`). Excluidos: imágenes de raíz 17 (`ipados-root/*.img`), volúmenes 17 grandes de `xnu-ipados17-inputs` y `c54-crash.json`.

Ensamblado en macOS: `artifacts/.tmp/v45-mac.sh` (equivale a `v45.sh` de WSL). `tools/build_ufs_root_candidate.sh` acepta `X910_ROOT`/`X910_PY`/`X910_TMPDIR` y `tools/prepare_source_xnu_test.py` acepta `X910_UNIXNU_UEFI` (fuente del panic en `sources/uefi-sheng`); sin esas variables el comportamiento en WSL no cambia. **Comprobación de reproducibilidad:** V42 reensamblado en macOS desde su artefacto CI da byte a byte kernel `9d6a6e72…`, unfilled `885611e8…`, ADT `7fd9b6c6…` y trust cache `7416ca4f…`, idénticos a WSL.

V45: CI [41870545958](https://github.com/agcarbajo/UniXNU-q2q/actions/runs/41870545958) (`b5c97e5`, macos-15-intel, 24 min de compilación real), artefacto `q2q-xnu-source-203` `BUILT`, kernel fuente `da08fb5c…` con símbolos `x910_pac_*` y `x910_sc_*`. `v45.sh` citaba el run fallido 41855792029: corregido. Auditorías HID, display (todos los hashes ejecutables originales) y pila **PASS**. Kernel final `58c3cf8aedf22315c532aa7648e411a08303321c5967ae01c28373292b6f6fec`, ADT `7fd9b6c6` (igual que V42), trust cache original `7416ca4f`. Desplegado sobre V42 con `update_ufs_root.py` (owner trust `3a6e583f…`, addon `197a8a91…`) y menú `18808b5d…`; relectura independiente de la ESP en solo lectura coincide en los cinco ficheros. ESP 43 MB libres. Registro `artifacts/xnu-ufs-root-gpu-v45/deploy-20261104T225656Z/record.json` con procedencia corregida (CI, readbacks; sin `autonomous_return` heredado de V42). Tablet antes de la ronda: TWRP, SM-X910, X910XXS5CYG1, 95 % cargando.

#### Ronda V45 (2026-11-04 23:57 CET)

`run_x910_timed_boot.py v45` verificó kernel/menú, reinició y observó la desconexión, pero **`adb wait-for-recovery` agotó 520 s** sin que la tablet volviera a aparecer. macOS tampoco la ve en el árbol USB (ioreg). Sin observación de pantalla (la capturadora `USB3.0 Video` abre pero no entrega fotograma) no se puede distinguir entre un cuelgue/no retorno de V45 y un problema de enumeración USB del Hackintosh (sin mapa USB). Pendiente: observación del propietario. No se ha escrito el `v45-return.json`.

Causa aclarada por el propietario: `boot` contenía otra imagen y la tablet arrancó **Android**; V45 no llegó a ejecutarse (la desconexión observada era ese arranque). Por orden del propietario, UEFI v27 restaurada en `boot` **sin backup**: preimagen `bb7be3cea122f3ac60c710c7b6932d7f3bf98e46b086aa8e6dad4b9c113a68dc` registrada solo por hash, relectura completa `358e8a72…`, registro `artifacts/flashes/sm-x910-20261104T232234Z/record.json`. Ninguna otra partición escrita. Se repite la ronda V45.

#### V45 en hardware (2026-11-05 00:23 CET)

Retorno automático en **347,1 s**, recovery 6,34 s, 98 % cargando (`artifacts/.tmp/v45-return.json`). Informe `artifacts/.tmp/v45.json` (775371 páginas, 95 bloques, incluye arranques anteriores; se usan solo los `build=v45`). Ronda UI: MobileSafari[286] sale a 287 s con `rv=6` (SIGABRT), como antes.

**Safari, causa encontrada (filas 1460-1467, 280 syscalls con error):** en todos los frameworks del Cryptex de Safari (SafariShared, SafariSharedUI, MobileSafari, MobileSafariUI, SafariServices, WebBookmarks) aparecen `getdirentries64` (344) → **EINVAL** ×4 y búsquedas de nombres ausentes (`lstat64` 340, `open_nocancel` 398 de `<fw>//Base.lproj`, `<fw>/<binario>`) → **ENOTDIR**; en frameworks normales (UIKitCore, CoreFoundation, Foundation…) el mismo patrón da el ENOENT esperado. El listado 7-Zip del OS original confirma que esos frameworks son **enlaces simbólicos** de 72-87 bytes hacia `../../../System/Cryptexes/OS/...` (37 en total), mientras UIKitCore/CoreFoundation son directorios. Con SystemOS montado en unión encima del OS en `/` (`flags=14809021`, fila 1450):
- `getdirentries_common` (xnu-10063.141.1 `bsd/vfs/vfs_syscalls.c`), al agotar la capa superior en un montaje `MNT_UNION`, llama a `lookup_traverse_union` y vuelve a `unionread`, que exige `VDIR` o devuelve **EINVAL**.
- `lookup_traverse_union` (`bsd/vfs/vfs_lookup.c:1507-1513`) resuelve la ruta en la capa inferior **sin FOLLOW**: obtiene el enlace (VLNK). En `lookup()` el fallo ENOENT de la capa superior baja a ese VLNK y la siguiente búsqueda da **ENOTDIR**.
- CFBundle no puede enumerar el bundle → `URLForResource:` nil → `NSData` lanza excepción → SIGABRT (coherente con V39-V42). Las lecturas desde el kernel (filas 1400-1412) funcionaban porque abren rutas existentes, que la capa superior resuelve sin bajar.

**V46** (commit `ff2a6d9`, CI [41935352419](https://github.com/agcarbajo/UniXNU-q2q/actions/runs/41935352419)): `ci/x910-union-dir-only.patch` hace que `lookup_traverse_union` devuelva ENOENT si la ruta inferior no es un directorio. La lectura termina en la capa superior y un nombre ausente da ENOENT. No toca binarios Apple ni comprobaciones; no hay parámetro de arranque (el menú ya está en 1017 caracteres). Validado aplicando y revirtiendo sobre xnu `d8b80295`; ningún parche base ni de `ci/` toca `vfs_lookup.c`/`vfs_syscalls.c`. Pendiente CI y hardware.

**WiFi V45:** anuncio DDR `10000000+3000000` y TLV33 ofrecido (`on-demand valid=1 value=1`): RDDM a **1005 ms**, antes del escaneo, mismo assert `0x185efc4:0x1a2a414 line#3264` que V41/V42. **TLV33 no es la variable**; el adelanto del fallo va con el anuncio del rango DDR (V40, sin él: escaneo de 41 canales y assert `line#12629` a ~1404 ms). Log `artifacts/.tmp/v45-wifi.txt`.

#### Ronda PAC (V45, menú `3a7795d9…`, `x910-test=7`), 2026-11-05 00:36 CET

Retorno en **345,2 s**, recovery 6,35 s, 97 % cargando (`artifacts/.tmp/v45-pac-return.json`). Informe `artifacts/.tmp/v45-pac.json`: un solo bloque 1500 en todo el almacén (la sonda no se había ejecutado nunca), `build=x910-pac-el1-v1`, uptime 95 s, `state=4 delivered=8 seen=ff`.

**Resultado: PASS en EL1 en las 8 CPU.** Cada CPU: `el=4` (EL1), `keys=1f` (las 5 parejas de claves APIA/APIB/APDA/APDB/APGA reescritas y releídas), `ia_restore=ff`, `ia_change=ff` (PACIA/AUTIA funcionan y la firma cambia con el modificador), `ga=ff` (PACGA no nulo), **`traps=0`**, `esr=0`. `ID_AA64ISAR1_EL1=0x10111101211052`: APA=5 (PAuth arquitectónica QARMA con FPAC/combined), API=0, GPA=1, GPI=0. Por tanto el hipervisor no atrapa ni las escrituras de claves ni las instrucciones PAC: el bloqueo principal del plan 27 (F1) queda superado. Sigue **sin probar**: EL0 (se demostrará cuando launchd arm64e ejecute en F4) y valores de clave nuevos (la sonda reescribe los mismos valores). `SCTLR_EL1` varía en los bits 5/7 entre CPU (0x…593d / 0x…599d), sin relación con EnIA/EnIB; no se interpreta más.

#### WiFi: comparación con sheng y CNSS2 Samsung (análisis estático, 2026-11-05)

Hechos (rutas en el espacio de trabajo):
- Sheng (mismo SM8550/WCN7850) **escanea, asocia WPA2 5 GHz y obtiene DHCP** con firmware `c7-00108` (`sources/UniXNU-ipados27/docs/devices/sheng-bai805.md:462,477`) y **no anuncia rango DDR**; solo añade TLV 0x33 (`sources/Ath12kWifi/tools/prepare.sh:54-73`). Su ventana DMA WiFi pasó de 48 a 128 MiB en el runtime nuevo (`sources/UniXNU-sheng-ipados27/scripts/check-wifi-dma.py:27,63`); la nuestra es 48 MiB (`ci-worktree/ci/x910-native-ufs-wifi-window.py:58,134-135`).
- CNSS2 de Samsung no envía `mem_cfg_mode`; `nm_modem` solo lleva reloj interno; anuncia ddr_range = pool IOVA del DT (fijo 0xa0000000+0x10000000 con kernel ≥6.5), con S1 fastmap (`experiments/wifi-fix/samsung-modules/cnss2/qmi.c:305-366`, `pci_qcom.c:629-675`). ath12k (nuestro y sheng) envía `nm_modem` = HOST_CSTATE|SLEEP_CLOCK_INTERNAL|PCIE_GLOBAL_RESET.
- Nuestro `amss.bin` (Samsung c3-00424, 6414400 B) tiene los segmentos 18-20 paginados (flag 0x100000, 0x178f000-0x1bb6000): **los PC de ambos asserts (12629 y 3264) caen ahí**. `ddr_check` usa offsets de sheng (0xe9000-0x3b3000, `sources/Ath12kWifi/src/nw_wifi.c:64-66`), no los de nuestro firmware (0xde000-0x505000): el "714 páginas a cero" de V38 no es válido.
- Con rango DDR falta la "memory ready indication" que en V40 llega 4 ms tras la respuesta de memoria.

Experimentos propuestos, uno por ronda: (1) volver a la base V40 (sin rango DDR) y atacar el fallo del escaneo; (2) firmware amss/m3/board-2 del manifiesto de sheng (`firmware/wcn7850/manifest.json`), nada más cambiado; (3) quitar de `nm_modem` HOST_CSTATE y PCIE_GLOBAL_RESET; (4) solo lectura: reguladores en el escaneo y `/sys/firmware/fdt` de TWRP (supplies, bdf-postfix, sleep-clk, cbc, addr-pool). Todo esto son hipótesis salvo lo marcado como hecho.

### V46: arreglo de la unión SystemOS/OS (Safari)

CI [41935352419](https://github.com/agcarbajo/UniXNU-q2q/actions/runs/41935352419) (`ff2a6d9`, macos-15 arm64, ~12 min), artefacto `q2q-xnu-source-204` `BUILT`, kernel fuente `8889e3f1…`; `lookup_traverse_union` contiene la nueva comprobación (`cmp w8,#0x2`, VDIR) que V45 no tiene. Ensamblado en macOS (`artifacts/.tmp/v46-mac.sh`), auditorías HID/display/pila **PASS**, kernel final `8fcb5ce778e85d446093db8aeb7257f7b77412c49e05f6a8f1d13d3a9127fb39`, ADT `7fd9b6c6`. Desplegado sobre V45; menú `18808b5d…` (`x910-test=6`); relectura independiente de los cinco ficheros correcta. Ronda: retorno automático confirmado.

**Atención a la procedencia:** las etiquetas `build=v45` de las filas son texto fijo de la sonda y no distinguen V45/V46; además la ronda PAC (`x910-test=7`) también ejecutó la prueba Safari (pid 269, SIGABRT 218 s, mismos EINVAL/ENOTDIR). Se compara el contenido entre escaneos sucesivos (`v45.json` → `v45-pac.json` → `v46.json`).

Resultado V46 (`artifacts/.tmp/v46.json`, `v46-msg.txt`): `GPUU … ui=4` y `x910 ui test: … Safari dock press` a 216,6 s (secuencia completa). La ronda PAC reescribió exactamente las filas 930 (salida MobileSafari) y 1460-1467 (volcado de syscalls); **V46 no reescribió ninguna fila de salida ni de syscalls** hasta el informe de 305 s. Hasta V45 Safari abortaba siempre ~1,5 s después de abrirse. Conclusión provisional: **MobileSafari ya no aborta al abrirse**. `GPUN MobileSafari 1` no es prueba (aparece también en la ronda PAC). Falta observación visual de que la ventana se dibuja y responde.

Repetición V46 (`--label watch`, retorno 347,8 s, 94 %): `ui=4`, `MobileSafari[269]` lanzado a 216,8 s y **ninguna fila de salida (930) ni de syscalls (1460+) nueva** respecto al escaneo anterior (`v46-watch.json`). Dos rondas consecutivas sin el SIGABRT que se reproducía siempre hasta V45. Sin observación visual todavía (nadie miró la pantalla). En el gesto de 210 s aparece Spotlight[268] lanzado: el desbloqueo pudo abrir Spotlight; no afecta a la conclusión sobre el cierre.

Confirmación del propietario (2026-11-05 ~01:30): en V46 **Safari se queda abierto y ya no se cierra**.

### Compilación local en macOS (Xcode 16.4)

`~/x910-build/build-local.sh <etiqueta>` reproduce `.github/workflows/xnu-source.yml` (Xcode 16.4 / SDK 18.5, `llvm@18` de MacPorts primero en el PATH, Python 3.12, `brew` mínimo en `~/x910-build/bin/brew` que solo responde `--prefix` con rutas MacPorts) con `--jobs 14` y trabajo persistente en `~/x910-build/ci-work`. **Medido: V46 (`ff2a6d9`) BUILT en 553 s** incluyendo todos los clones (GitHub: ~12 min en arm64 o ~24 min en Intel, más cola). Kernel local `e8e94f18…` frente a CI `8889e3f1…`: mismos 74261 símbolos, mismo `__text` (9121692 B) y segmentos; `__cstring` +247 B por las 247 rutas incrustadas (`/Users/agcar/x910-build` frente a `/Users/runner`), y las diferencias de código se concentran en ADD-imm/ADRP (desplazamiento de direcciones de cadenas). No es bit a bit reproducible entre hosts; las auditorías siguen siendo la puerta antes de desplegar.

### V47: sin anuncio del rango DDR (compilación local)

Commit `02a9782` (subido): `ci/wifi/x910-hostcap.py` deja `ddr_range_valid=0` y solo ofrece TLV 0x33, como sheng; etiqueta de informes `build=v47` en `X910UIExitProbe.inc` y su copia embebida en `x910-userland-probe.patch` (idénticas, 263 líneas). Compilado en local (559 s, `aab57fe1…`), cadena `not advertised` presente en el binario. Ensamblado: auditorías PASS, kernel `bfd43261050e8becdeefb40f94fd25eeec6ac90546ec7e4cea98fe8fab91ca58`, ADT `7fd9b6c6`. Desplegado sobre V46, menú `18808b5d…`. Ronda: retorno 356,3 s, 91 %.

**Resultado WiFi (`artifacts/.tmp/v47-wifi.txt`):** vuelve el comportamiento de V40: `qmi firmware memory ready indication` a 864 ms (ausente con rango DDR), board.bin api 1 con `board_id 0xff`, firmware ready 905 ms, 101 canales, **escaneo de 41 canales a 1063 ms**, vdev 0, y RDDM a **1392 ms** con el assert de V40 `0x17943f0:0x1915930 line#12629`. Conclusión: el anuncio DDR de V41-V45 provocaba el fallo temprano; retirado. Queda el fallo original, ~330 ms tras el inicio del escaneo (primer uso de RF).

### Firmware WiFi del port postmarketOS del propietario (V47 + contenedor nuevo)

En `Ubuntu Touch/PostmarketOS/pmaports/device/testing/firmware-samsung-gts9uwifi/APKBUILD` (port Linux del propietario para esta misma tablet, ath12k mainline) consta: "Samsung's downstream amss stalls WLAN start under mainline ath12k" y se usa el **amss oficial de linux-firmware** (`official-amss.bin` 6090816 B `43aadfd3…`, mismo tamaño que el de sheng), **m3 canónico** (`0e72f44d…`), `official-board-2.bin` (`1abee713…`) y **`qrd-board.bin` como board.bin** ("proven QRD ELF fallback", `0ef5f6f3…`), `regdb.bin` (`75cc1075…`). Nuestro contenedor usaba un `amss.bin` `26dd51c9…` (6414400 B, distinto de ambos), `m3.bin` `f42ae531…` y el `bdwlan.elf` de Samsung como board.bin.

- `tools/make_x910_wifi_fw.py`: generador del contenedor WFW1; reproduce **byte a byte** el instalado (`0bd8adf4…`) a partir de `artifacts/wifi-inputs`.
- Contenedor nuevo `artifacts/wifi-inputs-pmos/wifi-fw.wfw` `8f186ae7cf16092216d716fb450448c65be9bca729554484061d1da4b0123f53` (8773632 B: amss, m3, board-2, board, regdb del port pmOS).
- `tools/update_x910_esp_file.py`: sustituye un único fichero de `EFI/UniXNU/X910/` con identidad TWRP/SM-X910, GPT `69c0b69f…`, hash previo exacto, copia vía RAM y relectura independiente. Instalado sobre `0bd8adf4…` (registro `artifacts/wifi-inputs-pmos/deploy-*/record.json`). Vuelta atrás: el mismo comando con `artifacts/wifi-inputs/wifi-fw.wfw` y `--expect 8f186ae7…`.
- Ronda `v47 --label wifi-pmos` lanzada (mismo kernel/menú; solo cambia el firmware).

**Trampa del contenedor WiFi en la ESP:** la primera ronda con el contenedor nuevo (`v47 --label wifi-pmos`, retorno 356,4 s) **siguió cargando el firmware antiguo** (`amss.bin: 6414400 bytes`, `board.bin size 88760`). El kernel no abre `wifi-fw.wfw` por nombre: `native_ufs_part_find("oops")` recorre la ESP en bruto y toma el **primer** bloque de 4 KiB con una cabecera `WFW1` sana (`ci/x910-native-ufs-return.py`). Al sustituir el fichero, la copia vieja quedó en clústeres libres sin borrar y aparecía antes (`tools/x910_esp_wfw_scan.py`, solo lectura: bloque 27442 `0bd8adf4…` antes que el 66045 `8f186ae7…`). Arreglo: relleno de ceros del espacio libre a través de FAT (fichero temporal hasta llenar, `sync`, borrado; 42,7 MB), sin tocar clústeres en uso; hashes de wifi-fw, menú y kernel intactos; nuevo escaneo: **una sola cabecera, `8f186ae7…`, contigua**. `tools/update_x910_esp_file.py` hace ahora ese relleno siempre que sustituye `wifi-fw.wfw`. Ronda repetida como `wifi-pmos2`.

### Cargador arm64e validado en QEMU

QEMU 11.1.3 y GDB 17.2 compilados sin sudo en `~/x910-build/{qemu,gdb}`; firmware `edk2-aarch64-code.fd` de QEMU (la base de la RAM propia cambia de 0x4007C000 a 0x4807C000 respecto al AAVMF de WSL; desplazamientos idénticos). `tools/verify_launchd_prefix_qemu.py` acepta `X910_QEMU`, `X910_AAVMF`, `X910_GDB`, `X910_LLVM_NM`, `X910_EXTRA_BOOT_ARGS` (sin ellas, igual que en Linux). Candidato `artifacts/xnu-launchd-prefix-ufsdma` con `--no-vmm-present`, como la calificación original. Script `~/x910-build/loader-test/qualify.sh`.
- Referencia instalada `ef349c1e…`, el mismo fuente compilado en macOS (`96959531…`) y el arm64e: **PASS**, salida serie idéntica byte a byte (`X910 UFS DMA`, `X910 OWNED HANDOFF`, `DARWINBOOT: ARM64 va/pa/entry`) y `LAUNCHD PREFIX SCREEN_VERIFIED`.
- Un rechazo de arranque deja el menú UniXNU esperando una tecla para siempre (timeout negativo con teclas presentes). Por eso el cargador final (`DarwinBootArm64e.efi` **`68906751…`**, fuente `8323049d…`) **no rechaza** si falla el armado de misc sin watchdog: avisa y arranca (el kernel 17 conserva su propia vuelta). Con `x910-loader-wdt` sí rechaza. QEMU: sin argumentos **PASS**; con `x910-loader-misc=1` (QEMU no tiene misc) imprime `0 misc partitions` / `misc not armed; booting without the loader's return` y **PASS** hasta launchd.

### HITO 2026-11-05: escaneo WiFi completo en iPadOS 17 (V47 + firmware linux-firmware)

Ronda `v47 --label wifi-pmos2` (kernel V47 `bfd43261…`, menú `18808b5d…`, contenedor `8f186ae7…` como único WFW1 de la ESP): retorno 356,1 s, 89 %. Log `artifacts/.tmp/v47-wifi-pmos2.txt`:
- `amss.bin: 6090816 bytes` (oficial), `phy capability resp valid 1 single_chip_mlo_support 1`, memory ready 978 ms, board-2.bin consultado (sin entrada para board-id 255 → regdb y board por el nombre genérico `bus=pci`/board.bin QRD).
- `wifi: scan starts on 41 channels` 1197 ms, `scan event started ... freq 2412` 1259 ms, **beacons recibidos desde 1293 ms**, `scan event completed ... freq 5865` 7894 ms, **`wifi: scan 1 finished, 18 networks`** 7904 ms. **Sin RDDM ni assert** durante todo el arranque (MSIs hasta 211 s).
- Conclusión: el fallo 12629 venía del firmware `amss.bin` de Samsung (`26dd51c9…`) con el host ath12k; el oficial de linux-firmware (`43aadfd3…`), con m3 canónico y board QRD, funciona como en el port postmarketOS del propietario.
- Pendiente: asociación/DHCP (la red y su contraseña las introduce el propietario en Ajustes; no se guardan credenciales) y comprobar que la lista aparece en Ajustes > Wi-Fi.
