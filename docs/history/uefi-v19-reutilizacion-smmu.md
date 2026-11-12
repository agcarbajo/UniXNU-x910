# v19: permitir la reutilización de una entrada SMMU retirada

## Resultado físico v18

Vídeo `5969809678773788291.mp4`, 26,54 s con un corte indicado por el usuario, SHA256 `d59643deed13297ad495b6d30fef9e13af9e66f31cb861e62001180937801147`. [Fotograma final](../artifacts/diagnostics/20261023-v18/end.png), [secuencia](../artifacts/diagnostics/20261023-v18/contact.png).

Después de cargar controladores, se ve la apertura del gestor de arranque y la carga de su aplicación. La pantalla termina con rechazos repetidos `X910 SMMU guard failure: stage=8 value=9`, `UFS READ ... -5`. La etapa 8 de v17 comprueba S2CR0 y exige cero. Esta lectura confirma que S2CR0 ha cambiado a 9; el vídeo no muestra el valor contemporáneo de SMR0, por lo que todavía no prueba a qué stream pertenece la entrada.

La guarda añadida por nosotros conservaba una condición incorrecta después de la retirada: un SMR inválido no utiliza su S2CR, y el controlador puede reutilizar ese slot para otro stream. La política no debe reservar permanentemente el slot 0 de un asignador nativo compartido. No se atribuyen los rechazos a GPT dañada ni a un fallo físico de UFS.

## Cambio

- Solo se puede retirar SMR0 cuando coincide exactamente con el duplicado original UFS `80000060`, con S2CR0 cero y colas vacías.
- Un SMR0 inválido o un stream diferente se conserva y no impone un valor concreto a S2CR0.
- Se escanean las 105 entradas antes y después; tras la transición debe existir exactamente la coincidencia UFS conservada en SMR8/S2CR8. Se rechazan solapamientos exactos o enmascarados y un duplicado cuyo banco haya cambiado.
- Se vuelven a comprobar propiedad y colas después del mensaje preflight, antes de escribir SMR0, porque la impresión puede permitir callbacks. No se toca una entrada reasignada durante ese intervalo.
- Un rechazo de etapa 8 incluye ahora SMR0 y S2CR8, para distinguir reutilización ajena de un nuevo conflicto UFS si vuelve a ocurrir.

No hay escrituras de mapas ajenos, S2CR, bancos, tablas o controles globales. El cambio del binario UFS queda limitado al gate en `2c000..2cfff` y su checksum. Clock, BDS, el menú directo y la exclusión temporal de RscDxe/StorageProbeDxe permanecen como en v18.

Fuentes: [guarda](../firmware/UfsSmmuReusableSlot.S), [parche](../tools/patch_v19_reusable_slot.py), [pruebas](../tests/test_v19_reusable_slot.py).

## Validación

Trece pruebas de la candidata pasan, más nueve pruebas v17 importadas. Cubren slot inválido con banco 9, reutilización por streams ajenos con colas ocupadas, solapamientos enmascarados y exactos que no se pueden retirar, colas/propiedad modificadas desde el callback del logger, lectura posterior ignorada, destino original y preservación de registros/pila, integridad PE y controles anteriores. La validación de concurrencia real y de la apertura del menú requiere la tablet.

UFSDxe SHA256 `2733fde0aa42f1d182433e3da783042e8c30f4f265253d407565930ac5cd869c`.

Compilación Mu correcta y validación de entrega PASS. El paquete verifica diez módulos exactos, ausencia de RscDxe/StorageProbeDxe y BDS con la biblioteca de menú propia. Boot SHA256 `b0899a8f5c9c727f64d9ee86903613a3b4c2efb2af294cd5ec5f59efd2cac16a`.

Flasheada únicamente `boot` → `/dev/block/sda21` en SM-X910 `<adb-serial>`; lectura completa de 96 MiB coincide. Se verifica y reutiliza la imagen v18 existente como copia exacta del boot anterior, sin crear otro backup. [Registro](../artifacts/flashes/sm-x910-20261023T154813Z/record.json). Tablet dejada en TWRP, sin reinicio automático; resultado físico v19 pendiente.

Prueba: reiniciar a sistema y grabar hasta el menú, error estable o reinicio. Si aparece el menú, seleccionar `X910 UFS diagnostic and boot`. Siguen pendientes el arranque desde un filesystem UFS, datos LUN, USB dispositivo, RSC e iPadOS 17.

Resultado físico: `5969809678773788335.mp4` muestra dos filesystems FAT instalados, sin el rechazo anterior visible; después de abrir el gestor termina en una marca de inicialización PHY USB. [Prueba directa v20](uefi-v20-informe-directo.md).
