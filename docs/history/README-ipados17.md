# Galaxy Tab S9 Ultra: UEFI UFS y UniXNU

Trabajo del 22 de octubre de 2026 para **SM-X910 / gts9uwifi**, con firmware de referencia **X910XXS5CYG1**. Iteración con pruebas físicas de UEFI; el arranque UFS y el modo USB dispositivo todavía no están validados.

**Actualización (23 de octubre):** el usuario confirma Power y ambos menús nativos funcionando en v25. [v26 elimina las trazas repetitivas de almacenamiento](docs/uefi-v26-storage-sin-trazas.md); flasheada en boot con lectura completa verificada y sin nuevo backup, tablet en TWRP. Las seis GPT se han leído y validado sin escrituras: no requieren reparación; no hay ESP dedicada ni hueco suficiente sin modificar el particionado. [Siguiente etapa iPadOS 17](docs/ipados17-siguiente-etapa.md): kernel/ADT X910, compilación macOS remota y volúmenes Apple. USB Function I/O y RSC siguen pendientes.

**Actualización (24 de octubre):** Ubuntu se redujo conservando sus datos y se recuperó su arranque tras el bloqueo de la recuperación del panel. Dentro del hueco liberado se ha desplegado una [ESP UFS de 512 MiB](docs/esp-ufs-20261024.md), conservando el resto del particionado. v26 está instalada otra vez; el propietario confirma que el menú nativo lee la configuración de la nueva ESP UFS. Ya hay un kernel fuente XNU con ADT X910 en la ESP; no hay volúmenes iPadOS instalados.

**Actualizacion (25 de octubre, PMGR):** el [nuevo kernel con PMGR de sheng](docs/pmgr-el0-20261025.md) publica el ApplePMGRNub original y ejecuta codigo de usuario Apple desde EL0 en QEMU sin declarar una VM. El candidato fisico incorpora un reinicio condicionado en la primera llamada Mach desde EL0; el propietario confirma el reinicio condicionado en la tablet, acreditando ejecucion inicial de codigo Apple desde EL0. No equivale al arranque del iPadOS principal ni de SpringBoard.

**Continuacion del 25 de octubre:** la [variante con PAN nativo](docs/pmgr-after-el0-20261025.md) supera el bloqueo de copyin/copyout y ejecuta inicializacion de libignition del proceso init de restauracion en QEMU. El resultado fisico de esta continuacion esta pendiente; no acredita arranque del iPadOS principal.

**Diagnostico visible:** la continuacion PAN deja en hardware las barras y el menu retenido; esa foto no confirma libignition. Se instala un [checkpoint visible del mensaje original](docs/ignition-visible-checkpoint-20261025.md), cualificado por framebuffer en QEMU. La fotografia del propietario confirma el checkpoint de libignition en hardware. Aun no se confirma inicializacion completa de launchd ni el sistema principal.

## Entregables

