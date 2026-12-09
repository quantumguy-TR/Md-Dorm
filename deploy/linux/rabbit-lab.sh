#!/bin/sh
# Linux RabbitMQ laboratuvari. Hizmet, PATH ve guvenlik duvari degismez.
# Ortam degiskenleri yalniz cocuk surece verilir.
set -eu
ISLEM="${1:-}"
ROOT="${2:-}"
ARSIV="${3:-}"
if [ "$ISLEM" != "kur" ] && [ "$ISLEM" != "baslat" ] && [ "$ISLEM" != "durdur" ] && [ "$ISLEM" != "durum" ]; then
    echo "Kullanim: rabbit-lab.sh kur|baslat|durdur|durum KOK [ARSIV]" >&2
    exit 2
fi
if [ -z "$ROOT" ] || [ ! -d "$ROOT" ]; then
    echo "Kurulum kökü yok." >&2
    exit 2
fi
ROOT=$(CDPATH= cd "$ROOT" && pwd)
LAB="$ROOT/lab/rabbitmq"
BASE="$LAB/base"
RUN="$LAB/run"
SECRET="$LAB/secrets"
SERVER="$LAB/server"
export PYTHONPATH="$ROOT"
python() { python3 "$@"; }

choose_ports() {
    python3 -m mdorm.rabbit_lab portlar
}

if [ "$ISLEM" = "kur" ]; then
    if [ -z "$ARSIV" ] || [ ! -d "$ARSIV" ]; then
        if command -v rabbitmq-server >/dev/null 2>&1 && command -v erl >/dev/null 2>&1; then
            mkdir -p "$LAB"
            printf '%s\n' "sistem" > "$LAB/KAYNAK.txt"
            echo "Sistem rabbitmq-server kullanılacak. Hizmet kurulmadı. Arşiv açılmadı."
            exit 0
        fi
        echo "Arşiv klasörü yok ve sistem rabbitmq-server yok. İndirme yok." >&2
        exit 2
    fi
    python3 -m mdorm.rabbit_lab pin --dizin "$ARSIV" --ad rabbitmq-server-generic-unix-4.1.4.tar.xz >/dev/null
    mkdir -p "$SERVER"
    tar -xJf "$ARSIV/rabbitmq-server-generic-unix-4.1.4.tar.xz" -C "$SERVER"
    printf '%s\n' "tarball" > "$LAB/KAYNAK.txt"
    echo "Generic-unix arşivi açıldı. Hizmet kurulmadı."
    exit 0
fi

if [ "$ISLEM" = "durum" ]; then
    port=""
    alive=false
    if [ -f "$RUN/amqp.port" ]; then port=$(cat "$RUN/amqp.port"); fi
    if [ -f "$RUN/rabbit.pid" ]; then
        pid=$(cat "$RUN/rabbit.pid")
        if kill -0 "$pid" 2>/dev/null; then alive=true; fi
    fi
    echo "port=$port"
    echo "canli=$alive"
    exit 0
fi

