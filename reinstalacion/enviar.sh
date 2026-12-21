#!/usr/bin/env bash
set -euo pipefail
cd -- "$(dirname -- "${BASH_SOURCE[0]}")"
robot=${1:-unitree@192.168.123.18}
if [[ $# -gt 2 || ( $# -eq 2 && $2 != --instalar ) ]]; then
    echo "Uso: $0 [unitree@192.168.123.18] [--instalar]" >&2
    exit 2
fi
printf 'Destino: %s:~/proyecto_go2/rl_recuperacion\n' "$robot"
# Upload only the software and runtime. The private captures stay on the PC.
# A reconnect can repeat the transfer without erasing the installed environment or test CSVs.
tar -C robot -cf - . | ssh "$robot" 'mkdir -p "$HOME/proyecto_go2/rl_recuperacion" && cd "$HOME/proyecto_go2/rl_recuperacion" && tar -xf - && sha256sum -c SHA256SUMS'
echo "COPIA_OK. En SSH: cd ~/proyecto_go2/rl_recuperacion && bash instalar.sh"
if [[ ${2:-} == --instalar ]]; then
    ssh "$robot" 'cd "$HOME/proyecto_go2/rl_recuperacion" && bash instalar.sh'
fi
