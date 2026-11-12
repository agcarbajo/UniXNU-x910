# Continuación X910: FBSDisplayMode después del registro gráfico

Continúa el port real de iPadOS 17.7.11 / 21H461 (iPad7,1, j120ap) a Samsung Galaxy Tab S9 Ultra SM-X910. Objetivo inmediato del propietario: ver SpringBoard original, aunque todavía no funcione el táctil. No crear una simulación de interfaz. Escribir al propietario en español. Lee README.md y el final de docs/ufs-ipados-macos.md, especialmente C13 y la prueba de escala 1.

## Entorno y permisos vigentes

- Workspace Windows: `C:\Users\agcar\Desktop\Aplicaciones\Custom Roms\GALAXY TAB S9 ULTRA\iPad OS`. El directorio raíz no es Git; el repositorio de compilación está en `ci-worktree`.
- Tablet comprobada en TWRP 3.7.1_12-0, ADB local **<adb-serial>**. `adb devices -l` muestra erróneamente model SM_X710; los scripts verifican `androidboot.em.model=SM-X910` en cmdline y bootloader **X910XXS5CYG1**. Seleccionar siempre el serial.
- Boot **UEFI v27**, SHA256 **358e8a7224ad1c5fa9c20d796455c981a6ad22e8235cbbe3194a963f016d99ab**, comprobado al preparar este traspaso. El propietario había usado boot Ubuntu y autorizó reinstalar v27 **sin backup**; ya está hecho y documentado. Ahora no hace falta volver a escribir boot.
- Autorizado en esta sesión: actualizar candidatos en la ESP y reiniciar, conservando preimágenes/hashes. No tocar Android userdata (sda34), Ubuntu root (sda35), GPT o Data persistente. ESP sda36; ipadosroot sda37. Las verificaciones de los desplegadores no deben omitirse.
- WSL Ubuntu, Python `/home/agcar/.local/bin/python3.12`, LLVM22 y QEMU/gdb-multiarch. Usar TMPDIR en `artifacts/.tmp` del volumen Windows. El bind `/mnt/x910-ipados` puede desaparecer al detenerse WSL: restablecerlo desde la carpeta real antes de los scripts que lo requieren, en la misma sesión WSL que ejecute la preparación.

## Estado instalado exacto

- Kernel **C13**, SHA256 **975dc6ffbd0d8b1e744b6ef24b6e85fc678e8528ef3e233330cf7721d3382fcd**, local `artifacts/xnu-ufs-root-c13/kernel.macho`.
- Registro que debe usarse como `--previous` en el próximo reemplazo: **artifacts/xnu-ufs-root-c13-scale1/record.json**. La última operación fue exclusivamente de menú, sin sustituir el kernel.
- Menú instalado SHA256 **cfacfd9b05ec52f90fdb1c44788967d372b3c105150c04f73292ad848f66f5d5**; `config/x910-ufs-root.toml`. Primera entrada: **offline-legacy-unit-scale=1**. La copia de escala 2 está en `config/x910-ufs-root-before-scale1.toml`.
- ADT **ded2a31dbf6d2c9227ef8954f805bbc764cdfb0c103a958f255d913ace5d87d6**, ventana XNU de 6 GiB.
- Trust cache static+system original **7416ca4f8377146626bb284e2133c76bee6cb4e3ee0af5d648b186235a7323a7**.
- Semilla Data sparse de 16 GiB **f0c7c3809196078d3248dbd7ffd2c8a9b3f9f9564d185d06cff3e72e9270702e**; UUID **B3A302CD-24A9-4E93-9F5F-51E9056E2490**. Preservar Data existente, no regenerarlo ni reiniciar Setup para probar el modo.
- OS UFS y unión SystemOS montan, Data lectura/escritura funciona, launchd y SpringBoard originales ejecutan. watchdogd se omite temporalmente mediante la política Data ya documentada; no hay watchdog hardware implementado. Restaurarlo requiere explícitamente `sheng-disable-watchdogd=0`; quitar el argumento no borra el override persistido.
- Pilas de hilo de **64 KiB** mediante `ci/x910-kernel-stack.patch`; guardas preservadas. C10 desbordaba con 16 KiB; desde C11 se vuelve a alcanzar SpringBoard sin ese fallo en las pruebas recibidas.

## Lo que ya funciona físicamente y el bloqueo actual

C12 mostró que IOSurface cargaba pero su raíz no aparecía en una espera de 5 s. NativeRamBlock e IOSurface comparten IOResources/IOBSD; el primero calcula el hash de 16 GiB durante start. C13 conserva el objeto de pantalla y completa el arranque **después de montar Data y antes de launchd**, mediante `x910_display_after_data` en load_init_program. Busca la clase original **IOSurfaceRoot**, con espera acotada de 30 s. Esta combinación corrigió el bloqueo en hardware.

La última foto, **artifacts/native-ram-block-diagnostic/c13-scale1-hardware.png**, confirma:

- family_load=0, stage=10, meta=0, init=1, probe=1, start=1, reg=1, parent=1, released=0.
- IOSurface status=0, found=1, DT=1, scale_status=0, PM=4/0, deferred=1, afterData=1, wait_ms=0.
- GOP físico **0xb8000000, 2960×1848, stride=11840, 32 bpp, display=1, rotate=0**, **scale=1**; dos clientes con status=0, **copies=0**.
- SpringBoard[26] termina por BRK: rv=5, namespace=2, code=5. x0str leído correctamente: **FBSDisplayMode cannot be configured as requested**, descripción **infxinf… (2960x1848/0) 60Hz sRGB SDR**.
- PC **0x1b8318744**, cache slide **0x18f48000**, PC sin slide **0x19f3d0744**.