if [ "$ISLEM" = "durdur" ]; then
    if [ ! -f "$RUN/rabbit.pid" ]; then
        echo "Kayıtlı broker yok. Kimse durdurulmadı."
        exit 0
    fi
    pid=$(cat "$RUN/rabbit.pid")
    recorded=$(cat "$RUN/rabbit.started" 2>/dev/null || true)
    recorded_exe=$(cat "$RUN/rabbit.exe" 2>/dev/null || true)
    recorded_base=$(cat "$RUN/rabbit.base" 2>/dev/null || true)
    live=""
    exe=""
    command=""
    alive=false
    if kill -0 "$pid" 2>/dev/null; then
        alive=true
        if [ -r "/proc/$pid/exe" ]; then exe=$(readlink -f "/proc/$pid/exe" || true); fi
        if [ -r "/proc/$pid/cmdline" ]; then command=$(tr '\0' ' ' < "/proc/$pid/cmdline"); fi
    fi
    base_match=false
    if [ "$recorded_base" = "$BASE" ]; then
        if [ "$alive" = false ]; then
            base_match=true
        elif printf '%s' "$command" | grep -F "$BASE" >/dev/null || printf '%s' "$exe" | grep -F "$LAB" >/dev/null; then
            base_match=true
        fi
        if [ -r "/proc/$pid/environ" ] && tr '\0' '\n' < "/proc/$pid/environ" | grep -F "RABBITMQ_BASE=$BASE" >/dev/null; then
            base_match=true
        fi
    fi
    if [ "$alive" = true ]; then
        live=$(python3 -m mdorm.rabbit_lab baslangic --pid "$pid" | python3 -c 'import json,sys; print(json.load(sys.stdin)["baslangic"])')
    fi
    plan=$(python3 - "$pid" "$alive" "$recorded" "$live" "$exe" "$recorded_exe" "$BASE" "$recorded_base" "$command" "$base_match" <<'PY'
import json, sys
from mdorm.rabbit_lab import plan_rabbit_stop
pid, alive, recorded, live, exe, recorded_exe, base, recorded_base, command, base_match = sys.argv[1:]
report = plan_rabbit_stop({
    "pid": int(pid),
    "pid_alive": alive == "true",
    "recorded_start": recorded,
    "live_start": live,
    "exe": exe,
    "recorded_exe": recorded_exe,
    "base": base,
    "recorded_base": recorded_base,
    "command": command,
    "base_eslesir": base_match == "true",
    "processes": [{"pid": int(pid), "ppid": 0, "exe": exe, "command": command}],
})
print(json.dumps(report))
sys.exit(0 if report.get("uygun") else 2)
PY
)
    arsiv=$(printf '%s' "$plan" | python3 -c 'import json,sys; print("1" if json.load(sys.stdin).get("arsivle") else "0")')
    durdur=$(printf '%s' "$plan" | python3 -c 'import json,sys; print("1" if json.load(sys.stdin).get("durdur") else "0")')
    if [ "$arsiv" = "1" ]; then
        dest="$RUN/stale-$(python3 -c 'import uuid; print(uuid.uuid4().hex)')"
        mkdir -p "$dest"
        for name in rabbit.pid rabbit.started rabbit.exe rabbit.base epmd.pid; do
            if [ -f "$RUN/$name" ]; then mv "$RUN/$name" "$dest/$name"; fi
        done
        echo "Bayat kayıt arşivlendi. Kimse durdurulmadı."
        exit 0
    fi
    if [ "$durdur" != "1" ]; then
        echo "Durdurma seçilmedi. Kimse durdurulmadı." >&2
        exit 2
    fi
    kill "$pid"
    if [ -f "$RUN/epmd.pid" ]; then
        epmd_pid=$(cat "$RUN/epmd.pid")
        if [ -r "/proc/$epmd_pid/cmdline" ] && tr '\0' ' ' < "/proc/$epmd_pid/cmdline" | grep -F "epmd" >/dev/null; then
            kill "$epmd_pid" 2>/dev/null || true
        fi
    fi
    rm -f "$RUN/rabbit.pid" "$RUN/rabbit.started" "$RUN/rabbit.exe" "$RUN/rabbit.base" "$RUN/epmd.pid"
    echo "Laboratuvar süreci durduruldu. Başka süreç seçilmedi."
    exit 0
fi

# baslat
if [ -f "$RUN/rabbit.pid" ] && kill -0 "$(cat "$RUN/rabbit.pid")" 2>/dev/null; then
    echo "Laboratuvar zaten çalışıyor. İkinci süreç açılmadı." >&2
    exit 2
fi
if [ ! -f "$LAB/KAYNAK.txt" ] && [ ! -x "$SERVER/rabbitmq_server-"*/sbin/rabbitmq-server ]; then
    echo "Kurulum yok. Önce kur." >&2
    exit 2
fi
plan=$(choose_ports)
amqp=$(printf '%s' "$plan" | python3 -c 'import json,sys; print(json.load(sys.stdin)["amqp"])')
epmd_port=$(printf '%s' "$plan" | python3 -c 'import json,sys; print(json.load(sys.stdin)["epmd"])')
dist=$(printf '%s' "$plan" | python3 -c 'import json,sys; print(json.load(sys.stdin)["dagitim"])')
mkdir -p "$BASE/log" "$BASE/mnesia" "$RUN" "$SECRET"
cat > "$BASE/rabbitmq.conf" <<EOF
listeners.tcp.default = 127.0.0.1:$amqp
distribution.listener.interface = 127.0.0.1
distribution.listener.port_range.min = $dist
distribution.listener.port_range.max = $dist
EOF
printf '%s\n' '[].' > "$BASE/enabled_plugins"
: > "$BASE/rabbitmq-env.conf"
cookie=$(python3 -c 'import secrets; print(secrets.token_hex(32))')
umask 077
rm -f "$SECRET/.erlang.cookie" "$LAB/.erlang.cookie"
printf '%s' "$cookie" > "$SECRET/.erlang.cookie"
cp "$SECRET/.erlang.cookie" "$LAB/.erlang.cookie"
chmod 400 "$SECRET/.erlang.cookie" "$LAB/.erlang.cookie"
password=$(python3 -c 'import secrets; print(secrets.token_hex(32))')
if [ -x "$SERVER"/rabbitmq_server-*/sbin/rabbitmq-server ]; then
    bin=$(echo "$SERVER"/rabbitmq_server-*/sbin)
    server_bin="$bin/rabbitmq-server"
    ctl_bin="$bin/rabbitmqctl"
    epmd_bin=$(dirname "$(command -v erl)")/epmd
