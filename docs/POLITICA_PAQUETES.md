# Política de paquetes y flujo financiero (S4-12 / SCRUM-92)

Paquetes **Flexible, Progreso e Intensivo**. Cada regla indica su fuente en el código, para poder verificarla.
Las cifras salen de `alumnos/paquetes.py`, que es la única fuente de precios (planes, Webpay y saldo del profesor).

> **Cómo leerlo.** Las secciones 1 a 5 describen el sistema **tal como está hoy**. La sección 6 recoge las **decisiones del equipo (26-oct-2026)** y lo que falta construir para cumplirlas. La sección 7 es el flujo de caja con esas decisiones.
> La sección 6 sigue la **versión consolidada del 26-oct-2026**, propuesta integral que espera la aprobación del equipo. Nada de este documento certifica cumplimiento legal ni autoriza a recibir pagos reales: antes hay que completar las validaciones de la sección 8.

## 1. Precio fijo de LBWUS

> **Decisión del 14-nov-2026:** el precio lo fija LBWUS, igual con todos los profesores. El profesor ya no define tarifa (se quitó `Profesor.tarifa`, migración `0038`). Las tablas de las secciones 7 en adelante que usan $15.000 / $59.000 / $116.000 son el análisis hecho con los precios anteriores.

> **Actualizado el 25-nov-2026** (antes de vender ningun plan): clase suelta **$18.990** (antes $15.990), comision de LBWUS **26%** en clases y en videos (antes 15% y 25%) y precio por clase **al peso mas cercano** (antes hacia abajo).

- Una clase suelta cuesta **$18.990** (`paquetes.TARIFA`), con cualquier profesor.
- Precio del paquete = `clases × TARIFA × (1 − descuento)`, llevado al número terminado en **$990** más cercano (`paquetes.precio`).
- El precio por clase de un paquete se redondea al peso mas cercano (`paquetes.por_clase`), la misma cuenta en la pagina de planes y en el pago al profesor: las clases del Progreso y del Intensivo suman $2 mas que el paquete.
- La tarifa, el monto y las clases **quedan fijos al comprar**. Si cambian los precios, solo afecta a ventas futuras (`PaqueteClases`).

| Plan | Clases | Descuento | Vigencia | Precio | Por clase |
|---|---|---|---|---|---|
| Flexible | 1 | 0 | 30 días | $18.990 | $18.990 |
| Progreso | 4 | 1/60 | 30 días | $74.990 | $18.748 (ahorro $970, 1,28%) |
| Intensivo | 8 | 1/30 | 60 días | $146.990 | $18.374 (ahorro $4.930, 3,25%) |

## 2. Descuentos

- El descuento lo fija el **plan**, no el profesor, y se aplica a todos los profesores. No existen cupones.
- Es voluntario para el alumno: lo obtiene solo si elige un paquete mayor.
- Por el redondeo a $990, el descuento real es **1,28%** (Progreso) y **3,25%** (Intensivo), no el 1/60 y 1/30 exactos: es el ahorro frente a las mismas clases sueltas ($970 de $75.960 y $4.930 de $151.920), y asi lo muestra la pagina de planes (`Cotizacion.descuento_pct`).

## 3. Vigencia

- El paquete se activa **solo cuando Webpay aprueba el pago**. La vigencia se cuenta desde ese momento (`_activar_pendientes`).
- Reenviar el mismo pago no lo activa dos veces ni extiende la vigencia (prueba de replay en `test_flujos_funcionales.py`).
- La clase debe comenzar **antes del vencimiento**. Con el paquete vencido no se puede reservar (`test_paquete_vencido_o_sesion_fuera_de_la_vigencia`).
- **Desde el 14-nov-2026** (antes, Progreso 60 y Intensivo 90 días): 1 y 4 clases, **30 días**; 8 clases, **60 días**. **Lo ya vendido no cambia**: cada paquete guarda su duración (`PaqueteClases.dias`) y con ella su calendario de videos (`ENTREGAS_ANTERIORES` en `alumnos/paquetes.py`), así que no se mueve ninguna fecha límite del profesor.
- Hoy las clases sin usar al vencer **se pierden**: no hay prórroga ni devolución. La decisión del equipo cambia esto (sección 6).

