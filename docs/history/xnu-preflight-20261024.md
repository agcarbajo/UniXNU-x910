# Medición del entorno EFI antes del ADT X910

24 de octubre de 2026. El propietario confirmó que el menú nativo muestra la configuración de la ESP UFS. La siguiente prueba ejecuta una aplicación EFI propia desde esa ESP; todavía no carga XNU ni iPadOS.

La aplicación lee CurrentEL, MIDR, MPIDR, CNTFRQ e ID_AA64MMFR0, obtiene el framebuffer GOP y enumera el mapa EFI. Intenta reservar y liberar 512 MiB contiguos con alineación de 2 MiB, usando exclusivamente EfiConventionalMemory. La reserva se libera antes de guardar el informe: DarwinBoot deberá obtener su propia ventana en cada arranque. La dirección observada no se convierte en una reserva permanente ni representa toda la RAM física.

Todos los comandos de tablet pasan por SSH a `agcar@msi-arturo`; los archivos y registros persistentes se conservan en este proyecto. Solo se reemplazan la aplicación y la configuración de UniXNU en la ESP ya existente. No se flashean boot, GPT, linuxroot ni userdata. Se verifica que boot sigue siendo v26 y que el array GPT conserva su hash esperado.

## Primera ejecución: informe vacío

La primera aplicación, SHA-256 `4e50ed6baf332f80c20a75b235cf5cb285b1ce9d93c8ac6a3248acb9eb344495`, volvió enseguida al menú. En TWRP se encontró `EFI/UniXNU/X910/kernel-preflight.txt`, pero con **cero bytes**. Esto demuestra que se ejecutó código de la aplicación desde la ESP y llegó a crear el archivo. No permite validar CPU, RAM ni GOP. La causa exacta del fallo de guardado aún no está identificada: la versión original hacía GetInfo/SetInfo antes de Write y no dejaba visible el resultado.

La captura vacía se conserva en `artifacts/kernel-preflight/runtime-20261024/kernel-preflight.txt`; el registro de despliegue original está en `artifacts/kernel-preflight/deploy-20261024T005327Z/record.json`.

## Segunda ejecución: guardado simplificado

La segunda aplicación, SHA-256 `45850c1652bd1f81ce316ce48c90d925f6cb64e113e08936f5a2cd0655cca3fa`, crea un archivo nuevo `EFI/UniXNU/X910/kernel-preflight-v2.txt`, sin GetInfo ni SetInfo. Rechaza sobrescribir un informe existente. Muestra el resultado de Write y Flush, el estado final y la reserva/liberación de memoria durante ocho segundos antes de regresar al menú nativo. Sigue pendiente recoger y validar ese informe.

Despliegue verificado: `artifacts/kernel-preflight/deploy-20261024T005710Z/record.json`. El menú conserva su configuración nativa; la cuenta de tres segundos solo se aplica al primer lanzamiento. El retorno de la aplicación no provoca un bucle automático.

**Resultado físico posterior:** se recogió el informe completo y pasó el validador. Está en `artifacts/kernel-preflight/runtime-20261024T010031Z/`, SHA-256 del texto `a5bc2f7951ce42920877e44cfd43687c3b6c28840bc29faec48ea6cd5cd8f0be`. La pulsación adicional del propietario no lo sobrescribió. La versión sin GetInfo/SetInfo sí guarda correctamente; no se ha aislado cuál de esas operaciones falló en la primera versión.

- CurrentEL = 1; MIDR = `0x411fd461`, Cortex-A510; afinidad MPIDR = 0.
- CNTFRQ = 19.200.000 Hz.
- GOP = 2960 × 1848, 2960 píxeles por fila, formato BGR de 32 bits, base física `0xb8000000`, 21.880.320 bytes.
- AllocatePages y FreePages devolvieron éxito para 512 MiB desde `0x88ba00000`. La dirección no se fija para el próximo arranque.

Esto valida ejecución de la aplicación EFI y escritura de un informe completo en la ESP UFS. No demuestra ejecución de XNU, de BOOTAA64.EFI ni soporte de almacenamiento posterior a ExitBootServices.

## ADT inicial generado

Se contrastó otra vez el DTB Samsung fijado, SHA-256 `613b3bb7729d55d1c60aaeda348a098163b79aed1efbf24cdcc582ff0d58ccc4`, mediante fdtget. CPU0 declara Cortex-A510 y reg 0; GIC distribuidor `0x17100000/0x10000`, redistribuidores `0x17180000/0x200000`, stride `0x40000`; PSCI declara SMC. Copia y observaciones: `artifacts/kernel-preflight/x910-hardware/`.

`tools/make_x910_bootstrap_adt.py` generó `artifacts/xnu-bootstrap/kernel.macho.adt` (10.092 bytes), con registro de procedencia junto al archivo. Incluye un solo CPU, temporizador medido, GIC, nodos del experto de plataforma y banco CHRP volátil. Solicita 512 MiB con `darwinboot-memory-size`; no inventa una región lineal que englobe bancos separados ni fija la dirección de la prueba. GOP se suministrará mediante boot_args.Video de DarwinBoot. No publica nodos UFS/GPU ni una raíz Apple.

Cuatro pruebas adicionales decodifican el binario independientemente: comprueban CPU/GIC, ausencia de ventana fija y destinos de almacenamiento, CHRP/entropía y rechazo de DTB no revisado o reserva fallida. El archivo ADT aún no está probado por un kernel en la tablet y no se ha desplegado en la ESP.

La configuración candidata de compilación está en `device-x910/`. UniXNU aceptó su defconfig con Python 3.12 en WSL. No es todavía una definición completa de imagen: faltan cualificar el prelink y su cierre de dependencias, integrar el payload y compilar XNU. No se ha vuelto a reiniciar ni flashear la tablet después de recoger el informe: queda en TWRP.

## Reconstrucción y recogida

```powershell
wsl -d Ubuntu -- bash tools/build_kernel_preflight.sh
python tools/collect_kernel_preflight.py
python -m unittest discover -s tests -p test_x910_preflight_report.py
python -m unittest discover -s tests -p test_x910_bootstrap_adt.py
python tools/make_x910_bootstrap_adt.py --report artifacts/kernel-preflight/runtime-20261024T010031Z/kernel-preflight-v2.txt --output artifacts/xnu-bootstrap/kernel.macho.adt
```

La recogida monta únicamente la ESP en solo lectura y guarda tanto el informe bruto como su interpretación validada. Si el archivo falta, está vacío o contiene un estado fallido, no se produce una validación positiva.

Las cinco pruebas verifican continuidad de descriptores libres, rechazo de huecos, rechazo de memoria reservada, rechazo de un fallo al liberar la reserva y campos duplicados/ausentes. No sustituyen la ejecución física del firmware. El validador no acepta presentar una suma de bancos separados como una ventana contigua.

## Implicaciones para el kernel

El ADT debe usar los datos medidos de X910, el GIC del DT fijado de Samsung y una configuración inicial de un solo núcleo. El driver NativeUfs de sheng busca literalmente `userdata`; no se habilitará para apuntar al almacenamiento Android existente. Tampoco se trasladan sin adaptar los controles de GPU, PMGR ni periféricos de Xiaomi. La compilación actual de XNU de UniXNU requiere Xcode/macOS; aún no hay un kernel X910 compilado. La prueba EFI sirve para medir y verificar su futuro entorno de entrada.