- [Primer kernel fuente XNU 17](docs/xnu-source-build-20261024.md): compilado con éxito mediante el flujo macOS existente, validado para DarwinBoot e instalado en la ESP con barras de progreso/panic. Entrada física y llegada previa a la MMU confirmadas mediante las barras azul y magenta; paso posterior a activar la MMU confirmado por reinicio controlado. Primera inicializacion de plataforma confirmada tambien. Retorno de arm_vm_init confirmado. La prueba de consola queda bloqueada antes del reinicio; KPRINTF tampoco reinicia y el propietario observa solo verde. La comparacion repite VM y confirma serial con los tres colores. Sondas interna y RET final de PE_init_kprintf confirmadas. La repeticion exterior KPRINTF pasa tambien. La consola vuelve a fallar; se identifica acceso al buffer de panic BCM2837 heredado y se preparan candidatos X910 que evitan ese acceso, conservando video. Correccion de consola validada fisicamente: el primer panic legible indica falta de dram-base. Nuevo cargador/ADT con enlace a la reserva real de 512 MiB probado en host y QEMU; La tablet supera ya ese panic y llega al asignador tipado; La prueba con kt_fixed_zones=120 muestra barras sin panic nuevo; la sonda tras zonas fijas reinicia correctamente. vm_mem_bootstrap completo tambien reinicia correctamente. clock_init retorna y reinicia correctamente. task_init/thread_init tambien retornan y reinician correctamente. Creacion del primer hilo confirmada antes de load_context. Ejecucion del hilo de arranque y retorno de sched_startup confirmados. Retorno de PE_init_iokit confirmado. Fase 16 y espera tras habilitar interrupciones confirmadas. Resto de fases startup hasta OSKextRemoveKextBootstrap confirmado. Tramo inmediatamente anterior a BSD, incluyendo POST y restricciones de memoria, confirmado. BSD hasta antes de buscar la raiz confirmado. Disco en RAM de 1 MiB preparado y entrega validada en QEMU; seleccion md0 confirmada fisicamente. [Primer modulo APFS original](docs/apfs-module-load-20261025.md) enlazado y carga/crypto comprobados en QEMU; carga confirmada tambien en X910. [Volumen APFS real de restauracion](docs/apfs-mount-20261025.md) registrado y montado en QEMU y confirmado fisicamente mediante reinicio condicionado. Aun no ejecuta el sistema principal de iPadOS. No incluye raíz iPadOS ni soporte UFS/GPU del kernel.

- [Prueba de transición de DarwinBoot](docs/darwinboot-handoff-20261024.md): validada físicamente en X910 con los cuatro PASS, ejecución en RAM alta y framebuffer después de ExitBootServices. No es todavía un kernel XNU.

- [Medición del entorno para XNU](docs/xnu-preflight-20261024.md): segunda aplicación EFI ejecutada desde ESP; informe completo validado, GOP/CPU/timer medidos y reserva/liberación de 512 MiB comprobada. ADT inicial X910 generado y configuración de compilación preparada; entrada de XNU confirmada posteriormente con la prueba fuente.

- `artifacts/uefi/SM-X910-UEFI-UFS-UniXNU-DEBUG-20261023-v26-quiet-storage-boot.img`: imagen Samsung v4 de 96 MiB, menús/Power funcionales y almacenamiento sin trazas repetitivas.
- `artifacts/uefi/SM-X910-UEFI-UFS-UniXNU-DEBUG-20261023-v26-quiet-storage-AP.tar`: contenedor Odin con **solo `boot.img`**.
- `artifacts/uefi/manifest.json` y `SHA256SUMS`: hashes, módulos incluidos y límites de validación.
- `artifacts/esp/files/`: payload mínimo UniXNU para probar una ESP en UFS.
- `artifacts/esp/X910-UFS-test-ESP-FAT32.img`: payload en FAT32 de 512 MiB, sectores de 4096 bytes. Es un filesystem, sin GPT.
- `artifacts/source/`: plataforma exportada y cambios del árbol Mu local, incluidos los cambios previos de WinPE.

Árbol aislado en WSL Ubuntu: `/home/agcar/unixnu-gts9u-20261022`, copiado de `/home/agcar/codex-gts9u-clean-20260826-484a82ad`. La base WinPE se ha conservado.

## Documentación

- [UEFI: cambios y prueba Samsung](docs/uefi-ufs-prueba.md).
- [Contenido UFS para iPadOS y macOS](docs/ufs-ipados-macos.md).
- [Proyectos recientes y piezas reutilizables](docs/proyectos-xnu-2026-10-22.md).
- [Versiones de las fuentes inspeccionadas](docs/sources-2026-10-22.json).
- [Pruebas de protocolo HackiOS en el host](docs/hackios-host-tests.json).

## Reconstrucción local

Requiere la copia local Mu y los binarios ya preparados en Windows ARM. No es una reconstrucción desde un clon limpio: la base contiene cambios sin commit y entradas locales de firmware.

