set -euo pipefail
umask 077
source_runtime=$(cat "$2/wsl-scratch-path.txt")
native=$(mktemp -d /var/tmp/srsi-4a2r2-XXXXXXXX)
printf '%s\n' "$native" > "$1/wsl-native-path.txt"
python3 -m venv --without-pip "$native/env"
export PYTHONPATH="$source_runtime/env/lib/python3.12/site-packages:$source_runtime/matrix-analytics"
export PYTHONDONTWRITEBYTECODE=1 OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 NUMEXPR_NUM_THREADS=1
p="$native/env/bin/python"
"$p" -B -c 'import sys,ssl,numpy,psutil,cryptography,torch,flwr,matplotlib; print(sys.version,ssl.OPENSSL_VERSION,numpy.__version__,psutil.__version__,cryptography.__version__,torch.__version__,flwr.__version__,matplotlib.__version__)'
"$p" -B -m pip check
mkdir "$native/review"
"$p" -B -m zipfile -e "$3" "$native/review"
test ! -e "$native/review/data"
mkdir "$native/review/src/evaluation/communication_stability"
for f in __init__.py extension.py experiment.py consolidation.py; do
    install -m 0600 "$4/src/evaluation/communication_stability/$f" "$native/review/src/evaluation/communication_stability/$f"
done
install -m 0600 "$4/configs/phase_4a2r2_stability.json" "$native/review/configs/phase_4a2r2_stability.json"
install -m 0600 "$4/tests/test_communication_stability.py" "$native/review/tests/test_communication_stability.py"
