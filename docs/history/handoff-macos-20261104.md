# Prompt de relevo: continuar desde macOS en el mismo PC

Habla en español. Trabaja de forma autónoma sin pedir confirmaciones rutinarias, con verificaciones reales; no declares éxito por un CI verde, una ruta existente o un plan. Objetivo final: iPadOS 27 funcional en la Galaxy Tab S9 Ultra SM-X910 (prioridad táctil, WiFi, GPU, botones; luego resto y rendimiento para Geometry Dash). Frentes abiertos: Safari, WiFi e iPadOS 27. El propietario autoriza reemplazar iPadOS 17 cuando la prueba 27 esté preparada; eso no autoriza tocar Android, GPT, datos ni la raíz Ubuntu.

## 0. Entorno: macOS en otro disco, disco Windows SOLO LECTURA

Ahora trabajas en macOS, arrancado en este mismo PC (i7-10700K, 8 núcleos/16 hilos, 32 GB) desde otro disco. El disco de Windows (NTFS) se ve en macOS **solo en lectura**. **No intentes escribir en él** ni montarlo en escritura (ni ntfs-3g, ni otros controladores): las herramientas del proyecto calculan `ROOT` a partir de la ruta del script y escribirían allí.

1. Localiza el proyecto en el volumen de Windows: `ls /Volumes`, y después `/Volumes/<disco>/Users/agcar/Desktop/Aplicaciones/Custom Roms/GALAXY TAB S9 ULTRA/iPad OS`. Guárdalo como `RO`. Los volúmenes 27 de `F:\Codex\X910-iPadOS27` estarán en otro `/Volumes/<disco F>/Codex/X910-iPadOS27`; también son de solo lectura y se usan como entrada.
2. Crea un espacio de trabajo escribible en el disco de macOS, p. ej. `~/x910/iPad OS`, y copia **solo** lo necesario (`artifacts` ocupa 135 GB, no lo copies entero):
   - `tools/` (2,5 MB), `config/`, `docs/`, `experiments/`
   - `artifacts/uefi/SM-X910-UEFI-UFS-UniXNU-DEBUG-20261026-v27-keep-ufs-awake-boot.img`, `artifacts/uefi/SHA256SUMS`
   - `artifacts/gpu-userland-v8/` (paquete de confianza del propietario `3a6e583f…` y addon GPU `197a8a91…`, usados en cada despliegue)
   - `artifacts/xnu-ufs-root-gpu-v42/` (kernel y registro de despliegue instalados: `deploy-20261104T020016Z/record.json`) y `artifacts/xnu-macos/v42/`
   - `artifacts/flashes/`, `artifacts/wifi-inputs/`, `artifacts/ipados27-inputs/`
   - de `artifacts/.tmp/`: `v42-report.json`, `v41*.json`, `v41-wifi.txt`, `v39-safari-crashes.json`, `v40-safari-repeat1.json`, `safari-*.txt`, `v42.sh`, `v45.sh`, `v45-deploy.ps1`, `arm-smmu.h` y `systemos-dyld/` (caché dyld para el análisis Safari)
   - `sources/`: mejor clonar de nuevo los repos que necesites que copiar 461 MB
   Verifica por SHA-256 cada binario copiado frente al original (p. ej. UEFI `358e8a7224ad1c5fa9c20d796455c981a6ad22e8235cbbe3194a963f016d99ab`).
3. Repo CI: `git clone git@github.com:agcarbajo/UniXNU-q2q.git ~/x910/iPad\ OS/ci-worktree && git -C ... checkout x910-v6`. Commit esperado en HEAD: `b5c97e5` o posterior (`45c0ab1` = V45). Hace falta una clave SSH con acceso de push; `gh auth login` si falta. El repo es **público**: no subas nunca imágenes ni binarios de Apple ni credenciales WiFi.
4. Herramientas: Xcode 16.4 (el kernel actual de iOS 17 lo exige el CI: `/Applications/Xcode_16.4.app`) y Xcode 26.x (necesario para el kernel 27). Además `brew install llvm@18 llvm cmake ninja unifdef android-platform-tools python@3.12`, y `pip3 install capstone`. Comprueba `xcrun --sdk iphoneos --show-sdk-version` y `xcrun --find iig` con cada Xcode.
5. ADB: `adb devices` debe mostrar `<adb-serial> recovery`. En macOS no aplica el truco `MSYS_NO_PATHCONV` de Git Bash. Recovery anuncia erróneamente SM-X710; el modelo real va en el cmdline como `androidboot.em.model=SM-X910`. Cámara de observación: OBS Virtual Camera era de Windows; en macOS comprueba si hay cámara equivalente (`ffmpeg -f avfoundation -list_devices true -i ""`). Si no la hay, trabaja con los informes del disco.

