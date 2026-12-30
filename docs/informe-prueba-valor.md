# Informe de prueba de valor (escenarios sintéticos) — P09

> **Conclusión directa (regla P05):** **A la fecha, este prototipo NO ha demostrado todavía que supera la línea base en un histórico de 90 noches reales**, porque aún no se cuenta con datos históricos reales del banco piloto ni con la repetición cronológica completa de 90 noches (`P05`). Todo el resultado que se presenta abajo proviene de **escenarios sintéticos** y **supuestos de negocio ilustrativos no verificados**. **Las metas no se ajustan.**

> **Documento base:** `docs/P09_SPEC.md` (`GFT-AVAL-REQ-20261222-09`, secciones 2, 5, 13, 15 y P05).
> **Etiqueta de datos:** `SINTÉTICO / NO VERIFICADO EN PRODUCCIÓN`.

---

## 1. Qué se evaluó y qué falta

| Dimensión | Estado actual | Qué falta para la compuerta de la semana 11 (F2) |
| :--- | :--- | :--- |
| **Motor de cuadre (`engine/balance.py`)** | Implementado y determinístico (`Decimal` exacto, sin IA). | Validar consultas (`CONFIRMAR_VERSION`) sobre réplica real de Flexcube y reproducir 20 cuadres a mano con Contabilidad (`CP-01`). |
| **Certificador (`engine/restart.py`)** | Implementado (TTL 10 min, SHA-256, bloqueo en réplica > 60 s). | Probar sobre histórico real del banco y 100 escenarios inyectados formales. |
| **Predicción y repetición cronológica (`P05`)** | **No implementada todavía en `/engine/predict`.** | Construir predictor estadístico, repetir 90 noches en orden cronológico y medir anticipación ≥ 30 min y falsas alarmas por cada 10 noches. |
| **Datos históricos del banco** | **No entregados.** Solo existen escenarios sintéticos. | Recibir 12 meses de historia del cierre e incidentes sin datos personales (`F0`/`F1`). |

---

## 2. Comparación línea base vs prototipo (escenarios sintéticos)

La **línea base** definida en `P05` corresponde a la operación habitual descrita en `P09_SPEC.md`: alerta cuando un programa supera un umbral fijo de duración y revisión manual en tres pantallas distintas (base de datos, aplicación y contabilidad), sin certificado de reinicio.

Los cuatro escenarios base de `specs/scenarios.json` son **datos sintéticos**:

| Escenario (sintético) | Situación simulada | Línea base (manual / umbral fijo) | Prototipo P09 (determinístico) | Resultado de seguridad |
| :--- | :--- | :--- | :--- | :--- |
| **SC-01** | `SI_EXEC` detenido a las `04:12` por bloqueo `enq: TX`, contrato a medias `CTR-SI-004291` y descuadre de `$1.420.000,00 COP`. | Solo ve caída de tiempo; tres equipos investigan manualmente si se puede reintentar. | Detecta diferencia exacta de `1420000.00 COP`, contrato a medias y sesiones activas; emite `NO_SEGURO` y bloquea reintento. | Sin riesgo de reintento a ciegas. |
| **SC-02** | `IC_LIQD` 3,4x más lento por regresión de estadísticas, pero cuadre exacto (`0,00 COP`). | Alerta tardía por duración fija; incertidumbre contable. | Confirma cuadre `CUADRADO` (`0,00 COP`), identifica regresión de estadísticas y sugiere `TPL-01`. | Evita escalamiento contable innecesario. |
| **SC-03** | `CL_ACCR` con tablespace al `3,8 %` libre y **réplica atrasada 240 s** (> 60 s). | Riesgo de confiar en una consulta desactualizada y reintentar sin espacio. | Detecta lag de `240 s > 60 s` y emite `SIN_PRUEBA`; **no permite `SEGURO`**. | Previene falsa sensación de seguridad. |
| **SC-04** | Noche normal (`05:24`), margen `+24 min`, cuadre `0,00 COP`. | Sin alerta. | `CUADRADO`, margen positivo, sin falsas alarmas. | Consistente con operación normal. |

> **Nota sobre cobertura de fallas:** además de estos 4 escenarios base, el repositorio cuenta con pruebas automatizadas (`tests/test_p09.py`) y un evaluador de escenarios sintéticos inyectados en `evals/` (ver `evals/report.json` generado por `python3 evals/run_evals.py`). Esos conteos demuestran **corrección lógica de las reglas determinísticas**, no desempeño predictivo ni ahorro económico real.

---

## 3. Ejemplo ilustrativo de impacto en una noche (datos ficticios)

Tomado directamente de la sección 5 de `docs/P09_SPEC.md` (**100 % ficticio**):

| Opción ante falla en préstamos (38.480 / 52.000 contratos) | Hora estimada de apertura | Efecto contable | Evaluación |
| :--- | :---: | :--- | :--- |
| Proceso manual del ejemplo | `06:38` (38 min tarde) | Sin certificado | Apertura tardía |
| Reintentar sin corregir | Sin hora confiable | Diferencia `0` | Puede volver a fallar |
| Omitir el programa | No aplica | `COP 451,3 M` sin causar | Bloqueada (`NO_SEGURO`) |
| Corregir y reintentar | `04:18` (102 min de margen) | Diferencia `0` | Recomendada (con firmas) |

---

## 4. Supuestos de negocio **NO verificados**

La sección 13 de `docs/P09_SPEC.md` incluye un ejemplo financiero para evaluar si el proyecto se paga solo. Se reproduce aquí **explícitamente como supuesto ilustrativo**, no como resultado ni proyección garantizada:

| Concepto | Valor ilustrativo (`P09_SPEC.md`) | Estado |
| :--- | ---: | :--- |
| Noches de cierre / año | 250 | Supuesto no verificado |
| Incidentes / año | 24 | Supuesto no verificado |
| Costo promedio por incidente | COP 45 millones | Supuesto no verificado |
| Aperturas tardías / año | 4 | Supuesto no verificado |
| Costo adicional por apertura tardía | COP 380 millones | Supuesto no verificado |
| Costo anual total | COP 2.600 millones | Calculado sobre supuestos |
| Ahorro por acortar incidentes (40 %) | COP 432 millones | Meta no demostrada |
| Ahorro en aperturas tardías (50 %) | COP 760 millones | Meta no demostrada |
| **Ahorro bruto anual** | **COP 1.192 millones** | **No verificado** |

**Regla de decisión (`P09_SPEC.md`, sec. 13):** una vez reemplazados estos valores con cifras reales del banco en F0, si el costo anual del servicio más la porción anual de implementación supera el ahorro real estimado, **la recomendación es no continuar**.

---

## 5. Siguientes pasos para emitir una decisión real (Go / No-Go, semana 11)

1. Obtener 12 meses de historia real (sin datos personales) y fijar la línea base de F0.
2. Implementar `/engine/predict` y repetir 90 noches en orden cronológico estricto (`P05`), informando aciertos, falsas alarmas, fallas no vistas y anticipación en minutos (con conteos e intervalos, no solo porcentajes).
3. Validar 20 cuadres a mano con Contabilidad (`CP-01`) y las consultas `CONFIRMAR_VERSION` en el ambiente del banco.
4. Ejecutar el protocolo de piloto de 6 semanas (`docs/protocolo-piloto.md`) con los 10 simulacros reportados por separado.
