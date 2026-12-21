# Levantamiento continuo y locomoción con el alumno GRU

Se reconstruye la postura inicial desde el primer segundo de telemetría de una captura física y la postura final desde la mediana de sus últimos cinco segundos. La primera muestra de la base se coloca en el plano por geometría de las plantas de los pies, porque la captura no contiene altura de base ni coordenadas de traslación. Las posiciones de pantorrilla que exceden el rango articular del modelo se recortan a ese límite y se registra la diferencia. El archivo físico `go2_01_levantarse.py` no estaba disponible. La referencia de posición medida bajo Sport no representa por sí misma la referencia que comandó ese controlador.

La nueva rutina utiliza 0,4 s de asentamiento echado, una interpolación quíntica de 3 s entre las poses medidas y 1 s de asentamiento de pie. El factor de rigidez 4 del sostén es el empleado exclusivamente en MuJoCo en la prueba anterior, con restauración de P0 durante los primeros 0,5 s del GRU. Se usa el mismo MjData durante levantamiento, FixStand, marcha, frenado, espera y reanudación. La postura de espera se obtiene de la primera captura y se congela para los dos ensayos.

```bash
python levantarse_continuo.py --calibration ruta/captura1.csv \
  --initial ruta/captura2.csv --out pruebas/levantarse-02 --view
```

Para repetir desde la primera captura, usa esa misma ruta en ambos argumentos y un nuevo directorio de salida. Las tres capturas originales permanecen privadas. Para los pulsos cortos ya estudiados:

```bash
python reproducir_mando.py --calibration ruta/captura1.csv \
  --initial ruta/captura2.csv --remote-csv ruta/mando.csv \
  --reactivation-s 0.10 --history-mode applied --phase-mode restart \
  --reactivation-curve linear --out pruebas/pulsos-candidata --view
```

| Métrica simulada | Captura 1 | Captura 2 |
| --- | ---: | ---: |
| Recorte máximo de la posición inicial | 3,235° | 3,246° |
| Altura inicial de base | 0,088 m | 0,092 m |
| Altura final del levantamiento | 0,336 m | 0,336 m |
| Inclinación máxima durante levantamiento | 5,65° | 5,86° |
| Máximo error articular al terminar levantamiento | 4,03° | 4,06° |
| Pico de fuerza normal total de contactos ajenos a los pies durante asentamiento/levantamiento, respecto al peso | 0,370 | 0,217 |
| Contactos ajenos a los pies después de la mitad del levantamiento | 0 | 0 |
| FixStand, 3 s | Aprobado | Aprobado |
| Maniobras de 3 s correctas | 7/7 | 7/7 |
| Esperas estables | 8/8 | 8/8 |
| Caídas y contactos ajenos a los pies durante marcha | 0 | 0 |
| Tiempo físico continuo | 53,4 s | 53,4 s |

Los contactos de pantorrilla, muslo y base durante el asentamiento de la postura echada se registran aparte. No aparecieron contactos nuevos en la primera mitad del levantamiento respecto al asentamiento y desaparecieron antes de la segunda mitad. El criterio de levantamiento incluye cuatro apoyos al finalizar, estabilidad, altura mínima e inclinación. Las fuerzas calculadas son diagnóstico de la física simulada. La comprobación del agarre, las ganancias, los límites, la parada, la transferencia de autoridad y la ejecución del controlador propio en el Go2 quedan pendientes. No se han calculado torques de mando a partir del torque físico archivado ni se ha modificado el programa de actuación física.