La prueba previa con escala 2 dio el mismo fallo. **Cambiar el argumento de 2 a 1 sí cambia la escala publicada, pero NO soluciona FBSDisplayMode. No repetir esa prueba como si estuviera pendiente.** No hay todavía interfaz dibujada, píxeles presentados, GPU Adreno activa ni táctil implementado.

## Siguiente investigación concreta

1. Contrastar la validación original y capturar los **80 bytes del objeto FBSDisplayMode señalado por x19** mientras la tarea de SpringBoard sigue siendo la actual. La captura existente guarda x0..x28; `X910UserFault.inc` imprime solo parte. Ampliar de forma acotada con copyin comprobado antes del teardown, nunca dereferenciar directamente memoria de usuario ni modificar registros/retornos. Conservar errores de lectura como evidencia.
2. Referencias útiles: `sources/UniXNU/scripts/check-original-mode-validation.py`, `check-original-display-mode.py`, `prepare-original-display-mode-observer.py`. Describen el inicializador original en **0x19f3d0500**, 584 bytes, SHA256 **ca4857e6617670f2369a0a6eb68be09e29135ce5dfda19ac1ea829229f0cc0ec**, BRK en +580 y retorno normal en +476. La referencia histórica halló preferredScale=0 y scaleOverride=0; **todavía no se han medido esos campos en esta Samsung**.
3. La referencia interpreta el objeto como `<4Q2d3QB>` más padding hasta 80 bytes: isa, width, height, preferredScale, scaleOverride, refreshRate, gamut, hdr, rotation, virtual. Verificar el ABI y los bytes originales antes de asumirlo para una nueva captura. Investigar de dónde sale preferredScale y por qué no recoge la política de escala publicada. El texto infxinf sugiere división por escala cero, pero no sustituye leer el objeto.
4. Revisar el papel de las consultas originales a `main-screen-scale`/MobileGestalt y los metadatos reales de pantalla/producto. No inventar identidad Apple ni capacidades de panel para silenciar la validación. `check-display-environment-diagnostic.py` de sheng solo prueba respuestas/defaults en su proceso propio, **no acredita las respuestas de SpringBoard**.
5. Mantener intactos los ejecutables Apple y su validación. Implementar la información/backend que falte en código propio o metadatos justificados; no saltar el assert/BRK ni forzar el valor de retorno del validador. Las pruebas históricas de sheng dependen de build products no presentes aquí: adaptarlas, no declarar que se han ejecutado ni importar su acreditación de hardware.

## Construcción y despliegue

CI público **agcarbajo/UniXNU-q2q**, rama **sheng-security-trustcache**, HEAD local/remoto **912a717**. Último run correcto **40746003122**, artefacto local **artifacts/xnu-macos/ufs-rootC13/q2q-xnu-source-49**. No hay una nueva compilación pendiente. `ci-worktree` contiene las modificaciones fuente reales; no subir IPSW, binarios/cache Apple, SDK propietario ni `artifacts/ipados-root/owner-keys/owner.pem`. El token gh no tiene scope workflow: cambiar comportamiento en `ci/`/scripts existentes, no editar workflows.

Flujo existente: commit/push cambios revisados; `gh workflow run "q2q source XNU" -R agcarbajo/UniXNU-q2q --ref sheng-security-trustcache`; descargar el run. Preparar en WSL con **X910_DISPLAY=1** y **ADT_ARGS='--memory 0x180000000 --root-uuid 04769D26-2CA0-4825-B443-E2E5F88300F2 --packed-data'**, usando **tools/build_ufs_root_candidate.sh ARTIFACT RUN OUT**. El script usa `/mnt/x910-ipados`.

Validaciones disponibles: `tools/audit_x910_display_candidate.py OUT --ci-artifact ARTIFACT --after-data`, `tools/audit_x910_stack_candidate.py OUT`, `tools/test_x910_display_qemu.py OUT --stack-size 0x10000 --display-observer`. Este último solo verifica registro en la ruta QEMU de restauración, **no el montaje Data/UFS aplazado, SpringBoard ni presentación real**. Los originales Apple y políticas se comprueban durante la preparación.

Despliegue con **tools/update_ufs_root.py OUT --previous artifacts/xnu-ufs-root-c13-scale1/record.json**; solo reemplaza los archivos que cambien, verifica preimágenes y relectura. Si cambia el menú, **tools/update_ufs_config.py** requiere el hash instalado **cfacfd9b…**. Actualizar procedencia/expectativa en el registro nuevo para no heredar CI viejo ni observaciones físicas anteriores. Solo después de comprobaciones correctas, reiniciar por ADB y pedir primera entrada/foto del siguiente resultado. El comando reboot suele devolver 1 al cerrarse el transporte: registrar solicitud y desconexión, no afirmar arranque visual confirmado.

Escribir cada resultado nuevo al final de docs/ufs-ipados-macos.md. No tratar el informe intencional, un registro de servicio o QEMU como una interfaz real funcionando.
