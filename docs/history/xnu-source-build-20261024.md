# Compilación fuente de XNU 17 para la siguiente prueba

24 de octubre de 2026. Tras observar los cuatro PASS de DarwinBoot en la X910, se prepara un kernel real de XNU 10063.141.1 / Darwin 23.6. No se confunde el Mach-O sintético anterior con este kernel.

## Ruta Linux: preparación y límite encontrado

Las fuentes están bajo `artifacts/xnu-linux/`, dentro del proyecto de Windows accesible mediante bind mount `/mnt/x910-ipados` en WSL. Se prepararon las referencias fijadas de XNU, libplatform, libdispatch, libpthread, AvailabilityVersions y el port multiplataforma de MIG. MIG y las herramientas de host de XNU compilaron con Clang 22. Los cambios de compatibilidad del host están aislados de las referencias originales.

Se aplicaron las 55 modificaciones de UniXNU a una copia de trabajo y se recuperaron 26 cabeceras públicas verificando sus hashes Git. La exportación de cabeceras llegó hasta DriverKit. Falló porque el SDK de Linux no incluye el generador propietario de Apple `iig`, necesario para IOBufferMemoryDescriptor.h y las implementaciones RPC generadas. La ruta HackiOS incluye un generador de stubs que deja métodos en kIOReturnUnsupported; no se utilizó como sustituto de esas implementaciones. Los logs reales se conservan en `artifacts/xnu-linux/bootstrap.log`.

Los scripts de preparación Linux son experimentales y todavía no constituyen una cadena completa de compilación. El SDK público de Theos descargado es 16.5 y tampoco se presenta como un SDK 17 validado. Este trabajo no produjo un kernel ejecutable.

## Reutilización del flujo macOS existente

Se inspeccionó el flujo público ya existente del usuario `agcarbajo/UniXNU-q2q`, `q2q source XNU`. La ejecución 39499834282 del commit `d67aea801a727df283d7a20f4ca034c216596deb` había terminado correctamente el 20 de octubre y exportaba un kernel fuente, informes y logs. Sus artefactos habían caducado.

Se pidió **repetir esa ejecución existente**, intento 2. No se modificaron repositorios remotos, workflows ni ramas; no se subieron fuentes de este proyecto, firmware, fotos, identificadores ni datos de la tablet. El trabajo usa macos-15 con Xcode 16.4, descarga fuentes públicas fijadas y ejecuta su compilación ya definida. Registro local: `artifacts/xnu-macos/rerun-record.json`.

El flujo es un constructor fuente genérico, aunque su descripción diga q2q/SM8350. Activa ArmDTPlatform, ArmCpu, temporizador nativo, pthread y corecrypto fuente; desactiva UFS, GPU y PMGR sheng. Omite prelink, IPSW y despliegue. Por ello puede aportar un **candidato inicial** de CPU/plataforma, que debe validarse con el ADT X910 y no implica compatibilidad de hardware entre dispositivos.

Sus referencias relevantes son UniXNU `0597c81b4d571f4706f7bbcf03ca51fe5b6e868b`, el constructor de sheng `ae61b4d7849ef816c7ed1b67a5d7d3c0742b6282` y XNU `d8b80295118ef25ac3a784134bcf95cd8e88109f`. CPU y experto de plataforma conservan los commits fijados que usa la referencia local. Las diferencias posteriores de UniXNU afectan principalmente a userland/GPU y a la lógica de bootstrap del constructor. Se conservaron el workflow, el script y las configuraciones inspeccionadas en `artifacts/xnu-macos/` y `artifacts/xnu-linux/`.

## Validación antes de instalar

`tools/inspect_xnu_candidate.py` comprueba el contrato real del parser v26: MH_EXECUTE ARM64 ordinario, comandos acotados, segmentos sin solapamientos, entrada LC_UNIXTHREAD ejecutable, tamaño y alineación aceptados. Después exige Darwin 23.6 y los símbolos fuente de CPU/plataforma. Cinco pruebas negativas/positivas del validador pasan usando como fixture el Mach-O que ya ejecutó la tablet.

`tools/prepare_source_xnu_test.py` está preparado para comprobar el SHA del artefacto contra el informe de CI y exigir la referencia exacta de XNU. Trabaja sobre una copia local; las barras de entrada/MMU y el renderizador de panic se insertan solo tras verificar instrucciones, símbolos y espacio vacío. Tras modificar __text se recalcula el HMAC de integridad de compilación del proveedor fuente; no se desactivan sus pruebas en ejecución. El ADT de la X910 se conserva, con un núcleo y petición de 512 MiB.

## Resultado de la compilación y candidato preparado

El intento 2 terminó correctamente. Se descargó el artefacto `q2q-xnu-source-5`, ID 12557015117, bajo `artifacts/xnu-macos/download/`. El kernel fuente tiene 21.400.848 bytes y SHA-256 `9e6d4aa4175f797be525264264add404eafe31dd5cdf0bea0234369d7a9efb6d`. El informe confirma Xcode 16.4/SDK iPhoneOS 18.5, fuentes de XNU 10063.141.1 y objetivo de despliegue iOS17/4 KiB. El uso de ese SDK no cambia la versión del código XNU compilado.

La comprobación local confirmó Darwin 23.6, entrada `0xfffffff0073f9488`, base `0xfffffff007004000`, final `0xfffffff008540000` y extensión de imagen de 22.265.856 bytes, aceptada por el parser de DarwinBoot v26. Se localizaron los símbolos reales de arm_init, panic, vinfo, ArmDTPlatform y ArmCpu. La entrada de Mach-O se obtiene de LC_UNIXTHREAD; el símbolo de esta compilación se llama `__start`, no `_start`.

Apple clang rellenó el hueco de alineación posterior al salto de entrada con NOPs AArch64, mientras el instrumento upstream espera ceros. En la copia se comprobó que el intervalo `0xfffffff0073f9500..0xfffffff0073f9ff0` contiene únicamente NOPs, que no hay símbolos en él y que termina antes de LowExceptionVectorBase. Solo ese hueco no ejecutado se normalizó para alojar los diagnósticos. Se conservaron su hash y límites en `artifacts/xnu-first-boot/alignment-padding.json`; el kernel original descargado permanece idéntico.

La copia instrumentada incluye barras azul y magenta, pantalla de panic y **ninguna sonda de reinicio**. El renderizador ocupa 0x9fd bytes, dentro del hueco comprobado. Se recalculó el campo POST HMAC de la fuente criptográfica después de modificar __text. Kernel candidato: `artifacts/xnu-first-boot/kernel.macho`, SHA-256 `9fa23b4177b4a72949c0920dc351916cecf8c53cd1d6dacf7ea573a9c68cc90a`; ADT SHA-256 `202fe4346acdf88307a26622bd69eb1f5744ad653513a23d83bdfbd1162ea792`.

La configuración de prueba, `config/x910-source-xnu.toml`, usa el menú nativo y DarwinBoot del FV, con argumentos `-v debug=0x14e cpus=1`. El destino es `EFI/UniXNU/X910/kernel-source.macho` más su sidecar ADT en la ESP existente. El despliegue verifica identidad/GPT/boot/preimagen de configuración y los hashes de cada archivo. No flashea boot ni escribe volúmenes Apple, Android o Ubuntu. La prueba física posterior confirmó las barras de entrada y de llegada previa a la MMU.

