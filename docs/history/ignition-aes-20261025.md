# Image4 ignition y NativeAES

La continuacion sin sonda, sin vmm-present, llega a la consulta original security.mac.img4.ignition_blob. Se observa name2oid con el nombre real y sysctl_root con MIB (102,101,118,100). El proceso se duerme dentro del handler AppleImage4: caller 0xfffffff004a94998, enlazado al gate wait del kernel. No se ha alterado ningun registro ni resultado del invitado.

Observacion: artifacts/xnu-apfs-pmgr-pan-candidate/qemu-ignition-wait/gdb.log y ignition-wait-analysis.json. El observador de thread_block incluye esperas de otros hilos; no se confunde la CPU idle con el hilo init.

El upstream documenta la misma ruta en scripts/check-image4-service-checkpoints.py: falta el servicio IOAESAccelerator antes de publicar el blob. El numero dinamico del primer OID varia entre builds. Su NativeAES ofrece claves software AES-CBC, pruebas NIST 128/192/256 y rechazo explicito de claves hardware; no simula claves Apple.

Se integra el submodulo fijado a a34964b8c2fec2e83c8e4f68fb7d6fb7e4b2227b y sus bindings registrados para el kernelcache original fijado, conservando objetos para auditoria local. CI 40193990082, commit bcd0f06. La seleccion del proveedor crypto prelinked se realiza por configuracion de compilacion, como requiere NativeAES upstream. Pendiente compilacion, auditoria final de ABI y ejecucion QEMU; no hay nueva cualificacion fisica todavia.

## Compilacion y resultado QEMU

CI 40193990082 finaliza correctamente; source SHA a3bed8dd1cb6724a7fbc3da8c9257a41db195b5e43da7f363a24e56cae81ac95. El perfil omite source_corecrypto14_bootstrap por configuracion y usa el proveedor Apple prelinked, sin parchear checks POST ni sus ejecutables. Se adapta la preparacion para no llamar al sellador del proveedor fuente ausente.

Candidate normal artifacts/xnu-apfs-pmgr-aes-candidate/kernel.macho SHA d8843acdc9364d63e923b912c0698358036941ab6787e5c782abe4544e8d3760: pasa auditoria final de 181 slots AES y 340 PMGR, imports originales fijados y codigo Apple intacto. QEMU sin vmm-present muestra los mensajes originales de configuracion, hello y goodbye: ignition sequence complete. Despues dyld rechaza /usr/lib/libSystem.B.dylib por firma invalida (errno=1), cdhash consultado da8ff8dc9c36ad0d2c20483edf2faf87a2672a40. No se atribuye a esto un arranque completo de launchd.

El observador antiguo solo rompe en _panic; otras rutas llegan directamente al renderizador diagnostico. Por eso panicked=false y un timeout no acreditan ausencia de panic. Aqui se observa el renderizador a 0xfffffff0073e95d4 y se conserva la denegacion textual original de dyld. El contador impreso esta limitado a 48, no es el total de syscalls.

## Prueba visible para X910

Se prepara artifacts/xnu-ignition-complete-v2/kernel.macho SHA 5b3d92c36f0d1bfe8725c03a7bb95149e25f4614ea2aca0dde9493bd9d9463a4. Sonda en __bcopyin: longitud 25 y comparacion de los primeros 24 bytes exactos nition sequence complete, dentro de ventana PAN nativa, comprobacion AT/PAR y de no cruzar pagina. Exige native_aes_kat_status=1 y native_aes_registered=1 junto con trust cache cargado. No cambia el resultado de ninguna llamada Apple. Muestra X910 IGNITION COMPLETE y se detiene deliberadamente.

La primera variante de sonda comparaba longitud 24: no coincidio y llego al fallo posterior, se conserva como control local no instalado en artifacts/xnu-ignition-complete-checkpoint. Se corrige a los 25 bytes reales del write (incluido newline); la version v2 pasa los audits de nuevo, alcanza la sonda desde el proceso real y valida los marcadores finales del framebuffer. Se renderiza y revisa visualmente qemu-screen/screen.png. No hay escritorio iPadOS.

Siguiente dependencia: explicar el rechazo original de firma de libSystem del ramdisk y suministrar correctamente la confianza requerida por ese volumen, sin desactivar AMFI ni editar ejecutables Apple. OS/SystemOS principales y almacenamiento nativo siguen pendientes.

## Despliegue

Instalacion por SSH agcar@msi-arturo y ADB serial <adb-serial> verificada: artifacts/xnu-ignition-complete-v2/deploy-20261025T125416Z/record.json. Se reemplaza solo el kernel anterior preservado localmente; menu escrito al final, hashes de kernel/ADT/trustcache/config comprobados. No se escribe boot, GPT ni Ubuntu. Se observa marcador X910_IGNITION_COMPLETE_REBOOT_REQUESTED antes de desconexion USB. Resultado fisico pendiente. Primera opcion: X910 - Native AES / ignition complete. Pantalla esperada X910 IGNITION COMPLETE; parada diagnostica deliberada.

## Confirmacion fisica

Foto codex-clipboard-16a94618-40fa-48e6-9578-532f24ff42c3.png: X910 IGNITION COMPLETE, TCR 0x22a51a251a, SCTLR 0x3454593d, pages 0x107d2, free 0xf27f. Confirma el mensaje final original de libignition y los predicados AES KAT/registered=1 en X910. Parada deliberada; no acredita launchd main, escritorio ni la denegacion posterior vista solo en QEMU.
