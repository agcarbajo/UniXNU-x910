# Táctil de la Galaxy Tab S9 Ultra bajo XNU: plan

Estado: diseño y datos de partida (29 oct. 2026). No hay todavía código del driver ni pruebas en hardware.

## Hardware (fuentes: DTS del port Ubuntu del propietario y `sm8550.dtsi` de Linux 7.2-rc3 `a13c140c`)

| Elemento | Valor | Fuente |
| --- | --- | --- |
| Controlador | Goodix **GT9916** (familia Berlin; el firmware Samsung se identifica como GT6936) | `touchscreen@5d`, parche `support-samsung-goodix-16-byte-events.patch` |
| Bus | **I2C4** = SE4 del wrapper `qupv3_id_0` (GCC llama a sus relojes `QUPV3_WRAP1`), registros **0x00a90000**, 0x4000 bytes, 400 kHz, IRQ GIC SPI 357 | DTS X910 `&i2c4`, `sm8550.dtsi` |
| Modo del SE | **Solo GSI/GPI**: «I2C4 (touch) and I2C6 (PTN3222) are GPI-only on SM8550» | comentario del DTS X910 |
| DMA | **GPI_DMA1** en **0x00a00000** | `sm8550.dtsi` |
| Dirección I2C | 0x5d | DTS |
| Interrupción | TLMM **GPIO 25**, nivel bajo | DTS |
| Reset | TLMM **GPIO 24**, activo en bajo | DTS |
| Alimentación | AVDD **LDO14B 3,2 V**, VDDIO **LDO12B 1,8 V** (RPMh) | DTS |
| Geometría | 1848 × 2960, ejes intercambiados y X invertida respecto al panel horizontal | DTS (medido por el propietario con el lápiz/táctil) |
| Eventos | Formato Samsung de **16 bytes por punto**, aunque IC_INFO declare 8 | parche de Samsung del port Ubuntu |
| Relojes GCC (base 0x00100000) | `wrap1_s4` CBCR 0x184e4; `wrap_1_m_ahb` 0x2327c; `wrap_1_s_ahb` 0x23280; `wrap1_core` 0x23284; `wrap1_core_2x` 0x23294 (bit 31 CLK_OFF) | `gcc-sm8550.c` |
| TLMM | 0x0f100000, una página de 0x1000 por GPIO (CFG +0, IN_OUT +4). Reservados por TZ: GPIO 36-39 | `sm8550.dtsi`, DTS X910 |
| RPMh | `apps_rsc` 0x17a00000 | `sm8550.dtsi` |

## Cadena de software en XNU

1. **Alimentación**: votos RPMh para LDO14B/LDO12B. Es posible que el cargador las deje encendidas porque el panel comparte raíles; se mide antes de escribir nada. ios-sweet y sheng votan regulares por RPMh (`sweet_rpmh.c`).
2. **Relojes e interconexión**: `wrap1_s4`, AHB y core del wrapper, y los votos de interconexión `qup-core`/`qup-config`. Sin ellos, leer el SE puede colgar el bus. Primero se comprueba con los CBCR (lectura segura de GCC).
3. **Transporte I2C con GPI**: el SE4 no admite FIFO. Hay que programar un canal GPI (anillos de TRE de configuración, go y DMA para escritura y lectura) en GPI_DMA1 y llevar el SE4 en modo GSI. Es la parte nueva respecto a ios-sweet, que usó FIFO en otro SoC.
4. **Protocolo Berlin**: reset por GPIO 24, IC_INFO para la dirección de datos de toque, lectura del evento al bajar GPIO 25, eventos de 16 bytes, escritura de limpieza. Implementación propia: el driver Linux es GPL-2.0 y no se copia código, solo los hechos del protocolo (direcciones y formato).
5. **HID**: publicar contactos como servicio HID que backboardd acepte. Sheng ya lo hace (`NativeHidInput` y `HidInputProbe.cpp`, `sheng-touch-hid=1`) para su NT36532E por SPI: se reutiliza la parte HID y se cambia el origen de los contactos.

## Etapas propuestas

1. **Sonda de solo lectura** (`x910-touch-probe=1`): CBCR de GCC del wrapper y del SE4, TLMM GPIO 24/25 (CFG e IN_OUT) y, solo si los relojes están encendidos, `GENI_FW_REVISION_RO` (protocolo cargado) y `GENI_IF_DISABLE_RO` (FIFO deshabilitado = GSI) del SE4. Indica qué deja encendido el cargador.
2. **Alimentación y reloj** si hacen falta, con votos explícitos y reversibles.
3. **GPI + I2C**: lectura de IC_INFO (versión de firmware del GT9916) como primera prueba de transporte.
4. **Interrupción y eventos** en el informe en pantalla (coordenadas en bruto).
5. **HID hacia backboardd** (`x910-touch-hid=1`).

## Riesgos

- Leer el SE o el GPI con relojes o interconexión apagados puede bloquear el bus: por eso la etapa 1 empieza por los CBCR.
- GPIO reservados por TZ (36-39) provocan violaciones XPU: no se tocan.
- El firmware del GT9916 no se reprograma en ningún caso.

## Lado HID (reutilizable de sheng)

- `NativeHidInput` (submódulo UniXNU fijado `d16d2192`, `NativeHidInput.cpp` 16,9 KB) define la fuente de entrada propia y un servicio táctil (`native_hid_touch_allocate`). `HidInputProbe.cpp` de sheng los registra y vigila el `IOHIDEventDriver` que backboardd engancha; con `sheng-touch-hid=1` publica los contactos del NT36532E.
- Para la X910 solo cambia el **origen** de los contactos (GT9916 por I2C/GPI en lugar de NT36532E por SPI). Se conserva la publicación HID ya validada por sheng con backboardd.
- `offline-hid-auto-home=<s>` (de sheng) genera pulsaciones de Inicio sin hardware: útil para pruebas de interfaz sin táctil.

## Resultados

- **Etapa 1 (C26, hardware, dos arranques)**: `wrap1_s4` CBCR 0x80004000 y `wrap_1_s_ahb` 0x80000002 con **CLK_OFF**; `m_ahb` 0, `core` y `core_2x` 0x4000 (en marcha). GPIO 24 y 25: CFG 1 (función GPIO, entrada, pull-down), nivel 0. El cargador no deja el táctil preparado. En C24, leer el SE4 sin su reloj colgó el bus.
- **Etapa 2 (C27, `x910-touch-probe=2`)**, cada paso guardado en el archivo de informe de Data:
  - A. Voto de ramas GCC `0x152008` y RCG del SE4 (`0x1184f0`/`0x1184f4`), solo lectura.
  - B. Reset liberado (GPIO 24 en salida a 1). Muestreo de GPIO 25 (entrada con pull-down) cada 0,5 ms durante 3 s. Si sube, el GT9916 está alimentado y su línea de interrupción en reposo alto. Si sigue a 0, faltan LDO14B/LDO12B (RPMh).
  - C. Votos `wrap1_s4` (bit 26) y `wrap_1_s_ahb` (bit 21) en `0x152008`, según `gcc-sm8550.c`, y espera a que CLK_OFF se limpie.
  - D. Solo con ambos relojes en marcha, palabras del SE4 (FW_REVISION, IF_DISABLE, STATUS, HW_PARAM).
  - Sin votos de reguladores, sin configurar el SE4 y sin transferencias I2C.
