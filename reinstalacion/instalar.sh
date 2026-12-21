#!/usr/bin/env bash
set -euo pipefail
cd -- "$(dirname -- "${BASH_SOURCE[0]}")"
root=$PWD
if [[ $(uname -m) != aarch64 ]]; then
    echo "Este instalador contiene binarios ARM64 para el Go2." >&2
    exit 2
fi
if ! printf '%s\n' '2.31' "$(getconf GNU_LIBC_VERSION | awk '{print $2}')" | sort -V -C; then
    echo "Se esperaba glibc 2.31 o posterior." >&2
    exit 2
fi
for tool in gcc g++ cmake make tar sha256sum; do
    command -v "$tool" >/dev/null || { echo "Falta $tool del sistema. Revisa el apartado de dependencias." >&2; exit 2; }
done
if (( $(df -Pk . | awk 'END{print $4}') < 2097152 )); then
    echo "Se necesitan 2 GiB libres para instalar y compilar." >&2
    exit 2
fi
sha256sum -c SHA256SUMS
mkdir -p deps/src pruebas
if [[ ! -x python/bin/python3.11 ]]; then
    tar -xzf deps/python311-arm64.tar.gz
fi
python/bin/python3.11 --version
if [[ ! -x .venv311/bin/python ]]; then
    python/bin/python3.11 -m venv .venv311
fi
py="$root/.venv311/bin/python"
"$py" -m pip install --no-index --find-links "$root/deps/wheels" \
    setuptools wheel rich-click 'numpy==1.26.4' 'opencv-python==4.11.0.86' 'torch==2.10.0+cpu'
if [[ ! -d deps/src/cyclonedds-0.10.2 ]]; then
    tar -xzf deps/cyclonedds-native-0.10.2.tar.gz -C deps/src
fi
if [[ ! -d deps/src/unitree_sdk2_python ]]; then
    tar -xzf deps/sdk-unitree.tar.gz -C deps/src
fi
export CYCLONEDDS_HOME="$root/deps/cyclonedds"
export LD_LIBRARY_PATH="$CYCLONEDDS_HOME/lib:$CYCLONEDDS_HOME/lib64${LD_LIBRARY_PATH:+:$LD_LIBRARY_PATH}"
cmake -S deps/src/cyclonedds-0.10.2 -B deps/build-cyclonedds \
    -DCMAKE_BUILD_TYPE=Release -DCMAKE_INSTALL_PREFIX="$CYCLONEDDS_HOME" \
    -DBUILD_TESTING=OFF -DBUILD_EXAMPLES=OFF -DBUILD_DDSPERF=OFF \
    -DENABLE_SSL=OFF -DENABLE_SECURITY=OFF -DENABLE_SHM=OFF
cmake --build deps/build-cyclonedds --parallel 2
cmake --install deps/build-cyclonedds
"$py" -m pip install --no-index --find-links "$root/deps/wheels" \
    --no-build-isolation "$root/deps/cyclonedds-0.10.2.tar.gz"
"$py" -m pip install --no-index --find-links "$root/deps/wheels" \
    --no-build-isolation -e "$root/deps/src/unitree_sdk2_python"
"$py" -m pip check
"$py" -B verificar_modelo.py
"$py" -B -m unittest -v test_remote_shadow
if [[ ! -e pruebas/a2-bench-profile.json ]]; then
    "$py" -c 'import json, os; from pathlib import Path; d=json.loads(Path("pruebas/a2-bench-profile.template.json").read_text()); d["iface"]=os.getenv("GO2_IFACE","eth10"); Path("pruebas/a2-bench-profile.json").write_text(json.dumps(d,indent=2)+"\n")'
fi
echo "INSTALACION_OK: entorno, SDK y GRU comprobados localmente. Siguiente: ./go2.sh observe."