**Despliegue completado y verificado:** `artifacts/xnu-first-boot/deploy-20261024T100852Z/record.json`. Coinciden los hashes de kernel, ADT y configuración leídos de la ESP. Se solicitó el reinicio a través del MSI. El menú espera selección manual; no hay cuenta atrás que provoque un bucle de arranque. Boot sigue siendo v26 y no se ha escrito GPT. La foto posterior del propietario confirmó la entrada física de XNU y la barra previa a activar la MMU.

## Qué observar en la primera prueba real

Seleccionar **Boot source XNU 17 - CPU/platform test** y pulsar Power. Una barra azul demuestra ejecución del punto de entrada instrumentado del kernel real; la magenta indica llegada a la instrucción que activa la MMU. La barra verde inicial sigue perteneciendo a DarwinBoot. Si aparece verbose o un panic, fotografiar el texto; si solo hay barras, pantalla negra o reinicio, grabar la secuencia. Esta primera prueba no puede llegar a SpringBoard: no contiene raíz iPadOS ni drivers de almacenamiento/gráficos del kernel activados.


## Resultado físico y prueba posterior a la MMU

La fotografía del propietario conservada en `artifacts/xnu-first-boot/physical-20261024/entry-bars.png` muestra verde, azul y magenta. Confirma que el kernel fuente ejecutó su entrada y llegó a la sonda anterior a activar la MMU. No demuestra todavía ejecución después de ese paso ni llegada a arm_init.

Se preparó una variante separada mediante `--mode mmu-reset`, conservando intactos el kernel original y el candidato con pantalla de panic. El instrumento upstream verifica la secuencia de SCTLR y sitúa la sonda posterior en `0xfffffff0073fb370`. Ejecuta la instrucción desplazada, espera seis segundos con el contador de 19,2 MHz y solicita PSCI SYSTEM_RESET mediante SMC. Esta variante no instala renderizador de panic. Tras instrumentarla se recalcula el HMAC fuente.

Candidato: `artifacts/xnu-mmu-checkpoint/kernel.macho`, SHA-256 `55bd4af0ea89909e0f5ce172ffbf4dab9fec023a58dab09065512d5e0c2e959a`. Conserva el ADT X910 comprobado. El menú nativo `config/x910-mmu-checkpoint.toml` espera selección manual de **XNU 17 - MMU checkpoint (6 second reset)**; no tiene cuenta atrás.

Un reinicio alrededor de seis segundos después de las barras demostraría ejecución de la sonda posterior a la activación y comprobación de SCTLR. Si permanece en las barras, no permite atribuir por sí solo el bloqueo a la MMU: también deben considerarse el contador y la llamada SMC. El TCR inicial inspeccionado tiene T0SZ/T1SZ=26 e IPS=2; las direcciones actuales caben en esos límites.

Despliegue verificado: `artifacts/xnu-mmu-checkpoint/deploy-20261024T110201Z/record.json`. Los tres hashes coinciden en la ESP. Reinicio solicitado mediante MSI; resultado fisico posterior a la MMU pendiente. Las cinco pruebas del validador Mach-O pasan.


## MMU validada y siguiente punto de plataforma

El propietario confirma reinicio tras los seis segundos y regreso a TWRP. El registro de despliegue de la prueba MMU queda marcado como superado: hay ejecucion posterior a SCTLR, contador funcional y PSCI SYSTEM_RESET en ese entorno. Esto no demuestra todavia inicializacion de plataforma ni consola XNU.

La variante `--mode platform-reset` reemplaza esa sonda por otra despues de la primera llamada a `_PE_init_platform` dentro de `_arm_init`, comprobada en `0xfffffff0079e63e4`. La sonda ejecuta la llamada desplazada antes de esperar seis segundos y reiniciar. Comprueba por tanto llegada a C, preparacion inicial de la imagen y retorno de PE_init_platform(FALSE, args), incluyendo su lectura inicial del ADT. No prueba GIC, temporizador por interrupciones ni almacenamiento.

Kernel: `artifacts/xnu-platform-checkpoint/kernel.macho`, SHA-256 `5651f194e6894b24653ec8200e67f29076aad5619c94c71ff3020f317875bbde`. ADT sin cambios. Menu manual: **XNU 17 - Early platform (6 second reset)**. El kernel original y las variantes anteriores se conservan.

Despliegue de plataforma verificado: `artifacts/xnu-platform-checkpoint/deploy-20261024T111737Z/record.json`. Kernel, ADT y menu coinciden en lectura de ESP. Reinicio solicitado por MSI; resultado fisico pendiente.


## Plataforma temprana validada; prueba de memoria virtual

El propietario confirma reinicio tambien en la prueba posterior a la primera llamada a PE_init_platform y regreso a TWRP. Se marca ese punto como superado en el registro de despliegue de plataforma.

Siguiente variante: `--mode vm-reset`, con llamada verificada a `_arm_vm_init` en `0xfffffff0079e65a4` dentro de `_arm_init`. La sonda ejecuta la llamada original y, si retorna, espera seis segundos y solicita reinicio. Entre el punto anterior y este estan el analisis inicial de topologia CPU, bootstrap del hilo/CPU, reloj temprano y preparacion de memoria virtual. Un fallo no identifica por si solo cual de esas fases se detuvo. Todavia no demuestra interrupciones GIC, consola, almacenamiento ni userland.

Candidato `artifacts/xnu-vm-checkpoint/kernel.macho`, SHA-256 `0542979e49bcccbb595b216d9b133d12e54c0b7f90c601a110e3e5d0f2a6860e`; ADT conservado, HMAC fuente recalculado. Menu manual: **XNU 17 - Virtual memory (6 second reset)**. Se conservan las variantes previas.

Despliegue VM verificado: `artifacts/xnu-vm-checkpoint/deploy-20261024T112208Z/record.json`. Los tres hashes coinciden en ESP. Reinicio solicitado mediante MSI; resultado fisico pendiente.


## Memoria virtual validada; prueba de consola

El propietario confirma reinicio en la prueba posterior a arm_vm_init y retorno a TWRP. Se marca el punto VM como superado; esto confirma el retorno de la preparacion inicial de memoria virtual con el ADT y ventana RAM actuales.

La siguiente variante `--mode console-reset` ejecuta la primera llamada a `_PE_init_printf` de `_arm_init`, comprobada en `0xfffffff0079e66f4`, y reinicia seis segundos despues de su retorno. Entre VM y esta sonda estan serial_init, inicializacion de subsistemas tempranos y PE_create_console. El retorno no implica por si solo salida visible correcta: esa observacion sigue siendo independiente. No se avanza hasta la segunda inicializacion de plataforma/GIC ni hasta el arranque de userland.

Kernel `artifacts/xnu-console-checkpoint/kernel.macho`, SHA-256 `5509b0de6b327e690decd7303d9cde15175e6b447eabb93e55a95dc13f3dd447`. ADT sin cambios, HMAC fuente recalculado. Menu: **XNU 17 - Console init (6 second reset)**.

Despliegue consola verificado: `artifacts/xnu-console-checkpoint/deploy-20261024T112732Z/record.json`. Kernel, ADT y menu coinciden en lectura de ESP. Reinicio solicitado mediante MSI; resultado fisico pendiente.


## Consola sin reinicio: intervalo acotado

El propietario informa que la prueba posterior a PE_init_printf no reinicia. Foto conservada en `artifacts/xnu-console-checkpoint/physical-20261024/no-reset.png`: barras de entrada y menu anterior, sin consola XNU observable. El registro deja la sonda de consola sin superar. El ultimo punto confirmado sigue siendo retorno de arm_vm_init; no se atribuye todavia el bloqueo a una funcion concreta.

