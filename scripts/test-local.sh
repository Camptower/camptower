#!/usr/bin/env bash
set -uo pipefail

if [[ "${CI:-}" == "true" ]]; then
  printf 'Dieses Script ist nur fuer lokale manuelle Tests gedacht und in CI/CD deaktiviert.\n'
  exit 2
fi

pytest_workers="${PYTEST_WORKERS:-4}"
if [[ ! "${pytest_workers}" =~ ^[0-9]+$ ]]; then
  printf 'PYTEST_WORKERS muss eine nicht-negative Ganzzahl sein.\n'
  exit 2
fi

declare -a STEPS=(
  "Ruff lint|.venv/bin/python -m ruff check ."
  "Ruff format|.venv/bin/python -m ruff format --check ."
  "Django check|.venv/bin/python src/manage.py check"
  "Python tests|.venv/bin/python -m pytest -n ${pytest_workers} --dist=loadfile --ignore=tests/test_migrations.py"
  "Python migration tests|.venv/bin/python -m pytest tests/test_migrations.py"
  "E2E (Playwright)|npm run test:e2e"
)

declare -a RESULTS=()
overall=0
pass_count=0
fail_count=0
run_timestamp="$(date +%Y%m%d-%H%M%S)"
log_dir=".test-local-logs/${run_timestamp}"

mkdir -p .test-local-logs || exit 1
mkdir "${log_dir}" || exit 1

print_line() {
  printf '%s\n' "----------------------------------------------------------------------------------------------------------"
}

print_header() {
  print_line
  printf '%-18s | %-7s | %-8s | %-30s | %s\n' "Schritt" "Status" "Dauer" "Befehl" "Log"
  print_line
}

# Keep the schema-mutating suite serial in its own process. Only overlap
# independent in-memory SQLite runs. Never share an external DB or cache.
overlap=0
overlap_browser=0
if [[ "${pytest_workers}" =~ ^0*([2-9]|[1-9][0-9]+)$ && -z "${DATABASE_URL:-}" && ! -f .env &&
      "${DJANGO_SETTINGS_MODULE:-config.settings}" == config.settings ]]; then
  overlap=1
  # Budget two additional cores for Playwright. Older Node versions fall
  # back to waiting for both Python steps. Keep configured worker counts.
  cores="$(node -p 'require("node:os").availableParallelism()' 2>/dev/null || true)"
  if [[ "$cores" =~ ^[0-9]+$ ]] && (( 10#${pytest_workers} + 2 <= 10#${cores} )); then
    overlap_browser=1
  fi
fi

run_command() {
  local command="$1" logfile="$2" started=$SECONDS result=0
  local -a argv
  # All arguments in STEPS are fixed, space-delimited words or validated digits.
  read -r -a argv <<< "${command}"
  "${argv[@]}" >"${logfile}" 2>&1 || result=$?
  printf '%ss\n' "$((SECONDS - started))" >"${logfile}.duration" || return 1
  return "${result}"
}

declare -a pending=()
finish_steps() {
  local step pid label command logfile status duration result
  for step in "${pending[@]}"; do
    IFS='|' read -r pid label command logfile <<< "${step}"
    result=0
    wait "${pid}" || result=$?
    pending=("${pending[@]:1}")
    duration="?"
    if read -r duration <"${logfile}.duration" && [[ "${result}" == 0 ]]; then
      status="PASS"
      pass_count="$((pass_count + 1))"
    else
      status="FAIL"
      overall=1
      fail_count="$((fail_count + 1))"
      printf '    %s fehlgeschlagen, letzte 30 Log-Zeilen (%s)\n' "${label}" "${logfile}"
      tail -n 30 "${logfile}"
    fi
    RESULTS+=("${label}|${status}|${duration}|${command}|${logfile}")
    printf '    %s %s (%s)\n' "${label}" "${status}" "${duration}"
  done
}

# Give each step its own process group so cancellation also reaches workers.
set -m
cancel_steps() {
  local step
  for step in "${pending[@]}"; do
    kill -TERM -- "-${step%%|*}" 2>/dev/null || true
  done
  wait
  exit "$1"
}
trap 'cancel_steps 130' INT
trap 'cancel_steps 143' TERM

for step in "${STEPS[@]}"; do
  IFS='|' read -r label command <<<"${step}"
  printf '\n==> %s\n' "${label}"
  safe_label="$(printf '%s' "${label}" | tr '[:upper:]' '[:lower:]' | tr ' ' '-' | tr -cd 'a-z0-9-_')"
  logfile="${log_dir}/${safe_label}.log"
  if [[ "${overlap}" == 1 && "${label}" == "Python migration tests" ]]; then
    command="env DATABASE_URL=sqlite:///:memory: ${command} -o cache_dir=${log_dir}/pytest-cache-migrations"
  fi
  run_command "${command}" "${logfile}" &
  pending+=("$!|${label}|${command}|${logfile}")
  if [[ "${overlap}" == 1 && "${label}" == "Python tests" ]]; then
    continue
  fi
  if [[ "${overlap_browser}" == 1 && "${label}" == "Python migration tests" ]]; then
    continue
  fi
  finish_steps
done

printf '\n'
print_header
for result in "${RESULTS[@]}"; do
  IFS='|' read -r label status duration command logfile <<<"${result}"
  printf '%-18s | %-7s | %-8s | %-30s | %s\n' "${label}" "${status}" "${duration}" "${command}" "${logfile}"
done
print_line
printf 'Bestanden: %s | Fehlgeschlagen: %s | Logs: %s\n' "${pass_count}" "${fail_count}" "${log_dir}"

if [[ "${overall}" -eq 0 ]]; then
  printf 'Gesamt: PASS\n'
else
  printf 'Gesamt: FAIL\n'
fi

exit "${overall}"