## 4. Reprogramación y cancelación

- **Reprogramar** (`reprogramar_inscripcion`): la reserva debe estar activa y no haber empezado. La nueva sesión debe ser del **mismo profesor**, futura, con cupo, no reservada ya por el alumno y dentro de la vigencia. No gasta otra clase. **Hoy solo se puede con 4 h o más de anticipación; no hay límite de veces.**
- **Cancelar** (`cancelar_inscripcion`): se puede mientras la clase no haya empezado. La clase **vuelve al paquete**, porque las usadas se cuentan, no se restan. Si el profesor cancela la sesión, la clase también vuelve al alumno. **La regla vigente es de 4 horas, no de 24: con menos de 4 h se pierde la clase y el profesor cobra.**
- Las reglas de saldo, reserva, duplicados y concurrencia, con sus pruebas, están en la sección 11.

## 5. Devoluciones y renovación automática (estado actual)

**Devoluciones en dinero de clases: no están implementadas, y se decidió (13-nov) que por ahora no se hacen.** Los paquetes son una compra: la clase se puede reagendar o cancelar con la anticipación permitida y vuelve al paquete como crédito, pero no se devuelve dinero. Esto choca con los puntos 1 y 3 de la sección 6 (devolución total o proporcional de lo no usado) y con un posible derecho de retracto: queda para la **revisión jurídica** (Ley N.º 19.496) antes de cobrar con tarjetas reales. **Sí existe** la devolución de dinero por **videos no entregados** (sección de videos más abajo), con reembolso automático por Webpay (`Transaction.refund`).

**Sin renovación automática: se cumple.** Evidencia:
- Cada compra es un pago Webpay Plus explícito. No se guarda la tarjeta ni se usa inscripción OneClick.
- El `Procfile` define solo el proceso `web`: no hay tareas programadas ni colas.
- `requirements.txt` no incluye librerías de planificación.

**Resuelto (15-nov): los Términos y Condiciones ya no contradicen el sistema.** El archivo `terminos_y_condiciones.txt` (suscripción mensual, planes Básico/Medio/Superior, precios y plazos viejos) se eliminó y lo reemplaza la página `/terminos/` (`alumnos/views_legal.py`), que lee los precios, vigencias y plazos del mismo código que los aplica: no puede volver a quedar atrás. Su texto sigue pendiente de revisión jurídica (ver `PENDIENTES_LBWUS.md`).

## 6. Política consolidada (26-oct-2026) y lo que falta construir

Sigue los puntos 1 a 11 de la versión consolidada del equipo. Los puntos 12 a 15 están en las secciones 8 y 9.

