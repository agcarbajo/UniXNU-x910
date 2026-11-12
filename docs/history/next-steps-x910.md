# X910: siguientes pasos (31 oct. 2026)

Análisis de escritorio, sin probar en hardware salvo donde se indica.

## Qué instalar y probar primero

Con la tablet en TWRP:

```
python tools/update_ufs_root.py artifacts/xnu-ufs-root-c48 --previous artifacts/xnu-ufs-root-c46/deploy-20261031T024918Z/record.json --owner-trust artifacts/gpu-userland-c1/owner-trust.bundle --gpu-addon artifacts/gpu-userland-c1/x910.gpuaddon
```

Menú sin cambio (1543aa58…). Boot v27 esperado: 358e8a72…; si el propietario volvió a Ubuntu, reinstalar con `flash_from_twrp.py`. Registro: corregir a mano `esp_kernel_readback_sha256`, `ci_run`, `ci_commit`, `ci_artifact`.

Prueba única: entrada 2, abrir varias apps, TWRP. Leer `ZVA` y `GPUA`.

## Rendimiento

Medido: copia a pantalla de 155 ms de media (22 MB por swap). El propietario estima unos 2 fps.

1. **Tipo de memoria de las superficies.** `DC ZVA` da fallo de alineación sobre memoria Device, así que algún búfer de pantalla de backboardd probablemente se mapea así. Si `ZVA wimg` lo confirma, se dibuja y se lee sobre memoria sin caché. Cambiarlo a write-combining o caché es el candidato más barato para mejorar sin GPU. Sin comprobar.
2. **Addon Metal.** Primero que se instale (`GPUA`), luego `sheng-fb-gpu=1` hace la copia con la GPU, y después `--publish` compone el sistema con Metal.
3. **Argumentos de sheng aún sin usar**, a añadir de uno en uno:
   - `sheng-gpu-perf=8`: GPU a 680 MHz. Por defecto va a 220 MHz, así que hay que subirlo al componer con Metal.
   - `sheng-vsync`: aquí 60, sheng 144.
   - `-no_slto_panic` y `ml-timeout-lock-panic-scale=40`: estabilidad bajo carga. El primero necesita el trozo de `startup.c`, ya incluido.
   - `sheng-staged-apps=1`: requiere otro parche (`zzy-staged-system-apps`).
4. **Dibujo a 2960×1848 con `scale=2`.** No se ha medido cuánto cuesta frente a la copia.

## Arranque inconsistente

Sigue sin causa. Hace falta un informe de un arranque bloqueado: volver a TWRP sin reintentar. Si es posible, con la entrada 1.

## Siguiente hardware

Sheng no tiene ninguno de estos (su tabla marca Wi-Fi, Bluetooth, audio, USB, batería y sensores sin soporte), así que no hay código que reutilizar. El port de Ubuntu de esta tablet sí documenta cómo funciona cada uno en Linux.

| Prioridad | Pieza | Hardware (port Ubuntu) | Esfuerzo relativo | Por qué |
| --- | --- | --- | --- | --- |
| 1 | **Botones** | Power y volumen abajo en PON de la PMIC; volumen arriba en PM8550 GPIO 6; por SPMI (`spmi@c400000`) | Bajo | `NativeHidInput` ya tiene un teclado HID y reportes de consumo. Permite bloquear y usar volumen. Riesgo: acceso SPMI bajo el firmware |
| 2 | **Batería** | SM5714 por I2C; el port lee porcentaje, tensión, corriente y temperatura | Medio | Saber la carga sin salir de iOS. El transporte I2C/GPI ya existe, aunque en otro SE. Falta un proveedor que iOS acepte |
| 3 | **Tapa** | GPIO 107 (hall), activo en bajo | Bajo, tras botones | Bloquear al cerrar |
| 4 | **Suspensión** | Sin estudiar | Alto | Necesaria para uso real; sheng tampoco la tiene |
| 5 | **Audio** | Cuatro CS35L45 por PRIMARY_MI2S, ADSP con AudioReach | Muy alto | Hace falta arrancar el ADSP y un driver CoreAudio propio. Sin protección de altavoces cargada: riesgo físico, volumen conservador |
| 6 | **Bluetooth** | WCN7850 por QUP SE14 | Muy alto | Pila HCI propia frente a `bluetoothd` de Apple |
| 7 | **Wi-Fi** | WCN7850/ath12k por PCIe | El mayor | Sin PCIe en XNU todavía y firmware Qualcomm tras un driver Apple que espera otro chip |
| – | USB | SM5714 + dwc3 | Alto | Útil para depurar; sin evaluar para iOS |

**Recomendación:** botones primero, en cuanto el rendimiento y el arranque estén encarrilados. Son lo más barato y dan más uso real (bloquear, volumen). Wi-Fi y Bluetooth son proyectos muy grandes: se necesita un driver que hable el protocolo que los daemons de Apple esperan, o un sustituto, y eso no está demostrado que sea viable.
