# Saldos de viajes y filtro de estado

Rama independiente de `main` y del piloto de conductor. No contiene cambios de esquema, migraciones de datos, credenciales, despliegues ni ajustes de Heroku.

## Contrato y comportamiento

- `GET /api/trips` mantiene su forma de lista y añade `advance_received`, `balance_received`, `received`, `pending` y `net`. El estado de cobro proviene de la misma consulta SQL. Opcionalmente admite `year`, `month`, `driver`, `vehicle`, `payment_status` y `operational_status` (IDs o `unassigned` para conductor/vehículo). Los parámetros se validan y se enlazan sin interpolar valores.
- `GET /api/receivables/summary?year=2027&driver=1&vehicle=2` devuelve el saldo actual de los viajes de ese año y los 12 totales por mes. El servidor agrega los pagos una vez por viaje con SQL, incluso pagos de meses posteriores. El resumen del frontend usa directamente esos totales y los de viaje; no busca los pagos viaje por viaje. Ante desconexión o un servidor anterior, se mantiene una referencia local con el índice de pagos por viaje (una pasada) y se identifica como no verificada. Si el servidor entrega saldos individuales pero falla la consulta del total, la cifra aparece como «Por verificar».
- `GET /api/reports/{year}/{month}` conserva la respuesta anterior, añade `pending` y los saldos individuales. El informe usa ese total. Los cobros mensuales conservan su propia fecha de recepción, no la del viaje.
- `Viajes y saldos` conserva búsqueda y fechas, añade conductor, vehículo, estado de cobro (Todos, Pendiente, Parcial, Pagado, Liquidado) y estado operativo independiente (Activo, Anulado). Las selecciones se combinan; limpiar filtros vuelve a Todos. Las operaciones del administrador y el detalle para socios se conservan. Un anticipo parcial ya cuenta como Parcial.
- Liquidar sigue mostrando cero pendiente sin alterar cobros/gastos; reabrir restaura el cálculo. La edición ordinaria nueva no reenvía `collection_closed`; si el cliente omite el campo, el SQL no lo escribe. Se conserva la compatibilidad del API para clientes que lo pasan explícitamente.

## Deliberadamente sin cambio de política

Saldo de viajes del período = flete menos cobros acumulados de esos viajes, o 0 si liquidado. Un sobrepago conserva un valor negativo, y un viaje anulado no liquidado continúa aportando su saldo como antes. No se excluyen ni ajustan créditos/cancelaciones sin una decisión posterior. Los saldos de meses anteriores son saldos **actuales**, no cierres contables históricos.
Caja, gastos y salarios utilizan sus reglas existentes. No se incorpora el piloto de conductor, ni se altera el flujo ya existente de sincronización de formularios. La aplicación todavía descarga viajes/pagos completos porque los demás formularios y detalles los necesitan; la paginación y la retirada del mecanismo de sincronización de instantáneas son mejoras separadas.

## Pruebas

- `python -m unittest backend.test_receivables -v` usa una SQLite temporal.
- La misma prueba permite `SALO_TEST_PG_DSN=postgresql://...@127.0.0.1:55432/postgres`, exclusivamente contra una instancia PostgreSQL descartable y vacía; el test rechaza otras direcciones.
- Casos: pagos posteriores al viaje, pago solo de anticipo, liquidar/reabrir sin movimiento, edición que omite el flag, sobrepago, anulado, sin pagos, sin asignar, filtros cruzados, total mensual y anual y cobro por fecha efectiva.
- Prueba en navegador contra PostgreSQL de prueba: se usó una semilla ficticia, se interceptó `frontend-config.js` para dirigirlo a localhost, y se bloqueó toda solicitud a otro origen. No abrir la versión antigua en un staging público sin aislar su configuración y sus datos iniciales. El navegador no accedió a producción.

No fusionar ni desplegar esta rama hasta revisión de Andrés.

Para repetir el smoke test del navegador (requiere Playwright y Chromium, no incluidos en las dependencias productivas): con la instancia aislada de PostgreSQL e iniciada, ejecuta primero la prueba API con `SALO_TEST_PG_DSN` para crear el fixture. En esa misma base de pruebas inserta una fila `app_state` con `id=1` y el JSON `{"trips":[],"payments":[],"expenses":[],"salaries":{}}`. Inicia Uvicorn en 127.0.0.1:8000 contra esa **misma base descartable**. Ejecuta `python backend/smoke_receivables_browser.py` (opcional `SALO_CHROMIUM_PATH` y `SALO_SCREENSHOT_DIR`). Verifica que solo existan los cinco manifiestos DEMO antes de ejecutar acciones. El smoke test liquida/reabre el viaje ficticio B y registra un pago ficticio por $800.000; comprueba que el filtro Parcial queda vacío, que caja/cobros y saldo se actualizan y que el pago no se duplica. Reinicializa la base descartable antes de repetirlo.
