# Prompt de relevo: Safari, WiFi e iPadOS 27

Habla en español. Continúa trabajando de forma autónoma en los tres frentes hasta obtener resultados reales verificados. No pidas confirmaciones rutinarias. Trabaja en paralelo durante compilaciones y rondas de hardware. No declares éxito por un CI verde, una ruta existente o un plan. El objetivo final es iPadOS 27 funcional en la Galaxy Tab S9 Ultra SM-X910, con el mejor soporte posible: primero táctil, WiFi, GPU y botones; después lo demás y rendimiento para juegos como Geometry Dash.

Directorio de trabajo:
`C:\Users\agcar\Desktop\Aplicaciones\Custom Roms\GALAXY TAB S9 ULTRA\iPad OS`

## Primera acción: restaurar UEFI en boot, SIN backup del boot actual

Instrucción expresa y más reciente del propietario: la tablet está conectada por USB en TWRP. El propietario cambió `boot` para usar Ubuntu. **Vuelve a flashear la UEFI conocida en `boot`. No hagas backup del boot actual de Ubuntu.** Esta exención de backup está autorizada; no vuelvas a pedirla. Registrar su hash no es hacer una copia de la partición.

Imagen local verificada al preparar este relevo:
`artifacts/uefi/SM-X910-UEFI-UFS-UniXNU-DEBUG-20261026-v27-keep-ufs-awake-boot.img`

SHA-256 completo:
`358e8a7224ad1c5fa9c20d796455c981a6ad22e8235cbbe3194a963f016d99ab`

Usa `tools/flash_from_twrp.py`, que YA implementa `register-without-backup`, valida identidad/tamaño, verifica la preimagen por hash, prepara la imagen en RAM y relee el boot completo después de escribir. **Su valor por defecto es v26: debes seleccionar explícitamente v27 mediante las variables siguientes.** Ejecuta en PowerShell desde el directorio de trabajo:

```powershell
$env:X910_FLASH_SOURCE = (Resolve-Path -LiteralPath 'artifacts/uefi/SM-X910-UEFI-UFS-UniXNU-DEBUG-20261026-v27-keep-ufs-awake-boot.img').Path
$env:X910_FLASH_SHA = '358e8a7224ad1c5fa9c20d796455c981a6ad22e8235cbbe3194a963f016d99ab'
$registration = python tools/flash_from_twrp.py register-without-backup --serial <adb-serial> | ConvertFrom-Json
if ($LASTEXITCODE -ne 0 -or -not $registration.record) { throw 'No se pudo registrar la preimagen sin backup' }
python tools/flash_from_twrp.py flash --serial <adb-serial> --record $registration.record
if ($LASTEXITCODE -ne 0) { throw 'Flasheo o relectura fallidos; no reiniciar' }
```

Lee primero el script. No uses acciones `backup` ni `register-existing-backup`, ni reutilices un registro viejo: el boot actual cambió. Comprueba relectura SHA-256 y estado final `flashed; full readback verified; left in TWRP`. Escribe únicamente boot con esta herramienta. No reinicies hasta verificar también qué kernel y menú hay en la ESP.

Serie ADB: `<adb-serial>`. Recovery suele anunciar erróneamente SM-X710; el identificador real en cmdline es `androidboot.em.model=SM-X910`. El script espera firmware `X910XXS5CYG1` y boot de100663296bytes. Si alguna comprobación real cambia, diagnostica; no elimines las protecciones para forzar el flasheo.

## Invariantes y herramientas

