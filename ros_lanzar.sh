#!/usr/bin/env bash
set -eo pipefail
cd -- "$(dirname -- "${BASH_SOURCE[0]}")"
kind=${1:?Especifica dds o sim}
shift
case "$kind" in dds|sim) ;; *) exit 2;; esac
if [[ "$kind" == dds ]]; then
    ros_setup=${GO2_ROS_SETUP:-/opt/ros/foxy/setup.bash}
else
    default_setup=/opt/ros/jazzy/setup.bash
    if [[ ! -r "$default_setup" && -r /opt/ros/humble/setup.bash ]]; then
        default_setup=/opt/ros/humble/setup.bash
    fi
    ros_setup=${GO2_ROS_SETUP:-"$default_setup"}
fi
if [[ ! -r "$ros_setup" ]]; then
    echo "No se encontró $ros_setup. Si el sistema ROS fue borrado, hay que restaurarlo; el SDK directo sigue disponible." >&2
    exit 2
fi
export GO2_WORKER_NATIVE_LIBS="${LD_LIBRARY_PATH:-}"
source "$ros_setup"
export ROS_DOMAIN_ID=${GO2_ROS_DOMAIN:-42}
export OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 CUDA_VISIBLE_DEVICES=''
worker=${GO2_WORKER_PYTHON:-"$PWD/.venv311/bin/python"}
if [[ ! -x "$worker" ]]; then
    echo "No existe el Python del GRU: $worker" >&2; exit 2
fi
mkdir -p pruebas
out=$(mktemp -d "$PWD/pruebas/ros-$kind.XXXXXX")
echo "Registro: $out/registro.csv"
# The system ROS interpreter and the GRU worker have independent Python runtimes.
exec /usr/bin/python3 -B ros_node.py --worker-python "$worker" --source "$kind" --csv "$out/registro.csv" "$@"
