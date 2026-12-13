# Prototipo del rol conductor

Abrir index.html en un navegador para probar el flujo con datos ficticios. No realiza solicitudes de red ni cambia viajes, cobros o gastos. No forma parte de las rutas actuales de la aplicación.

La caja por mes y vehículo es la suma de cobros registrados menos gastos aprobados de los viajes del conductor en ese vehículo. Se usa la fecha del movimiento, no la del viaje. Los gastos pendientes se muestran por separado; sueldos, gastos generales y datos de otros conductores quedan fuera. El cálculo puro de servidor se puede probar desde la raíz con `python -m unittest backend.test_driver_cash`.

Pendiente antes de habilitarlo: conectar la sesión y los permisos de conductor y vehículo en el servidor, sumar solo movimientos de los viajes autorizados y ofrecer una respuesta que contenga únicamente los totales necesarios. La selección de la interfaz no establece permisos. Aún no incluye sesión real, consulta a la base de datos ni envío de comprobantes.
