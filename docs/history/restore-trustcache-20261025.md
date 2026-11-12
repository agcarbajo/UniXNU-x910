# Caché original de restauracion v1

La foto del propietario confirma X910 IGNITION COMPLETE; se registra en docs/ignition-aes-20261025.md. La continuacion QEMU del kernel normal denegaba libSystem.B.dylib porque su cdhash da8ff8dc9c36ad0d2c20483edf2faf87a2672a40 no existe en StaticTrustCache ni SystemTrustCache del OS principal. Si existe como entrada alineada en RestoreTrustCache original del mismo IPSW (267 hashes, formato v1).

Se conserva integro ese modulo original, incluidos version, UUID, hashes, tipos y flags. Se suministra como primer modulo estatico para el ramdisk real de restauracion. Sidecar SHA 9db1cff4d2a0cd10c625d97f71b018f76b0a5ec405a956f3f0846ceed2b50c8e. No conversion a v2 ni incorporacion de hashes propios.

DarwinBoot original limitaba su validador a v2/entradas 24 bytes. Se crea copia aislada del cargador con v1/22 y v2/24, limites y orden estricto, sin aceptar otras versiones ni alterar la transicion DarwinEnter (148 bytes identicos a v26). Build tools/build_darwinboot_owned_tcv1.py, output artifacts/darwinboot-owned-tcv1. SHA 47b350e309771afd362b40d1daa19630e7e85fb988afe63a0ccef2cc5ac96a54. El artefacto del cargador anterior se conserva intacto.

Se ejecuta el codigo C real del validador con los tres modulos originales y siete casos corruptos (version, limites, offset, truncado, tipo de hash y orden/duplicados). Pasan los diez casos; los corruptos se rechazan. Resultado validator-results.json. El parser original del kernel/AMFI acepta el modulo v1 en QEMU, sin modificaciones de politicas.

## Continuacion observada

Kernel normal d8843acdc9364d63e923b912c0698358036941ab6787e5c782abe4544e8d3760, sin parada artificial. Todos los ejecutables y el kernel fuente son identicos al candidato AES normal ya auditado. El unico cambio funcional es suministrar el modulo correcto mediante el validador compatible. QEMU sin vmm-present carga numerosas bibliotecas y supera el antiguo error de libSystem. Llega a un fallo posterior, registrado exactamente en panic_with_options: initproc failed to start, namespace 7, subcode 1, _container_init(): sandbox_get_container_expected() failed: %d.

No se deduce launchd main de este punto: libSystem puede fallar en inicializadores antes de main. El Sandbox original no figura aun en la clausura minima; investigar su integracion y su registro real, no sustituir el resultado de la llamada. El board upstream sheng incluye com.apple.security.sandbox.

Observaciones artifacts/xnu-apfs-aes-restore-tc/qemu-restore-panic y qemu-restore-continuation. La primera observacion de 45s corta mientras se cargan bibliotecas y no es un resultado de arranque. El observador de copyin puede capturar buffers ajenos si conserva ultimo numero BSD a traves de Mach; en la segunda variante se limpia ese estado. No se usan esos buffers para inferir exito.

Nueva prueba fisica: config/x910-restore-trustcache.toml, primera opcion iPadOS 17 - Restore trust cache / continue. El cargador nuevo tiene nombre EFI propio DarwinBootRestore.efi; el anterior sigue preservado. Continuan las opciones antiguas v2. No hay nueva escritura boot/GPT/Ubuntu. Resultado fisico pendiente.

Despliegue verificado artifacts/xnu-apfs-aes-restore-tc/deploy-20261025T131317Z/record.json: SHA kernel, ADT, trustcache, cargador y menu leidos en destino; sync y marcador X910_RESTORE_TC_REBOOT_REQUESTED observados. Se solicita reinicio, resultado fisico pendiente.

## Retorno inmediato en hardware y seleccion del cargador

El video 20261025_143845.mp4 muestra retorno casi instantaneo al menu, sin evidencia de entrada al kernel. No se infiere ningun avance nuevo en hardware de esa prueba. El mensaje de estado queda fuera del encuadre, por tanto no se atribuye al video un codigo de error concreto.

Se identifica una diferencia no cubierta por la primera cualificacion: DarwinBootEntry devuelve EFI_ALREADY_STARTED si existe cualquier proveedor del protocolo UniXNULoader. Con el cargador anterior ya instalado, el nuevo no se activa y LocateProtocol usa el que solo acepta v2. Control QEMU reproduciendo expresamente ese orden: qemu-loader-old-first-control/serial.log muestra start failed: Already started y boot refused: Compromised Data, sin llegar al kernel. Esto reproduce el sintoma, sin demostrar aun el estado interno de protocolos de la tablet.

Correccion aislada artifacts/darwinboot-owned-restore-select, script tools/build_darwinboot_restore_select.py: el driver elegido explicitamente enumera los proveedores del protocolo; solo admite cero o uno, comprueba revision y Boot, y sustituye el unico proveedor previo con ReinstallProtocolInterface. Conserva interfaz/handle anteriores y los restaura al descargar el driver. Rechaza multiples proveedores ambiguos. La ruta sin proveedor instala la interfaz normalmente. No se cambia el kernel, trust cache ni la transicion DarwinEnter. Ante error de Boot limpia la consola y mantiene el diagnostico 8 segundos antes de volver, para que no quede tapado inmediatamente por el menu.

QEMU positivo con el mismo proveedor antiguo cargado primero: qemu-loader-old-first-fixed/serial.log muestra TC1/TC2 active, prior=1, entrada, carga del trust cache original, APFS, exec y primera SVC original de init. Termina por checkpoint del observador, no por timeout. El control anterior no llegaba a EL0. Restauracion al descargar revisada en codigo pero no ejercitada en este arranque; no se afirma cualificacion runtime de ese callback.

Nuevo loader SHA 4d95afed8c94d1da23dc29c5fa019f03e3b001654d884edcd9959f039f265220. La instalacion cambia exclusivamente EFI/UniXNU/X910/DarwinBootRestore.efi despues de comprobar los cinco hashes del despliegue anterior; artefacto anterior preservado. Resultado fisico de la correccion pendiente.

Loader corregido instalado y SHA leido en destino. Se observa marcador X910_RESTORE_SELECT_REBOOT_REQUESTED y se solicita reinicio; pendiente confirmacion del propietario.

## Confirmacion fisica tras seleccion del cargador

Foto codex-clipboard-b9c8b360-3e3d-4856-9b5a-84da1ba1f8ac.png confirma entrada al kernel y panic initproc failed to start, namespace 7/subcode 1, _container_init(): sandbox_get_container_expected() failed: %d. Coincide con el fallo posterior observado en QEMU y ya no retorna inmediatamente al menu. No acredita launchd main ni escritorio.
