# Primer modulo APFS original para X910

25 de octubre de 2026. El propietario confirma reinicio de la prueba RAM disk root selected: XNU retorna de IOFindBSDRoot con `rd=md0` y una imagen entregada por DarwinBoot. No se ha montado un filesystem ni ejecutado userland.

## Componentes reales del objetivo

`tools/fetch_x910_ipados17_inputs.py` usa la lectura por rangos del IPSW oficial de Apple fijado por UniXNU-sheng: iPad7,1 / j120ap / iPadOS 17.7.11 / 21H461. Descarga localmente kernelcache, DeviceTree y dos trust caches; no publica archivos ni cambia repositorios remotos. El kernelcache ARM64 descomprimido coincide con el pin `f18b4df865405f2a287b84977d7aca745e056d656d9fc9df1662970ce2969de7`.

La inspeccion del DeviceTree original confirma `/chosen/crypto-hash-method=sha2-384`, que el ADT X910 ya contenia. Evidencia: `artifacts/xnu-ipados17-inputs/ipsw/21H461/target-dt-evidence.json`. Los headers del IPSW identifican un RestoreRamDisk con payload APFS de aproximadamente 176 MiB; solo se ha inspeccionado su cabecera, no se ha montado ni instalado. OS/SystemOS completos siguen sin descargarse.

El prelink de APFS y su cierre de dependencias se puede realizar con Python en WSL sobre el kernel fuente existente. `tools/prepare_apfs_load_candidate.py` conserva los bytes ejecutables originales de todos los componentes Apple, verifica sus hashes tras el enlace y valida la geometria final para DarwinBoot. Extent de carga: 70.197.248 bytes; fichero: 53.948.416 bytes. No incorpora GPU ni UFS nativos.

## Proveedor criptografico y resultados de QEMU

La primera combinacion fallo en el assert `!prng_ready`: se inicializaban tanto el proveedor fuente de bootstrap como el original preenlazado. En esta variante exclusiva de root/prelink se selecciona el proveedor original: el prologo fijado de `source_corecrypto14_bootstrap` se cambia a RET. Las imagenes anteriores conservan su proveedor fuente. Esto representa la seleccion que un futuro build debe expresar deshabilitando el inicializador fuente; no se eliminan asserts de PRNG ni se modifica el codigo POST de Apple. Las rutinas fuente permanecen en el binario, pero su inicializador EARLY_BOOT deja de ejecutarse por segunda vez.

`tools/test_apfs_load_qemu.py` arranca el candidato exacto a traves de UniXNU/DarwinBootOwned y observa con breakpoints, sin escribir estado del guest. Confirma entrada del corecrypto original, constructores y entrada original de APFS, resultado de carga 0, PRNG listo y tabla criptografica perteneciente al componente Apple. El ADT del emulador describe sus recursos reales; no sustituye la validacion fisica X910.

**Limite observado:** en este punto APFS no aparece en `vfsconf`: tanto el indicador del probe como un recorrido independiente de la lista dan cero. Por ello el resultado positivo es carga del modulo, no registro VFS ni montaje. Una observacion posterior a IOKitBSDInit tampoco produjo un resultado positivo antes de detenerla. Se conserva la evidencia de candidatos previos; falta resolver la ruta de registro y su relacion con el dispositivo/volumen real, sin atribuirle todavia una causa definitiva.

## Prueba fisica preparada

Menu: `Apple APFS module load (6s reset)`. Se habilita el probe fuente existente `offline-apfs-load=1`. Tras su checkpoint se comprueban carga exitosa, inicializacion criptografica y PRNG antes de esperar seis segundos y solicitar PSCI SYSTEM_RESET. Si falla una condicion, la sonda no reinicia; el panic original sigue teniendo renderizador.

Para alojar las comprobaciones se reutiliza tambien el hueco de la barra azul y se restaura el salto original de entrada. **Solo queda la barra verde de DarwinBoot; azul y magenta se omiten en esta variante.** El renderizador de panic conserva su intervalo, sin solaparse con la sonda. HMAC actualizado despues de las modificaciones del kernel fuente; codigo Apple inalterado.

Kernel SHA-256 `3a0015d9dc2a3a3d8674c38e9486cd5092e75dd6f8edbb3030486ee5e5aea5df`. ADT SHA-256 `1546e5b688bc1d01b6e05feeed75074249d2076a555d2f0589b169448132d4da`. Artefactos y observacion: `artifacts/xnu-apfs-load-checkpoint/`, con `qemu/result.json` y `qemu/gdb.log`. `apfs_vfs_registered=false` y `filesystem_mounted=false` son limites explicitos del informe.

Despliegue de kernel/ADT/menu verificado en artifacts/xnu-apfs-load-checkpoint/deploy-20261024T225711Z/record.json. Reinicio solicitado por MSI; resultado fisico pendiente.


Actualizacion: el propietario confirma reinicio de la prueba de carga en X910. La investigacion posterior con el volumen real ha observado registro VFS y montaje correcto en QEMU; ver docs/apfs-mount-20261025.md. La ausencia temprana de registro queda acotada al punto de observacion anterior.
