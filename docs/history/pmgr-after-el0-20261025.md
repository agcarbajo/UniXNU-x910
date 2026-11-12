# X910: continuacion despues del primer SVC de EL0

El propietario confirma el reinicio condicionado del candidato 2b5e3820 (primera llamada Mach desde ARM64/EL0t, PMGR publicado y trust cache cargado). Se registra en el despliegue anterior y en README. No acredita inicializacion completa de launchd.

## Observacion sin reinicio

Kernel normal 844fc29b, mismo proveedor PMGR y trust cache. tools/observe_pmgr_after_el0_qemu.py deja continuar las llamadas; no usa vmm-present ni modifica registros/memoria. Evidencia artifacts/xnu-apfs-pmgr-candidate/qemu-after-el0/.

Secuencia observada: mprotect (74), mach_thread_self (-28), mach_reply_port (-26), thread_selfid (372), shared_region_check_np (294). PC de usuario valido y CPSR EL0t. Tras 65 segundos se captura una detencion en __bcopyin+0x18 (ldp desde direccion de usuario), llamado por backtrace_user durante la ruta de excepciones. PSTATE capturado 0x60400204 tiene PAN=1. Otra observacion previa se habia agotado en __bcopyout.

## Hipotesis y cambio fuente

El perfil actual estaba basado en BCM2837/Cortex-A53 sin CONFIG_XNU_NATIVE_PAN. En copyio.c los accesos controlados a usuario solo bajan y restauran PAN si __ARM_PAN_AVAILABLE__ esta definido. La configuracion sheng ya habilita CONFIG_XNU_NATIVE_PAN=y y el parche upstream native-arm-pan.patch activa ese contrato. No se desactiva PAN globalmente: se compila el acceso controlado normal de XNU y se mantiene la proteccion fuera de copyin/copyout.

Se habilita CONFIG_XNU_NATIVE_PAN=y en la rama CI sheng-security-trustcache, commit e9440ea. Run 40189991987. Mantiene PMGR, trust cache, cache de hashes y panic por DT. El build upstream aplica -march=armv8.1-a a copyio/pcb/platform_tests. Pendiente comprobar el binario y repetir QEMU antes del despliegue fisico.

El MSI no responde por SSH al comenzar esta iteracion. Se ha pedido al propietario que lo conecte con la tablet en TWRP; se continua el trabajo local mientras tanto.


## Control de la causa

tools/observe_pan_fault_control_qemu.py con el kernel anterior se detiene en sleh_synchronous por un Data Abort del mismo EL: ESR=0x9600000f (permission fault nivel 3), FAR=0x16f0b1b30, PC=__bcopyin+0x18, estado previo 0x60400204 (PAN=1). Se obtiene despues de las mismas llamadas iniciales de usuario. Evidencia artifacts/xnu-apfs-pmgr-candidate/qemu-pan-fault-control/. El observador no escribe registros ni memoria. Esto confirma el fallo de acceso de usuario con PAN activado; falta comprobar que el kernel recompilado lo resuelva.

El MSI vuelve a responder; TWRP 3.7.1_12-0 confirmado tras el aviso del propietario.


## Kernel PAN y continuacion real en QEMU

CI 40189991987 completo, fuente SHA256 219da45bfc6b3fa7241a4ad8f1b345121ec2059e52fb7aea361338dc7f151b5a. Candidato prelinkado artifacts/xnu-apfs-pmgr-pan-candidate/kernel.macho SHA256 53058c1c19f3db13df5fa722d2dfaf2903aea11f122acda740dbd8722ca8eaa4. ADT 3e87ae20411089f80c88852b5837a8fc235ecc21292a8ddaa7b92bf9d60f28d4. Trust cache c9e50d678793ecaf8329ce022856c23c27775333181becb130c73ea93f376d17.

El generador exige MRS PAN y las dos escrituras de control en cada funcion copyin/copyout del binario real. Pasa tambien el audit final de 340 slots PMGR y del codigo Apple original. Sin vmm-present se supera shared_region_check_np (el antiguo punto 3) y se observan 31 llamadas BSD junto a llamadas Mach de asignacion/mapeo. La observacion acotada de 40/65 segundos termina en espera del kernel (WFI/idle), sin panic ni fallo de permisos con PAN. No se interpreta ese timeout como inicializacion completa del proceso.

Evidencia valida principal: qemu-after-el0/result.json (observer_error=false, unix_syscalls_observed=31, pan_permission_abort_observed=false). Primera continuacion independiente: qemu-after-el0-first-continuation. Se conservan dos observaciones de diagnostico incompletas: qemu-invalid-signed-address-filter (FAR de kernel interpretado como signed; corregido a comparacion unsigned) y qemu-write-capture-signed-error (puntero GDB signed rechazado por Python; corregido a mascara de 64 bits). Ninguna acredita arranque completo ni se usa para cualificar.

## Mensajes originales del proceso

El acceso GDB al buffer de write desde EL1 esta impedido por PAN; no se cambia PSTATE para leerlo. tools/observe_dyld_writes_qemu.py se detiene en __bcopyin, dentro de la ventana de acceso normal con PAN bajado por el kernel. Asi se leen los mismos bytes que el kernel copia, con breakpoints hardware y sin alterar estado del guest.

Se capturan los mensajes originales: Darwin Ignition Sequence Version 1.0.0, libignition_core/RELEASE_ARM64; ignition level 0x5; force dylib root 0x0; halt after stage n/a. Esto es ejecucion de inicializacion de libignition del proceso init de restauracion. No es el sistema principal ni SpringBoard; sigue sin comprobarse finalizacion de launchd. Evidencia qemu-dyld-writes/gdb.log.

## Espacio de la ESP

Antes del despliegue quedaban 9016 bloques de 4096 bytes, insuficientes. Se retira solo el antiguo gate APFS/trustcache anterior a PMGR, que carecia de la propiedad AMFI. Cada kernel/ADT/trustcache se verifica por SHA contra los archivos conservados en artifacts/xnu-apfs-trustcache-gated. Se actualiza el menu para eliminar la referencia antes de borrar esos tres archivos. Se conserva el checkpoint EL0 confirmado y las otras entradas de control. Auditoria: artifacts/storage-esp/retire-pre-pmgr-20261025T120106Z/record.json; 22215 bloques libres. No se escriben boot/GPT/Ubuntu.

Menu de la nueva continuacion: iPadOS 17 - Continue with native PAN. No lleva reinicio de diagnostico. Despliegue verificado; prueba fisica pendiente.


## Despliegue final

Instalado y leido de vuelta con hashes correctos: artifacts/xnu-apfs-pmgr-pan-candidate/deploy-20261025T120148Z/record.json. Configuracion d0979a013c3eb63652aee7c9285ad065574ab374f526ab7e4085611ff0fdc507. Se solicito sync/reboot con marcador previo; el transporte ADB puede cerrarse durante el reinicio. El propietario debe seleccionar Continue with native PAN, dejar aproximadamente un minuto y fotografiar el estado final. Sin reinicio de diagnostico en esta variante; resultado fisico pendiente. Boot/GPT/Ubuntu intactos.
