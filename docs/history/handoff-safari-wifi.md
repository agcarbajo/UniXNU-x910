# Prompt de relevo: Safari + WiFi (X910 / iPadOS 17.7.11)

Copia todo lo que hay debajo de la línea en una sesión nueva de Claude Code abierta en
`C:\Users\agcar\Desktop\Aplicaciones\Custom Roms\GALAXY TAB S9 ULTRA\iPad OS`.

---

Habla en español. Vas a seguir de forma autónoma el port de iPadOS 17.7.11 con SpringBoard original a una Galaxy Tab S9
Ultra (SM-X910). Kernel XNU compilado por CI, arranque por UFS. La tablet está conectada al PC por USB y ahora mismo está
en TWRP (`adb` en modo recovery). No pidas confirmación al dueño, ejecuta, verifica con relectura e informa. Solo le
pides algo cuando haga falta tocar la tablet (abrir Safari, conectar el WiFi desde Ajustes). El dueño se conecta él
mismo al WiFi: no guardes nunca credenciales de WiFi en el repo ni en ningún fichero.

## Reglas que no se negocian
- Los binarios de Apple y su validación quedan intactos: nada de saltarse asserts ni de forzar retornos.
- Hay que conservar Data, Android, la raíz de Ubuntu y la GPT. Usa solo los desplegadores verificados
  (`tools/update_ufs_root.py`, que relee lo instalado) y no escribas bloques a mano fuera de lo que ya hacen las herramientas.
- Documenta cada hallazgo y cada versión en `docs/ufs-ipados-macos.md`. La documentación llega hasta V23, así que falta
  todo lo del WiFi y Safari (V24–V35).
