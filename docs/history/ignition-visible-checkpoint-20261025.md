# X910: checkpoint visible de libignition

## Foto recibida

Tras seleccionar Continue with native PAN, el propietario ve barras verde/azul/magenta y el menu retenido, sin cambios posteriores. Las barras acreditan entrada y paso por la sonda de MMU; no permiten confirmar continuacion a EL0 o libignition en esta variante. No se traslada automaticamente el resultado de QEMU a hardware.

## Diagnostico acotado

Se conserva el mismo kernel fuente PAN y los componentes originales Apple. La nueva sonda intercepta la entrada nativa __bcopyin. Solo cuando la copia contiene el prefijo exacto de 8 bytes Darwin I (inicio de Darwin Ignition Sequence), PMGR stage=5/status=0 y trust cache cargado, muestra un diagnostico y se detiene. En rutas no coincidentes ejecuta la instruccion original desplazada y continua. No se falsea el resultado de una llamada ni se altera codigo ejecutable Apple.

La lectura del prefijo ocurre dentro de la ventana normal PAN=0 de copyio. Se exige longitud >=8 y que los ocho bytes no crucen pagina, se excluyen direcciones de kernel y se consulta AT S1E1R/ISB/PAR_EL1 antes de leer. Se reutilizan solo los 192 bytes de las dos antiguas sondas de colores, restaurando sus instrucciones originales desde el CI inmutable. El renderizador diagnostico ya validado se conserva; no se llama a panic ni se fuerza reinicio.

Texto esperado: X910 LIBIGNITION REACHED / DIAGNOSTIC - NOT IPADOS DESKTOP. La parada tras ese texto es deliberada y no equivale a escritorio ni a inicializacion completa de launchd.

## Cualificacion independiente

Generador tools/prepare_pmgr_el0_checkpoint.py --ignition-screen. Candidato artifacts/xnu-ignition-screen-checkpoint/kernel.macho SHA256 22da89508fc817aeadc3f94fc85bc5b1d3c3371e7d91bfba426713cf528583aa. Pasa otra vez el audit final de 340 slots PMGR y codigo original Apple. QEMU sin vmm-present verifica la coincidencia real en el write original, llega al renderer y comprueba sus dos marcadores al terminar de dibujar. Se guarda y revisa visualmente el framebuffer completo de 800x600: qemu-screen/screen.png. Resultado screen_qualified=true, sin panic ni error del observador.

## Despliegue

Para conservar espacio se reemplaza solo el kernel PAN actual, cuyo SHA256 53058c1c... se comprueba contra su copia exacta preservada localmente en artifacts/xnu-apfs-pmgr-pan-candidate/kernel.macho. Se guardan el menu anterior y los hashes; config final se escribe al terminar y verificar los archivos. Los otros controles permanecen. No se escriben boot/GPT/Ubuntu. Despliegue verificado y reinicio solicitado; resultado fisico pendiente.

Registro final: artifacts/xnu-ignition-screen-checkpoint/deploy-20261025T122142Z/record.json. Kernel, ADT, trust cache y configuracion verificados en destino; marcador de solicitud de reboot emitido. Primera entrada: X910 - libignition visible checkpoint.


## Confirmacion fisica por fotografia

El propietario aporta foto que muestra X910 LIBIGNITION REACHED / DIAGNOSTIC - NOT IPADOS DESKTOP. Queda confirmado el checkpoint en X910: el proceso init de restauracion ejecuta el codigo Apple que emite el banner de libignition y el kernel accede al buffer de usuario con PAN controlado. La parada es deliberada en la sonda, no un bloqueo observado de la continuacion original. No acredita inicializacion completa de launchd ni arranque del sistema principal.

Lectura de la foto: TCR=0x00000022a51a251a, SCTLR=0x000000003454593d, pages=0x10787, free=0xf234. Referencia de imagen: C:/Users/agcar/AppData/Local/Temp/codex-clipboard-d6e46363-3344-4790-9053-c08ee2f88ea7.png. Registro de despliegue actualizado con physical_ignition_confirmed=true.

Siguiente investigacion: dejar continuar el kernel sin sonda y localizar la espera posterior de libignition, observando las solicitudes sysctl y el estado real del proceso. Los volumenes principales OS/SystemOS siguen pendientes; no se presupone que instalarlos sea suficiente sin diagnosticar esa espera.