Se reviso el tramo del binario: PE_consistent_debug_inherit, serial_init, primera llamada a kernel_startup_initialize_upto (argumento 4/KPRINTF), kprintf, configuracion de consola y PE_create_console, antes de PE_init_printf. La siguiente prueba se detiene tras la primera llamada a `_kernel_startup_initialize_upto` dentro de `_arm_init`, en `0xfffffff0079e65cc`. Ejecuta la llamada original y espera seis segundos antes de PSCI SYSTEM_RESET. Un reinicio separaria el tramo inicial de la posterior configuracion/consola; ausencia de reinicio estrecharia la busqueda al tramo VM-KPRINTF.

Candidato `artifacts/xnu-kprintf-checkpoint/kernel.macho`, SHA-256 `d5af98416ab86e66f1d77293f6f7aff1cb9cabd7d9e06cc9bbdd7e4f25feda73`, ADT conservado, HMAC recalculado. Menu manual: **XNU 17 - Early log init (6 second reset)**.

Despliegue KPRINTF verificado: `artifacts/xnu-kprintf-checkpoint/deploy-20261024T114859Z/record.json`. Los tres hashes coinciden en la ESP. MSI detecto TWRP tras un timeout SSH temporal; reinicio solicitado correctamente. Resultado fisico pendiente.


## KPRINTF sin reinicio y sin barras azul/magenta observadas

El propietario informa ausencia de reinicio y solo barra verde en la prueba KPRINTF, con regreso a TWRP. Se releen por MSI los hashes del kernel KPRINTF, su ADT y el kernel VM de control: coinciden con los candidatos preparados. La configuracion apunta a la ruta correcta. La ausencia de azul/magenta en el resultado final no demuestra que nunca se ejecutaran: tambien pueden haber sido sobreescritas. No se atribuye el fallo a KPRINTF basandose solo en esta observacion.

Nueva variante serial-reset: primera llamada a `_serial_init` desde `_arm_init`, comprobada por el instrumento antes de instalar. Reinicio seis segundos despues del retorno. Kernel SHA-256 `ee9aa6435306d1159b65155ae1f8f2956d711043909ba7e1718a87d9d647411d`; ADT sin cambios, HMAC fuente recalculado.

Se prepara un menu nativo comparativo con 1) kernel VM exacto que ya reinicio, 2) nueva prueba serial, 3) kernel KPRINTF exacto de la prueba anterior. El despliegue verifica tambien los cuatro archivos kernel/ADT de comparacion que conserva en la ESP. Primero probar VM como control. Si reinicia, seleccionar Serial; KPRINTF queda disponible para repetir sin otra instalacion. Registrar reinicio y colores por entrada. Esto permite detectar variacion entre arranques sin asumir que un resultado anterior se reproduce siempre.

Despliegue comparativo verificado: `artifacts/xnu-serial-checkpoint/deploy-20261024T115413Z/record.json`. Se verificaron los archivos nuevos y los kernels/ADT de control. La auditoria local confirma cuevas de barras de entrada y pre-MMU identicas entre VM, serial y KPRINTF. Reinicio solicitado por MSI; comparacion fisica pendiente.


## Control VM repetido y serial confirmados

El propietario confirma que VM y serial reinician y que ambas pruebas muestran verde, azul y magenta. La repeticion del control VM queda validada y la sonda posterior a serial_init tambien. El fallo posterior sigue sin localizarse dentro de KPRINTF; el kernel KPRINTF anterior no se repitio en esta ronda.

Se inspecciono el binario real: primera llamada a kernel_startup_initialize_upto en arm_init con argumento 4, correspondiente a KPRINTF. La tabla de simbolos contiene una entrada de ese subsistema para PE_init_kprintf. Esta rutina llama de nuevo a serial_init y selecciona PE_kputc. La sonda nueva esta dentro de PE_init_kprintf, tras su llamada a serial_init en `0xfffffff007a52eb4`. Solo si se alcanza esa llamada y retorna esperara seis segundos antes del reinicio. No evita la inicializacion ni altera su resultado; termina la prueba antes de la seleccion de PE_kputc.

Variante `--mode kprintf-inner-reset`, kernel SHA-256 `3435a7bba0b6f9daa1ddc76b2cfd5ce4aa9d16399913e58e91fbf8829271d62b`; ADT sin cambios y HMAC recalculado. Se registra reset_in en el manifiesto para distinguir esta sonda de la primera llamada serial de arm_init. Menu **XNU 17 - Inside early log init (6s reset)**, manteniendo disponibles los controles previos.

Despliegue interno KPRINTF verificado: `artifacts/xnu-kprintf-inner-checkpoint/deploy-20261024T121357Z/record.json`. Kernel/ADT/menu leidos con hashes coincidentes; controles conservados y comprobados. Reinicio solicitado mediante MSI; resultado fisico pendiente.


## Sonda interna KPRINTF validada; prueba en su retorno

El propietario confirma reinicio y los tres colores para la sonda dentro de PE_init_kprintf. Se confirma entrada al callback y retorno de su comprobacion serial. MSI vuelve a detectar recovery/TWRP.

Siguiente sonda: instruccion RET final de PE_init_kprintf, VA `0xfffffff007a52edc`, despues de seleccionar/guardar PE_kputc y restaurar frame/link registers. No se afirma todavia que la rutina retorne al despachador: la prueba la termina justo antes. Permite separar las instrucciones restantes del callback del avance posterior de la fase KPRINTF.

Se agrega instrumentacion local a prepare_source_xnu_test.py, sin modificar el script upstream ni el kernel fuente original: sobre una copia con barras y sin sonda de reinicio upstream se exige funcion acotada, un unico RET final, epilogo LDP esperado y la instruccion STR de seleccion de salida. Se coloca una espera de seis segundos y PSCI SYSTEM_RESET en 72 bytes del hueco ya comprobado. Se valida alcance/alineacion del salto y ceros del hueco. El desensamblado independiente conservado en return-site.disasm.txt confirma llamada serial original intacta, store de PE_kputc, epilogo y salto en lugar de RET. El HMAC se recalcula despues.

Candidato `artifacts/xnu-kprintf-return-checkpoint/kernel.macho`, SHA-256 `5cc24be0ba8b844eb68ac4339c61a382d15db4decfe9fe3ebb83daa6044adaf4`; ADT conservado. Menu **XNU 17 - Early log return (6s reset)**. Los controles anteriores se conservan.

Despliegue RET KPRINTF verificado: `artifacts/xnu-kprintf-return-checkpoint/deploy-20261024T122012Z/record.json`. Kernel/ADT/menu con hashes coincidentes, reinicio solicitado por MSI. Resultado fisico pendiente.


## RET de PE_init_kprintf validado; repeticion del punto exterior

El propietario confirma reinicio en la sonda del RET final; su descripcion literal dice seis colores, sin fotografia nueva. El reinicio confirma llegada al RET despues de guardar PE_kputc y restaurar el frame. No se interpreta el numero de colores adicional ni se afirma todavia que se complete el retorno al despachador y su fase.

Dado que las sondas interna y final del callback pasan, se repite ahora el kernel exterior KPRINTF exacto ya instalado, cuyo fallo anterior se observo una sola vez sin barras azul/magenta al final. No se crea un supuesto arreglo basandose en ese resultado aislado. Solo se reordena el menu con Early log init como primera opcion y seleccion predeterminada. Se verifican en la ESP los diez archivos kernel/ADT de las cinco variantes conservadas; no se vuelve a escribir ningun kernel. Configuracion: config/x910-kprintf-recheck.toml. Herramienta: tools/deploy_kprintf_recheck.py.

