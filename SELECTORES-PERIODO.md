# Selección de mes y año

Cambio únicamente visual en las cinco vistas de filtrado: Resumen, Viajes y saldos, Pagos y saldos, Gastos detallados y Reportes.

- El año es ahora un selector nativo de móvil/escritorio; el año actual (Bogotá) está primero y claramente identificado. Todos los años permitidos previamente (2020–2100) siguen disponibles, agrupados en anteriores y siguientes.
- Meses consistentes/capitalizados; se preservan «Todos los meses» y «Todos los años» donde existían. Resumen, Viajes y Reportes conservan su año inicial; Pagos/Gastos siguen mostrando todos los años inicialmente. Reportes conserva el mes actual al abrir.
- No se modifica el formulario de registro de salario: sus fechas de escritura son independientes del filtro de lectura.
- No cambia el backend, la base de datos, la política de saldos, la lógica de reportes ni el formato de los valores guardados.

## Prueba
El smoke test `backend/smoke_period_selectors.py` usa una app en localhost:8000 con base de prueba. Bloquea cualquier solicitud externa y cualquier escritura del navegador.
Crea en una SQLite descartable dos viajes ficticios con IDs DEMO-2026 y DEMO-2027, salida el 10 de octubre de sus años; fletes 1.000.000 y 2.000.000, sin gastos de viaje; anticipos del 12 de octubre por 200.000 y 500.000, respectivamente; gastos externos el 11 de octubre por 30.000 y 70.000, con descripciones «Gasto ficticio 2026» y «Gasto ficticio 2027». Crea en app_state id=1 el JSON vacío {"trips":[],"payments":[],"expenses":[],"salaries":{}} para evitar hidratación de semilla.
Inicia el servidor de prueba contra esa base y ejecuta el script con Playwright/Chromium. Verifica que el año cambie correctamente en las cinco vistas y socios, que limpiar filtros restablezca las opciones, que aparezcan los mismos saldos esperados (800.000 y 1.500.000) y que no se efectúen escrituras. No utiliza datos reales.

No fusionar ni desplegar sin revisión de Andrés.
