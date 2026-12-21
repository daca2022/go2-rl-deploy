# ROS 2 y el alumno GRU

El nodo `ros_node.py` utiliza Python del sistema ROS y ejecuta `ros_worker.py` con el Python del entorno de PyTorch. ROS recibe Twist en `/go2_rl/cmd_vel`. El worker limita la consigna a los rangos de la política y la lleva a cero a los 250 ms sin mensaje nuevo. Publica una muestra JSON de telemetría, consigna y 12 objetivos a través de `/go2_rl/shadow/telemetry`. En el Go2, el worker usa DDS 0 y LowState en modo de lectura. Los mensajes de proyecto utilizan el dominio ROS 42 por defecto. No se crean publicadores LowCmd ni se cambia el servicio Sport.

Con el entorno MuJoCo y PyTorch instalado, y ROS local:

```bash
export ROS_LOCALHOST_ONLY=1 GO2_WORKER_PYTHON=/ruta/venv/bin/python
bash ros_lanzar.sh sim --seconds 30
```

En otra terminal con el mismo ROS y el dominio 42:

```bash
export ROS_LOCALHOST_ONLY=1 ROS_DOMAIN_ID=42
python3 prueba_ros_local.py --out /tmp/go2-ros-local.json
```

La prueba local con Jazzy y MuJoCo recibió 101 mensajes observados, 30 con avance, 34 con lateral y 36 con consigna cero tras expirar la entrada. El worker completó 745 ciclos (14,90 s simulados), sin caída. El SDK, la inferencia y la lectura del mando también se verificaron en CPU con cinco pruebas unitarias existentes. La conexión con Foxy de la unidad y la latencia física después de reinstalar quedan por verificar en el Go2. La ruta directa por SDK y mando oficial permanece disponible.

Para revisar la postura física antes del primer banco, `revisar_posturas.py --iface eth10 --csv pruebas/postura.csv` usa `model/posturas-referencia.json` generado a partir de las dos capturas privadas. El paquete offline contiene ese JSON. La captura registra los cuatro canales de fuerza de pie crudos y compara la mediana de los ángulos SDK con las referencias medidas de echado y de pie. El origen de coordenadas, el orden de fuerza y los umbrales de apoyo deben comprobarse sobre la unidad. Esta prueba es de lectura pasiva.
