set -euo pipefail
umask 077
source_runtime=$(cat "$2/wsl-scratch-path.txt")
native=$(cat "$1/wsl-native-path.txt")
export PYTHONPATH="$source_runtime/env/lib/python3.12/site-packages:$source_runtime/matrix-analytics"
export PYTHONDONTWRITEBYTECODE=1 OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 NUMEXPR_NUM_THREADS=1
export MPLCONFIGDIR="$native/mpl"
p="$native/env/bin/python"
cd "$native/review"
case "$3" in
pilot)
    "$p" -B -m pytest -p no:cacheprovider -q tests/test_secure_communication.py tests/test_multiprocess_communication.py tests/test_communication_stability.py
    "$p" -B -m src.evaluation.communication_lab.runner --output "$native/pilot" --phase pilot
    "$p" -B -m src.evaluation.communication_stability.experiment --root "$native/diagnostics" --stage diagnostic
    "$p" -B -m src.evaluation.communication_stability.experiment --root "$native/diagnostics" --stage stability
    ;;
matrix)
    "$p" -B -m src.evaluation.communication_stability.experiment --root "$native/diagnostics" --stage matrix \
        --output "$native/scientific" --prior results/security/communication-phase-4a2-partial-v1 \
        --recovered results/security/communication-phase-4a2r-v1
    if test -f "$native/scientific/matrix/complete.json"; then
        "$p" -B -m src.evaluation.communication_stability.consolidation --matrix "$native/scientific" --target "$native/consolidated"
    fi
    ;;
esac