```powershell
wsl -d Ubuntu -- python3 tools/refresh_overlay.py
wsl -d Ubuntu -- python3 tools/patch_ufs_post_link.py --repo /home/agcar/unixnu-gts9u-20261022
wsl -d Ubuntu -- python3 tools/patch_ufs_uic_trace.py
wsl -d Ubuntu -- python3 tools/patch_ufs_link_resume.py
wsl -d Ubuntu -- python3 tools/patch_ufs_refclk.py
wsl -d Ubuntu -- python3 tools/patch_ufs_peer_guard.py
wsl -d Ubuntu -- python3 tools/patch_ufs_queue_handoff.py
wsl -d Ubuntu -- python3 tools/trace_ufs_io.py
wsl -d Ubuntu -- python3 tools/patch_ufs_smmu_snapshot.py
wsl -d Ubuntu -- python3 tools/patch_ufs_unique_stream.py
wsl -d Ubuntu -- python3 tools/quiet_ufs_trace.py
wsl -d Ubuntu -- python3 tools/apply_native_clock_reference.py
wsl -d Ubuntu -- python3 tools/trace_native_clock.py
wsl -d Ubuntu -- python3 tools/preserve_display_clock.py
wsl -d Ubuntu -- python3 tools/patch_v17_storage_clock.py
wsl -d Ubuntu -- python3 tools/prepare_v18_menu.py
wsl -d Ubuntu -- python3 tools/patch_v19_reusable_slot.py
wsl -d Ubuntu -- python3 tools/prepare_v20_direct_report.py
wsl -d Ubuntu -- python3 tools/prepare_v21_readonly_usb.py
wsl -d Ubuntu -- python3 tools/prepare_v22_normal_boot.py
wsl -d Ubuntu -- python3 tools/prepare_v23_storage_only.py
wsl -d Ubuntu -- python3 tools/prepare_v24_native_menus.py
wsl -d Ubuntu -- python3 tools/prepare_v25_power_quiet_ui.py
wsl -d Ubuntu -- python3 tools/prepare_v26_quiet_storage.py
wsl -d Ubuntu -- python3 tools/patch_partition.py
wsl -d Ubuntu -- bash tools/build_uefi.sh
wsl -d Ubuntu -- python3 tools/package_uefi.py
wsl -d Ubuntu -- python3 tools/build_test_esp.py
wsl -d Ubuntu -- python3 -m unittest discover -s tests -v
```

`prepare_uefi.py` aplica el overlay inicial a una copia nueva con el nombre esperado. Compilación y empaquetado solo producen archivos locales. El flasheo posterior autorizado se registra por separado en el documento enlazado arriba.


### 2026-10-25: Image4 ignition / NativeAES

La espera posterior al banner queda localizada en security.mac.img4.ignition_blob. Se integra NativeAES upstream con claves software y pruebas NIST, manteniendo PAN y los ejecutables Apple intactos. CI 40193990082, auditorias de 181 slots AES / 340 PMGR. La continuacion QEMU llega al mensaje original ignition sequence complete y despues dyld rechaza libSystem.B.dylib por firma; no arranca el escritorio. Nueva prueba visible X910 IGNITION COMPLETE, cualificada en QEMU y preparada para X910: [detalle](docs/ignition-aes-20261025.md).


### 2026-10-25: restauracion / trust cache v1

Confirmado IGNITION COMPLETE en X910 por fotografia. Se identifica la denegacion de libSystem como cache incorrecta para el ramdisk: el hash esta en RestoreTrustCache original v1. Se habilita el formato v1 real en una copia aislada de DarwinBoot y se conserva el modulo Apple intacto. Diez casos sobre el validador C y continuacion QEMU sin vmm-present: supera las bibliotecas y llega al fallo posterior de _container_init/sandbox_get_container_expected (namespace 7, subcode 1), sin confirmar launchd main ni escritorio. [Detalle](docs/restore-trustcache-20261025.md).


### 2026-10-25: Sandbox y launchd original

