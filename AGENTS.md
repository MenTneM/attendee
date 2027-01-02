[PROYECTO: attendee | MARCA: mentnem | WORKER: cachyos-miguel | PROD: no]

# AGENTS.md — Attendee / Reuniones MenTneM (L1)

## 1. Identidad y alcance
- **Proyecto:** Reuniones / Attendee (`meets.mentnem.com`).
- **Slug L0:** `attendee` | **Marca:** `mentnem` | **Worker:** `cachyos-miguel`.
- **Odoo:** `https://projects.mentnem.com` (proyecto `MenTneM Sistemas`).
- **Repositorio:** `MenTneM/attendee` (rama `main`).
- **Origen:** fork de `attendee-labs/attendee`. No es un espejo puro: tiene cambios propios de Nextcloud Talk.
- **Nivel de privacidad Meta Muse:** `rojo` (puede haber contenido de reuniones).
- **Idioma obligatorio:** español de España en commits propios, documentación interna y respuestas. El código y los textos upstream pueden seguir en inglés.

## 2. Qué es
- API de bots de reunión para plataformas como Zoom, Google Meet y, en el fork de MenTneM, Nextcloud Talk.
- **Cambios propios:** soporte MVP de Nextcloud Talk y detección de voz para no salir a los 30 minutos.
- **Talk:** una URL de reunión solo se acepta si el host está en `NEXTCLOUD_TALK_ALLOWED_HOSTS`.
- **Documentación propia:** `docs/nextcloud_talk.md`.
- **Versión declarada en el árbol:** ver `version.json`.

## 3. Sincronización con upstream
- Hay una PR abierta para integrar upstream v1.115.6. No fusionarla desde esta migración.
- Esta preparación solo añade `AGENTS.md`, `_bmad/custom/` y `.cursor/hooks/`.
- Esos caminos no existen en upstream ni en la PR de integración, así que un merge de upstream no debería borrarlos ni chocar con ellos.
- No reescribir historial ni forzar la rama `main`.
- No convertir este fork en un espejo que descarte los commits de Nextcloud Talk.

## 4. Seguridad
- **Producción:** el entorno asociado es `x86-odoo-NB`. Cualquier SSH o despliegue allí exige confirmación explícita de Miguel.
- **Reuniones:** no extraer ni versionar transcripciones, grabaciones o datos de participantes reales.
- **Secretos:** tokens, webhook secrets y claves de proveedores fuera de Git.
- **Sin BMAD previo:** no había `_bmad/` ni `AGENTS.md`; no se crea `archive-v6/`.

## 5. Reglas duras BMAD 7.3 (bmod-mentnem)
- **Modelo único:** `grok-4.6-medium`, `effort = "medium"`, `fast = false`.
- **Revisión y bucle:** `review_model = ""`, `disable_bmad_loop = true` en `_bmad/custom/bmad-agent-dev.toml`.
- **Hook obligatorio:** `.cursor/hooks/subagent-start-guard.py` (`failClosed = true`).
- **PRs solo de documentación (Regla 9):** no fusionarlas sin Miguel.
- **Cupos:** `preflight_check.py`.
- **Aislamiento de prompts (Regla 15):** sin bots internos ni IDs de Odoo.

## 6. Comandos de verificación
- Seguir los tests del propio proyecto (`Makefile` / suite Django) cuando un cambio toque código.
- Esta preparación no modifica código de la aplicación.

## 7. Fast Lane y Full Depth
- **Fast Lane (≤ 5.000 tokens):** documentación interna, ajustes acotados de Talk o correcciones ya descritas.
- **Full Depth (≤ 12.000 tokens por etapa):** integración de upstream, cambios de bots, grabación o despliegue.
- **Escalado obligatorio:** parar ante producción, secretos o una sincronización upstream que pueda pisar cambios propios.

## 8. Retorno seguro
- **Etiqueta:** `pre-bmad-7.3`.
- **Ramas:** una rama por historia.
- **Lecciones:** registrar correcciones nuevas en español antes de cerrar.
## 9. Límites de esta migración
- No fusionar la PR de integración upstream.
- No alterar el código de Nextcloud Talk.
- No desplegar en `meets.mentnem.com` ni en `x86-odoo-NB`.
- Mantener la posibilidad de sincronizar upstream sin borrar estos ficheros de gobierno.
- No dar por cerrado un cambio sin evidencia revisable.

## Verificación de historias
- Amelia (`bmad-agent-dev`) ejecuta la skill local [.cursor/skills/verificar-historia/SKILL.md](.cursor/skills/verificar-historia/SKILL.md) al terminar cada historia, antes de pasarla a pruebas o a revisión, y durante la revisión de código (`bmad-code-review`). Los cambios de plan los lleva Sofia (`bmad-agent-po`) y el cierre de épica `bmad-retrospective`.
- La evidencia va únicamente en el fichero de resultado de la historia (`<ID>-result.md`) y en `docs/evidencias/<ID>/`. Cualquier aceptación de un riesgo no verificado se registra en el campo `riesgos_aceptados` de `<ID>-result.md` (riesgo, quién lo acepta, fecha y motivo); si no consta ahí, no cuenta.
- En Odoo/doodba se usan únicamente los entornos existentes (puertos 8069 y 8169), sin crear bases de datos nuevas ni tocar producción.
- Modelo único, también en subagentes: `grok-4.6-medium` con `fast=false`, sin paneles multimodelo.
- Este bloque es la referencia de verificación del repositorio; las skills compartidas no modifican `AGENTS.md` ni `_bmad/custom`.