| # | Política consolidada | Sistema hoy | Falta construir |
|---|---|---|---|
| 1 | **Devoluciones y retracto.** Devolución total si no usó ninguna clase; proporcional al precio pagado (con su descuento) si usó parte. No se descuentan multas ni costos de Transbank. Retracto de 10 días cuando sea aplicable, antes de la prestación. Si Webpay no permite devolver directamente, un procedimiento alternativo autorizado y documentado | No existe | Solicitudes de devolución total y parcial, su estado y la trazabilidad de los montos devueltos |
| 2 | **Cancelaciones.** Gratis con 4 h de anticipación (decidido 07-nov; antes 24 h), recuperando el crédito. Con menos de 4 h: **una excepción gratuita por paquete**. Cancelaciones tardías injustificadas reiteradas: registro de incidencias y posible revisión administrativa de reservas futuras, con criterios objetivos. **Sin multas, retenciones ni pérdida automática de créditos.** Las clases canceladas no cuentan como realizadas ni generan pago al profesor ni comisión | Con 4 h o más se cancela y la clase vuelve al paquete. Con menos queda "cancelada con menos de 4 h": se pierde la clase y el profesor cobra (`ANTICIPACION_SIN_COSTO`) | Contador de la excepción por paquete (no existe) y registro de incidencias. **Por decidir:** esta fila dice "sin pérdida automática de créditos" y el sistema la pierde con menos de 4 h |
| 3 | **Vigencia.** Clases de 60 min. Vigencia de 30 y 60 días desde la confirmación de la compra. **Prórroga gratuita única de 15 días** en Progreso e Intensivo, pedida antes del vencimiento. Vencido el paquete no se reserva, pero lo no realizado **no pasa a ser ingreso** de LBWUS y se puede pedir su devolución proporcional. Si el vencimiento se debe al profesor o a la plataforma, LBWUS ofrece una solución | Duración y vigencias **implementadas** (`DURACION_CLASE_MIN`, `vigencia_dias`). Las clases vencidas se pierden | Prórroga única y tratamiento de lo vencido como obligación |
| 4 | **Términos y Condiciones** reescritos: precios, descuentos, vigencias, cancelaciones, reprogramaciones, devoluciones, retracto, responsabilidades de profesores, reclamos, datos personales, menores y apoderados. Revisión jurídica antes de pagos reales y **aceptación expresa al contratar** | Desactualizados (sección 5). La compra **no muestra ni pide aceptar** los Términos; el pie de página los marca como "próximamente" | Redacción, revisión jurídica, publicación y aceptación en el flujo de compra |
| 5 | **Tarifas y descuentos voluntarios.** Tarifa del profesor desde su panel. Cada profesor decide **por paquete** si ofrece Progreso e Intensivo; si no, ese paquete no se puede contratar y queda Flexible. Descuentos de ≈1,67% y ≈3,33% sobre la tarifa, redondeo a $1.000. Precios de referencia: $15.000, $59.000 y $116.000. Los cambios solo afectan compras futuras | Tarifa, descuentos, redondeo, precios y condiciones fijas al comprar: **implementado**. Todos los profesores ofrecen los tres paquetes | Opción del profesor por paquete y ocultar el paquete no ofrecido |
| 6 | **Comisión** de 26% IVA incluido sobre el precio final (25-nov-2026; la versión consolidada decía 15%); 74% bruto para el profesor. LBWUS asume sus costos de procesamiento sin cambiar la comisión del profesor. El 26% **no es ingreso neto** | **Implementado** (`COMISION`) | Nada en el cálculo |
| 7 | **Reprogramación:** **máximo 2 por clase contratada**, dentro de la vigencia y normalmente con el mismo profesor. **Cancelar y volver a reservar con el mismo crédito cuenta como reprogramación.** Lo causado por el profesor, por LBWUS o por circunstancias justificadas no cuenta. El límite no puede impedir devoluciones | Sin límite de veces; solo con 4 h o más de anticipación. Ya impide reservar dos veces la misma sesión | Contador por clase, historial de cada cambio y registro de su causa. **Ojo:** los créditos no tienen identidad propia (se cuentan, no se registran uno a uno), así que seguir "el mismo crédito" entre una cancelación y una nueva reserva requiere diseñarlo |
| 8 | **Planes antiguos** (Básico, Medio, Superior y suscripciones) se dejan de vender. Solo Flexible, Progreso e Intensivo, sin suscripciones obligatorias ni renovación automática. Se conserva el historial | `planes.html` ya no los muestra por nombre. El modelo `Suscripcion` conserva el historial. No hay renovación automática (sección 5) | Verificar que ninguna ruta permita contratarlos |
| 9 | **Transbank:** 2,29% y 1,49% + IVA como referencia, con mínimos y sujeto a contrato. LBWUS absorbe los costos de procesamiento y anulación sin descontarlos de las devoluciones. Registrar operaciones aprobadas, rechazadas, anuladas y reembolsadas, y conciliarlas | Solo registra pagos aprobados y rechazados (`_activar_pendientes`) | Estados de anulación y reembolso, conciliación y registro del costo del proveedor |
| 10 | **Pagos a profesores:** solo clases realizadas y conciliadas. Lo pendiente, cancelado, no realizado o en reclamo no se liquida. **El profesor elige cobro semanal (corte el viernes) o mensual (corte el último viernes del mes)** y pide el pago; se paga el lunes siguiente al corte, o el siguiente día hábil si es feriado. **Mínimo $10.000 por retiro**; bajo eso el saldo se acumula. Un cambio de frecuencia rige desde el ciclo siguiente; un profesor nuevo parte en semanal. Separar lo cobrado, las obligaciones pendientes y lo devengado. Confirmar que el proveedor permite administrar y transferir fondos a los profesores | El profesor pide el retiro y el admin lo aprueba, transfiere y registra el n.º de operación (`solicitar_retiro`, `aprobar_retiro`, `marcar_pagado_retiro`). Ciclo, día de pago y mínimo en `alumnos/liquidacion.py`. Cuenta propia y cifrada (`CuentaBancaria`) | Conciliación y reporte de lo cobrado, pendiente y devengado (ejemplo en la sección 7). Revisión contable antes de pagar con dinero real |
| 11 | **Proyección:** 300 clases el primer año (132 / 26 / 8) y 50% crédito / 50% débito o prepago. **Son supuestos**, no datos observados; se reemplazan con ventas reales | No aplica | Nada: los escenarios de medios de pago (todo crédito, 50/50, todo débito) ya están en la sección 7 |

