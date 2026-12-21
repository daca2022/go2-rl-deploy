#!/usr/bin/env bash
set -euo pipefail
cd -- "$(dirname -- "${BASH_SOURCE[0]}")"
robot=${1:-unitree@192.168.123.18}
release_base=https://github.com/daca2022/go2-rl-deploy/releases/download/go2-reconexion-v1
archive=Go2_Robot_ARM64.tar.gz
cache="$PWD/deps/reconexion-go2-v1"
mkdir -p "$cache"
for tool in curl sha256sum tar ssh; do
    command -v "$tool" >/dev/null || { echo "Falta $tool en la PC." >&2; exit 2; }
done
# An interrupted download can be repeated without disturbing the robot.
cd "$cache"
curl -fL --retry 3 "$release_base/$archive.sha256" -o "$archive.sha256"
if ! sha256sum -c "$archive.sha256" >/dev/null 2>&1; then
    curl -fL --retry 3 "$release_base/$archive" -o "$archive.part"
    mv "$archive.part" "$archive"
fi
sha256sum -c "$archive.sha256"
tar -xzf "$archive"
bash enviar.sh "$robot" --instalar
