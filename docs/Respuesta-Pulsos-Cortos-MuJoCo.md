# Respuesta a pulsos cortos (desarrollo, exclusivamente MuJoCo)

Base: `c4ef8af6e5f7cf37a29933a5cb67273767bf2671`. Se preservan los pesos, q0, escala, ganancias P0, captura inicial 2, wait-mean de la captura 1, FixStand, mezcla inicial y retorno de 0,50 s y reactivación de 0,10 s. Cinco pulsos remuestreados a 50 Hz sin alterar su duración ni sus consignas. La política anterior permanece como default.

**Diagnóstico.** El reloj de las observaciones del actor tiene un periodo de 0,6 s, mayor que cada pulso de traslación (0,34–0,40 s). En la espera se calculan acciones GRU que no son las que recibe la planta; por ejemplo, antes del lateral izquierdo, la diferencia máxima entre objetivo bruto y aplicado llegó a 20,21°. El primer paso del blend aún aplica la postura anterior. El experimento evalúa estas discrepancias, no demuestra por sí solo que expliquen todo el defecto de seguimiento.

Se compararon historial bruto/aplicado tras entrar en espera, fase continua/congelada/reiniciada y reset completo del actor, además de interpolación cuadrática de salida en tres variantes. La candidata reinicia solo el reloj de fase al volver de espera, conserva el estado recurrente, restaura el historial de acción a partir del objetivo aplicado y conserva mezcla lineal. No aumenta ni prolonga consignas. La referencia exacta se reprodujo y los 102 primeros ciclos conservan la misma trayectoria física. Ambas corridas se repitieron de forma idéntica excluyendo tiempos de cómputo.

| Pulso | Integral solicitada | Antes (0,10 s) | Candidata |
|---|---:|---:|---:|
| Retroceso | −4,82 cm | −0,056 cm | −0,759 cm |
| Izquierda | +6,80 cm | +0,808 cm | +0,835 cm |
| Derecha | −7,14 cm | −0,119 cm | −0,540 cm |
| Giro izquierda | +4,64° | +3,74° | +3,09° |
| Giro derecha | −5,50° | −4,84° | −4,32° |

Ambas corridas son 5/5 signos, 2/5 umbrales publicados, 2/5 esperas confirmadas; cero caídas y contactos ajenos a los pies. Inclinación máxima 2,71° → 3,16°. Salto máximo total 11,21° → 10,96°, aunque aumenta el salto dentro de cada pulso. La deriva tras soltar el mando aumenta en tres pulsos: se informa por separado; no debe confundirse con respuesta al mando. En la prueba larga de 49 s: 7/7 maniobras, 8/8 esperas, cero caídas y contactos ilegales; inclinación 3,11°. La prueba con captura 1 y otra con 0,20 s de espera inicial adicional preservaron los cinco signos para la candidata, aunque no mejoró cada magnitud respecto de cada referencia; no son evaluaciones reservadas. No se afirma precisión de desplazamiento corto, ya que la traslación en el registro original sigue por debajo de 1 cm.

## Reproducción

Desde el directorio del código, con las dependencias MuJoCo y PyTorch del proyecto:

```bash
python reproducir_mando.py --calibration /ruta/captura1.csv \
  --initial /ruta/captura2.csv --remote-csv /ruta/mando.csv \
  --reactivation-s 0.10 --history-mode applied --phase-mode restart \
  --reactivation-curve linear --out pruebas/pulsos-candidata --view
```

`comparar_respuesta_pulsos.py` con las tres rutas y `--out` reproduce referencia, candidata, control centrado, protocolo y sensibilidad; `--full` añade las nueve variantes diagnósticas. Los parámetros son exclusivos del banco de simulación y no afectan `a2_robot.py` ni SDK.