## 7. Cambio del precio promedio y flujo de caja

**Antes:** valor fijo de $15.000 por clase, con $12.000 para el profesor (constantes `VALOR_INSCRIPCION` y `PAGO_PROFESOR` del código anterior). Equivale a una comisión de 20%.
**Ahora:** precio según plan y tarifa, y comisión de **15%, IVA incluido**.

| Por clase (tarifa base) | Paga el alumno | Ingreso de LBWUS | Profesor |
|---|---|---|---|
| Antes | $15.000 | $3.000 (20%) | $12.000 |
| Flexible | $15.000 | $2.250 | $12.750 |
| Progreso | $14.750 | $2.212,5 | $12.537,5 |
| Intensivo | $14.500 | $2.175 | $12.325 |

El ingreso de LBWUS por clase **baja entre 25% y 27,5%**. Pesa más que el descuento por paquete.

### Escenario de referencia del primer año (proyección de 300 clases)

Las **300 clases son una proyección de partida, no un tope**: el volumen real puede ser mayor. Los valores **por clase y por compra** (tablas anteriores y siguientes) no dependen del volumen.

Mezcla inicial del equipo: **132 compras Flexible, 26 Progreso y 8 Intensivo**. Es una distribución de partida, **no son ventas reales**. No incluye devoluciones, prórrogas ni clases vencidas.

| Plan | Compras | Clases | Cobrado | Comisión LBWUS (15%) |
|---|---|---|---|---|
| Flexible | 132 | 132 | $1.980.000 | $297.000 |
| Progreso | 26 | 104 | $1.534.000 | $230.100 |
| Intensivo | 8 | 64 | $928.000 | $139.200 |
| **Total** | **166** | **300** | **$4.442.000** | **$666.300** |

- **Ticket medio:** $26.759 por compra.
- **Precio medio por clase:** $14.807, es decir 1,3% menos que los $15.000 anteriores.
- **Profesores (85%):** $3.775.700.
- **IVA contenido en la comisión de LBWUS:** $106.350 (`iva_incluido`).

### Costo de Transbank (supuesto referencial)

Tasas del equipo: **2,29% + IVA** para crédito y **1,49% + IVA** para débito o prepago. Son referenciales: están sujetas a mínimos y a las condiciones reales del contrato. El cálculo no aplica mínimos. La comisión se cobra sobre el total pagado, incluida la parte del profesor.

| Por compra | Crédito | Débito o prepago | Comisión LBWUS | Neto (crédito / débito) |
|---|---|---|---|---|
| Flexible ($15.000) | $409 | $266 | $2.250 | $1.841 / $1.984 |
| Progreso ($59.000) | $1.608 | $1.046 | $8.850 | $7.242 / $7.804 |
| Intensivo ($116.000) | $3.161 | $2.057 | $17.400 | $14.239 / $15.343 |