- Conserva Android, GPT, raíz Ubuntu y datos del propietario. La autorización para reemplazar iPadOS17 cuando esté lista una prueba27 no autoriza destruir esas otras instalaciones.
- No modifiques binarios Apple ni desactives su validación o sus asserts. No guardes credenciales WiFi en el repo ni en archivos. No publiques imágenes Apple: el repositorio GitHub es público.
- Lee `docs/ufs-ipados-macos.md`, `docs/ipados27-progress.md`, `docs/geometry-dash-support.md` y el relevo anterior `docs/handoff-safari-wifi.md`. Sus apartados antiguos pueden estar desactualizados: consulta los resultados añadidos al final, artefactos y estado real.
- Lee la memoria en `C:\Users\agcar\.claude\projects\C--Users-agcar-Desktop-Aplicaciones-Custom-Roms-GALAXY-TAB-S9-ULTRA-iPad-OS\memory\`, especialmente autónomo/GPU/táctil.
- Checkout activo17: `ci-worktree`, repo `agcarbajo/UniXNU-q2q`, rama `x910-v6`. Último commit local observado: `7029f625fc885113708d1e3c9d2c8aa90fa23997`. `artifacts-metal/` sin seguimiento era preexistente; no lo borres.
- Kernel último instalado: **V42**, hash `9d6a6e724d4d92163f76be74a932acd3e46c56c866c519a73b654a671f8aac31`; menú `5c682f5f04654bd162ac55cb85ca2f5eaf6245eef5b6912832522e4d3d2b73dd`. Revalida: el propietario ha intervenido después.
- V42 volvió a TWRP en355,7s, recovery6,43s,84% cargando. Log `artifacts/.tmp/v42-boot.log`. **Falta recoger su informe**: `python tools/scan_x910_report_file.py <ruta-absoluta-de-salida.json>`. El escáner es de solo lectura de bloques; incluye arranques anteriores y puede perder informes partidos entre páginas no contiguas.
- Desplegar candidatos: `tools/update_ufs_root.py --previous <record.json>`; menús: `tools/update_ufs_config.py <hash-del-menú-instalado>`. No escribas bloques a mano. `record.json` hereda campos históricos: corrige procedencia y no atribuyas observaciones antiguas a kernels nuevos.
- Arranque de prueba: `python -u tools/run_x910_timed_boot.py vNN`. Para repetir conservando resultados: `--label nombre-unico`. Verifica kernel/menú/modelo/batería y retorno. Entrada `ipados-metal`, `x910-return-twrp=300`; el ciclo completo tarda unos350s. Límite de argumentos1017caracteres.
- Los scripts `artifacts/.tmp/v40.sh`, `v41.sh`, `v42.sh` muestran ensamblado WSL y auditorías. Monta el bind WSL y trabaja en la misma llamada. No uses ciegamente `tools/x910-round.sh`: consulta el run/commit exacto y comprueba `BUILT`, auditorías y hashes antes del despliegue.
- No regeneres el parche userland con el generador antiguo: pierde ediciones manuales. El `.inc` debe coincidir con el contenido compilado dentro de `ci/x910-userland-probe.patch`.
- La cámara virtual OBS está activa. Observa DIRECTAMENTE, sin abrir ni manejar OBS: `ffmpeg -hide_banner -loglevel error -rtbufsize 64M -f dshow -i 'video=OBS Virtual Camera' -frames:v 1 -update 1 -y artifacts/.tmp/tablet-camera.jpg`, luego visualiza el archivo. Para abrir apps primero hay que desbloquear deslizando desde abajo.

## Safari: estado y próximo paso

V37 corrigió las rutas canónicas Cryptex mediante scaffold Data y bindfs de solo lectura. Ambas rutas y recursos de muestra resuelven, pero Safari **sigue abortando**. V39 automatizó desbloqueo y toque Safari con `x910-test=2`; resultados reales: swipe210s, toque216,6s, MobileSafari ejecutado216,8s, SIGABRT218s. `ui=4` significa secuencia completada; `ui=9` cancelación por contacto físico. Una cancelación no demuestra un cierre nuevo.

V40 añadió captura del hilo actual al salir sin breakpoint. Primera ronda cancelada; repetición válida en `artifacts/.tmp/v40-safari-repeat1.json`: MobileSafari[268], SIGABRT218s, registros y3frames. `image0` apunta a un plugin cargado y NO demuestra causalidad del plugin.

IPS recuperadas: `artifacts/.tmp/v39-safari-crashes.json`,20cabeceras con fragmentos de varios arranques. Traza `NSData initWithContentsOfURL:...` -> bloque `WBSRemotelyUpdatableDataController` -> `_loadBuiltInSnapshotIfNeeded`. **La clase pertenece a SafariCore.framework, no SafariShared.**

Análisis estático: `tools/safari/cache_reader.py`, `inspect_resources.py`, caché original en `artifacts/.tmp/systemos-dyld/System/Library/Caches/com.apple.dyld`. `artifacts/.tmp/safari-resource-callers.txt` y `safari-password-url.txt`: una ruta llama a `safari_safariCoreBundle` y busca `WBSPasswordWarningTopFraudTargets.plist` con `URLForResource:withExtension:`. Este archivo y el Info.plist existen en SystemOS. Falta demostrar cuál es el recurso de la instancia que falla y por qué devuelve URL nil.

**V42 contiene la comprobación pendiente decisiva:** abre y lee16bytes de Info.plist y la lista de SafariCore, por ruta normal y canónica; registra errores/residuo/cabecera en1400+, montajes1450. Recoge y analiza ese informe primero. Existencia sin lectura/bundle correctos no prueba resolución del problema. No fuerces retornos de NSData ni ignores asserts.

## WiFi: estado y próximo experimento

Fuentes `ci-worktree/ci/wifi`, Ath12kWifi pin `f6bf561`. Firmware Samsung local `artifacts/wifi-inputs`, sin join.txt. PCIe Gen2x2/MHI/QRTR/QMI funcionan; versiones anteriores registran101canales e inician escaneo41canales, después RDDM a1,4s. Assert inicial `cmnos_thread_patch.c:1239:0x8 ...0x17943f0:0x1915930 line#12629`. Los fallos RESET92s/READY182s son recuperación posterior, no causa primaria.