- Lee antes la memoria del proyecto en
  `C:\Users\agcar\.claude\projects\C--Users-agcar-Desktop-Aplicaciones-Custom-Roms-GALAXY-TAB-S9-ULTRA-iPad-OS\memory\`
  (sobre todo `x910-autonomous-loop.md`, `x910-gpu-lessons.md` y `x910-touch-lessons.md`).

## Cómo funciona el ciclo autónomo
- Fuente del kernel: el checkout `ci-worktree/` (repo `agcarbajo/UniXNU-q2q`, rama `x910-v6`). Haz commit, push y lanza:
  `gh workflow run "q2q source XNU" -R agcarbajo/UniXNU-q2q --ref x910-v6`. Espera a que aparezca un run nuevo antes de
  seguir. El primer "linker failed" del log es normal y se tolera. Si el runner cancela el run, relánzalo.
- `bash tools/x910-round.sh NOMBRE ANTERIOR [noboot]`: espera al CI, descarga el artefacto en
  `artifacts/xnu-macos/NOMBRE`, construye el candidato con WSL (a partir de la plantilla `artifacts/.tmp/v9.sh`), lo
  instala con `update_ufs_root.py --previous` sobre ANTERIOR y relee el sha de la ESP. Sin `noboot`, además reinicia,
  espera a que la tablet vuelva sola a TWRP y lee el informe con `tools/scan_x910_report_file.py`.
  Usa nombres de versión correlativos. La última instalada es **v35** (sha del kernel `b4999ed6dd818fad`), así que la
  siguiente es `bash tools/x910-round.sh v36 v35`.
- La vuelta a TWRP es automática por misc/BCB: `x910-return-twrp=300` reinicia tras 300 s. Los modos 301/302/303 son de
  pruebas de panic y apagado.
- Menú de la ESP (`config/x910-ufs-root.toml`):
  - Entrada 1 `ipados-normal`: uso normal, `sheng-wifi=5`, sin retorno automático. Es la que usa el dueño.
  - Entrada 2 `ipados-metal`: rondas autónomas, con `x910-return-twrp=300 sheng-wifi=5`.
  - Entrada 3: V4 estable.

  Los args del kernel tienen un límite de ~1017 caracteres.
- El informe se lee desde la página de Data. Filas GPU*: GPUB es la batería, GPUU el watchdog, GPUI el estado PCIe/MHI
  del WiFi y GPUJ el log del módulo WiFi. Las rondas de salida de procesos (Safari/WebKit) van en 930–933 y las
  rondas 1300–1304 deberían volcar el log del WiFi (`x910-wifi-N.txt`).
  `tools/scan_x910_crash_reports.py SALIDA.json MobileSafari` busca .ips de ReportCrash en Data. La última vez no
  encontró ninguno.
- Las sondas de salida se escriben en `ci-worktree/ci/X910UIExitProbe.inc`, pero lo que se compila es
  `ci/x910-userland-probe.patch`. No regeneres ese patch con `tools/generate_x910_userland_probe_patch.py`, porque pierde
  ediciones hechas a mano: empalma el `.inc` en el patch a mano.
- Trampa: en heredocs del tool Bash, el `"\n"` dentro de strings de Python/C se convierte en un salto de línea real. Para
  strings C con `\n`, usa el tool Edit.

## Frente 1: Safari se cierra al abrirlo (SIGABRT)
Causa encontrada:
- `+[NSData dataWithContentsOfURL:]` recibe nil en
  `WBSRemotelyUpdatableDataController _loadBuiltInSnapshotIfNeeded`: el recurso de la lista integrada de SafariShared no
  se encuentra.
- En el volumen OS, `System/Library/PrivateFrameworks/SafariShared.framework` es un symlink de 85 B a
  `/private/preboot/Cryptexes/OS/System/Library/PrivateFrameworks/SafariShared.framework`, y `System/Cryptexes/OS` es otro
  symlink de 35 B.
- Nuestro arranque monta el cryptex SystemOS en unión (MNT_UNION) sobre `/`. Lo hace
  `sources/UniXNU/patches/xnu/offline-owner-systemos-mount.patch` con `XNU_OWNER_UNION_SYSTEMOS`. Sin la unión, el
  mountpoint sería `/private/preboot` con `DYLD_SHARED_CACHE_DIR=/private/preboot/System/Library/Caches/com.apple.dyld`.
- Resultado: `/private/preboot/Cryptexes/OS/...` no existe y todo lo que resuelve recursos del cryptex por esos symlinks
  falla. Seguramente también afecta a WebKit.

Pasos:
1. Haz primero una ronda de diagnóstico (entrada 2, sin tocar la tablet). En userland, registra en el informe qué resuelve
   `realpath`/`stat` de `/private/preboot/Cryptexes/OS`, de `/System/Cryptexes/OS` y de la ruta completa de
   `SafariShared.framework/.../Resources`. Saca también la lista de montajes con sus flags.
2. Arreglo: haz que `/private/preboot/Cryptexes/OS` muestre el contenido de SystemOS. Por ejemplo, con un montaje o bind
   de solo lectura adicional, hecho en el arranque en el mismo camino que ya monta la gpu-addon/bindfs (ver
   `ci-worktree/ci/x910-native-ufs-return.py`, que ya tiene `x910_unmount_boot_overlays`). Mantén la unión sobre `/`: el
   SpringBoard actual depende de ella. No toques los binarios de Apple.
3. Comprueba en otra ronda que la ruta resuelve. Después instala con noboot y pide al dueño que abra Safari desde la
   opción 1. Lee las rondas 930–933 y busca .ips.

## Frente 2: WiFi (en Ajustes no aparece ninguna red / no funciona)
Estado:
- Enlace PCIe Gen2x2 levantado, endpoint `17cb:1107` leído, firmware de Samsung (`kiwi`, contenedor WFW1 en la ESP,
  `EFI/UniXNU/X910/wifi-fw.wfw`) cargado (mhi=21).
- `en0` se adjunta a los ~260 s y llegan peticiones de wifid.
- Pero el log del módulo muestra "POWER ON RESET" a 1,7 s y, a ~92 s,
  "Exiting with PM state: DISABLE, MHI state: RESET" / "qmi wifi fw del server". Ojo: las filas GPUJ pueden mezclar
  arranques distintos.
- El hilo del informe deja de escribir tras la ronda 2 (~156–216 s), por eso nunca se escribieron las páginas de WiFi
  1300+.

Código: `ci-worktree/ci/wifi/` (WifiProbe, WifiNet, MhiBoot, QcomRpmh, ath12k adaptado de sheng `Ath12kWifi` f6bf561),
`ci-worktree/ci/x910-native-ufs-wifi-window.py` (ventana SMMU con banco de contexto propio: no reutilices el banco de
bypass compartido, que rompe el táctil, ya pasó en V31) y `ci-worktree/ci/X910LegacyDisplayProbe.cpp` (filas GPUI/GPUJ).

Pasos:
1. Arregla que las rondas del informe sigan después de la 2. Mira por qué se para el hilo: bloqueo, espera o watchdog.
   Así se escriben las rondas 1300+ con el log completo del módulo y se ven con tiempos fiables.
2. Con el log completo, averigua quién dispara el DISABLE/RESET a ~92 s: un timeout de QMI/MHI, el PM del driver o un
   watchdog. Corrígelo hasta que el firmware siga vivo y wifid pueda escanear.
3. Cuando en el informe salga que el escaneo devuelve redes, instala con noboot y pide al dueño que se conecte desde
   Ajustes con la opción 1.

## Después
Lo siguiente es rendimiento (para Geometry Dash hace falta OpenGL ES sobre Metal, tipo MetalANGLE). Sigue abierto un
panic de vnode al apagar, que no se ha podido concluir. No empieces con esto hasta que Safari y el WiFi estén resueltos o
bloqueados con un diagnóstico claro.