| Escenario de 300 clases | Costo Transbank | Neto de LBWUS | % de lo cobrado |
|---|---|---|---|
| Todo en crédito | $121.049 | $545.251 | 12,3% |
| **Supuesto del equipo: 50% crédito y 50% débito o prepago** | $99.905 | $566.395 | 12,8% |
| Todo en débito o prepago | $78.761 | $587.539 | 13,2% |

El 50/50 es un supuesto financiero, no un comportamiento observado. Se reemplaza con datos reales cuando existan. Es antes de otros costos e impuestos.

### Cómo se registra el dinero cobrado por adelantado

El alumno paga todo el paquete al comprar, pero las clases se dictan durante 30 o 60 días. Hay que separar tres cosas. Ejemplo con un **Intensivo ($116.000) tras 2 de 8 clases realizadas**:

| Concepto | Monto |
|---|---|
| Efectivo cobrado | $116.000 |
| Ingreso ya devengado de LBWUS (2 × $2.175) | $4.350 |
| Por liquidar al profesor (2 × $12.325) | $24.650 |
| Obligación pendiente por 6 clases no dictadas | $87.000 |
| **Suma** | **$116.000** |

Mientras no se dicten las clases, ese dinero es una **obligación**, no un ingreso. Con los puntos 1 y 3 de la sección 6, tampoco pasa a ser ganancia al vencer el paquete.

### Devolución proporcional al precio pagado

Se devuelve lo no usado al **precio por clase efectivamente pagado**, no a la tarifa del profesor. Según los puntos 1 y 9 de la sección 6, el estudiante recibe el monto completo y LBWUS absorbe el costo de Transbank:

| Plan | Clases usadas | Devolución |
|---|---|---|
| Progreso | 0 | 4 × $14.750 = $59.000 |
| Progreso | 1 | 3 × $14.750 = $44.250 |
| Progreso | 2 | 2 × $14.750 = $29.500 |
| Intensivo | 0 | 8 × $14.500 = $116.000 |
| Intensivo | 1 | 7 × $14.500 = $101.500 |
| Intensivo | 2 | 6 × $14.500 = $87.000 |

## 8. Validaciones previas al lanzamiento comercial

Fuera del alcance de esta tarea, pero condición para cobrar dinero real:
- **Revisión jurídica (punto 12)** según la Ley N.º 19.496 de Protección de los Derechos de los Consumidores: retracto, proporcionalidad de las restricciones, cancelaciones e inasistencias, devoluciones, responsabilidades de intermediación, y protección de menores y de sus datos. Ninguna regla interna puede restringir derechos irrenunciables.
- **Revisión contable y tributaria (punto 13)** de las comisiones, los documentos tributarios, las obligaciones de los profesores, los pagos anticipados, las devoluciones y el reconocimiento de ingresos, incluidos los costos de Transbank y sus impuestos.
- **Validación operativa de pagos (punto 14):** contrato verificado con el proveedor, conciliación y devolución funcionando, y un procedimiento autorizado para liquidar a profesores. Se prueba con operaciones de prueba: compras, rechazos, anulaciones, devoluciones parciales, clases completadas y escenarios de error.

## 9. Aprobación y trazabilidad

El equipo debe confirmar expresamente que este documento refleja las decisiones comerciales acordadas. Una vez aprobado, es la referencia para actualizar los Términos y Condiciones, el flujo de caja, las reglas del sistema y los criterios de aceptación de las tareas de Jira.

**Aprobadores (punto 15):** Francheska, Franco y Benjamín.
**Estado de aprobación:** pendiente.

La aprobación del equipo **no reemplaza** las revisiones jurídica, contable, tributaria ni contractual necesarias para operar con dinero real.

**Los puntos de este documento son propuestas para aprobación interna. No constituyen certificación de cumplimiento legal ni autorización para recibir pagos reales.**

## 10. Cómo reproducir las cifras

Las funciones de `alumnos/paquetes.py` (`cotizar`, `precio`, `comision`, `pago_profesor`, `iva_incluido`) devuelven los valores de las secciones 1, 2 y 7. Las pruebas están en `tests/test_paquetes.py`. La comisión de Transbank es `monto × tasa × 1,19`, sin mínimos.