Menu de repeticion desplegado y verificado: `artifacts/xnu-kprintf-checkpoint/recheck-20261024T122539Z/record.json`. Diez archivos kernel/ADT existentes comprobados. Reinicio solicitado mediante MSI. Resultado exterior repetido pendiente.


## Fase KPRINTF exterior validada al repetir

El propietario confirma tres colores y reinicio al repetir el kernel exterior KPRINTF exacto, sin recompilarlo. Se confirma retorno de kernel_startup_initialize_upto(KPRINTF). El fallo previo no se reprodujo; su causa permanece sin determinar. No se presenta ningun cambio de codigo como solucion de ese fallo aislado.

Se prepara un menu con Console init (6s reset), Continue XNU (no diagnostic reset) y el control KPRINTF ya validado. Reutiliza archivos existentes: kernel-console-reset.macho y kernel-source.macho (primera variante fuente, con barras y pantalla de panic, sin sonda de reinicio). Se verifican los seis archivos kernel/ADT antes de cambiar solo el menu. Primero repetir consola; si reinicia, continuar XNU en la segunda opcion y fotografiar mensajes o panic. La opcion Continue no incluye raiz iPadOS ni almacenamiento/GPU de XNU; permite observar el siguiente bloqueo del arranque real.

Configuracion: config/x910-console-resume.toml. Herramienta: tools/deploy_console_resume.py. No se reemplaza ningun kernel, boot ni GPT.

Menu consola/continuacion desplegado y verificado: `artifacts/xnu-console-checkpoint/recheck-20261024T123030Z/record.json`. Seis archivos kernel/ADT existentes comprobados. Reinicio solicitado mediante MSI; resultados fisicos pendientes.


## Consola vuelve a fallar; acceso de panic BCM2837 encontrado

El propietario confirma que la primera opcion Console init no reinicia. Foto en artifacts/xnu-console-checkpoint/physical-repeat-20261024/console-no-reset.png muestra tres barras y menu anterior. TWRP detectado por MSI.

Se preparo primero una sonda anterior a PE_create_console (kernel e32a510ec00ee8eb6d1b595eca00dad460d5ff16d5c730f9354d5eb69d4af413), se instalo y verifico sin reiniciar. Mientras se revisaba el tramo se encontro una dependencia concreta de la placa base de compilacion: PE_create_console contiene la ruta inline de check_for_panic_log con PLATFORM_PANIC_LOG_PADDR=0x3c0fc000 y tamano 0x4000 de BCM2837.h. El binario llama a ml_io_map_wcomb, lee esa direccion y puede borrar el supuesto buffer antes de inicializar video. Es un acceso de Raspberry Pi ajeno al mapa de la X910, no un recurso descrito por su ADT.

El upstream ya ofrece native-dt-panic-region.patch y CONFIG_XNU_DT_PANIC_REGION, pero la compilacion CI reutilizada no activo esa opcion. Se agrega CONFIG_XNU_DT_PANIC_REGION=y a device-x910/configs/x910_bootstrap_defconfig para futuras reconstrucciones. No se modificaron workflows ni repositorios remotos.

Para probar ahora se preparan copias acotadas mediante tools/prepare_x910_panic_fix.py: exige SHA del original fijado, identidad del candidato/ADT y funcion PE_create_console completa identica a ese original. Solo admite el ADT X910 revisado, sin pram. Tras el prologo cambia dos instrucciones: w20=1 (requerido por la seleccion posterior de modo de video), y salto a la inicializacion de video en 0xfffffff00794c828. Esto equivale a omitir check_for_panic_log cuando no existe pram; conserva prologo, restauracion de registros y toda la consola. El bloque de acceso antiguo permanece en bytes, pero no se ejecuta por esa ruta. El kernel original queda intacto.

Se recalcula HMAC fuente despues de la correccion. Dos pruebas locales confirman que solo cambian esos ocho bytes de la funcion, que el salto llega al inicio de video, que el resto del kernel no cambia por repair(), y que se rechaza una funcion con instrucciones alteradas. El desensamblado independiente confirma el salto; las pruebas de integridad criptografica en ejecucion siguen pendientes.

Candidatos: artifacts/xnu-console-fixed/kernel.macho SHA-256 0a9401ea3bb00d38916621b640e11769e9ef53930d5a99f771d01c12604fd17f (sonda posterior a PE_init_printf, seis segundos); artifacts/xnu-source-fixed/kernel.macho SHA-256 46fff8be2d51920c2968cdf13c5dc717b4cef8a7c3dbe650373a31242f4edf80 (pantalla de panic, sin reinicio de diagnostico). ADT sin cambios. La causa fisica exacta del bloqueo y la correccion deben validarse en la tablet; no se declara consola funcional antes de esa prueba.

Menu: Console fixed - X910 (6s reset), Continue XNU fixed (no diagnostic reset), control KPRINTF. Se conserva la sonda anterior a consola como artefacto no probado; no se reinicia con ella porque la prueba con correccion ya es mas informativa.

Candidatos corregidos desplegados y verificados: `artifacts/xnu-console-fixed/deploy-20261024T163819Z/record.json`. Cinco archivos leidos con hashes coincidentes, boot/GPT sin escribir. Reinicio solicitado mediante MSI; correccion fisica pendiente.


## Consola corregida validada; primer panic XNU legible

El propietario confirma que Console fixed reinicia y aporta el video C:/Users/agcar/Downloads/APKs/temp/20261024_184207.mp4 para Continue XNU fixed. Se extraen fotogramas en artifacts/xnu-source-fixed/physical-20261024. El frame-002.jpg muestra un panic real: arm_init: Unable to find 'dram-base' entry in the 'chosen' DT node. La consola y el renderizador de panic ya funcionan. Se validan fisicamente la correccion de region de panic y la llegada de XNU al punto posterior a la segunda inicializacion de plataforma/CPU; no implica comprobar interrupciones efectivas ni userland.

El codigo de arm_init exige dram-base y dram-size. gPhysBase/Size controla la memoria administrada; gDramBase/Size se usa por is_dram_addr para clasificar direcciones. Se mantiene deliberadamente una vista restringida de 512 MiB para este bootstrap: no se representa como continua toda la RAM Samsung ni se incluyen huecos entre bancos. Los valores deben coincidir con la reserva real de cada arranque, no con una direccion de una fotografia.

### Cargador separado con enlace de memoria en ejecucion

Se construye DarwinBootOwned.efi como componente aislado de Mu en WSL, sin alterar el driver FV ni reflashear boot. Parte del DarwinBoot fijado, con DebugLib UefiDebugLibStdErr y el mismo protocolo. La secuencia DarwinEnter completa (148 bytes, SHA-256 2ce57cfcc58acdf9ff7ebc8071cd1c3a873bb9b8f2fdbfb0de922ed9b4217463) coincide exactamente con la version v26 validada.

El ADT derivado incorpora en /chosen dos campos de ocho bytes inicialmente cero, dram-base y dram-size, y el marcador darwinboot-owned-dram=1. El cargador los enlaza despues de AllocateWindow con Address/WindowSize antes de copiar el ADT a la reserva. Esto concuerda con boot_args PhysicalBase/MemorySize y no usa una direccion fisica fija. Solo modifica ADTs que optan explicitamente por el marcador; los ADTs anteriores se conservan sin cambios. Rechaza marcador fuera de chosen, campos ausentes/duplicados, valores previos no cero, tamanos invalidos y desbordamientos, sin escrituras parciales.

