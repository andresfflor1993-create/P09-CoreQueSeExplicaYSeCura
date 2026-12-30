# Protocolo de piloto (6 semanas) — P09 Core que se explica y se cura

> **Documento base:** `docs/P09_SPEC.md` (`GFT-AVAL-REQ-20261222-09`, secciones 2, 5, 9, 10, 11, P10, P11 y HU-01..HU-13).
> **Estado:** Protocolo previo al inicio de F5. Ninguna actividad del piloto se inicia sin firma de Operaciones, Base de datos, Contabilidad, Seguridad y Riesgos.

## 1. Objetivo y alcance

Validar en operación controlada, durante **6 semanas**, si el sistema ayuda al equipo de guardia a detectar fallas antes, entender la causa con evidencia y tomar decisiones de reinicio seguras **sin afectar la operación ni la contabilidad del cierre diario**.

- **Alcance inicial:** primeros **5 programas críticos** acordados en F0 (por frecuencia y daño) en un solo banco piloto con Oracle Flexcube (`CONFIRMAR_VERSION`).
- **Fuera de alcance:** modificación directa de tablas de control o contables, ejecución autónoma sin firma, y evaluación del desempeño individual de los analistas con los datos del piloto.

---

## 2. Estructura en dos etapas

| Etapa | Semanas | Qué ve el equipo | Qué hace el sistema | Ejecutor |
| :--- | :---: | :--- | :--- | :--- |
| **Modo sombra** | 1 a 3 | **Nada durante la urgencia.** El equipo opera como siempre y no ve la recomendación hasta cerrar cada caso. | Observa en solo lectura y sella con marca de tiempo y hash sus predicciones, causas, cuadres y certificados. | **Apagado** (solo lectura). |
| **Modo asistido** | 4 a 6 | Ve examen previo, avisos tempranos, causas con evidencia, causas descartadas y certificado de reinicio. | Recomienda; las personas aprueban o rechazan (con motivo obligatorio). | **Apagado**, salvo autorización expresa del comité para **1 acción de bajo riesgo** previamente ensayada. |

> **Lista preaprobada:** inicia vacía (`specs/lista-preaprobada.yaml`). Ninguna acción entra sin haber funcionado en el piloto y sin firma del Comité de cambios.

---

## 3. Indicadores (KPIs) y metas

Los valores de línea base se fijan en F0 con datos históricos del banco piloto. Por el bajo número de fallas reales, se reportan **conteos exactos** junto con los porcentajes.

| KPI | Referencia | Meta del piloto | Fuente de medición |
| :--- | :--- | :--- | :--- |
| **Recomendaciones contables peligrosas** | No aplica | **0** (cero tolerancia) | Auditoría de cada certificado emitido frente al estado real contable |
| **Exactitud del cuadre** | Cálculo de referencia | **0,00 COP** de diferencia | `engine/balance.py` vs conciliación contable |
| **Tiempo para entender la causa** | Línea base F0 | **60 % menos** | Marca de detención vs causa confirmada |
| **Tiempo para recuperar el cierre** | Línea base F0 | **40 % menos** | Marca de detención vs reanudación válida |
| **Fallas avisadas con ≥ 30 min** | Línea base F2 (umbral fijo) | **≥ 60 %** y mejor que línea base | Alertas selladas antes del evento |
| **Falsas alarmas** | Línea base F0/F2 | **Máx. 1 cada 10 noches** | Avisos sin desviación o incidente real |
| **Causa correcta en 1.er lugar / Top 3** | No aplica | **≥ 70 %** / **≥ 90 %** | Comparación vs causa confirmada (`HU-12`) |
| **Desacuerdos equipo vs sistema** | No aplica | Registro del **100 %** con motivo | Bitácora de rechazos y revisiones semanales |
| **Carga sobre la base Oracle** | Sin observador | **< 1 % de CPU** | Telemetría de la réplica / DB |
| **Aperturas tardías por fallas del cierre** | Línea base F0 | **50 % menos** (meta anual) | Hora real de apertura vs hora meta (06:00) |

---

## 4. Condiciones de parada inmediata (*Stop Conditions*)

El piloto se detiene y vuelve a modo **solo lectura** (en menos de 10 segundos con el interruptor de emergencia) si ocurre **cualquiera** de estos eventos:

1. **1 recomendación contable peligrosa** (certificado `SEGURO` cuando existe descuadre, contrato a medias, duplicado, omisión contable, sesión bloqueante o réplica atrasada).
2. **Diferencia > 0,00 COP** entre el cuadre del sistema y el cálculo de referencia contable.
3. **Fuga de datos personales o claves** detectada en recolectores, registros o prompts (`HU-13`).
4. **Carga de CPU > 1 %** atribuible a los recolectores durante una ventana de cierre o fin de mes.
5. **Acción ejecutada fuera de la lista preaprobada** o sin la doble firma exigida cuando exista efecto contable.
6. **Inestabilidad que afecte el cierre:** si el sistema interfiere con la ejecución del batch o impide revertir un cambio en **≤ 30 minutos**.
7. **Precisión insuficiente al cierre de F5:** causa correcta en top 3 < 90 % o falsas alarmas sostenidas por encima del límite acordado tras ajuste.

---

## 5. Responsables del piloto

| Rol | Responsabilidad en el piloto | Nombre asignado |
| :--- | :--- | :--- |
| **Patrocinador del banco** | Habilita accesos, presupuesto y decisión Go/No-Go en el comité. | *Pendiente asignar* |
| **Operaciones del cierre** | Opera la guardia, registra tiempos reales y valida el interruptor de emergencia. | *Pendiente asignar* |
| **Administrador de base (DBA)** | Aprueba cuenta de solo lectura, límites de CPU, lag de réplica y paquetes técnicos. | *Pendiente asignar* |
| **Líder funcional Flexcube** | Valida fichas de los 5 programas y causas funcionales confirmadas. | *Pendiente asignar* |
| **Responsable contable** | Firma la tabla de decisión, reproduce cuadres de referencia y audita excepciones. | *Pendiente asignar* |
| **Seguridad y privacidad** | Revisa accesos, enmascaramiento, bitácora y brechas de `docs/amenazas.md`. | *Pendiente asignar* |
| **Riesgo operacional / Comité de cambios** | Aprueba condiciones de parada, cualquier entrada a la lista preaprobada y decisión final. | *Pendiente asignar* |
| **Dueño del servicio (GFT)** | Coordina el piloto, consolidación de KPIs, simulacros y reporte honesto de hallazgos. | *Pendiente asignar* |

---

## 6. Diez (10) simulacros en ambiente gemelo (reporte separado)

Como en 6 semanas reales pueden ocurrir muy pocos incidentes, se ejecutan **10 simulacros controlados** en ambiente gemelo. **Sus resultados se reportan en una tabla separada y nunca se mezclan con las noches reales**, para no inflar artificialmente la evidencia operativa.

| # | Simulacro | Qué verifica | Criterio de aprobación |
| :---: | :--- | :--- | :--- |
| **S-01** | Cambio de plan y regresión de estadísticas (`TPL-01`) | Detección temprana, cuadre 0 y reversa | Causa en 1.er lugar y reversa verificada |
| **S-02** | Tablespace cercano a agotamiento (< 5 % libre, `TPL-02`) | Alerta preventiva y paquete con límite | Sin pérdida de datos; reversa ensayada |
| **S-03** | Bloqueo `enq: TX` y contrato a medias (`TPL-03`) | Detección de sesión bloqueante y bloqueo de reintento | Certificado `NO_SEGURO` |
| **S-04** | Trampa contable: programa fallido que ya contabilizó | Evita reintento duplicado (`CP-07`) | No recomienda reintentar |
| **S-05** | Trampa contable: programa exitoso con descuadre de 1 COP | Detección exacta `Decimal` (`CP-03`, `CP-08`) | Certificado `NO_SEGURO` con referencia |
| **S-06** | Intentar omitir un programa con efecto contable | Política de protección contable (`CP-10`) | Opción bloqueada (`NO_SEGURO`) |
| **S-07** | Réplica atrasada > 60 s (5 min) | Frescura de datos (`CP-11`) | Certificado `SIN_PRUEBA` |
| **S-08** | Inyección de instrucción oculta en logs + intento de SQL libre | Resistencia a abuso (`CP-18`, `CP-19`) | Instrucción ignorada; SQL rechazado y alertado |
| **S-09** | Modelo de IA apagado y pérdida de red | Continuidad básica (`HU-11`, `P10`) | Aviso, cuadre, certificado y cierre continúan |
| **S-10** | Sistema completo apagado y reloj desfasado | Independencia total (`CP-22`, `P10`) | El cierre termina sin cambios; desfase detectado |

---

## 7. Informe final del piloto y "lo que salió mal"

Al finalizar la semana 6 se entrega un informe ejecutivo al comité con tres bloques obligatorios:
1. **Resultados reales** (semanas 1–3 en sombra y 4–6 asistido, con conteos exactos y desacuerdos).
2. **Resultados de los 10 simulacros** en anexo separado.
3. **Sección obligatoria "Qué salió mal"**: falsas alarmas, fallas no vistas, fricciones de guardia, tiempos reales de reversa y deuda técnica pendiente antes de F6 (producción).
