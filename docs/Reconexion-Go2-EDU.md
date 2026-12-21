# Go2 EDU · reconexión del alumno GRU

Paquete de recuperación para el módulo de expansión ARM64 Ubuntu 20.04, Python 3.11 aislado, PyTorch 2.10 CPU, CycloneDDS 0.10.2 y SDK2 Python fijado. Incluye U2000, U4000 y el alumno final destilado. El archivo de GitHub Releases contiene lo necesario para reinstalar sin Internet en el robot; la PC descarga y transfiere por SSH. El robot necesita conservar las herramientas de compilación CMake, GCC/G++, Make y las bibliotecas básicas del sistema. Si faltan, obtiene los paquetes del Ubuntu de la unidad antes de reinstalar.

## 1. Desde la PC del laboratorio

Abre una terminal local (fuera de SSH) y conecta Ethernet. La configuración que se usó antes era PC 192.168.123.50/24, Go2 192.168.123.18/24, interfaz interna eth10. Configura la IPv4 manual de la PC en esa subred, sin añadir gateway al enlace directo. Comprueba la ruta y conexión.

```bash
sudo apt update
sudo apt install -y git curl openssh-client
cd ~
git clone https://github.com/daca2022/go2-rl-deploy.git
cd go2-rl-deploy
ip route get 192.168.123.18
ssh unitree@192.168.123.18 'uname -m; getconf GNU_LIBC_VERSION; ip -br addr; command -v gcc g++ make cmake'
bash reinstalar_go2.sh unitree@192.168.123.18
```

Si ya existe el repositorio, entra en él y usa `git pull --ff-only` en main (con el árbol limpio). El instalador verifica la descarga, copia solo la carpeta de recuperación a `~/proyecto_go2/rl_recuperacion` y crea allí el venv. Espera `INSTALACION_OK`. No se requiere clonar en el Go2 ni alterar el Python de ROS Foxy. Si la copia se completó, pero faltó instalar, retoma por SSH con `cd ~/proyecto_go2/rl_recuperacion && bash instalar.sh`.

## 2. Prueba de referencia completa en MuJoCo

En la PC, instala el entorno CPU y ejecuta la rutina de 53,4 s. Las medianas de las posturas y la referencia de espera están incluidas, por lo que no necesitas conseguir los CSV crudos.

```bash
cd ~/go2-rl-deploy
sudo apt install -y python3-venv libgl1 libglfw3
python3 -m venv .venv-sim
.venv-sim/bin/python -m pip install torch==2.10.0 --index-url https://download.pytorch.org/whl/cpu
.venv-sim/bin/python -m pip install -r requirements-sim.txt
mkdir -p pruebas
.venv-sim/bin/python levantarse_continuo.py --capture 2 --out "pruebas/secuencia-$(date +%s)" --view
```

Repite con `--capture 1` para la otra postura de partida. La secuencia usa el alumno original, 3 s de levantamiento, 3 s de FixStand y la transición wait-mean con reactivación de 0,10 s. Las dos referencias se verificaron con siete maniobras correctas y ocho esperas estables.

## 3. Go2 real, verificación inicial

```bash
ssh unitree@192.168.123.18
cd ~/proyecto_go2/rl_recuperacion
bash go2.sh check
bash go2.sh observe 10
bash go2.sh postura 5
```

Con el robot quieto y Sport activo, estas pruebas verifican la inferencia del alumno, los ticks y la postura. Los canales de fuerza de pie se guardan crudos. Tras levantarse mediante Sport y el mando de fábrica, repite `bash go2.sh postura 5` para comparar las posturas físicas de echado y de pie. Los CSV y los JSON se guardan en subcarpetas nuevas de `pruebas/` en el robot.

## 4. Secuencia guiada real en shadow

Con Sport activo, operador junto al Go2 y mando preparado, iniciar:

```bash
bash go2.sh rutina
```

Con el Go2 inicialmente echado, sigue las instrucciones de la terminal durante 60 s. Levántalo mediante Sport, déjalo unos segundos de pie, mueve una palanca a la vez y retórnala al centro. El CSV incluye la fase indicada y el resumen registra sus instantes de inicio. El GRU lee los sensores y las órdenes del mando, calcula sus 12 objetivos y los registra durante la secuencia. Sport sigue moviendo las patas. El resumen informa cero publicadores LowCmd. La capacidad del alumno de gobernar físicamente esa rutina queda por comprobar.

## 5. Primera actuación con el modelo entrenado

Para pasar del cálculo en shadow al primer pulso real en banco, se debe medir y completar el perfil `pruebas/a2-bench-profile.json`. El instalador crea la plantilla sin inventar signos, ceros, ganancias, límites ni torque permitido. Verifica el perfil con:

```bash
bash go2.sh bench-check
```

El siguiente comando utiliza el alumno GRU y envía los objetivos articulares físicos durante 0,5 s. Se utiliza en el Go2 sostenido, patas libres, bajo el procedimiento de banco con operador y paro verificado. El servicio Sport debe haber sido desactivado manualmente y MotionSwitcher debe confirmar que no hay otro servicio activo de movimiento. Hay un perfil de banco comprobado, exigencias de postura y los límites de torque y tiempo del adaptador existente.

```bash
bash go2.sh banco --arm
```

El levantamiento propio, el sostén cargado, el cambio de autoridad a la GRU, la locomoción en el piso y la parada con pérdida de comunicación todavía necesitan validación física. El factor de rigidez utilizado en el levantamiento simulado no se transfiere automáticamente a motores reales. El primer resultado necesario es comprobar el banco y recoger las posturas y fuerzas de pie de esta unidad, antes de fijar el contrato del controlador físico de levantamiento completo. El paquete conserva el código de la secuencia validada para esa adaptación.

## ROS 2 opcional

Con ROS Foxy todavía disponible en el sistema del robot:

```bash
bash go2.sh ros-shadow --seconds 60
```

El nodo emplea `/go2_rl/cmd_vel` y `/go2_rl/shadow/telemetry` en dominio ROS 42. La inferencia se ejecuta en el Python 3.11 aislado; las comunicaciones ROS usan el Python del sistema. El modo físico sigue siendo de lectura. Véase [ROS2-GRU-Shadow.md](ROS2-GRU-Shadow.md).

## Evidencia y archivos

[Levantamiento continuo](Levantarse-GRU-Sim.md) · [Respuesta a pulsos cortos](Respuesta-Pulsos-Cortos-MuJoCo.md). Las referencias derivadas de dos capturas se incluyen en `model/posturas-referencia.json`. Los CSV físicos originales se conservan de forma privada. Los modelos comparados y el alumno están en `model/`. El paquete ARM64 se publica en [Releases](https://github.com/daca2022/go2-rl-deploy/releases/tag/go2-reconexion-v1).