Codigo: firmware/DarwinOwned/OwnedDram.h; construccion tools/build_darwinboot_owned.py; ADT tools/prepare_owned_dram_adt.py. Ocho pruebas ejecutan el mismo header C en host y comparan propiedades decodificadas independientemente, incluyendo reservas en direcciones distintas y casos malformados. Prueba QEMU de extremo a extremo: el payload sintetico, despues de ExitBootServices y con MMU/caches apagadas, confirma que dram-base/size coinciden con boot_args. Ademas pasan las comprobaciones originales de transicion y contador. Esta prueba QEMU no ejecuta XNU.

Resultados: artifacts/darwinboot-owned/qemu/result.txt y serial.log. Driver SHA-256 ac5637d6b87dbb79779172ff479d470ab65e5db87a1ed3d3f9d97166fdf16a28. ADT SHA-256 1546e5b688bc1d01b6e05feeed75074249d2076a555d2f0589b169448132d4da. Kernel conservado SHA-256 46fff8be2d51920c2968cdf13c5dc717b4cef8a7c3dbe650373a31242f4edf80, sin sonda de reinicio, con pantalla de panic. El nuevo loader se selecciona explicitamente desde la ESP y sustituye la carga por FV en esta configuracion; kits autoload sigue desactivado.

Despliegue: tools/deploy_owned_dram.py valida TWRP/modelo/firmware, boot v26, GPT, preimagen de menu y kernel fuente existente. Copia ese kernel en la ESP con nombre nuevo, instala el nuevo sidecar/driver y publica el menu al final, verificando hashes. No escribe boot ni GPT. Primera opcion: XNU 17 - Runtime DRAM boot. La validacion fisica del nuevo enlace y el siguiente punto de arranque siguen pendientes.

Nuevo cargador/ADT desplegados y verificados: `artifacts/xnu-owned-dram/deploy-20261024T165307Z/record.json`. Reinicio solicitado mediante MSI; boot v26 y GPT conservados. Seleccionar XNU 17 - Runtime DRAM boot y recoger el siguiente resultado fisico.


## Panic DRAM superado; presupuesto de zonas tipadas

Video del propietario C:/Users/agcar/Downloads/APKs/temp/20261024_190133.mp4, fotogramas/evidencia en artifacts/xnu-owned-dram/physical-20261024. XNU supera la lectura obligatoria de DRAM y llega al asignador: kalloc.c:1779 Assertion failed: n_zones_sig + n_zones_type + 1 <= 32. Se observan paginas gestionadas/libres, coherentes con que ya avanza el bootstrap de memoria. No hay userland iPadOS.

La comprobacion protege un array local de 32 zone_t en kalloc_type_create_zones_fixed. No se elimina ni se amplia a ciegas: el parametro nativo kt_fixed_zones controla el presupuesto que kalloc_type_apply_policy reparte entre firmas y tipos. La configuracion predeterminada de este objetivo es 260, mientras el propio XNU usa 120 en su perfil Watch/KASAN y los boards locales UniXNU-sheng, UniXNU-qemu y UniXNU-droidvm ya especifican kt_fixed_zones=120. Nuestra entrada X910 no llevaba ese parametro.

Se prepara config/x910-typed-heap.toml anadiendo solo kt_fixed_zones=120 al arranque XNU principal. Kernel, ADT y nuevo cargador permanecen identicos. La politica de asignacion por tipos y las comprobaciones de limites siguen presentes. Se conserva device-x910/configs/x910_bootstrap.args para reproducir estos argumentos de bootstrap; este fichero no sustituye por si solo una definicion de payload.

Herramienta tools/deploy_typed_heap_menu.py: valida boot/GPT/preimagen y hashes del loader/kernel/ADT existentes antes de escribir solo el menu. La nueva entrada se llama XNU 17 - Typed heap boot. El efecto en el siguiente arranque fisico esta pendiente; no se declara resuelto el asignador antes de probarlo.

Menu de presupuesto tipado verificado: `artifacts/xnu-owned-dram/typed-heap-20261024T170549Z/record.json`. Kernel, loader y ADT comprobados sin cambiarlos. Reinicio solicitado mediante MSI; resultado fisico pendiente.


## Video con kt_fixed_zones=120: sin panic visible; sonda tras zonas fijas

El propietario aporta C:/Users/agcar/Downloads/temp/20261024_201759.mp4 y retracta el comentario de texto que lo acompanaba. Se ignora por tanto la supuesta descripcion de reinicios/opciones. Fotogramas en artifacts/xnu-owned-dram/physical-typed-heap-20261024: tres barras y menu retenido con Typed heap boot seleccionado; no se observa panic nuevo. Esto no confirma que el asignador haya terminado ni demuestra por si solo en que punto se detiene.

Se prepara una sonda despues de la llamada a kalloc_type_view_init_fixed desde kalloc_init, VA 0xfffffff0079acf20. La inicializacion que contiene la comprobacion anterior de 32 entradas sigue ejecutandose intacta. Solo si retorna se espera seis segundos y se solicita PSCI SYSTEM_RESET. Se mantienen kt_fixed_zones=120, el nuevo loader, ADT de reserva enlazada y la correccion del acceso de panic BCM2837.

Para no perder la pantalla de panic, esta variante omite la barra magenta: conserva verde de DarwinBoot y azul de entrada XNU. El hueco de la antigua barra magenta aloja la sonda de reinicio y el renderizador sigue en 0xfffffff0073f95c0 (0x9fd bytes), con cobertura de panic y su funnel comun. Se restaura la instruccion SCTLR original; no se modifica la transicion MMU. Se genera una copia local del instrumento upstream con cuatro sustituciones exactas y comprobadas, sin cambiar el repositorio de referencia. El desensamblado y la verificacion independiente de instrucciones confirman el salto desde kalloc_init, el BL original del inicializador en la sonda y el MSR SCTLR nativo. Se recalcula HMAC tras instrumentar y corregir la region de panic.

Artefactos: artifacts/xnu-kalloc-probe-raw (generacion inicial, no instalado) y artifacts/xnu-kalloc-fixed-checkpoint (candidato final). Kernel SHA-256 0282cd0af523476047a2354c1bfdd26918c9786bf30ad0254dd10817465d335e; ADT conservado 1546e5b688bc1d01b6e05feeed75074249d2076a555d2f0589b169448132d4da. Pantalla de panic conservada; magenta_probe=false. Menu: Kalloc fixed zones (6s reset). Si no reinicia o muestra panic, registrar texto/imagen en vez de dar por superado el asignador.

Sonda de zonas fijas desplegada y verificada: `artifacts/xnu-kalloc-fixed-checkpoint/deploy-20261024T182252Z/record.json`. Loader de memoria existente comprobado. Reinicio solicitado mediante MSI. Resultado fisico pendiente.


## Zonas fijas terminan; sonda tras vm_mem_bootstrap

El propietario confirma reinicio de Kalloc fixed zones y tablet de nuevo en TWRP. Se valida el retorno de kalloc_type_view_init_fixed con kt_fixed_zones=120, conservando los asserts originales. La comprobacion que antes fallaba deja por tanto de bloquear esta ruta probada; no se declara aun finalizado todo el asignador ni el arranque completo.

La nueva sonda pregunta si retorna vm_mem_bootstrap desde kernel_bootstrap. Esa funcion cubre bootstrap de paginas, zonas, objetos/mapas VM, kmem y toda la fase ZALLOC, que incluye la parte variable del asignador y liberacion de su scratch temporal. Una vez retorna, espera seis segundos y reinicia. El kernel conserva pantalla de panic, correccion BCM2837 y ADT con enlace de memoria en ejecucion. Solo verde y azul: no hay barra magenta en esta variante.