FSR=`0x400` es FORMAT, **no FAULT** según las definiciones Linux (`artifacts/.tmp/arm-smmu.h`). FAR/FSYNR sin bits de fallo no son una dirección de fallo vigente. Las714páginas cero de `ddr_check` tampoco prueban un problema: esa comprobación presupone offsets de una imagen de firmware y CNSS Samsung llama a tipo1 remote heap. No copies amss allí sin justificar el protocolo.

V41 (`eb866e7`, CI41754592772 success) anuncia rango DDR real `0x10000000+0x3000000` mediante TLV1f con descriptor start/size u64; desactiva TLV33 si PHY no declara soporte. **Resultado negativo:** RDDM antes,1000ms, assert nuevo `0x185efc4:0x1a2a414 line#3264`. Logs `artifacts/.tmp/v41.json`, `v41-wifi.txt`. Cambió dos variables; hay que aislar.

`ci/wifi/x910-hostcap.py` implementa la transformación. Referencia CNSS Samsung aislada: `experiments/wifi-fix/samsung-modules`, commit a1fdd086; anuncia rango IOVA con SMMUS1 y su esquema no define TLV33. El módulo Linux tenía descriptor anidado DDR ausente: se añadió.

V44 (`7029f62`, CI41757799219) conserva rango y vuelve a ofrecer TLV33=1 para aislar el cambio, **pero no compiló** por el parche PAC heredado, no por un resultado WiFi. Conserva bancos SMMU propios: nunca reutilices el banco de bypass del táctil/UFS.

## iPadOS27: estado y bloqueo de compilación actual

Autorización vigente: cuando esté preparada una prueba27 puedes reemplazar iPadOS17, sin pedir otra confirmación. Mantén las demás instalaciones/datos. Perfil objetivo iPad Pro13: iPad17,3/j820ap,27.0.1 build24A446. Checkout aislado `sources/UniXNU-ipados27` (HEAD observado82b847c), arquitectura arm64e, kernelcache MH_FILESET.

Inputs pequeños en `artifacts/ipados27-inputs/ipsw/24A446`; kernelcache SHA `38e6d9fa5f789b8228f4617ef4c6d2a3fd8ab564abdc9b62920f1db53fc1780a` verificado. Volúmenes AEA y extraídos en `F:\Codex\X910-iPadOS27\ipsw\24A446`. Root verificó los `.dmg` completos contra pins upstream:
- OS `043-68950-668.dmg`,9613344768bytes, SHA `8a12cdad43f8f0d33dadcf01a800a560222baf40c05f71374c460ba57ba3a739`.
- SystemOS `043-69086-713.dmg`,6016729088bytes, SHA `d5b4873d35c85f96eaafaa31c59602b485afe33b5067eff1af67ba31204cdb4a`.
Evidencia `artifacts/ipados27-inputs/plain-volume-verification.json`. Ya están extraídos aunque algunos párrafos antiguos aún lo llamen pendiente. Herramientas `tools/ipados27/fetch_inputs.py`, `fetch_volumes.py`; se descargó ipsw Go Windows para AEA en el trabajo anterior. No hace falta volver a bajar16GB.

PAC aún no probado en hardware. `tools/ipados27/make_pac_probe.py` e `integrate_pac_probe.py`, salidas `artifacts/ipados27-pac`, integración en V43 (`ced396f`, CI41757696800). Usa bit0 de x910-test, no cambia valores de claves; distingue EL1 de EL0 pendiente, recupera solo traps en PCs de la sonda. **V43 y V44 fallaron en CI:** `patch failed: osfmk/arm64/sleh.c:2405`, `patch does not apply`. Repara aplicación/reversión del parche PAC o sepáralo temporalmente del experimento WiFi. No despliegues V43/V44 ni los consideres BUILT. `git apply --numstat` solo valida sintaxis, no prueba que aplique a la cadena real.

Todavía no existe un candidato X91027 cualificado/instalado: faltan integración de perfil/controladores/ABI y arranque. Prioriza táctil, WiFi, GPU y botones. Para la vista Cryptex27 consulta el parche upstream `patches/xnu-12377/zzyb-native-cryptex-os-view.patch`, que enlaza System y usr por separado sin unión.

Juego objetivo del propietario: `C:\Users\agcar\Downloads\IPAs\Geometry_Dash_2.208_r7r5rxaj.ipa`. Inspección en `artifacts/game-support/geometry-dash-inspection.json`, herramientas `tools/game-support`, sonda propia `experiments/game-support/gles_probe.mm`. Usa EAGL/OpenGL ES2 y extensiones, no Metal directo; Metal del compositor no basta. No está instalado ni validado; sonda escrita pero sin build/hardware demostrado. Mantén IPA original intacta y no eludas DRM.

Los subagentes alcanzaron límites de uso; no supongas que siguen trabajando. Revisa archivos y procesos actuales antes de duplicar tareas. Documenta cada hallazgo y versión en los docs correspondientes y conserva el objetivo completo hasta verificar Safari, WiFi y el progreso real del port27.
