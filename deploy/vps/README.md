# VPS: Docker Compose

Ubuntu 24.04 amd64, Docker Engine/Compose, 2 vCPU, 4 ГБ RAM, 40 ГБ SSD.
Приложение состоит из `web` (nginx + статика), `backend` (Java 21) и `db`
(PostgreSQL 18). Maven и Node на VPS не нужны. Certbot работает на хосте.

## Обычное обновление одной командой

После успешного CI целевые ветки публикуют deployment prerelease
`deploy-COMMIT` с контейнером, COMMIT и SHA-256. Изменение приложения
и публикация сборки автоматизированы; запуск обновления VPS выполняется явно.

```sh
teza-release BACKEND_COMMIT_40_HEX WEB_COMMIT_40_HEX
```

Сервер напрямую скачивает сборки из публичных GitHub Releases, проверяет
успешный CI, целевой commit и SHA-256 (включая digest GitHub asset), загружает
образы, делает дамп, заменяет только версии web/backend и ждёт healthy.
GitHub-токен на VPS не нужен. Повторное скачивание использует кэш и resume;
одновременные обновления блокируются. Приватные репозитории этим способом
не поддерживаются. Для GitHub API действует лимит анонимных запросов.

При неуспехе возвращаются прежние версии образов. Миграции БД автоматически
не откатываются: совместимость отката проверяется до выпуска миграции.
Старая конфигурация сохраняется в `/var/backups/teza/releases` (root only).
Для будущего переноса с обратимо несовместимой миграцией нужен отдельный план.
Скорость зависит от CI и сети, обновление не обещает нулевой простой.

Сценарии: `deploy-release.py` и `update-stack.py`. Их устанавливает
`install-stack.py`; для существующего стенда скопировать в `/usr/local/lib/teza`
и установить `teza-release` в `/usr/local/bin`.

## Установка

1. Проверить SSH-доступ ключом и сохранить независимую копию исходной БД.
2. Скопировать этот каталог на сервер и выполнить от root:
   `bash bootstrap-ubuntu.sh`. Скрипт отключает парольный SSH: до запуска
   обязательно проверить отдельное подключение ключом.
3. В CI обоих прикладных репозиториев выбрать успешные сборки. Скачать
   image artifacts; передать `load-images.py` приватный JSON с ключами
   `backend` и `web`. Каждый содержит `commit` (40 hex), `zip_sha` (SHA-256
   GitHub ZIP) и `url` (временная ссылка скачивания). Не сохранять JSON в Git.
4. Выполнить `docker pull postgres:18-alpine`, затем
   `python3 load-images.py /root/downloads.json`. Проверяются ZIP, commit и
   SHA-256 архива образа; ссылки не выводятся. Образы фиксируются в
   `/etc/teza/images.env`, включая digest PostgreSQL.
   При сетевом сбое можно скачать ZIP на другом компьютере, проверить SHA-256
   и передать по SCP в `/opt/teza/artifacts/КОМПОНЕНТ/COMMIT/artifact.zip`.
   Повторный запуск использует локальный ZIP после проверки той же суммы.
5. Пока порт 80 свободен, выпустить доверенный сертификат:

   ```sh
   /opt/teza/certbot/bin/certbot certonly --standalone \
     --ip-address PUBLIC_IP --preferred-profile shortlived --cert-name teza-ip \
     --non-interactive --agree-tos --register-unsafely-without-email
   ```

6. Подготовить приватный каталог snapshot: `database.dump` (custom pg_dump18),
   `editor.env` (только `EDITOR_PASSWORD=...`), `metadata.json`
   (`dump_sha256`, `questions`). Каталог 700, файлы 600, никаких секретов в Git.
   Выполнить `python3 install-stack.py /root/snapshot PUBLIC_IP`.
   Восстановление разрешено только в пустую БД и отмечается hash-маркером.
   Уже заполненная БД автоматически не перезаписывается.
7. Переключить обновление сертификата на работающий webroot:

   ```sh
   /opt/teza/certbot/bin/certbot reconfigure --cert-name teza-ip \
     --webroot --webroot-path /var/lib/teza/acme \
     --deploy-hook /usr/local/lib/teza/reload-web.sh --non-interactive
   /opt/teza/certbot/bin/certbot renew --cert-name teza-ip --dry-run --run-deploy-hooks
   systemctl enable --now teza-certbot.timer
   ```