elif [ -x /usr/lib/rabbitmq/bin/rabbitmq-server ]; then
    # Dağıtım sarmalayıcısı kök kullanıcı ve /var/lib/rabbitmq ister. Laboratuvar onu çağırmaz.
    server_bin=/usr/lib/rabbitmq/bin/rabbitmq-server
    ctl_bin=/usr/lib/rabbitmq/bin/rabbitmqctl
    epmd_bin=$(command -v epmd)
else
    server_bin=$(command -v rabbitmq-server)
    ctl_bin=$(command -v rabbitmqctl)
    epmd_bin=$(command -v epmd)
fi
if [ -z "$epmd_bin" ] || [ ! -x "$epmd_bin" ]; then
    echo "epmd yok. Broker açılmadı." >&2
    exit 2
fi
env ERL_EPMD_ADDRESS=127.0.0.1 ERL_EPMD_PORT="$epmd_port" "$epmd_bin" -address 127.0.0.1 -port "$epmd_port" >/dev/null 2>&1 &
echo $! > "$RUN/epmd.pid"
erlang_home=$(dirname "$(dirname "$(command -v erl)")")
set +e
env \
    ERLANG_HOME="$erlang_home" \
    RABBITMQ_BASE="$BASE" \
    RABBITMQ_CONFIG_FILE="$BASE/rabbitmq" \
    RABBITMQ_MNESIA_BASE="$BASE/mnesia" \
    RABBITMQ_LOG_BASE="$BASE/log" \
    RABBITMQ_PID_FILE="$RUN/rabbit.pid" \
    RABBITMQ_ENABLED_PLUGINS_FILE="$BASE/enabled_plugins" \
    RABBITMQ_CONF_ENV_FILE="$BASE/rabbitmq-env.conf" \
    RABBITMQ_ERLANG_COOKIE="$cookie" \
    RABBITMQ_NODENAME="mdormlab@127.0.0.1" \
    RABBITMQ_USE_LONGNAME=true \
    ERL_EPMD_ADDRESS=127.0.0.1 \
    ERL_EPMD_PORT="$epmd_port" \
    HOME="$LAB" \
    "$server_bin" >"$RUN/broker.out" 2>"$RUN/broker.err" &
set -e
i=0
while [ ! -s "$RUN/rabbit.pid" ] && [ "$i" -lt 60 ]; do
    i=$((i + 1))
    sleep 1
done
if [ ! -s "$RUN/rabbit.pid" ]; then
    echo "Broker kalkmadı. Başka süreç durdurulmadı." >&2
    if [ -f "$RUN/epmd.pid" ]; then kill "$(cat "$RUN/epmd.pid")" 2>/dev/null || true; fi
    exit 2
fi
    pid=$(cat "$RUN/rabbit.pid")
    exe=$(readlink -f "/proc/$pid/exe")
    python3 -m mdorm.rabbit_lab baslangic --pid "$pid" | python3 -c 'import json,sys; print(json.load(sys.stdin)["baslangic"])' > "$RUN/rabbit.started"
    printf '%s\n' "$exe" > "$RUN/rabbit.exe"
printf '%s\n' "$BASE" > "$RUN/rabbit.base"
printf '%s\n' "$amqp" > "$RUN/amqp.port"
lab_ctl() {
    env \
        ERLANG_HOME="$erlang_home" \
        RABBITMQ_BASE="$BASE" \
        RABBITMQ_ERLANG_COOKIE="$cookie" \
        RABBITMQ_NODENAME="mdormlab@127.0.0.1" \
        RABBITMQ_USE_LONGNAME=true \
        ERL_EPMD_ADDRESS=127.0.0.1 \
        ERL_EPMD_PORT="$epmd_port" \
        HOME="$LAB" \
        "$ctl_bin" "$@"
}
lab_ctl wait "$RUN/rabbit.pid"
lab_ctl add_vhost mdorm_lab || true
if ! lab_ctl add_user mdorm_lab "$password"; then
    lab_ctl change_password mdorm_lab "$password"
fi
lab_ctl set_permissions -p mdorm_lab mdorm_lab ".*" ".*" ".*"
lab_ctl delete_user guest || true
if lab_ctl list_users | awk 'NR>1 {print $1}' | grep -qx guest; then
    echo "guest duruyor. connection.env yazılmadı." >&2
    exit 2
fi
umask 077
rm -f "$SECRET/connection.env"
printf 'MDORM_RABBIT_URL=amqp://mdorm_lab:%s@127.0.0.1:%s/mdorm_lab\n' "$password" "$amqp" > "$SECRET/connection.env"
chmod 600 "$SECRET/connection.env"
echo "Laboratuvar dinliyor. Yönetim eklentisi kapalı. Parola yazdırılmadı."
