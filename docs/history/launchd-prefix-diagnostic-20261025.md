# X910: sonda corta de logs y marcador previo a exec de init

El propietario confirma que la prueba del saludo permanece 90 segundos con barra verde y menu retenido. Solo acredita entrada; no confirma que launchd siga ejecutando. La sonda del saludo exigia una copia >=67 bytes con texto hello, l a offset 59, dependiente del formato y fragmentacion. No se afirma que esta dependencia sea la causa del resultado fisico.

Se mantiene el mismo kernel fuente, Sandbox y componentes originales de la variante normal que en QEMU produce logs y tareas de launchd. Se modifica exclusivamente la instrumentacion nativa. La coincidencia final solo exige >=16 bytes y el prefijo exacto com.apple.xpc.la al principio, con AT/PAR y sin cruce de pagina. Muestra X910 LAUNCHD y se detiene. Identifica un registro con ese prefijo, no un escritorio ni el main confirmado por simbolo. Ya no exige fecha, saludo, UUID ni longitud larga.

Se agrega una sonda no terminal en _load_init_program_at_path. Antes de la instruccion original de prologo pinta 65536 pixeles amarillos desde la base GOP que contiene _vinfo; estos 262144 bytes caben en los framebuffers verificados de QEMU (800x600x4) y X910 (2960x1848x4). Usa registros temporales caller-saved, dsb sy, ejecuta el SUB SP original desplazado y reanuda en el siguiente PC. Significa intento de ejecutar init, no exec completado ni libignition. Puede dispararse para la ruta de desarrollo que no existe y luego para /sbin/launchd. Nunca escribe persistencia ni fuerza un retorno Apple.

El prototipo v3 intentaba pintar al reconocer Darwin I desde una copia de usuario: no se observo el marcador en QEMU y la prueba de pixeles lo rechazo. No se instalo. Se sustituye por el punto de kernel _load_init_program_at_path para que el marcador temprano no dependa de datos de usuario. Los prototipos que no cabian o no validaban quedan locales, nunca desplegados.

Variante final artifacts/xnu-launchd-prefix-v4/kernel.macho SHA 4a66681191bf675f16008d0bd4b02e987dfab8bf8a76b4f5c399c6dd0754acbc. Sondas dentro de los 192 bytes de padding y prologos comprobados contra el CI inmutable; extents ejecutables Apple intactos. Auditorias 181 slots AES / 340 PMGR repetidas sobre el candidato final. QEMU sin vmm-present alcanza ambos puntos y la pantalla final sin error del observador ni timeout. Se verifica ademas que los primeros 8192 pixeles del dump real son 0x00ffff00, y se revisa qemu-screen/screen.png.

Preparacion tools/prepare_launchd_prefix.py, cualificacion tools/verify_launchd_prefix_qemu.py, despliegue tools/deploy_launchd_prefix.py. Config x910-launchd-prefix.toml, primera opcion X910 - Launchd log / yellow init marker. Se preserva la variante anterior exacta y se comprueban hashes antes y despues de sustituir solo kernel/ADT/trustcache/config en ESP. Loader de seleccion determinista se reutiliza. No se cambia boot/GPT/Ubuntu.

## Cambio de conexion

El propietario indica que la tablet esta ahora conectada a este PC. ADB local confirma <adb-serial> en recovery/TWRP. tools/x910_remote_adb.py usa local por defecto; la opcion explicita X910_ADB_HOST permite seleccionar un relay SSH en el futuro. shell, exec-out y staging usan el serial explicito. Los archivos siguen en este PC; ya no se usa MSI para este despliegue.

Resultado fisico nuevo pendiente. Amarillo indicara que llego al intento de ejecutar init; X910 LAUNCHD confirmara la coincidencia con el registro. Si solo queda verde, no se traslada el resultado QEMU a hardware: se investigara un punto anterior, incluida carga de politicas y arranque de init.

Instalacion local verificada: artifacts/xnu-launchd-prefix-v4/deploy-20261025T182538Z/record.json, hash de los cuatro archivos leido en destino y hash del loader comprobado. Marcador X910_PREFIX_LOCAL_REBOOT_REQUESTED observado; resultado fisico pendiente.

Resultado fisico recibido: codex-clipboard-29deec56-8f8f-4e86-9480-c767cf268a89.png. El propietario indica que permanece asi: solo barra verde, menu retenido, sin amarillo ni X910 LAUNCHD. No se acredita el intento de exec de init. Se prepara la localizacion anterior descrita en security-stages-20261025.md.