IP-сертификат короткоживущий; timer проверяет обновление дважды в сутки.
Webroot не требует останавливать сайт. Deploy hook проверяет конфигурацию
nginx и перечитывает сертификат. См. [Certbot](https://eff-certbot.readthedocs.io/en/stable/using.html)
и [IP-сертификаты Let's Encrypt](https://letsencrypt.org/2026/03/11/shorter-certs-certbot.html).

## Доступ и проверка

Публичны только TCP 80/443 и SSH 22. PostgreSQL не публикует порт хоста;
backend доступен на хосте только через 127.0.0.1:8080, приватный web — 8090.
Публичный nginx отдаёт только UI/API, добавляет Secure к cookie сессии,
ограничивает частоту попыток входа и закрывает Swagger/actuator.
Для Swagger использовать SSH-проброс порта 8080.

Ограничения запросов/соединений, таймауты и границы защиты описаны в
[NFR](../../docs/NONFUNCTIONAL-REQUIREMENTS.md). Изменение конфигурации
существующего стенда: `python3 apply-hardening.py PUBLIC_IP`. Скрипт проверяет
синтаксис до перезагрузки nginx/SSH и возвращает файлы при ошибке.
`bootstrap-ubuntu.sh` использует тот же `ssh-key-only.conf`.

```sh
teza-compose ps
curl --fail https://PUBLIC_IP/
# Из teza-web/deploy/native: проверка с настоящей авторизацией,
# создаёт один явно синтетический вопрос. Пароль читает только на сервере.
python3 smoke.py https://PUBLIC_IP /etc/teza/compose.env
systemctl list-timers teza-certbot.timer teza-backup.timer
# На VPS; создаёт один явно синтетический разбор, без вывода текста/пароля:
python3 smoke-analysis.py https://PUBLIC_IP
# Проверка только своей синтетической private-карты, графа и видимости:
python3 smoke-knowledge.py https://PUBLIC_IP
# Небольшая серия 80 GET, параллелизм 8; проверка 429 и восстановления:
python3 verify-limits.py
```

Дополнительно проверить доступ из нужной сети без VPN, закрытые служебные
маршруты, сохранность вопросов после перезагрузки и восстановление дампа.
Не выводить разрешённую Compose-конфигурацию с секретами; для проверки
использовать `teza-compose config --quiet`.

## Данные, обновление и восстановление

`/etc/teza/compose.env` (root:600) содержит пароли и версии образов;
`.env.example` показывает имена переменных. Novita настраивается переменными LLM_* из `.env.example` и передаётся только
backend. При первом включении синхронизировать `compose.yaml` в `/opt/teza/stack`,
сохранить защищённую копию compose.env, добавить LLM_* без изменения паролей,
DB_IMAGE и тома. Проверить `teza-compose config --quiet`; затем обычный релиз.
Для разрешённых платных вызовов нужен LLM_ALLOW_PAID=true; fallback отсутствует.
`teza_postgres-data` — именованный том БД; `/opt/teza/stack` — конфигурация.
Не использовать `down -v`, `volume rm` и очистку volumes при обновлении.

Перед обновлением выполнить `systemctl start teza-backup.service` и скачать
дамп на независимое устройство. Затем загрузить проверенные CI-образы,
заменить **только** BACKEND_IMAGE/WEB_IMAGE в `compose.env`, выполнить
`teza-compose config --quiet` и `teza-compose up -d --wait`. Пароли и DB_IMAGE
при обычном обновлении приложения сохраняются. Проверить health и сценарий
редактора. Автоматическая смена основной версии PostgreSQL не предусмотрена.
Откат backend зависит от совместимости уже применённых миграций БД.

Daily timer сохраняет custom-дампы в `/var/backups/teza` с правами 600,
удаляя только свои дампы старше семи дней. Копии на том же VPS не защищают
от потери VPS: требуется независимая внешняя копия. Автоматическая отправка
внешних копий пока не настроена. Файлы конфигурации с секретами сохранять
отдельно в защищённом месте; публичный Git их не заменяет.

Проверять восстановление в отдельной пустой БД командой `pg_restore`
PostgreSQL18 с `--no-owner --no-acl --exit-on-error`, сравнивать число и
содержимое вопросов. Готовая проверка: `python3 verify-backup.py /path/to/backup.dump`.
Она создаёт отдельную временную БД, восстанавливает дамп, сравнивает число
и digest полных строк вопросов/разборов/доводов/связей и удаляет только свою временную БД.
Во время сравнения не редактировать вопросы; иначе повторить проверку.
Рабочую БД не использовать для пробного восстановления.
Для полного аварийного восстановления повторить установку на чистом VPS
с независимым snapshot. Исходную копию до проверки не удалять.

Flyway V3 добавляет видимость/версию карт и таблицы ручного графа; старые V1/V2
не меняются, существующие карты остаются private. Смена образа не удаляет
новые таблицы. Возврат к версии до KNOW-02 после создания ручных карт требует
учесть, что старый интерфейс/API не поддерживает карты без SourceDocument;
автоматическое восстановление дампа поверх рабочей БД не выполняется.
