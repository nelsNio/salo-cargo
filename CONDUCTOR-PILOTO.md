# Salo Cargo · piloto del conductor

**Rama:** prototipo/conductor-caja-vehiculo. No desplegar automáticamente ni fusionar a main.

## Flujo integrado

- Administrador: en el Resumen, sección Acceso de conductores, elige un conductor existente, usuario, vehículos activos y guarda. La contraseña aleatoria se muestra una sola vez; puede regenerarse. No se crean cuentas automáticamente ni se cambia la asignación de viajes históricos.
- Conductor: accede en /login con su cuenta. Si tiene un vehículo autorizado entra directo; si tiene más, elige uno. Usa Resumen, Viajes y saldos, Registrar gasto y Gastos detallados con el alcance validado por el servidor. Puede adjuntar JPG/PNG/WebP (hasta 3 MB). No puede registrar pagos ni ver datos de otro conductor.
- Administrador: Gastos detallados contiene la bandeja de revisión. Al aprobar, se crea un único gasto normalizado asociado al viaje y se incrementa el total de gastos del viaje en la misma transacción. Al rechazar, no se descuenta caja. La contraseña y los comprobantes no se guardan en almacenamiento local del navegador.
- La caja por vehículo es **cobros recibidos menos gastos atribuibles**, no efectivo físico del conductor ni utilidad. Los nuevos gastos aprobados se deducen por su fecha de gasto; en períodos históricos se conserva el total base del viaje por la fecha del viaje. No se suman nuevamente las líneas históricas normalizadas. Los saldos de viajes del mes no equivalen a toda la cartera.

## Requisitos previos de despliegue

Primero probar en **otra app Heroku con otra base PostgreSQL y datos ficticios**, no la base de producción.
La rama exige estas Config Vars propias, configuradas de forma privada:

- `SALO_ADMIN_PASSWORD`: contraseña larga, aleatoria, mínimo 16 caracteres, usuario `admin`.
- `SALO_SESSION_SECRET`: secreto aleatorio independiente, mínimo 32 caracteres.
- `SALO_REVIEW_PASSWORD`: opcional, mínimo 16 caracteres, distinta de admin; usuario `socio` (solo lectura). Si falta, acceso socio no habilitado.

Nunca pegar credenciales en Git, mensajes ni capturas. Sin configuración válida, esta rama **bloquea la app**. Confirmar HTTPS y acceso a roles en staging. Para varias instancias/workers, usar un control de intentos compartido antes de aumentar exposición; el piloto limita intentos por proceso y usuario, usa contraseñas generadas y sesiones firmadas de 8 horas.

El arranque solo asegura esquema y tablas nuevas. No reimporta el snapshot histórico. La interfaz usa endpoints normalizados sin sincronización de sobrescritura. Si una instalación solo tiene el snapshot y no tablas normalizadas, **no desplegar** hasta verificar migración y respaldo independientes.

Para evaluar un paso a producción: confirmar release anterior, respaldar PostgreSQL, comparar conteos de viajes/pagos/gastos y totales antes/después en copia aislada; revisar accesos de admin y socios. Si el flujo falla, detener entradas nuevas y revisar. Un rollback de código no restaura datos, y la versión anterior desconocerá comprobantes/roles; no usar la versión antigua para continuar operaciones sin conciliar primero. No restaurar una base sobre producción para probar.

## Pruebas

`python -m unittest backend.test_driver_integration -v` usa SQLite temporal con datos ficticios; verifica aislamiento, rechazo, aprobación repetida, adjuntos privados, bloqueo de escritura por socios y bloqueo de sincronización destructiva.

Escenario de prueba de browser + PostgreSQL aislado: viaje ficticio 31/oct con 100.000 de gasto base, cobro de 1.000.000 el 1/nov, peaje reportado 38.500 el 1/nov. Pendiente no modifica caja. Aprobado: noviembre 961.500 y octubre conserva el gasto de 100.000; detalle del viaje 138.500. Nunca utilizar credenciales o registros reales para pruebas.
