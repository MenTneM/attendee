<!-- Contenido que se integra en el fichero de resultado de la historia: <slug>-result.md (la revisión actualiza el mismo fichero). No es un fichero aparte. -->

## Verification & AC Proof

| ID | Implementation (file:line) | Executed Test / Command | Observed Result |
|---|---|---|---|
| <criterio> | `<fichero:línea>` | `<comando exacto>` (directorio: `<dir>`, salida <código>) | <VERIFICADO / NO VERIFICADO / INCONCLUSO> — <salida relevante> — [evidencia](<ruta relativa a docs/evidencias/<ID>/...>) |

### Contexto de la verificación
- Historia: <ID y título>
- Rama y commit: `<rama>` `<sha>` (indicar si había cambios sin confirmar)
- Entorno usado: <nombre del entorno de pruebas> (destino comprobado: host `<host>`, base `<bd>`; no es producción)
- Fecha y hora: <AAAA-MM-DD HH:MM> (Europe/Madrid)
- Variante: <odoo-doodba | web-next | airflow | python-bi-iot>
- Modelo: `grok-4.6-medium`, `fast=false`

### Auditoría de lo ejecutado
- Pruebas que corrieron: <n> (ninguna saltada, ninguna filtrada). Las del criterio aparecen: sí / no.
- Rojo antes del verde: <demostrado con `…` | no demostrado: motivo>.
- Errores o avisos nuevos en el log: <ninguno | lista>.
- Radio de impacto comprobado: <qué dependientes se probaron y cuáles quedan sin probar>.
- Qué no se pudo verificar: <lista concreta, con el motivo y lo que haría falta>.
- **Veredicto global:** VERIFICADO | NO VERIFICADO | INCONCLUSO

### Riesgos aceptados (`riesgos_aceptados`)
<!-- Si no hay riesgos no verificados aceptados, dejar `riesgos_aceptados: []`. Una aceptación que no conste aquí no cuenta. -->
```yaml
riesgos_aceptados: []
# Ejemplo cuando Miguel acepta explícitamente un riesgo no verificado:
# riesgos_aceptados:
#   - riesgo: "<descripción concreta del riesgo o criterio no verificado>"
#     aceptado_por: "Miguel Mesa"
#     fecha: "AAAA-MM-DD"
#     motivo: "<motivo explícito de la aceptación>"
```

## Review
- Nivel de revisión: <none | low | medium | high>. Modelo: `grok-4.6-medium`, `fast=false`.
- Verificación durante la revisión: <commit, comprobaciones y veredicto, con enlaces a docs/evidencias/<ID>/>.
- Hallazgos y carencias de cobertura: <lista o ninguno>.

<!-- Sin datos personales ni secretos en esta evidencia. -->
