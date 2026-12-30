# Modelo de amenazas STRIDE — P09 Core que se explica y se cura

> **Documento base:** `docs/P09_SPEC.md` (`GFT-AVAL-REQ-20261222-09`, secciones P06, P07, P08, P10, 10 y HU-07, HU-08, HU-09, HU-11, HU-13).
> **Estado:** Versión 1.0 (prototipo con datos sintéticos; pendiente validación con Seguridad, Riesgos y Jurídica del banco antes de producción).

## 1. Alcance y principio de seguridad

El sistema observa el cierre diario de Oracle Flexcube, calcula el cuadre contable de forma determinística, emite un certificado de reinicio y prepara correcciones ensayadas. **La IA no calcula cifras, no certifica reinicios ni ejecuta acciones.** Si el modelo de lenguaje se apaga, el control básico continúa operando (`HU-11`).

Superficie analizada: recolectores de solo lectura, réplica contable Oracle, motor de cuadre (`engine/balance.py`), certificador (`engine/restart.py`), diagnóstico (`engine/diagnose.py`), futuro explicador LLM, ejecutor acotado (`engine/executor.py`), bitácora de auditoría y flujo de aprobaciones.

---

## 2. Matriz STRIDE

| Categoría | Amenaza específica | Impacto | Mitigación **presente** en el prototipo | Mitigación **pendiente** para producción |
| :--- | :--- | :--- | :--- | :--- |
| **S — Suplantación** (*Spoofing*) | **Suplantación de firma** o autoaprobación (*maker = checker*) en correcciones con efecto contable (`HU-07`). | Muy alto | `BoundedExecutor.sign_action` exige dos firmas en acciones con `accounting_effect` y bloquea que el mismo identificador `actor` firme dos veces (`engine/executor.py`). | Inicio de sesión único (SSO), segundo factor (2FA/MFA) para firmar desde teléfono, firma criptográfica asimétrica vinculada a identidad corporativa y reloj confiable (NTP). Reloj inteligente solo avisa, nunca firma. |
| **T — Manipulación** (*Tampering*) | **Registros manipulados** (alteración de `audit_log.json`, logs de aplicación o evidencia del certificado para ocultar un descuadre). | Muy alto | Cadena de hashes SHA-256 (`prev_hash` + `hash`) en la bitácora y huella SHA-256 del certificado de reinicio con vencimiento (TTL) de 10 minutos (`engine/restart.py`, `engine/executor.py`). | Almacenamiento de escritura única (WORM / *append-only* inmutable) y envío en tiempo real al SIEM/bitácora corporativa del banco (`P10`). Verificación periódica de integridad de la cadena y firma digital del certificado. |
| **T — Manipulación** (*Tampering*) | **Réplica atrasada (> 60 s)** que presenta una foto vieja donde un descuadre aún no aparece (`CP-11`, `P06`). | Muy alto | `check_balance` marca `SIN_PRUEBA` si `replica_lag_seconds > 60` (`engine/balance.py`). `issue_restart_certificate` jamás emite `SEGURO` con réplica atrasada. | Monitoreo continuo del lag real sobre Oracle Data Guard / réplica del banco (`CONFIRMAR_VERSION`), validación de zona horaria/desfase de reloj entre base, app y contabilidad, y bloqueo ante pérdida de telemetría. |
| **R — Repudio** (*Repudiation*) | Negar haber aprobado, rechazado o activado el interruptor de solo lectura (`HU-07`, `HU-09`). | Alto | Registro de `actor`, `role`, `timestamp` UTC, evento y motivo obligatorio al rechazar (`sign_action` rechaza sin `reason`). | Identidad fuerte no repudiable (SSO + 2FA), retención inmutable por el plazo que defina el banco (12 meses o más para auditoría) y exportación automática a la mesa de cambios e incidentes (`P10`). |
| **I — Divulgación** (*Information Disclosure*) | **Fuga hacia el modelo de lenguaje** de cuentas, nombres, documentos o claves en prompts o registros (`HU-13`, `P07`). | Muy alto | En el prototipo actual **no hay llamadas a ningún LLM** ni datos reales; todos los escenarios son sintéticos. | Enmascaramiento obligatorio en origen (cuentas como `****1234`, sin nombres ni documentos), pruebas automáticas anti-fuga que rompan CI (`P04`), bóveda de secretos del banco, y despliegue inicial con modelo interno dentro del perímetro del banco. |
| **I — Divulgación / Integridad** | **Inyección de instrucciones (*prompt injection*)** oculta en mensajes de error o registros (`CP-18`, `P07`). | Alto | Los motores de cuadre, reinicio y diagnóstico no interpretan texto libre con un LLM; solo aplican reglas y aritmética `Decimal`. | Tratar todo registro como dato no confiable al integrar el explicador (`P07`). Bloquear cualquier salida del LLM que contenga cifras ausentes en la evidencia del motor determinístico. |
| **D — Denegación de servicio** (*Denial of Service*) | Sobrecarga sobre la base Oracle en fin de mes o caída del sistema de monitoreo (`HU-11`, `CP-22`, `CP-23`). | Alto | Arquitectura desacoplada: los motores evalúan instantáneas sin escribir en tablas del core. | Cuenta de solo lectura con *timeout* y concurrencia limitada, pausa automática de recolectores bajo presión (< 1 % CPU), y simulacro obligatorio de sistema apagado donde el cierre continúa sin cambios. |
| **E — Elevación de privilegios** (*Elevation of Privilege*) | **Abuso del ejecutor**: ejecución de SQL libre, plantillas sin firma, texto de IA o acciones fuera de la lista preaprobada (`HU-08`, `CP-19`, `P08`). | Muy alto | `BoundedExecutor.request_action` rechaza `raw_sql`, exige `template["signed"] == True` y respeta el interruptor `read_only_kill_switch`. `specs/lista-preaprobada.yaml` inicia vacía (`acciones: []`) en modo `solo_lectura`. | Cuentas de base separadas (lectura ≠ ejecución), bóveda de claves, verificación criptográfica real de firmas de plantillas, revalidación previa a ejecutar (si cambia el estado se anula la firma), kill switch probado < 10 s y aislamiento de red del ejecutor. |

