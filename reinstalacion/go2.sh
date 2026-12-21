#!/usr/bin/env bash
set -euo pipefail
cd -- "$(dirname -- "${BASH_SOURCE[0]}")"
export CYCLONEDDS_HOME="$PWD/deps/cyclonedds"
export LD_LIBRARY_PATH="$CYCLONEDDS_HOME/lib:$CYCLONEDDS_HOME/lib64${LD_LIBRARY_PATH:+:$LD_LIBRARY_PATH}"
export OMP_NUM_THREADS=1 MKL_NUM_THREADS=1
py="$PWD/.venv311/bin/python"
iface=${GO2_IFACE:-eth10}
mode=${1:-check}
if [[ $# -gt 0 ]]; then shift; fi
if [[ ! -x "$py" ]]; then
    echo "Ejecuta primero bash instalar.sh." >&2; exit 2
fi
mkdir -p pruebas
case "$mode" in
    check) exec "$py" -B verificar_modelo.py ;;
    observe|shadow|remote)
        out=$(mktemp -d "$PWD/pruebas/$mode.XXXXXX")
        if [[ "$mode" == observe ]]; then
            exec "$py" -B a2_robot.py observe --iface "$iface" --seconds "${1:-10}" --csv "$out/registro.csv"
        elif [[ "$mode" == shadow ]]; then
            exec "$py" -B a2_robot.py shadow --iface "$iface" --policy-update student --seconds "${1:-10}" --csv "$out/registro.csv"
        else
            exec "$py" -B a2_robot.py shadow --remote --iface "$iface" --policy-update student --seconds "${1:-10}" --csv "$out/registro.csv"
        fi ;;
    rutina)
        out=$(mktemp -d "$PWD/pruebas/rutina.XXXXXX")
        exec "$py" -B a2_robot.py shadow --remote --guide --iface "$iface" \
            --policy-update student --seconds 60 --csv "$out/registro.csv" ;;
    postura)
        out=$(mktemp -d "$PWD/pruebas/postura.XXXXXX")
        exec "$py" -B revisar_posturas.py --iface "$iface" --seconds "${1:-5}" --csv "$out/registro.csv" ;;
    bench-check) exec "$py" -B revisar_banco.py --iface "$iface" "$@" ;;
    banco)
        if [[ ${1:-} != --arm ]]; then
            echo "Uso: bash go2.sh banco --arm (solo Go2 sostenido en banco, perfil físico verificado)" >&2
            exit 2
        fi
        "$py" -B revisar_banco.py --iface "$iface"
        out=$(mktemp -d "$PWD/pruebas/banco.XXXXXX")
        exec "$py" -B a2_robot.py bench --iface "$iface" --policy-update student \
            --seconds 0.5 --command forward --bench-profile pruebas/a2-bench-profile.json --csv "$out/registro.csv" ;;
    ros-shadow) exec bash ros_lanzar.sh dds --iface "$iface" "$@" ;;
    *) echo "Uso: $0 check|observe [s]|shadow [s]|remote [s]|rutina|postura [s]|bench-check|banco --arm|ros-shadow"; exit 2 ;;
esac
