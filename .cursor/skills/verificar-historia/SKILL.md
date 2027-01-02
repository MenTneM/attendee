---
name: verificar-historia
description: >-
  Verifica con comandos ejecutados y salida pegada que lo desarrollado funciona,
  antes de dar una historia, tarea o arreglo por hecho. Úsala al terminar la
  implementación, antes de marcar la historia como hecha, en la revisión de
  código y cuando alguien afirme que algo funciona o que los tests pasan. Tiene
  variantes para Odoo/doodba, web con Next, Airflow y Python para BI e IoT. No sirve para planificar.
---

# Verificar historia (evidencia ejecutada antes de «hecho»)

> Skill local de verificación para BMAD 7.3. Implementa el principio `prove-it-works` de pstack (MIT); atribución y licencia al final.
> Modelo único: `grok-4.6-medium` con `fast=false`, también en los subagentes.

## Regla de hierro

**Nada se da por hecho sin evidencia ejecutada en este mismo turno.** Evidencia es
el comando exacto, el directorio, la rama y el commit, el código de salida y la
salida relevante (recuentos incluidos). No cuentan: «compila», «debería pasar»,
una ejecución anterior, el informe de otro agente ni un SUCCESS sin contrastar
el resultado. Si una comprobación no se pudo ejecutar, el veredicto es
INCONCLUSO, nunca «pasa».

## Límites (no negociables)

- Producción: no se toca. Nunca se ejecuta contra la base, el servidor o la URL de producción, ni siquiera de solo lectura, sin excepciones para esta skill.
- Sin fusionar PR, sin subir a la rama de producción, sin desplegar, sin enviar mensajes ni crear tickets, sin acciones externas.
- No se crean bases de datos nuevas ni efímeras para tests. En Odoo se usan solo los entornos doodba existentes de los puertos **8069** y **8169**. En los demás stacks se usa el entorno de pruebas que ya existe y figura en `entornos.md`. Si no hay, el veredicto es INCONCLUSO y se pregunta.
- Secretos: no se imprimen, no se pegan en la evidencia, no se usa `set -x` ni `echo` sobre ellos. Solo se leen de `~/.config/cursor-worker/*.env`, que debe tener permisos 600.
- Sin datos personales ni de clientes en la evidencia: recorta o sustituye por marcadores.
- Modelos: el agente y todos los subagentes usan exclusivamente `grok-4.6-medium` con `fast=false`, fijado expresamente al lanzarlos. No se usan paneles multimodelo ni `arena` o `swarm` de pstack.
- Si algo falla, no se relanza ni se «arregla de paso», aunque el flujo por defecto de BMAD admita reintentos. Se registra el fallo, se busca la causa y se informa; solo se continúa con una orden nueva.

## Cuándo se invoca

1. Con Amelia (`bmad-agent-dev`), al cerrar la implementación de la historia (`BUILD` u `ORCHESTRATE`), antes de pasarla a pruebas o a revisión.
2. En la revisión de código de Amelia, tanto la integrada en la implementación como la independiente (`REVIEW`, `bmad-code-review`).
3. Cuando alguien afirma «ya funciona», «los tests pasan» o «arreglado».

Si la revisión encuentra que la evidencia corresponde al mismo commit final y está completa, la comprueba. Si el código cambió después, hace falta una verificación de ese cambio autorizado; un fallo anterior no se relanza por iniciativa propia. Los cambios de planificación los lleva Sofia (`bmad-agent-po`).

## Procedimiento

### 0. Preparación y entorno
1. Lee `entornos.md` de esta carpeta (o el que apunte AGENTS.md). Anota: rama y commit (`git rev-parse HEAD`), directorio de trabajo y entorno de pruebas que vas a usar.
2. Comprueba que el destino NO es producción, leyendo host y base de datos reales del proceso que va a ejecutar (sin imprimir contraseñas). Si no puedes demostrarlo, para y marca INCONCLUSO.
3. Elige la variante: `variantes/odoo-doodba.md`, `variantes/web-next.md`, `variantes/airflow.md` o `variantes/python-bi-iot.md`, según las que incluya el proyecto. Si el cambio toca varias, aplica cada una.

### 1. Traduce los criterios de aceptación a afirmaciones falsables
Para cada criterio de aceptación de la historia escribe una fila: criterio → comando o recorrido que lo puede refutar → resultado esperado. Un criterio sin comprobación posible se marca ya como INCONCLUSO y se explica por qué. Si la historia tiene matriz de entradas y casos límite, cada fila de la matriz necesita una prueba que se haya ejecutado (una prueba que existe pero no corrió, está filtrada o saltada cuenta como inexistente).

### 2. Decide qué probar con el radio de impacto
Antes de ejecutar, lista qué más puede romper el cambio: quién llama a lo modificado, vistas, datos, esquemas, contratos de API, módulos o rutas que dependen. Busca más allá del diff. Elige las pruebas que cubren esos puntos, no solo las del fichero tocado. Para cada hecho del que depende la seguridad del cambio, indica hasta dónde lo comprobaste: 1 lo dices, 2 señalas `fichero:línea`, 3 razonas que el caso malo no ocurre, 4 lo ejecutaste, 5 lo reprodujiste en la aplicación en marcha. Para lo importante, llega al 4 o al 5.

