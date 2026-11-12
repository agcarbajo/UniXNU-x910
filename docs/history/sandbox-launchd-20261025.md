# Sandbox original y saludo de launchd

## Resultado anterior en la tablet

Foto codex-clipboard-b9c8b360-3e3d-4856-9b5a-84da1ba1f8ac.png: el cargador corregido ya entra en el kernel y alcanza el fallo _container_init(): sandbox_get_container_expected(), namespace 7/subcode 1. Coincide con QEMU. Se conserva el kernel anterior exacto en artifacts/xnu-apfs-aes-restore-tc/kernel.macho.

## Integracion

La clausura minima no incluia com.apple.security.sandbox. Se agrega ese root original del mismo kernelcache fijado, conservando sus dependencias (AMFI, AppleMatch, interfaces KPI), su metadata AppleSecurityExtension y sus bytes ejecutables completos. tools/prepare_apfs_trustcache_candidate.py --sandbox. El bootstrap fuente KLDBootstrap::loadSecurityExtensions carga los modulos con AppleSecurityExtension antes del bloqueo MAC. No se suministran resultados falsos a sandbox_get_container_expected ni se parchean las politicas. No se agrega un inicializador manual para Sandbox.

Candidate normal: artifacts/xnu-apfs-aes-sandbox/kernel.macho, SHA cf8d2b874aa94e3d61021c4179cc07140c8ed3b342339271a51c778b480c4aca. Source original CI 40193990082 SHA a3bed8dd1cb6724a7fbc3da8c9257a41db195b5e43da7f363a24e56cae81ac95. Conserva PAN, AES y PMGR, trustcache original de restauracion v1 y el cargador con seleccion determinista. Auditorias completas pasan de nuevo: 181 slots AES, 340 PMGR, codigo Apple intacto incluido Sandbox. sandbox-audit.json recoge digest y entrypoints del modulo.

## QEMU normal

Sin vmm-present, desaparece el fallo de _container_init. El proceso original emite hello, launchd UUID: 4B525992-8C69-315E-A51A-CC9433E45B51; Darwin Bootstrapper Version 7.0.0; Restore environment starting; y tareas originales de arranque, entre ellas init-with-data-volume y fixup-mobile-tmp. Esta ultima registra Read-only file system al crear /private/var/mobile/tmp. Se observan mas cargas de procesos/bibliotecas despues. Son checkpoints del entorno de restauracion, no el sistema principal ni SpringBoard. El limite de 100 segundos interrumpe la observacion; no prueba un arranque estable/completo.

Log: artifacts/xnu-apfs-aes-sandbox/qemu-restore-panic/gdb.log. El nombre del directorio es heredado del observador; en esta prueba no se observa panic. launchd-log-fragments.txt contiene solo fragmentos con el prefijo real; las copias de usuario ajenas pueden aparecer en el log bruto si se conserva ultimo syscall BSD a traves de otras rutas. No se usan esas copias binarias como mensajes de exito.

## Prueba visible

artifacts/xnu-launchd-hello-checkpoint/kernel.macho SHA 8440f5e8407233b3f52cbb49f333a684ca5789f0baff0888790f426df0745f1e. tools/prepare_launchd_hello.py conserva el renderer y restaura las sondas antiguas desde el source CI inmutable. Intercepta __bcopyin en su ventana PAN nativa y compara los primeros 16 bytes com.apple.xpc.la y los 8 bytes hello, l a offset 59, con longitud >=67, AT/PAR y no cruce de pagina. Exige AES KAT/registered=1 y cache cargado. Las comparaciones se derivan del mensaje original observado, incluido el formato fijo de fecha; no se edita Apple ni el resultado de una llamada. La sonda muestra X910 LAUNCHD HELLO y se detiene. No es el escritorio.

QEMU con el loader correcto verifica la coincidencia real, ausencia de error del observador y los dos marcadores finales del framebuffer. Se genera y revisa screen.png. Ambos audits vuelven a pasar sobre el kernel instrumentado final. Config x910-launchd-hello.toml, primera opcion X910 - Original launchd hello / Sandbox. Instalacion prevista solo sobre ESP; kernel anterior preservado, cargador actual reutilizado. Resultado fisico pendiente.

## Siguiente trabajo

Confirmar este checkpoint en X910 y continuar el candidato sin sonda. Investigar el arranque del entorno de restauracion y su volumen de datos antes de afirmar que funciona. OS/SystemOS principales, un medio adecuado fuera de la ventana RAM y el soporte real de mas hardware siguen pendientes para iPadOS completo.

Instalacion verificada: artifacts/xnu-launchd-hello-checkpoint/deploy-20261025T140022Z/record.json, kernel/ADT/trustcache/config SHA leidos del destino. Cargador Restore SHA comprobado. Marcador X910_LAUNCHD_HELLO_REBOOT_REQUESTED observado; reinicio solicitado, resultado fisico pendiente.

## Primera foto de esta prueba en X910

Foto codex-clipboard-4a65cff9-3791-4f50-ad1e-abe90a559d5d.png muestra barra verde y texto de handoff con menu retenido. Confirma entrada al kernel; no el saludo ni un retorno al menu. El propietario indica al darle, sin duracion. Se solicita observacion 90s antes de concluir bloqueo. La sonda actual depende de que la cabecera y saludo aparezcan en una copia >=67 bytes con formato temporal fijo; una diferencia de fragmentacion de consola en hardware podria no coincidir aunque el proceso avance. No se asume esta hipotesis sin mas evidencia.