Se confirma en X910 el fallo de _container_init posterior a la confianza de bibliotecas. Agregando el Sandbox original, QEMU emite el saludo real de launchd y empieza las tareas del entorno de restauracion. Nueva prueba visible X910 LAUNCHD HELLO, detenida deliberadamente al detectar ese mensaje. No es SpringBoard ni arranque del sistema principal. [Detalle](docs/sandbox-launchd-20261025.md).


### 2026-10-25: launchd original en X910

El cargador con transicion desde RAM propia (DarwinBootOwnedTrace 1bde781c) entrega al kernel en hardware (bandas azul/magenta). Con el kernel launchd-prefix-v4 la tablet muestra la marca amarilla de init y la pantalla X910 LAUNCHD: launchd original del entorno de restauracion iPadOS 17 ejecuta en la tablet. No es aun el sistema principal ni SpringBoard. [Detalle](docs/owned-handoff-exception-20261025.md).


### 2026-10-26: iPadOS principal leído desde UFS

Partición propia `ipadosroot` (127,5 GiB) con OS y SystemOS originales; NativeUfs de sheng adaptado (selector ipadosroot, mapeo SMMU del firmware, DMA <4 GiB, despertar del dispositivo) y UEFI v27 que ya no apaga la UFS al salir. XNU publica y verifica por firma ambos volúmenes APFS (04769D26… OS, 8846FE78… SystemOS) sin fallos. Aún no arranca desde esa raíz. [Detalle](docs/ufs-ipados-macos.md).

### 2026-10-27: raíz OS, unión SystemOS y disco Data publicado

La raíz UFS autorizada ejecuta el launchd principal y SystemOS se monta en unión. C3 confirmó en hardware el rechazo de la semilla Data de 100 GiB por el límite de 2 GiB de NativeRamBlock. C4, con semilla de 16 GiB y el límite ampliado en el driver fuente, completa el arranque del driver y descubre su volumen APFS; se detiene en una segunda guarda de 2 GiB del montaje Data en XNU (error 22). C5 corrige esa guarda en fuente y añade diagnóstico de montaje; aún pendiente de prueba física. **Data no se ha montado y no se confirma SpringBoard.** [Estado y registros](docs/ufs-ipados-macos.md).

**Resultado C5 confirmado:** Data de 16 GiB montado en `/private/var` con comprobación de APFS, dispositivo y lectura/escritura. La tablet llega a ejecutar `watchdogd[129]`, que termina con SIGTRAP (namespace 2, subcode 5) y provoca el panic original de proceso crítico. C6 prepara captura del contexto EL0 para localizar la trampa. No se confirma SpringBoard ni pantalla/táctil nativos. [Evidencia física](docs/ufs-ipados-macos.md).

**C6 y ampliación de RAM confirmados:** captura del BRK de watchdogd y arranque con ventana de 6 GiB; quedan 2,02 GiB libres y persiste la misma trampa. C7 prepara la política temporal de launchd usada por sheng para omitir watchdogd durante el bring-up del backend. Aún pendiente de prueba física y del siguiente avance de userland. [Estado actual](docs/ufs-ipados-macos.md).

**Resultado C7:** barras y menú retenidos, sin panic visible; no confirma avance de launchd ni SpringBoard. C8 está compilado e instalado y añade un informe opt-in a los 60 segundos con estado vivo de Data/política y comprobaciones de firma y salidas observadas. Informe físico de C8 pendiente. [Detalle y evidencia](docs/ufs-ipados-macos.md).

**Resultado C8 confirmado:** Data montado en lectura/escritura, rutina de política con retorno correcto, 246 comprobaciones firma/MAC sin denegaciones y cinco salidas de SpringBoard. La interfaz sigue sin funcionar. C9 prepara una captura inmediata del primer cierre de SpringBoard con motivo y registros disponibles; compilación en curso. [Estado actual](docs/ufs-ipados-macos.md).

