# Noche 2026-11-06: resumen para la mañana

## Lo que ha avanzado
- **ADSP (audio, paso 1): arranca.** Con `x910-adsp-prefetch=1 x910-adsp-delay=90` (firmware leído a RAM 90 s tras el arranque; leerlo por el VFS mientras arranca Data congelaba la placa en todas las rondas anteriores) + relleno alineado: `[adsp] st=13 rdy=428 ms`, canales GLINK `adsp_apps`, `fastrpc`… abiertos. Falta el driver de los 4 amplificadores CS35L45 (I2C, PRIMARY_MI2S) y el grafo AudioReach: sin eso no hay sonido todavía. No se ha reproducido nada (volumen cero garantizado).
- **Brillo: el panel obedece.** Servicio `X910Backlight` (DCS 0x51 por el DMA de comandos del DSI, paquete por la ventana SMMU de la pantalla). Probado con el ayudante (`bl 300/2047/900`: 3 escrituras completadas, pantalla visiblemente más tenue). **CoreBrightness no lo usa aún** (ni por AppleARMBacklight ni por IOMFB): el deslizador del Centro de control no mueve nada todavía. Además, con el servicio publicado, los toques sintéticos del ayudante dejan de surtir efecto (sin él funcionan): hay que comprobar a mano si el táctil real responde con `x910-backlight=1`.
- **Rendimiento:** el voto de ancho de banda DDR (hackios) es seguro y está activo en las rondas de prueba (`x910-ddr-vote=8191 x910-ddr-step=4`); el X3 trabaja a ~2,9 GHz medidos (el "595 MHz" de las filas era lectura en reposo). Tweak de Safari a 120 fps: el ayudante escribe la clave `PreferPageRenderingUpdatesNear60FPSEnabled=false` en cada arranque (sin verificar en Safari).
- **Iconos de Ajustes:** el agente de iconos moría por el límite inactivo de 15 MB; parche de kernel (256 MB) y ya no muere. Sin foto de Ajustes que lo confirme (el ayudante no logró abrir Ajustes por URL).
- **Ayudante de pruebas:** debe ser arm64e (tres rondas perdidas por un binario arm64); ahora con `bl`, `blinfo`, `press`, reintento HID y parada en `log end`.
- **Hallazgo de método:** las sondas DSI/DDR nunca se habían ejecutado (copia equivocada de `LegacyDisplayProbe.cpp`); corregido.

## Lo que NO ha salido
- Geometry Dash: sin lanzar (las rondas con el ayudante no llevaban `x910-apps=1` por falta de bytes en el menú); la causa del cierre sigue sin traza.
- Apps del sistema abriéndose solas, cuadrícula de 6 columnas, personalización de la pantalla de bloqueo, manzana aplastada (la dibuja `mobile_obliterator`, sin corrección), 120 fps medidos con carga real: pendientes.
- Pantalla blanca tras desbloquear en la ronda ui4 (app sin contenido): por investigar con la tablet a mano.

## Estado de la tablet
- Siempre en TWRP al acabar. Entrada 4 por defecto: **use5** (r27 + use4 + `x910-backlight=1`, addon app13) si la ronda de validación de 30 min aguantó (ver `rounds/night16.sh` → `USE5-APPROVED`); si no, **use4** (igual que anoche).
- Kernels: r27 = base verificada (r28 descartado). Menús v86 (pruebas con ayudante), v93 (ADSP), v96 (uso).

## Cierre (07:25)
- **Entrada 4 por defecto = use4** (la misma de anoche: kernel r17 `c7f13429…`, addon app4, menú v84), verificada en la ESP y la tablet en TWRP con 52 % de batería.
- **use5 (r27 + use4 + `x910-backlight=1` + app13) aguantó su ronda de 30 min** (use5c: arranque completo, vuelta sola a TWRP), pero **no se ha promovido**: con el servicio de brillo publicado los toques sintéticos del ayudante no actúan, y no he podido comprobar que el táctil real sí; el brillo tampoco se controla aún desde el Centro de control. Para probarlo a mano: `touch ~/x910-build/27/x910-payload/use5k/APPROVED` y `zsh rounds/restore-use2.sh ~/x910-build/27/x910-payload/use4k config/x910-ufs-root-v84-ipados27-use4.toml` (desde `DATA/Proyectos/x910/iPad OS`); para volver, borrar APPROVED y repetir.
- Detalle del día en `docs/ipados27-x910-plan.md` (sección "Noche 2026-11-06").