---

## 3. Brechas críticas antes de producción

| Prioridad | Brecha | Acción requerida (Fase F4 / P10) |
| :--- | :--- | :--- |
| **Crítica** | Identidad de firmantes es texto plano en el prototipo. | Integrar SSO, 2FA en teléfono y roles RBAC (`operador`, `analista`, `líder funcional`, `DBA`, `auditor`, `administrador`). |
| **Crítica** | Firma de plantillas (`signed: true`) es booleana, no criptográfica. | Firmar paquetes (`00_pre.sql`, `01_cambio.sql`, `02_post.sql`, `99_reversa.sql`) con claves gestionadas en bóveda/KMS. |
| **Alta** | `audit_log.json` es un archivo local mutable. | Migrar a repositorio WORM/append-only con replicación al SIEM y exportación a ITSM. |
| **Alta** | Falta de validadores reales de enmascaramiento y *prompt injection*. | Implementar recolectores (`P04`) con pruebas de fuga en CI y compuerta de validación numérica del explicador (`P07`). |
| **Alta** | `read_only_kill_switch` inicia en `False` en memoria del proceso. | En producción iniciar en modo `solo_lectura` persistido y habilitar cambio de emergencia en < 10 s. |

## 4. Referencia normativa

- **Circular Básica Financiera (CE 004 de 2026):** gestión de riesgo operacional y continuidad del servicio (`P09_SPEC.md`, sec. 10). *[VALIDAR JURÍDICA]*
- **Circular Externa 028 de 2016:** reporte de interrupciones significativas y afectación a clientes. *[VALIDAR JURÍDICA]*
- **Ley 1581 de 2012 y Circular 002 de 2024 de la SIC:** uso mínimo y proporcional de datos personales en IA y enmascaramiento en origen. *[VALIDAR JURÍDICA]*