## 11. Control de saldos y reservas (S4-05 / SCRUM-85, verificado el 31-oct-2026)

**Modelo que se usa.** La compra y la reserva usan solo `PaqueteClases`:
- Compra: `comprar_paquete` → `iniciar_compra_paquete` crea el paquete `pendiente` con el monto del servidor → `confirmacion` → `PaqueteClases.confirmar_pago` lo activa (o lo rechaza) y fija la vigencia.
- Reserva: `InscripcionService.inscribir_alumno_en_sesion` → `_paquete_con_clases`, que bloquea los paquetes del alumno con ese profesor (`select_for_update`).
- `PlanAlumno` (`PlanesService.crear_plan_desde_pago` y `consumir_clase_de_plan`) **no se usa en el flujo de compra ni de reserva**: ninguna vista lo crea ni lo consume. Pero `calcular_saldos` sí suma los `PlanAlumno` con pago confirmado, y el admin de Django permite crearlos y editarlos: un registro histórico o creado a mano cambia el saldo del profesor. Si se retira o se conecta, lo decide el equipo; ver el reporte del sprint.
- Si el alumno anula en Webpay (`TBK_TOKEN`), el paquete queda `pendiente`: no se puede usar, pero tampoco pasa a rechazado. Si Transbank reenvía el retorno, `confirmacion` vuelve a llamar a `commit()`; Transbank lo rechaza y no se activa nada dos veces.

**Reglas** (todas en `alumnos/services.py` y en `alumnos/models/`, archivos `clases.py` y `pagos.py`):

| Regla | Dónde | Prueba |
|---|---|---|
| Saldo = `clases − inscripciones.consumidas()`; las consumidas son las activas (confirmada o pendiente) de sesiones no canceladas | `PaqueteClases.clases_disponibles`, `InscripcionQuerySet.consumidas` | `test_cada_paquete_permite_exactamente_sus_clases`, `test_compra_aprobada_de_cada_plan_deja_su_saldo` |
| Reservar gasta 1 clase; sin saldo, `SinClasesDisponiblesError` | `_paquete_con_clases` | `test_reservar_descuenta_exactamente_una_clase`, `test_sin_paquete_no_se_puede_reservar` |
| Solo sirve un paquete `activa` del mismo profesor, con la clase dentro de su vigencia | `_paquete_con_clases` | `test_paquete_de_otro_profesor_pendiente_o_ajeno_no_sirve`, `test_paquete_rechazado_no_se_usa`, `test_paquete_vencido_o_sesion_fuera_de_la_vigencia` |
| Se gasta primero el paquete que vence antes | `order_by('fecha_fin', 'pk')` | `test_se_gasta_el_paquete_que_vence_primero` |
| Cancelar antes del inicio devuelve la clase y libera el cupo; después del inicio no se puede | `Inscripcion.puede_cancelar` | `test_cancelar_devuelve_la_clase_y_libera_el_cupo`, `test_no_se_cancela_una_clase_que_ya_empezo` |
| Si el profesor cancela la sesión, la clase vuelve | `consumidas()` excluye sesiones canceladas | `test_si_el_profesor_cancela_la_sesion_la_clase_vuelve` |
| La misma sesión no se reserva dos veces: lo frena el servicio y, si dos llegan juntas, la restricción única | `InscripcionDuplicadaError`, `UniqueConstraint` | `test_misma_sesion_dos_veces_se_rechaza_y_descuenta_una`, `test_03_forzado_unique_constraint_en_base_de_datos` |
| Reprogramar mueve la reserva sin gastar otra clase | `reprogramar_inscripcion` | `test_mueve_la_reserva_sin_gastar_otra_clase`, `test_reprogramar_y_cancelar_deja_el_saldo_completo` |
| Una orden de Webpay que no es de un paquete no activa nada | `PaqueteClases.confirmar_pago` | `test_orden_desconocida_no_activa_ningun_paquete` |
| Dos reservas simultáneas por la última clase o el último cupo: gana una | `select_for_update` sobre sesión, inscripciones y paquetes | `TestConcurrenciaMultihiloInscripcion` (ver abajo) |