Se reutiliza la adaptacion local verificada de cuevas del instrumento upstream, sin alterar ese repositorio. HMAC recalculado tras instrumentacion y correccion de region de panic. Artefacto final artifacts/xnu-vm-bootstrap-checkpoint/kernel.macho SHA-256 3966880362bfdda4a21ef419a596cb2a53204f455920cabc892ff1893573de7a. ADT 1546e5b688bc1d01b6e05feeed75074249d2076a555d2f0589b169448132d4da. Menu VM bootstrap complete (6s reset). La sonda anterior sigue disponible como control.

Sonda VM completa desplegada y verificada: `artifacts/xnu-vm-bootstrap-checkpoint/deploy-20261024T182746Z/record.json`. Reinicio solicitado mediante MSI. Resultado fisico pendiente.


## vm_mem_bootstrap completo validado; siguiente tramo hasta clock_init

El propietario confirma el reinicio de VM bootstrap complete. MSI detecta la tablet en recovery/TWRP. Queda confirmado retorno de vm_mem_bootstrap y, por tanto, la fase completa de memoria/ZALLOC que contiene tambien la inicializacion variable y la liberacion temporal del asignador. Esto no demuestra aun arranque de hilos, interrupciones de reloj efectivas ni userland.

Siguiente sonda despues de la primera llamada a clock_init desde kernel_bootstrap. Entre el punto anterior y este quedan inicializacion de registros/OSLOG, consola interna, stackshot, sched_init, politicas MAC, Mach IPC, activacion del pmap y machine_init. Si retorna clock_init, espera seis segundos y solicita reinicio. Se conserva pantalla de panic, ausencia de barra magenta, ADT enlazado, correccion BCM2837 y kt_fixed_zones=120.

Candidato artifacts/xnu-clock-bootstrap-checkpoint/kernel.macho SHA-256 393a9e7c730f7142eb6d741a33efcb9072c0c6a3ea85797dc965e7f455cf9356. ADT 1546e5b688bc1d01b6e05feeed75074249d2076a555d2f0589b169448132d4da. La geometria/call site/cuevas se verifican antes de instrumentar; HMAC recalculado despues de la correccion. Se comprueba espacio libre de ESP antes de agregar este candidato. Menu Clock and core init (6s reset).

Sonda de reloj y nucleo desplegada y verificada: artifacts/xnu-clock-bootstrap-checkpoint/deploy-20261024T183326Z/record.json. Reinicio solicitado mediante MSI. Resultado fisico pendiente.



## clock_init retorna; sonda tras task_init y thread_init

El propietario confirma reinicio de Clock and core init (6s reset). Queda confirmado el retorno de clock_init desde kernel_bootstrap. No se deduce de ello que las interrupciones de reloj, el planificador en ejecucion ni el userland funcionen.

La siguiente sonda se coloca en la llamada a thread_init de kernel_bootstrap, VA 0xfffffff0072c310c. El tramo conserva thread_group_init, coalitions_init, code_signing_init/code_signing_configuration y task_init originales. Tras retornar thread_init espera seis segundos y solicita PSCI SYSTEM_RESET. El desensamblado guardado en artifacts/xnu-thread-bootstrap-checkpoint/checkpoint-site.disasm.txt verifica el salto al hueco revisado 0xfffffff0073f9560, la llamada original a thread_init, contador y SMC; el renderizador de panic sigue en 0xfffffff0073f95c0. No hay magenta.

Kernel artifacts/xnu-thread-bootstrap-checkpoint/kernel.macho SHA-256 4659cc5965188b4fdbe0bc0bce00331b3cd39e0305d5b1a81b064edc886bb90b. ADT SHA-256 1546e5b688bc1d01b6e05feeed75074249d2076a555d2f0589b169448132d4da. HMAC recalculado tras instrumentacion y correccion BCM2837. Menu Task and thread init (6s reset), argumentos con kt_fixed_zones=120. No hay kernel UFS/GPU nativo ni userland iPadOS.

Despliegue verificado en artifacts/xnu-thread-bootstrap-checkpoint/deploy-20261024T184035Z/record.json. Reinicio solicitado mediante MSI; resultado fisico pendiente.


## thread_init retorna; sonda de creacion del primer hilo de kernel

El propietario confirma reinicio de Task and thread init (6s reset). Queda confirmado retorno de thread_init desde kernel_bootstrap, con task_init y la configuracion de firma de codigo previas. Esto aun no demuestra que un hilo haya comenzado a ejecutarse.

El siguiente tramo conserva restartable_init, workq_init, turnstiles_init, mach_init_activity_id, host_statistics_init y exception_init. kernel_bootstrap llama kernel_thread_create, comprueba su resultado, establece el estado, registra el tiempo/nombre del hilo y libera su referencia adicional mediante thread_deallocate. La nueva sonda llama ese thread_deallocate original desde 0xfffffff0072c32c0 y, solo si retorna, espera seis segundos y solicita PSCI SYSTEM_RESET. El load_context posterior todavia NO se ejecuta en esta variante. Se conserva la rama nativa de panic si kernel_thread_create falla; no se falsea el resultado.

Artefacto artifacts/xnu-first-thread-checkpoint/kernel.macho SHA-256 ebe5aa1d4016f2eab79793ae730085869d58a933fd8796d1edca6b20e5d110ec. ADT enlazado SHA-256 1546e5b688bc1d01b6e05feeed75074249d2076a555d2f0589b169448132d4da. Desensamblado auditado en checkpoint-site.disasm.txt. Se mantienen pantalla de panic, verde/azul sin magenta, kt_fixed_zones=120 y correccion BCM2837. HMAC recalculado tras las modificaciones. Menu First kernel thread created (6s reset). Pendiente de prueba fisica, sin userland iPadOS.

Despliegue verificado en artifacts/xnu-first-thread-checkpoint/deploy-20261024T185050Z/record.json. Reinicio solicitado mediante MSI; resultado fisico pendiente.


## Primer hilo creado; sonda en el hilo de arranque tras sched_startup

El propietario confirma reinicio de First kernel thread created. Se confirma el camino exitoso de kernel_thread_create y el retorno de thread_deallocate que libera la referencia adicional, antes de load_context. Hasta esta prueba no se habia demostrado ejecucion del hilo.

La nueva sonda se situa despues de sched_startup dentro de kernel_bootstrap_thread, VA 0xfffffff0079b5dfc. A diferencia de la anterior, exige recorrer load_context/machine_load_context y ejecutar el cuerpo del hilo de arranque. Conserva current_processor, platform_stall_panic_or_spin e idle_thread_create previos. Si sched_startup retorna, espera seis segundos y solicita PSCI SYSTEM_RESET. No demuestra por si sola interrupciones de reloj funcionales, ejecucion de otros hilos, IOKit ni userland.

Kernel artifacts/xnu-scheduler-checkpoint/kernel.macho SHA-256 a6f2adbbbebda37887f0eba24ace6688b732eb8e227006298f32ff881852a858. ADT enlazado SHA-256 1546e5b688bc1d01b6e05feeed75074249d2076a555d2f0589b169448132d4da. Desensamblado auditado en checkpoint-site.disasm.txt: salto a 0xfffffff0073f9560, BL a sched_startup original, contador y SMC. Panic conservado en 0xfffffff0073f95c0; sin barra magenta. HMAC recalculado tras instrumentacion y correccion BCM2837. Menu Scheduler startup (6s reset), con kt_fixed_zones=120. Pendiente de resultado fisico.

