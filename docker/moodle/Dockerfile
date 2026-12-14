FROM php:8.3-apache-bookworm AS runtime
RUN apt-get update && apt-get install -y --no-install-recommends \
    libpq-dev libicu-dev libzip-dev libpng-dev libjpeg62-turbo-dev libfreetype6-dev \
    libxml2-dev python3 unzip \
    && docker-php-ext-configure gd --with-freetype --with-jpeg \
    && docker-php-ext-install -j4 pgsql intl zip gd soap opcache exif \
    && rm -rf /var/lib/apt/lists/*
RUN sed -ri 's!/var/www/html!/var/www/moodle/public!g' /etc/apache2/sites-available/000-default.conf \
    && printf 'ServerName localhost\n<Directory /var/www/moodle/public>\nRequire all granted\nAllowOverride None\n</Directory>\n' > /etc/apache2/conf-available/demo.conf \
    && a2enconf demo \
    && printf 'memory_limit=512M\nmax_input_vars=5000\nzend.exception_ignore_args=On\n' > /usr/local/etc/php/conf.d/demo.ini
WORKDIR /var/www/moodle

FROM runtime AS build
COPY --from=composer:2 /usr/bin/composer /usr/local/bin/composer
# Moodle v5.2.4
RUN curl -fsSL --retry 3 https://codeload.github.com/moodle/moodle/tar.gz/2df605b1e093248e8f8d1e2fc081fb3b1f65665f -o /tmp/moodle.tar.gz \
    && tar -xzf /tmp/moodle.tar.gz --strip-components=1 \
    && grep -F '5.2.4 (Build: 20261005)' public/version.php \
    && COMPOSER_ALLOW_SUPERUSER=1 composer install --no-dev --prefer-dist --no-progress --no-interaction --no-plugins --no-scripts

FROM runtime
COPY --from=build /var/www/moodle/ ./
COPY integration_feasibility/revision_ingestion/plugin/ public/local/revisioningest/
COPY integration_feasibility/task2/fixtures/ /demo/task2/fixtures/
COPY integration_feasibility/task2/evidence/analysis/*.majordomo.json /demo/task2/evidence/analysis/
COPY integration_feasibility/revision_ingestion/scripts/connector.py /demo/revision/scripts/
COPY integration_feasibility/revision_ingestion/scripts/student_course.php /demo/bin/
COPY docker/moodle/config.php config.php
COPY docker/scripts/ /demo/bin/
RUN chmod +x /demo/bin/demo-* && ln -s /demo/bin/demo-info /usr/local/bin/ && ln -s /demo/bin/demo-verify /usr/local/bin/
ENTRYPOINT ["sh", "/demo/bin/start.sh"]