## 1. Compilar localmente en lugar de GitHub Actions

El 4-nov GitHub no asignó runners macOS (arm64 ni Intel) durante más de una hora. Cuando se escribió este relevo, el run V45 [41870545958](https://github.com/agcarbajo/UniXNU-q2q/actions/runs/41870545958) (macos-15-intel, `b5c97e5`) estaba en curso. El vigilante de reintentos corría en Windows y ya no existe. Comprueba primero `gh run list -R agcarbajo/UniXNU-q2q -L 3`: si ese run terminó `success` con pasos reales, descarga el artefacto (`gh run download <id> -D artifacts/xnu-macos/v45`) y comprueba que `source-build-report.json` contiene `BUILT`.

Si no, compila en local. El workflow `.github/workflows/xnu-source.yml` ejecuta `python scripts/ci-source-kernel.py --work <dir> --jobs N` con `DEVELOPER_DIR=/Applications/Xcode_16.4.app/Contents/Developer` y `llvm@18` en el PATH. Ejecuta lo mismo en local con `--jobs 14` y un directorio de trabajo persistente (la caché de clones acelera las compilaciones siguientes). Después `python scripts/collect-ci-artifacts.py --work <dir>`. Revisa en el log si hay `patch failed` o `does not apply`. Estimación: 5-8 min por compilación, frente a los 12-20 min de GitHub más la cola. Documenta el tiempo real medido.

## 2. Ensamblado y despliegue (adaptar de WSL a macOS)

`artifacts/.tmp/v45.sh` (copia de `v42.sh`) se ejecutaba en WSL como root con un bind en `/mnt/x910-ipados`; `tools/build_ufs_root_candidate.sh` tiene esa ruta escrita a mano (línea 8). En macOS:
- O parametrizas la raíz (variable de entorno con valor por defecto igual al actual; no cambies el comportamiento en Linux)
- O ensamblas en una VM/contenedor Linux con el espacio de trabajo montado.
Antes de desplegar exige las tres auditorías `PASS` (HID, display, pila) y los hashes de kernel, ADT y trust cache.

Despliegue V45 sobre V42 (solo ESP, nunca boot, GPT ni Android):
```
python3 tools/update_ufs_root.py artifacts/xnu-ufs-root-gpu-v45 --previous artifacts/xnu-ufs-root-gpu-v42/deploy-20261104T020016Z/record.json --owner-trust artifacts/gpu-userland-v8/owner-trust.bundle --gpu-addon artifacts/gpu-userland-v8/x910.gpuaddon
X910_MENU=config/x910-ufs-root-v45-test.toml python3 tools/update_ufs_config.py 5c682f5f04654bd162ac55cb85ca2f5eaf6245eef5b6912832522e4d3d2b73dd
```
- Menú V45 SHA `18808b5d035012ad688bf0f5e80409924002d5fa8513d932970042b077ce5e0e` (V42 con `x910-test=6`, 1017 caracteres).
- Después de cambiar el menú, relee la ESP y pon `esp_config_readback_sha256` del nuevo `record.json` al hash leído. `run_x910_timed_boot.py` lo exige, y los registros heredan campos antiguos: corrige la procedencia.
- Ronda: `python3 -u tools/run_x910_timed_boot.py v45` (unos 350 s, vuelve sola a TWRP), y luego `python3 tools/scan_x910_report_file.py <ruta absoluta>/artifacts/.tmp/v45.json`.

## 3. Estado verificado al 4-nov

- Boot: UEFI v27 restaurada sin backup por orden del propietario. Preimagen Ubuntu `d94fd612…` registrada solo por hash, relectura `358e8a72…` verificada (`artifacts/flashes/sm-x910-20261104T150324Z/record.json`). ESP: kernel V42 `9d6a6e72…`, menú `5c682f5f…`. Batería 56 % cargando. Detén las rondas cerca del 15 %.
- Safari (V42): el kernel abre y lee `Info.plist` y `WBSPasswordWarningTopFraudTargets.plist` de SafariCore por ruta normal y por ruta Cryptex (`bplist00`). Los `open=-1` de directorios no son fallos: la sonda solo abre archivos regulares. `safari_safariCoreBundle` = `bundleForClass:(WBSCoreClass)`. NSData lanza la excepción porque la URL es nil, es decir, `URLForResource` falla dentro de MobileSafari. **V45 bit2** registra las syscalls con error de MobileSafari (con ruta) y las que tienen éxito si la ruta contiene SafariCore; se vuelcan al salir en las filas 1460+ (`/private/var/db/x910-sc-N.txt`). Busca ENOENT o EPERM (sandbox) en rutas del bundle o del Cryptex, y errores de enumeración de directorio.
- WiFi: V42 repite el resultado de V41: rango `10000000+3000000`, RDDM a 1000 ms, assert `0x185efc4:0x1a2a414 line#3264`. V45 mantiene el rango y vuelve a ofrecer TLV33=1 para aislar la variable. Compara contra V40 (assert `line#12629`, escaneo de 41 canales) y V41/V42. No reutilices el banco SMMU de bypass del táctil/UFS.
- CI: V43/V44 fallaban porque el include PAC iba después del ancla `#include "X910UserFault.inc"` de la que depende el parche userland. Está corregido en `45c0ab1`. El workflow acepta la entrada `runner`.
- PAC (puerta del 27): ronda con el mismo kernel V45 y el menú `config/x910-ufs-root-v45-pac.toml` (`x910-test=7`, SHA `3a7795d9…`). Fila 1500. Pasa si en las 8 CPU `key_pairs=0x1f`, `ia_changed=ia_restored=0xff`, `ga_nonzero=0xff` y `traps=0`. Que la CPU anuncie PAC no basta; EL0 queda pendiente.
- iPadOS 27: plan en `docs/ipados27-x910-plan.md` (F0-F5). Upstream sheng-bai805 arrancó 24A446 en hardware. Bloqueos: PAC sin calificar todavía; el cargador X910 rechaza arm64e (`cpusubtype==0`, `artifacts/darwinboot-ufs-dma/DarwinBoot.c:129-131`); el kernel 27 requiere Xcode 26 (ahora disponible en macOS); faltan el retorno TWRP, los fixes UFS del X910 sobre ShengUfs, el táctil GT9916 y la batería. Raíz 27 en una zona nueva de `ipadosroot` sin pisar la 17. Nunca `fastboot flash userdata`. Entradas: `artifacts/ipados27-inputs` y los volúmenes en el disco F (SHA OS `8a12cdad…`, SystemOS `d5b4873d…`).

## 4. Invariantes

Lee la memoria del proyecto si está accesible (en Windows estaba en `C:\Users\agcar\.claude\projects\C--Users-agcar-Desktop-Aplicaciones-Custom-Roms-GALAXY-TAB-S9-ULTRA-iPad-OS\memory\`; en macOS el directorio del proyecto será otro: copia esos `.md` a la memoria nueva). Lee también `docs/ufs-ipados-macos.md` (final), `docs/handoff-tres-frentes-20261104.md` y este documento.
- No modifiques binarios Apple ni desactives su validación o sus asserts.
- No regeneres el parche userland con el generador antiguo: edita el `.inc` y sincroniza su copia embebida en `ci/x910-userland-probe.patch` comparando contra HEAD.
- Valida cada parche aplicándolo y revirtiéndolo sobre la fuente real, no solo con `--numstat`.
- Escribe en la tablet únicamente con las herramientas verificadas del proyecto.
- Documenta cada versión y resultado en `docs/` del espacio de trabajo de macOS. Al volver a Windows, esos cambios tendrán que copiarse de vuelta: deja una lista de archivos modificados en `docs/macos-sync.txt`.
