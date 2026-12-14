#!/bin/sh
set -eu
rm -f /tmp/demo-ready
printf 'Listen %s\n' "$MOODLE_PORT" > /etc/apache2/ports.conf
sed -i "s/\*:80>/*:$MOODLE_PORT>/" /etc/apache2/sites-available/000-default.conf
printf 'date.timezone=%s\n' "$MOODLE_TIMEZONE" > /usr/local/etc/php/conf.d/timezone.ini
chown www-data:www-data /var/moodledata /demo/state
chmod 0700 /demo/state

state=/demo/state
if [ -e "$state/installing" ]; then
    echo "Incomplete installation. See the volume recovery steps in docs/setup.md." >&2
    exit 1
fi
if [ ! -f "$state/installed" ]; then
    touch "$state/installing"
    su -s /bin/sh www-data -c 'umask 077; python3 /demo/bin/credentials.py && php /demo/bin/install.php'
    mv "$state/installing" "$state/installed"
fi
su -s /bin/sh www-data -c 'umask 077; php /demo/bin/seed.php'

apache2-foreground &
server=$!
trap 'kill -TERM "$server" 2>/dev/null || true' INT TERM EXIT
curl -fsS --retry 10 --retry-connrefused --retry-delay 1 -o /dev/null "http://localhost:$MOODLE_PORT/login/index.php"
demo-verify --deliver
touch /tmp/demo-ready
echo 'Demo ready. Run docker compose exec moodle demo-info for student access.'
wait "$server"
