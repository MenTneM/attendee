# Variante Python / BI / IoT

Se aplica a servicios Python, transformaciones de datos, agentes, servidores MCP y dispositivos simulados. Complementa `SKILL.md`.

## Preparación
1. Lee `entornos.md` y usa solo los comandos de prueba que ya define el proyecto. No instales dependencias nuevas para verificar.
2. Comprueba el destino real antes de ejecutar. En los laboratorios, los servicios escuchan solo en `127.0.0.1`. No arranques, sincronices ni redespliegues un laboratorio durante la verificación si no estaba previsto; si no está disponible, marca INCONCLUSO.
3. Usa solo datos sintéticos. No leas los ficheros que el proyecto marque como prohibidos.

## Verificación
| Qué | Cómo | Evidencia |
|---|---|---|
| Lógica | Tests del componente con pytest, sin saltar los relativos al criterio | Comando, código de salida y recuento |
| Transformaciones | Ejecuta o compila el modelo con la configuración existente y compara recuentos y muestras | Salida y valores comparados |
| API y MCP | Llama al servicio real con un cliente del protocolo y lee la respuesta | Petición sin credenciales y respuesta |
| Dispositivos | Envía una lectura simulada por la vía que permita el proyecto y comprueba su efecto en los datos y en la interfaz | Valor leído o captura |

Un simulador o un doble solo demuestra el comportamiento del simulador. Si el criterio exige el servicio real y solo se probó con un doble, marca INCONCLUSO.
Las consultas a modelos de lenguaje del propio producto siguen la configuración aprobada del proyecto; no lances evaluaciones de pago que la historia no pida.

## Evidencia
Guarda salidas y capturas en `docs/evidencias/<ID>/` y enlázalas desde el fichero de resultado de la historia.
