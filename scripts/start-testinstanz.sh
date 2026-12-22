#!/usr/bin/env bash
set -euo pipefail

live_ui=1
case "${1:-}" in
    '') ;;
    --pwa) live_ui=0 ;;
    *) printf 'Aufruf: %s [--pwa]\n' "$0" >&2; exit 2 ;;
esac
if (( $# > 1 )); then
    printf 'Aufruf: %s [--pwa]\n' "$0" >&2
    exit 2
fi

port="${PORT:-8000}"
if [[ ! "$port" =~ ^[1-9][0-9]{0,4}$ ]] || (( port > 65535 )); then
    printf 'PORT muss eine ganze Zahl zwischen 1 und 65535 sein.\n' >&2
    exit 2
fi

repo_root="$(git -C "$(dirname "${BASH_SOURCE[0]}")" rev-parse --show-toplevel)"
cd "$repo_root"

runtime_dir="tmp/testinstanz"
venv_python="$runtime_dir/.venv/bin/python"
if [[ ! -x "$venv_python" ]]; then
    "${PYTHON_BIN:-python3.13}" -m venv "$runtime_dir/.venv"
fi
"$venv_python" -m pip --require-virtualenv install -r requirements.txt

# Use only local settings so exported deployment credentials cannot reach Django.
origin="http://localhost:$port"
local_env=(
    env -i
    "PATH=$PATH"
    DJANGO_DEBUG=1
    CAMPTOWER_LOCAL_TEST_INSTANCE=1
    "CAMPTOWER_LOCAL_TEST_LIVE_UI=$live_ui"
    "DATABASE_URL=sqlite:///$runtime_dir/db.sqlite3"
    "ACCOUNT_RECOVERY_PUBLIC_ORIGIN=$origin"
    PASSKEY_ENABLED=1
    PASSKEY_RP_ID=localhost
    "PASSKEY_ORIGIN=$origin"
)

"${local_env[@]}" "$venv_python" src/manage.py migrate --noinput
seed_calendar=(--active-today)
if [[ -n "${TEST_CAMP_DATE:-}" ]]; then
    seed_calendar=(--active-on "$TEST_CAMP_DATE")
fi
"${local_env[@]}" "$venv_python" src/manage.py seed_local_test_db --consent-demo --visual-demo --realistic-demo "${seed_calendar[@]}"
server_options=(--noreload)
if (( live_ui )); then
    # Route development assets through WhiteNoise and the no-store middleware.
    server_options+=(--nostatic)
fi
exec "${local_env[@]}" "$venv_python" src/manage.py runserver "127.0.0.1:$port" "${server_options[@]}"