Despliegue verificado en artifacts/xnu-scheduler-checkpoint/deploy-20261024T185947Z/record.json. Reinicio solicitado mediante MSI; resultado fisico pendiente.


## Hilo de arranque ejecutado y sched_startup retorna; sonda IOKit

El propietario confirma reinicio de Scheduler startup. Esto acredita ejecucion de kernel_bootstrap_thread despues de load_context/machine_load_context y retorno de idle_thread_create y sched_startup. No acredita ejecucion de otros hilos ni interrupciones periodicas funcionales.

La siguiente sonda avanza hasta retorno de PE_init_iokit en kernel_bootstrap_thread, VA 0xfffffff0079b5fec. El tramo ejecuta thread_daemon_init, la fase startup 14, thread_bind, mapping_adjust, clock_service_create, device_service_create, phys_carveout_init, kdp_init, alternate_debugger_init, bootprofile_init, la fase startup 15 y generacion temprana de valores aleatorios. No se saltan estas llamadas. Tras PE_init_iokit espera seis segundos y solicita PSCI SYSTEM_RESET. Las fases posteriores y la habilitacion explicita de interrupciones quedan fuera de esta sonda. Si falla, la pantalla de panic se conserva y se acotara el tramo segun el resultado.

Kernel artifacts/xnu-iokit-checkpoint/kernel.macho SHA-256 980c96dec0083122655f1f18ce32788dc5925df4c32d2c2f41302a1f6fa46c48. ADT enlazado SHA-256 1546e5b688bc1d01b6e05feeed75074249d2076a555d2f0589b169448132d4da. Desensamblado guardado en checkpoint-site.disasm.txt, salto revisado al hueco 0xfffffff0073f9560 que llama PE_init_iokit original antes de esperar/reiniciar. HMAC recalculado tras instrumentacion y correccion BCM2837. Mantiene kt_fixed_zones=120 y panic, sin magenta. Menu IOKit init (6s reset). Pendiente de prueba fisica, sin raiz iPadOS ni controladores nativos UFS/GPU.

Despliegue verificado en artifacts/xnu-iokit-checkpoint/deploy-20261024T190426Z/record.json. Reinicio solicitado mediante MSI; resultado fisico pendiente.


## PE_init_iokit retorna; sonda tras habilitar interrupciones

El propietario confirma reinicio de IOKit init. Se acredita retorno de PE_init_iokit y del tramo previo descrito. No se deduce de ese retorno soporte de dispositivos X910 ni disponibilidad de raiz Apple.

La siguiente sonda conserva la comprobacion nativa de interrupciones inicialmente deshabilitadas, ejecuta kernel_startup_initialize_upto(16) y llama ml_set_interrupts_enabled(TRUE). Sitio VA 0xfffffff0079b6004 dentro de kernel_bootstrap_thread. Si retorna, espera seis segundos con la politica de interrupciones que deja la llamada original y solicita PSCI SYSTEM_RESET. La sonda no vuelve a enmascararlas ni salta la fase 16. Un reinicio previsto confirmaria supervivencia de esa ventana, pero no contaria interrupciones entregadas ni demostraria por si solo un temporizador periodico correcto.

Kernel artifacts/xnu-interrupts-checkpoint/kernel.macho SHA-256 85a1daebe091e2ab2c009d2a2b69f749eec46736c2b37191a1cb17a6061098a8. ADT enlazado SHA-256 1546e5b688bc1d01b6e05feeed75074249d2076a555d2f0589b169448132d4da. Desensamblado auditado en checkpoint-site.disasm.txt: w0=1 original y BL de la funcion original desde el hueco revisado. Pantalla de panic conservada; sin magenta, kt_fixed_zones=120, correccion BCM2837 y HMAC actualizado. Menu Interrupts enabled (6s reset). Pendiente de prueba fisica; no ejecuta initialize_screen, commpage ni BSD posteriores.

Despliegue verificado en artifacts/xnu-interrupts-checkpoint/deploy-20261024T191030Z/record.json. Reinicio solicitado mediante MSI; resultado fisico pendiente.


## Habilitacion de interrupciones superada; sonda tras las fases startup

El propietario confirma reinicio de Interrupts enabled. Queda confirmado retorno de la fase 16 y ml_set_interrupts_enabled(TRUE), seguido de la espera de seis segundos. No se ha medido el numero de IRQ recibidas ni se declara validado un temporizador periodico por este resultado.

La siguiente sonda avanza hasta OSKextRemoveKextBootstrap, sitio 0xfffffff0079b6104 dentro de kernel_bootstrap_thread. Mantiene initialize_screen(0,4), vm_commpage_init, vm_commpage_text_init, mac_policy_initmach, vnguard_policy_init, dtrace_early_init, sdt_early_init y kernel_startup_initialize_upto(-1) originales antes de la llamada instrumentada. Si retorna OSKextRemoveKextBootstrap, espera seis segundos y solicita PSCI SYSTEM_RESET. No ejecuta aun mbuf_tag_init, machine_lockdown, kernel_do_post ni bsd_init posteriores. La inicializacion de pantalla puede cambiar la imagen visible.

Kernel artifacts/xnu-startup-complete-checkpoint/kernel.macho SHA-256 18ff792f4ea3e08bdf87a402de3c6b1ec1e055dc1c643b686c9ec3cf0f61c917. ADT enlazado SHA-256 1546e5b688bc1d01b6e05feeed75074249d2076a555d2f0589b169448132d4da. Desensamblado auditado en checkpoint-site.disasm.txt; instrumento confirma llamada original y espera/SMC en hueco revisado, con pantalla de panic y sin magenta. HMAC recalculado tras instrumentacion y correccion BCM2837. Menu Startup phases complete (6s reset), kt_fixed_zones=120. Resultado fisico pendiente, sin userland ni raiz iPadOS.

Despliegue verificado en artifacts/xnu-startup-complete-checkpoint/deploy-20261024T211743Z/record.json. Reinicio solicitado mediante MSI; resultado fisico pendiente.


## Fases startup superadas; sonda inmediatamente anterior a BSD (25 de octubre)

El propietario confirma reinicio de Startup phases complete. Queda confirmado retorno del tramo hasta OSKextRemoveKextBootstrap, con inicializacion de pantalla/commpage y kernel_startup_initialize_upto(-1). No hay aun confirmacion de bsd_init ni userland.

La nueva sonda ejecuta mbuf_tag_init, machine_lockdown, kernel_list_tests, kernel_do_post, su comprobacion nativa de resultado, PE_lockdown_iokit, vm_set_restrictions y kperf_init_early. Sitio 0xfffffff0079b61cc en kernel_bootstrap_thread. Solo si kperf_init_early retorna espera seis segundos y solicita PSCI SYSTEM_RESET. La llamada siguiente a bsd_init, 0xfffffff0079b61d0, queda sin ejecutar en esta variante. No se elimina ningun POST ni se cambia su resultado.

Kernel artifacts/xnu-pre-bsd-checkpoint/kernel.macho SHA-256 8465148cf4e80b671badd3f873bc68da0c3abea337a1b6f9103dc8124622b54a. ADT enlazado SHA-256 1546e5b688bc1d01b6e05feeed75074249d2076a555d2f0589b169448132d4da. Desensamblado auditado en checkpoint-site.disasm.txt. Pantalla de panic conservada, sin magenta, kt_fixed_zones=120, correccion BCM2837 y HMAC recalculado. Menu Before BSD init (6s reset). Pendiente de prueba fisica.

