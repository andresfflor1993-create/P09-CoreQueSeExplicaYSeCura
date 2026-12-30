# P09 · Core que se explica y se cura

Prototipo funcional del **Proyecto 09 · Core que se explica y se cura** (`GFT-AVAL-REQ-20261222-09`), seleccionado como el **puesto #2** en la *Matriz de priorización - 50 proyectos* (puntaje **4.25**, 7/7 veces en el top 5, inmediatamente después de P18).

> **Aviso importante:** Este repositorio usa **datos sintéticos** y no se conecta a ningún core bancario real. Las consultas Oracle/Flexcube incluyen la marca `CONFIRMAR_VERSION` y requieren validación formal antes de uso productivo.

## Principio de diseño

> **El core avisa antes de fallar, explica la causa con pruebas y prepara su corrección. Una persona aprueba.**

- **100 % determinístico (sin IA en el cálculo):** cuadre contable (`Decimal` exacto), certificación de reinicio (`SEGURO` / `NO_SEGURO` / `SIN_PRUEBA`, vencimiento 10 min) y diagnóstico por reglas.
- **Lista preaprobada vacía:** [`specs/lista-preaprobada.yaml`](specs/lista-preaprobada.yaml) inicia vacía (`acciones: []`).
- **Doble firma y kill switch:** toda acción con efecto contable exige dos firmas de personas distintas (`maker ≠ checker`), rechazar exige motivo, y el interruptor de **solo lectura** bloquea cualquier ejecución.
- **Nunca SQL libre:** el ejecutor solo acepta plantillas firmadas (`00_pre.sql`, `01_cambio.sql`, `02_post.sql`, `99_reversa.sql`).

## Estructura del repositorio

```text
P09-CoreQueSeExplicaYSeCura/
├── docs/P09_SPEC.md              # Especificación base GFT-AVAL-REQ-20261222-09
├── specs/
│   ├── program_cards.json        # Fichas de 5 programas críticos (CL, IC, SI, GL, EOD)
│   ├── remedy_templates.json     # 5 plantillas firmadas con pre/cambio/post/reversa
│   ├── lista-preaprobada.yaml    # Inicia vacía por política
│   └── scenarios.json            # 4 escenarios sintéticos de cierre nocturno
├── engine/
│   ├── balance.py                # Motor determinístico de cuadre contable
│   ├── restart.py                # Certificador de reinicio seguro (TTL 10 min, SHA-256)
│   ├── diagnose.py               # Diagnóstico por capas (Oracle / Flexcube / GL)
│   ├── remedy.py                 # Preparador y ensayo en ambiente gemelo
│   ├── executor.py               # Ejecutor acotado, maker-checker, kill switch, bitácora SHA-256
│   ├── simulator.py              # Integrador de escenarios
│   └── server.py                 # API REST + estáticos (puerto 8090 por defecto)
├── web/                          # Interfaz Swiss Light (barra lateral #001326, sin degradados)
└── tests/test_p09.py             # Suite automatizada unittest (10 pruebas)
```

## Cómo ejecutar

```bash
# Servidor local (puerto 8090 por defecto)
python3 engine/server.py

# Pruebas automatizadas
python3 -m unittest discover -s tests -v

# Verificación de sintaxis JS
node --check web/app.js
```

## Endpoints REST

- `GET /api/health`
- `GET /api/scenarios`
- `GET /api/evaluate?scenario=SC-01&action=REINTENTAR`
- `GET /api/programs`
- `GET /api/remedies`
- `GET /api/approvals`
- `POST /api/rehearse`
- `POST /api/actions/request`
- `POST /api/actions/sign`
- `POST /api/kill-switch`