**Concurrencia.** Las pruebas con hilos de `tests/test_concurrencia_inscripcion.py` corren siempre, contra PostgreSQL, y exigen el resultado exacto (gana una y la otra recibe `CupoAgotadoError` o `SinClasesDisponiblesError`). Para correrlas: `DATABASE_URL=<PostgreSQL de pruebas> python manage.py test tests.test_concurrencia_inscripcion`. **Nunca con la base de producción**: Django crea y borra una base `test_…` en ese servidor.

## 12. Agregado de videos (decidido 08-nov-2026)

Reglas en `alumnos/paquetes.py` y `alumnos/videos_extra.py`; pruebas en `tests/test_paquetes_videos.py` y `tests/test_*videos_extra*.py`. Ya funciona: venta junto con el paquete, biblioteca del profesor, entrega y visualización, aviso al profesor, pago, atrasos, reclamos y la compra de videos extra (pantalla del alumno adulto y del apoderado del menor, con registro de quién pagó) y la devolución de videos no entregados (la registra soporte desde el ticket). Falta: la reversa automática en Webpay de las devoluciones (hoy se devuelve a mano).

| Plan | Videos del agregado | Precio | Entrega obligatoria del profesor |
|---|---|---|---|
| Flexible | 1 | $10.000 | 1 video a más tardar el día 14 |
| Progreso | 4 | $40.000 | 2 videos el día 15 y 2 más a más tardar el día 23 |
| Intensivo | 6 | $60.000 | 2 videos el día 20, 2 el día 40 y 2 a más tardar el día 53 |

- **Precio fijo**: $10.000 por video ($5.000 hasta el 27-nov-2026; lo ya vendido conserva su precio), igual con todos los profesores. Se ofrece en una ventana al agregar el paquete y se paga junto con él.
- **Videos extra** (después de contratar): $10.000 cada uno, o la promoción de **3 por $27.000** (10% de descuento). Máximo **6 por paquete**, solo si al paquete le quedan 14 días o más; el profesor los comparte dentro de 14 días.
  Pueden comprarlos paquetes con o sin el agregado inicial (09-nov). Los 14 días corren desde cada compra con el pago confirmado; una compra pendiente cuenta para el tope pero no para el plazo, el cupo ni el saldo. El profesor recibe aviso al confirmarse. El valor por video es el promedio de lo pagado (agregado + extra); como todo video, se paga al compartirlo.
