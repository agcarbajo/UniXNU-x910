# Primera raiz APFS real: volumen de restauracion 17.7.11

25 de octubre de 2026. El propietario confirma reinicio de Apple APFS module load en X910: carga del modulo original y proveedor criptografico comprobados fisicamente. El siguiente objetivo es montar un volumen real; no iniciar aun el iPadOS principal.

## Volumen original

Se extrae del mismo IPSW fijado 21H461 el componente RestoreRamDisk, `044-75545-038.dmg`. Su contenedor IM4P contiene directamente APFS, sin modificar sus bloques. La imagen tiene 184.549.376 bytes (176 MiB), bloques de 4096 bytes y 45.056 bloques. El NXSB y la geometria coinciden con su longitud.

- Contenedor IM4P SHA-256: `5292e46076a5a2b5e1daf3b7b7c45a24fa4137becf01cca7e8d71c175680a42b`.
- Imagen APFS SHA-256: `aadb59ed21a8f0218a348f070913ab5a7679805c58408534d811170871f1fc05`.
- Evidencia: `artifacts/xnu-ipados17-inputs/ipsw/21H461/restore-apfs.json`.

Es el volumen de restauracion del iPad objetivo, no OS/SystemOS del sistema principal. No se han creado volumenes Apple en la UFS ni modificado Android/Ubuntu. DarwinBoot copia esta imagen desde la ESP a su reserva de RAM y XNU la recibe como md0.

## Registro y montaje observados

Se preparo primero un kernel preenlazado sin reinicio forzado para observar la secuencia completa. Al dejar avanzar BSD con la imagen real, QEMU ejecuto `vfs_fsadd` desde codigo original APFS y, despues, `vfs_mountroot` retorno 0. Un recorrido independiente de `vfsconf` encontro la entrada apfs. Por tanto, el indicador del probe temprano (`native_apfs_registered=0`) era una observacion anterior al registro, no una prueba de que APFS nunca pudiera registrarse. La personalidad original `com_apple_filesystems_apfs` depende del recurso IOBSD; la secuencia de matching puede continuar despues del checkpoint temprano.

La variante fisica exacta tambien pasa esta prueba. Evidencia: `artifacts/xnu-apfs-mount-checkpoint/qemu/gdb.log` y `qemu/result.json`. El observador no escribe registros ni memoria del guest: usa breakpoints en las entradas originales y en la sonda. Confirma constructores/entrada APFS, registro real, resultado de montaje 0 y proveedor criptografico original inicializado con su tabla dentro del componente Apple. El ADT de QEMU describe recursos de QEMU; el resultado no sustituye la prueba fisica Samsung.

## Candidato para la tablet

`tools/prepare_apfs_mount_candidate.py` conserva la seleccion del proveedor Apple y el codigo ejecutable original de sus componentes. La sonda llama a `vfs_mountroot` desde su sitio original de bsd_init (`0xfffffff0076b6884`). Solo espera seis segundos y solicita PSCI SYSTEM_RESET si el montaje devuelve 0 y las comprobaciones de carga/crypto pasan. No transforma un error en exito. Si una condicion falla, permanece detenido; panic conserva su renderizador.

Menu nativo: **APFS restore volume mount (6s reset)**. Argumentos: `-v debug=0x14e cpus=1 kt_fixed_zones=120 offline-apfs-load=1 rd=md0`. Solo barra verde; el espacio de las barras azul/magenta se reutiliza para la sonda. Todavia no se ejecuta el userland principal ni SpringBoard.

- Kernel SHA-256: `d1b8ef16e7d15ef537ac7c2a959295e1d922d30d41660fa9f3a4985b23397c66`.
- ADT SHA-256: `8fc857b003326a40cd62eea228f3bf7ba06fd7460371c8d9647f8b4b7d8c53ed`.
- Kernel, ADT y volumen: `artifacts/xnu-apfs-mount-checkpoint/`.

El montaje en RAM evita por ahora necesitar un controlador UFS dentro de XNU. No valida acceso UFS despues de ExitBootServices. La reserva permanece en 512 MiB: es una prueba acotada con este volumen pequeno, no una propuesta para alojar todo iPadOS en RAM.

## Despliegue

La ESP se compacto conservando las pruebas recientes APFS y md0, el candidato fuente normal y Return to firmware. Antes de retirar cada kernel/ADT antiguo se comprobaron hashes identicos contra copias locales conservadas; se guardo el menu anterior. Auditoria: `artifacts/storage-esp/compact-20261024T230739Z/record.json`. Despues quedaron 106.855 bloques libres de 4096 bytes.

El volumen grande se transmite a RAM de TWRP en fragmentos ASCII acotados de un gzip local. Cada fragmento valida hash y longitud antes de anexarse; despues se descomprime y verifica el hash completo de la imagen. Todos los comandos pasan por MSI/SSH, sin archivos persistentes en ese PC. El menu final se instala despues de verificar kernel, ADT y volumen en la ESP. Boot y GPT no se escriben.


Observacion adicional independiente durante la transferencia: el candidato sin reinicio tambien llega a load_init_program en QEMU, con la raiz APFS registrada. Evidencia artifacts/xnu-apfs-root-candidate/qemu-init-program/. Esto solo confirma llegada a la rutina que inicia el programa init, no ejecucion de launchd ni EL0. Se obtuvo tambien RestoreTrustCache del mismo IPSW para estudiar la siguiente fase; no se ha incorporado a la prueba fisica de montaje.

Despliegue de kernel, ADT, volumen completo y menu final verificado: artifacts/xnu-apfs-mount-checkpoint/deploy-20261024T230849Z/record.json. El propietario confirma el reinicio condicionado de seis segundos: montaje APFS en la tablet superado. Esto no demuestra ejecucion de launchd.
