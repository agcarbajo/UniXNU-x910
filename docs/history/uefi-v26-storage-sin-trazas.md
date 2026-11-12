# v26: quitar trazas repetitivas de almacenamiento

El usuario confirma Power y menús nativos funcionando en v25. Se eliminan los mensajes por Supported/Start, las trazas de cada pasada y los resúmenes impresos de `X910 storage`. Se conserva el diagnóstico de binding ausente y de errores reales de sondeo/inicio. La selección de drivers, los filtros de UFS y el orden de las cuatro pasadas no cambian.

[Fuente](../firmware/UfsStorageConnect.h), [preparación](../tools/prepare_v26_quiet_storage.py). Mu compila con 58 imágenes verificadas; la prueba de bindings y política pasa con ASan/UBSan. El paquete comprueba doce módulos y rechaza las cadenas repetitivas antiguas en X910UfsBoot. Las pruebas del auditor GPT también pasan.

Boot SHA256 `4727f757a60837800889c8bff31da5cfa2b34afe6d43cb3c71dd73575f049c22`.

Flasheada solo `boot` → `/dev/block/sda21` en SM-X910 `<adb-serial>`, firmware `X910XXS5CYG1`; lectura completa posterior de 96 MiB coincidente. Se verificó y reutilizó la imagen v25 existente, sin nuevo backup. Tablet dejada en TWRP. [Registro](../artifacts/flashes/sm-x910-20261023T190814Z/record.json).

El plan y la evidencia para continuar con el kernel iPadOS 17 se recogen en [siguiente etapa](ipados17-siguiente-etapa.md). Los dos menús funcionando no implican soporte XNU/UFS/GPU del sistema operativo.