- **Reparto**: **26% LBWUS** (aloja los videos; 25% hasta el 25-nov-2026) y 74% el profesor, que gana cada vez que comparte un video, aunque sea el mismo.
- **Videos**: el profesor los sube por cada materia que enseña, de **máximo 30 minutos**, y se los va compartiendo al alumno. Se guardan en Cloudflare R2 (el archivo) y PostgreSQL (su ficha, la compra y el saldo). El alumno solo ve los de su profesor y su materia, **mientras el paquete esté vigente**. Si renueva, el profesor comparte contenido nuevo.
- **Pago**: se suma al saldo del profesor (`user_profesor/saldos.py`) cuando comparte el video; lo ya entregado se paga aunque después venza el paquete. Un video compartido con un paquete vigente **no se puede borrar** hasta que el paquete venza (el alumno lo pagó).
- **Sin revisión previa**. El alumno reclama con un ticket: si **no corresponde a la materia**, soporte lo deriva al profesor, que tiene **2 días hábiles** para compartir el correcto; si es **inapropiado**, lo revisa soporte y toma las medidas.
- **Atrasos**: aviso al profesor 3 días antes de cada fecha; si pasa la fecha, se abre un ticket automático para soporte y ese video no se paga hasta que lo comparta. La última fecha es 7 días antes del vencimiento del paquete, para que un atraso alcance a corregirse (09-nov).
- **Reclamos** (09-nov): el alumno o su apoderado reporta el video desde el reproductor (el menor no abre tickets). Soporte lo ve desde el ticket y, si corresponde, lo **retira**: el alumno deja de verlo, al profesor **se le descuenta** y se libera el cupo para que comparta el correcto (nunca el mismo). Si ya lo había cobrado, se descuenta de lo próximo que gane.
- **Menores**: el agregado lo compra el apoderado, igual que el paquete. El apoderado **revisa cada video y lo habilita** antes de que su estudiante lo vea, y puede quitar la habilitación (decidido 09-nov). Se le avisa cuando el profesor comparte uno.
- **Devolución por videos no entregados** (decidido 09-nov; reembolso automático y aprobación, 13-nov): soporte la registra desde el ticket de Videos (solo el agente asignado). El sistema intenta devolver **por Webpay, por el mismo medio de pago** (reversa dentro de las 3 horas y por el total; después, anulación, hasta 90 días desde la venta; el parcial en crédito solo vale sin cuotas o con cuotas emisor). El agregado va dentro de la transacción del paquete y cada extra en la suya: el monto se reparte entre ellas sin pasarse de lo pagado en cada una, y cada reembolso queda registrado **antes** de llamar a Transbank para no devolver dos veces. Si Transbank rechaza, soporte ve el motivo y puede reintentar; si no se puede, **soporte pide la aprobación del administrador** para transferir a mano (opción A: el segundo control es solo para la transferencia manual) y recién entonces la marca "devuelta", una sola vez. Se devuelve lo pagado por cada video (el promedio entre el agregado y los extra) por los que faltan: lo contratado, menos lo compartido y lo ya devuelto. El monto lo calcula el servidor. Lo devuelto sale de lo que el profesor debe entregar (no puede compartirlo y cobrarlo dos veces ni cuenta como atraso) y no cambia lo que cobra por lo que sí entregó. Se le cuenta al alumno en el ticket y se avisa al profesor. **Requisito externo:** Transbank debe habilitar la anulación por API para el comercio.
- **Pendiente**: la devolución por clases en vivo (decidido 13-nov: no por ahora, ver sección 5).

## 13. Clase extra y plazos del paquete (decidido 14-nov-2026)

Reglas en `alumnos/clase_extra.py` y `alumnos/models/clase_extra.py`; pruebas en `tests/test_clase_extra.py`. Se construye por tramos, cada uno con su PR: primero el servidor (pedir, aceptar, rechazar, vencer), luego el asistente de 3 pasos del alumno, la bandeja del profesor y, al final, el pago cuando no hay paquete.

- **Qué es**: el alumno propone un día y una hora **fuera del horario del profesor** (no dentro de una franja semanal suya, aunque todavía no tenga bloques, ni sobre un bloque libre). El profesor decide. Si acepta, se crea la sesión de 60 minutos y se reserva con el mismo servicio de siempre, así que la sala virtual funciona igual que en cualquier clase.
- **Cómo se paga**: se descuenta del paquete que el alumno tiene con ese profesor. **Sin paquete**, paga el valor de la clase (la clase suelta, $18.990). Ese cobro **todavía no existe**: hoy, sin paquete, no se puede pedir la clase extra.
- **Plazo para responder**: 24 horas, o hasta 4 horas antes de la clase si eso llega antes. Pasado el plazo, la solicitud queda **vencida**. Se pide con 4 horas de anticipación como mínimo.
- **Si el paquete ya no sirve cuando el profesor acepta** (se agotó o venció): la solicitud queda **vencida**, no pendiente.
- **Los paquetes no duran para siempre**. Ya funciona: la vigencia es de **30 días** (Flexible y Progreso) y **60 días** (Intensivo) desde que Webpay aprueba el pago; el alumno y su apoderado ven «vence el …»; la clase debe **empezar antes del vencimiento** (también la clase extra, con prueba); y lo no usado al vencer se pierde. **Falta, y queda anotado**: un **aviso al alumno cuando a su paquete le queda poco** (no existe); la prórroga gratuita única de 15 días y la devolución proporcional de lo no usado, que ya están decididas en la sección 6.
