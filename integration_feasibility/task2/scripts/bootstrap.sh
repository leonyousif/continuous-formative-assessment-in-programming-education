#!/bin/sh
set -eu
if [ ! -f /var/www/moodle/public/version.php ]; then
    cp -a /source/moodle/. /var/www/moodle/
fi
cp /task2/scripts/config.php /var/www/moodle/config.php
mkdir -p /var/moodledata
chown -R www-data:www-data /var/moodledata /task2/runtime
if [ ! -f /task2/runtime/installed ]; then
    # PHP obtains the password from its environment; it is not present in docker command logs.
    su -s /bin/sh www-data -c 'php /task2/scripts/install.php'
    touch /task2/runtime/installed
fi