### 3. Línea base y rojo antes del verde
- Arreglo de un fallo: reproduce el fallo antes del arreglo (prueba que falla por la razón correcta). Después del arreglo, la misma prueba pasa. Si no puedes demostrar el rojo (migraciones, esquema, coste), dilo y usa la comprobación equivalente más cercana; no inventes que falló.
- Funcionalidad nueva: la prueba de cada criterio debe poder fallar. Comprueba una vez que falla si rompes a propósito el comportamiento (en una copia o revirtiendo el cambio de forma segura).
- Un test que sigue pasando cuando rompes el comportamiento no prueba nada. Un test que falla al cambiar solo la implementación está atado a ella. Mantén los que pasan la primera prueba y sobreviven a la segunda.

### 4. Ejecuta por capas, de barata a cara
Se para en la primera capa que falle, se informa y no se avanza (cada unidad termina en un estado comprobable).
1. Estática: compilar, tipos, lint, validez de XML o plantillas.
2. Unitarias y de integración del cambio.
3. Regresión: pruebas de lo que depende de lo tocado, y la suite completa que el proyecto defina como obligatoria.
4. Superficie real: ejecuta la funcionalidad como la usaría el usuario o el sistema (la variante dice cómo) y lee el valor real resultante.
5. Contrasta datos y efectos secundarios: lo escrito en base de datos, ficheros, mensajes. Un estado SUCCESS de una tarea o de un job no demuestra que los datos sean correctos: compara recuentos y muestras con lo esperado.

### 5. Audita lo que ejecutaste
- ¿Las pruebas corrieron de verdad? Recuento mayor que cero, nombres esperados presentes, ninguna saltada o filtrada.
- ¿Hubo errores o avisos nuevos en el log aunque el código de salida sea 0?
- ¿Mediste lo que crees medir? Si es un número, repite al menos 3 veces y da rango; pregúntate por qué no es el doble.
- Si algo pasó demasiado fácil, sospecha primero del método de observación.

### 6. Revisión por otro agente (solo si el proyecto la permite)
La revisión la hace el propio agente salvo que el proyecto pida un revisor. En ese caso, un único revisor con `grok-4.6-medium` y `fast=false`, respetando los cupos del proyecto. Cada hallazgo debe probarse con una ejecución (comando y salida). Sin ejecución, no hay hallazgo.

### 7. Resultado de la historia
Integra la verificación con el formato de `plantillas/resultado-verificacion.md` en el fichero de resultado de la historia, `<slug>-result.md`, en las secciones `## Verification & AC Proof` y `## Review`. Usa el fichero que Amelia genera para esa historia y conserva el resto de su contenido. Si la historia ya tiene un fichero de resultado detallado al que remite el de BMAD, escribe en ese fichero detallado. Si todavía no existe, créalo como borrador `in-progress` en la ruta que define Amelia y complétalo al finalizar.

Guarda las salidas, capturas y trazas en `docs/evidencias/<ID>/`, donde `<ID>` es el identificador de la historia, y enlázalas desde el resultado. Si guardas temporales en B5, usa `/home/miguel/.bots/tmp/`. No crees un informe paralelo ni escribas la evidencia en la especificación. Durante la revisión, actualiza ese mismo fichero; si un revisor solo puede leer, devuelve sus comprobaciones al agente principal para que las registre.
Una sola línea de veredicto por criterio:
- **VERIFICADO**: el comando se ejecutó, la salida muestra lo esperado y no hay confusores.
- **NO VERIFICADO**: el comportamiento no cambia, va al revés o no llega al umbral.
- **INCONCLUSO**: no hay entorno, línea base válida, recorrido necesario por la interfaz o la medición falló. No es un pase.

La historia solo pasa a pruebas o a revisión como correcta si todos los criterios están VERIFICADO. En otro caso queda `blocked`. No suavices un resultado negativo.

**Aceptación de riesgos no verificados (regla del 02-01-2027):** si Miguel acepta explícitamente un riesgo que no se ha podido verificar, se registra en el propio `<ID>-result.md` en el campo `riesgos_aceptados` indicando **riesgo**, **quién lo acepta**, **fecha** y **motivo**. El Tablero de Sombra refleja únicamente las aceptaciones que constan en ese campo; cualquier aceptación que no figure en `riesgos_aceptados` dentro de `<ID>-result.md` no cuenta.

## Excusas que no valen

| Excusa | Respuesta |
|---|---|
| «Debería funcionar» | Ejecuta el comando |
| «El lint pasó» | El lint no es compilación ni prueba |
| «El agente dice que pasó» | Lee el diff y exige la salida ejecutada; si no hubo ningún fallo, ejecuta la comprobación |
| «Pasó ayer» | Hoy, en este commit |
| «Es un cambio pequeño» | Un cambio pequeño también rompe; calcula su radio de impacto |
| «No hay entorno de pruebas» | Entonces INCONCLUSO y se pregunta, no se inventa uno |

## Atribución y licencia

Esta skill adapta ideas de verificación de pstack (sobre todo el principio `prove-it-works`), © 2026 Lauren Tan, licencia MIT, y de verify-this de cursor-team-kit, © 2026 Cursor, licencia MIT. Si se copian porciones literales, se conserva el aviso de copyright y el permiso MIT (ver `ATRIBUCION-Y-LICENCIA.md`).