Despliegue verificado en artifacts/xnu-pre-bsd-checkpoint/deploy-20261024T221727Z/record.json. Reinicio solicitado mediante MSI; resultado fisico pendiente.


## Pre-BSD superado; sonda dentro de BSD antes de buscar la raiz

El propietario confirma reinicio de Before BSD init. Se acredita el tramo con kernel_do_post y su comprobacion nativa, lockdown y restricciones de memoria hasta retorno de kperf_init_early. La prueba no habia entrado en bsd_init.

La nueva sonda entra en bsd_init y se coloca tras su llamada a inittodr, VA 0xfffffff0076b67e8, antes de IOFindBSDRoot (0xfffffff0076b6838). El camino contiene configuracion de proc0/credenciales, buffers, IOKitInitializeTime, vfsinit, servicios de procesos/eventos/pthread, subsistemas de red, memorystatus, IOKitBSDInit y net_init_run. Se conservan llamadas y ramas originales; las sondas optativas de APFS/GPU del build no se habilitan por nuevos argumentos. Si inittodr retorna, espera seis segundos y solicita PSCI SYSTEM_RESET. Todavia no busca ni monta raiz ni inicia procesos de usuario.

Kernel artifacts/xnu-bsd-services-checkpoint/kernel.macho SHA-256 e7e8a64171469b466567c6b74cca2871b7a9ab47551fd46a5290cb2afcfc026b. ADT enlazado SHA-256 1546e5b688bc1d01b6e05feeed75074249d2076a555d2f0589b169448132d4da. Desensamblado auditado en checkpoint-site.disasm.txt; instrumento confirma sitio dentro de bsd_init, llamada original y espera/SMC. Panic conservado; sin magenta, kt_fixed_zones=120, correccion BCM2837 y HMAC recalculado. Menu BSD before root search (6s reset). Resultado fisico pendiente.

Despliegue verificado en artifacts/xnu-bsd-services-checkpoint/deploy-20261024T222110Z/record.json. Reinicio solicitado mediante MSI; resultado fisico pendiente.


## BSD antes de raiz superado; seleccion real de disco en RAM

El propietario confirma reinicio de BSD before root search. Se confirma el tramo hasta inittodr dentro de bsd_init, anterior a IOFindBSDRoot. Se cambia de pruebas de inicializacion a entrega de un dispositivo de almacenamiento.

El binario fuente contiene mdevinit/mdevadd/mdevlookup y la ruta original IOFindBSDRoot que lee /chosen/memory-map/RAMDisk, registra un dispositivo md y selecciona rd=md0. No contiene implementaciones de montaje HFS/APFS ni mockfs: no basta con entregar un DMG para montar iPadOS. La configuracion inicial deshabilita NativeRamBlock y NativeUfs. El mdev integrado permite comprobar primero la entrega de una imagen sin escribir nuevas particiones ni compilar un controlador UFS a ciegas.

Nuevo generador tools/prepare_ramdisk_root_adt.py preserva el ADT de memoria enlazada y agrega exclusivamente RAMDisk de 16 bytes cero en el memory-map existente. DarwinBootOwned original rellena direccion/tamano al copiar initrd dentro de su reserva de 512 MiB. Se genera una imagen de transporte de 1 MiB, con marcadores al principio/final y ceros intermedios: NO es filesystem ni raiz iPadOS. Cuatro pruebas host comprueban preservacion exacta del arbol logico y rechazo de truncamiento, datos finales y RAMDisk existente.

La fixture sintetica opcional --ramdisk de HandoffProbe comprueba despues de ExitBootServices direccion/tamano dentro de RAM reservada/TopOfKernelData y todos los bytes de la imagen. QEMU con el DarwinBootOwned real y el nuevo ADT pasa RAMDISK RANGE AND ALL CONTENT, OWNED DRAM MATCHES BOOT_ARGS y contador. Evidencia artifacts/ramdisk-root/qemu/result.txt y serial.log. Esta fixture NO es XNU; solo valida la entrega del loader.

Prueba fisica preparada: kernel fuente instrumentado despues de IOFindBSDRoot dentro de bsd_init, sitio 0xfffffff0076b6838. Argumento nuevo rd=md0 e initrd en la entrada exclusiva. Se conserva el camino original que hace panic si md0 no esta registrado; si IOFindBSDRoot retorna, espera seis segundos y solicita PSCI SYSTEM_RESET. Aun no llama vfs_mountroot ni prueba lecturas de filesystem. Menu RAM disk root selected (6s reset). Las entradas anteriores conservan sus ADT/argumentos propios.

Kernel artifacts/xnu-ramdisk-root-checkpoint/kernel.macho SHA-256 089ff6f7facb1a2df34c7c321cb9f3f8df31e9bc669e6eaf459c9b2dc22dc7e6; ADT 8fc857b003326a40cd62eea228f3bf7ba06fd7460371c8d9647f8b4b7d8c53ed; imagen e86d75419a0b4bf2c9c748566790305e37e3c76b2f465bcd9a3ad8ccf8537818. Mantiene pantalla de panic, correccion BCM2837, HMAC recalculado y kt_fixed_zones=120. Loader inalterado. Despliegue incluye la imagen en el calculo de espacio y verifica sus hashes; config se copia ultima.

Siguiente limitacion real: integrar/controlar un filesystem compatible y el almacenamiento que lo alimenta, ademas de construir el prelink/trust caches y los volumenes exactos de iPadOS. La ventana actual de 512 MiB sirve para bootstrap y esta imagen minima; no se presenta como capacidad suficiente para un sistema iPadOS completo en RAM. UFS requiere controlador XNU propio, distinto del UFS de UEFI.


El primer intento de despliegue del disco en RAM se detuvo antes de copiar por falta de espacio en ESP (5260 bloques de 4096 bytes libres). Se retiraron exclusivamente siete pares kernel/ADT antiguos que no aparecen en el menu actual: mmu-reset, platform-reset, vm-reset, serial-reset, kprintf-inner-reset, kprintf-return-reset y console-before-reset. Antes de retirar se verificaron hashes identicos en la tablet y en las copias locales conservadas; se verifico tambien la preimagen del menu. No se retiro ningun fichero referenciado por el menu. Auditoria artifacts/storage-esp/retire-tests-20261024T223107Z/record.json y retire.sh. Despues quedaron 41856 bloques libres de 4096 bytes; se reintenta el despliegue.

Disco/ADT/kernel/menu desplegados y verificados: artifacts/xnu-ramdisk-root-checkpoint/deploy-20261024T223136Z/record.json. Reinicio solicitado mediante MSI; resultado fisico pendiente.


## md0 seleccionado; primer modulo Apple APFS

El propietario confirma reinicio de RAM disk root selected. La siguiente variante integra APFS original y su cierre de dependencias del IPSW 21H461, con proveedor criptografico original seleccionado y comprobado en QEMU. El registro VFS y montaje siguen pendientes: QEMU observa carga exitosa pero no registro APFS en este punto. Detalles, hashes y limites en docs/apfs-module-load-20261025.md. Solo barra verde; sin azul ni magenta, con panic conservado.


## APFS carga en X910; volumen real montado en QEMU

El propietario confirma reinicio de Apple APFS module load. Se extrae RestoreRamDisk original de 176 MiB, sin modificar sus bloques. Al avanzar BSD, APFS se registra y vfs_mountroot devuelve 0 en QEMU; el candidato exacto con sonda de montaje pasa tambien. Detalles en docs/apfs-mount-20261025.md. La prueba fisica queda pendiente. No es el sistema principal ni SpringBoard.
