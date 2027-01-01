# Separadores de miles al registrar viaje

- En los diez campos de dinero del formulario Registrar viaje y en el valor de cada línea de Mantenimiento / Otros, el usuario escribe pesos enteros y ve separadores colombianos automáticamente: 1400300 → 1.400.300.
- El teclado numérico está sugerido en móviles. Las fechas y selectores no cambian.
- El formato es únicamente visual. En los límites del formulario la función parseTripCop valida y convierte a número entero; la vista previa, el registro de viaje, anticipos, saldos y gastos reciben números, no texto con puntos. No se admiten negativos, letras, decimales ni números que JS no representa con seguridad; igual que los campos numéricos previos, los valores son pesos enteros. Se aceptan números sin puntos y con grupos de miles colombianos.
- Se mantiene backend, API, esquema, configuración y cálculo de saldos. No fusionar ni desplegar sin autorización.

## Prueba reproducible
Con una instancia descartable de PostgreSQL **sin datos de producción**, configura DATABASE_URL local, inicia el esquema y crea una fila app_state id=1 con JSON {"trips":[],"payments":[],"expenses":[],"salaries":{}}. Inicia Uvicorn contra esa base en 127.0.0.1:8000. Ejecuta `python backend/smoke_trip_cop.py` (requiere Playwright y Chromium; variable opcional SALO_CHROMIUM_PATH y SALO_SCREENSHOT_DIR).

El navegador bloquea cualquier destino distinto de localhost, reemplaza la configuración y semilla antigua solo en el entorno de prueba y verifica que no existan viajes antes de operar.
Prueba digitación de cifras, valores con puntos, negativos/decimales rechazados, gasto dinámico, vista previa, importes exactos enviados y persistidos en PostgreSQL, reset y ausencia de peticiones externas. El fixture registra un viaje ficticio, dos pagos y seis gastos. Reinicializa la base descartable para repetirlo.