**C9 compilado e instalado:** kernel **6eab7115…**, mismo ADT de 6 GiB y trust cache. La primera entrada añade `x910-ui-exit=1` para conservar el motivo del primer cierre de SpringBoard. Reinicio solicitado y ADB desconectado; resultado físico pendiente. No hay interfaz usable confirmada. [Registro y prueba esperada](docs/ufs-ipados-macos.md).

**28 de octubre, C10 instalado:** C9 confirmó **failed to find the main CADisplay**. C10 incorpora NativeLegacyDisplay y copia CPU al framebuffer GOP con la familia Apple original intacta. Compilación, auditoría final de alias y registro real de pantalla en QEMU pasan; kernel **cff9ffc7…** instalado y menú gráfico verificado. Reinicio solicitado; primera prueba física y dibujado de SpringBoard pendientes. [Detalle y evidencias](docs/ufs-ipados-macos.md).

**C10 físico: desbordamiento de pila; C11 instalado.** La foto muestra un fallo al guardar contexto de excepción sobre la pila agotada, sin identificar aún la llamada original. C11 amplía las pilas de hilo de 16 a 64 KiB con la opción fuente de XNU, conserva las guardas y añade retornos acotados al panic de overflow. Compilación, auditorías y QEMU confirman pila 65536 y registro gráfico. Kernel **2c9a8ab0…** instalado; UEFI v27 restaurada desde boot Ubuntu **sin backup**, según petición. Prueba física C11 y SpringBoard visibles pendientes. [Estado actual](docs/ufs-ipados-macos.md).

**Resultado C11 confirmado:** esta prueba supera el overflow y alcanza SpringBoard, que sigue cerrándose con **failed to find the main CADisplay**. C12 añade los estados reales del controlador y de PE_current_console al informe para localizar la diferencia con QEMU. Compilación en curso; C11 sigue instalado. [Detalle](docs/ufs-ipados-macos.md).

**C12 instalado:** kernel **fc049527…**, compilación/auditorías y QEMU pasan, incluida la conexión real del observador. El siguiente informe de salida mostrará las etapas de pantalla y los valores de vídeo de la Samsung. Reinicio solicitado; captura física pendiente. [Último registro](docs/ufs-ipados-macos.md).

**Resultado C12:** vídeo Samsung válido y familia cargada, pero el servicio IOSurface no aparece en la consulta inicial de 5 s; el objeto de pantalla se libera antes del probe/start. C13 prepara el arranque gráfico después de montar Data, buscando la clase original IOSurfaceRoot. Hipótesis de orden/tiempo por el arranque compartido de IOResources/IOBSD y el hash de Data. Compilación en cola; SpringBoard visible pendiente. [Detalle](docs/ufs-ipados-macos.md).

**C13 instalado:** kernel **975dc6ff…**, compilación y auditorías pasan, incluida la llamada posterior a Data; QEMU conserva el registro gráfico en la ruta de restauración. En UFS el objeto de pantalla se conserva hasta completar Data y se busca IOSurfaceRoot antes de launchd. Reinicio solicitado; corrección de orden/tiempo y SpringBoard visible pendientes de foto física. [Último registro](docs/ufs-ipados-macos.md).

**C13 físico confirmado:** IOSurface encontrado tras Data, pantalla registrada/iniciada y dos clientes conectados. SpringBoard avanza al fallo **FBSDisplayMode cannot be configured as requested**, con una descripción compatible con escala cero. Se instala una prueba de **escala UI 1**, cambiando solo un argumento del menú y conservando exactamente el kernel C13 y los 2960×1848 físicos. Reinicio solicitado; prueba de modo e interfaz visible pendientes. [Estado actual](docs/ufs-ipados-macos.md).

**Escala 1 probada:** el informe confirma scale=1 y el mismo fallo de FBSDisplayMode; no es una solución. Estado actual y siguiente investigación (capturar el objeto de modo real, no repetir el cambio de escala) en [traspaso del 28 de octubre](docs/handoff-20261028-display-mode.md). Tablet comprobada en TWRP con UEFI v27. No hay interfaz dibujada confirmada.
