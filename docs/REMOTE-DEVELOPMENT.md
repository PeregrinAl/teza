# Удалённый стенд на Linux без Docker

Первый вариант — отдельный ноутбук с Manjaro, PostgreSQL и JRE 21.
Основной компьютер открывает браузер и SSH-туннель; Docker и Maven ему
не нужны. [Спецификация этапа](specs/001-remote-development.md).

```text
GitHub Actions: тесты → app.jar + SHA-256 + COMMIT
                              ↓ ручная установка
Основной компьютер → SSH → Manjaro: systemd → Java API → PostgreSQL
```

Это стенд текущего backend: вход редактора, Swagger и вопросы. Интерфейс
разборов и LLM ещё не реализованы. Доступ из интернета пока не настраивается.

## 1. Проверить ноутбук

Выполнить на Manjaro:

```bash
free -h
df -h / /var
ip -brief address
whoami
```

Для первого небольшого стенда 8 ГБ RAM — разумный исходный ориентир,
а не результат нагрузочного теста. До установки нужен запас свободного
диска для пакетов, обновления ОС, БД и её копии; желательно хотя бы 3–5 ГБ
с последующим контролем роста. При меньшем запасе сначала выбрать место
для данных. Разделы Windows не форматируются и не переразмечаются.

На ноутбуке не хранятся Docker-образы и Maven-кэш. LLM работает через
внешний API после реализации адаптера, поэтому GPU и веса модели не нужны.
При загрузке Windows или выключении/сне ноутбука стенд недоступен.
Для длительной работы оставлять Manjaro включённой, подключить питание
и отключить автоматический сон на питании в настройках рабочего стола.

## 2. Подготовить Manjaro

После проверки диска установить пакеты из штатного репозитория:

```bash
sudo pacman -Syu jre21-openjdk-headless postgresql openssh curl unzip
/usr/lib/jvm/java-21-openjdk/bin/java -version
postgres --version
sudo systemctl enable --now sshd
```

`pacman -Syu` обновляет систему: перед запуском проверить предложенные
загрузки и свободное место. Не обновлять существующую БД на новую major-версию
без отдельного плана миграции. Manjaro может поставлять другую версию
PostgreSQL, чем Arch; фактическую версию сверить с результатами CI.
CI проверяет PostgreSQL 16 и 18, их успешность видна в конкретном запуске.

Новый кластер инициализируется **только если БД ещё нет**. Сначала проверить:

```bash
sudo test -s /var/lib/postgres/data/PG_VERSION
```

Код завершения `0` означает существующий кластер: `initdb` пропустить.
Если кластера ещё нет и каталог предназначен для новой БД:

```bash
sudo -iu postgres initdb -D /var/lib/postgres/data --locale=C.UTF-8 --encoding=UTF8 --auth-local=peer --auth-host=scram-sha-256
```

Далее:

```bash
sudo systemctl enable --now postgresql
sudo -iu postgres createuser --pwprompt --no-superuser --no-createdb --no-createrole teza
sudo -iu postgres createdb --owner=teza teza
sudo -iu postgres psql -Atc 'SHOW listen_addresses;'
```

Пароль роли `teza` вводится в интерактивном запросе и затем записывается
в `POSTGRES_PASSWORD` конфигурации приложения. Для существующей роли/БД
команды создания пропустить; не удалять их ради повторного запуска инструкции.
PostgreSQL должен слушать только localhost; TCP-аутентификация — `scram-sha-256`.
При нестандартном `pg_hba.conf` сначала проверить действующие правила,
не включать `trust` для подключения приложения.

## 3. Получить проверенный backend

В [Actions teza-backend](https://github.com/PeregrinAl/teza-backend/actions)
выбрать нужную ветку и коммит. Дождаться успеха **обеих** проверок PostgreSQL.
Скачать артефакт `teza-backend-<commit>` из этого запуска; он хранится 7 дней.
JAR не содержит секретов и не требует Maven на ноутбуке.

Скачать также репозиторий `teza-backend` той же ветки/коммита либо скопировать
из него каталог `deploy/native`. Нужны `install.sh`, `teza-backend.service`
и скрытый файл `.env.example`; при копировании папки его важно сохранить.

На серверном ноутбуке распаковать артефакт в `~/teza-release`. В каталоге:
`app.jar`, `app.jar.sha256`, `COMMIT`.

```bash
bash deploy/native/install.sh --check ~/teza-release
sudo bash deploy/native/install.sh --install ~/teza-release
```

Первый запуск установщика создаст `/etc/teza/backend.env` с правами `0600`
и остановится до запуска приложения. Заполнить файл на сервере:

```bash
sudoedit /etc/teza/backend.env
```

Задать пароль БД и отдельный пароль редактора: 12–72 ASCII-символа.
Значения — одной строкой, без кавычек. Сохранить `SERVER_ADDRESS=127.0.0.1`.
Затем повторить установку. Установщик сверяет SHA-256, создаёт системного
пользователя `teza`, устанавливает службу и ожидает readiness.

```bash
sudo systemctl status teza-backend
curl --fail http://127.0.0.1:8080/actuator/health/readiness
sudo journalctl -u teza-backend -n 100
ss -lnt
```

Ожидается `UP`, API слушает только `127.0.0.1:8080`; PostgreSQL — только
loopback. При ошибке пароль не копируется в отчёт; сначала изучить журнал
на сервере. Установщик не изменяет схему БД напрямую: миграции запускает Flyway.

## 4. Открыть с основного компьютера

В PowerShell Windows, Terminal macOS или Linux доступен одинаковый SSH-синтаксис:

```text
ssh -N -o ExitOnForwardFailure=yes -L 127.0.0.1:8080:127.0.0.1:8080 USER@LAN_IP
```

Подставить Linux-пользователя ноутбука и его адрес, например `192.168.1.20`.
При первом подключении сверить отпечаток хоста на самом ноутбуке:
`sudo ssh-keygen -lf /etc/ssh/ssh_host_ed25519_key.pub`.
Терминал с туннелем оставить открытым; завершение — `Ctrl+C`.
Открыть `http://127.0.0.1:8080/login`. При занятом порте на основном компьютере
заменить первый `8080` на `18080` и открыть `http://127.0.0.1:18080/login`.

Передача между компьютерами зашифрована SSH. `SESSION_COOKIE_SECURE=false`
нужно для HTTP на локальном конце туннеля; для будущего публичного HTTPS
потребуется отдельная конфигурация с secure-cookie. Порты API/БД на роутере
не открываются. Вне домашней сети этот маршрут без VPN или другого доступа
не работает.

Если SSH возвращает `No route to host` на macOS, проверить также
«Системные настройки → Конфиденциальность и безопасность → Локальная сеть»
для приложения, из которого выполняется подключение. Запрет этого разрешения
может блокировать локальный адрес независимо от VPN.
В Amnezia можно настроить исключение для конкретного локального IP,
если проблема действительно в маршрутизации; сначала проверить разрешения
macOS, не отключая VPN. [Локальная сеть macOS](https://support.apple.com/en-lk/guide/mac-help/mchla4f49138/mac),
[раздельное туннелирование Amnezia](https://docs.amnezia.org/documentation/instructions/vpn-split-tunneling/).

После входа открыть Swagger. Получить свежий CSRF-токен через
`GET /api/v1/auth/csrf`, передать его в Authorize, создать синтетический
вопрос и проверить чтение. Повторить чтение после перезапуска службы
и после перезагрузки ноутбука.

## 5. Резервная копия и обновление

На серверном ноутбуке, в каталоге пользователя, перед обновлением:

```bash
umask 077
sudo -iu postgres pg_dump --format=custom teza > teza-before-update.dump
```

Перенести дамп на основной компьютер, например из его терминала:

```text
scp USER@LAN_IP:~/teza-before-update.dump .
```

Для проверки восстановления на сервере создать отдельную тестовую БД
с новым, ещё не занятым именем:

```bash
sudo -iu postgres createdb --owner=teza teza_restore_check
sudo -iu postgres pg_restore --exit-on-error --no-owner --role=teza --dbname=teza_restore_check < teza-before-update.dump
sudo -iu postgres psql -d teza_restore_check -c 'SELECT id, title FROM questions ORDER BY created_at DESC LIMIT 3;'
```

Сверить тестовый вопрос. Эта операция не заменяет рабочую БД. Дамп,
восстановленная БД и журнал занимают диск; для постоянного использования
нужны согласованные периодичность, место хранения и очистка копий.

Новый артефакт распаковать отдельно и повторить `--check`, затем `--install`.
Существующий файл окружения сохраняется, предыдущий JAR остаётся как
`/opt/teza/backend/app.jar.previous`. Автоматического отката нет: предыдущий
JAR можно использовать только после проверки совместимости с выполненными
миграциями. При неуспешном запуске сначала сохранить журнал и проверить БД.

Основные источники: [пакет JRE 21](https://archlinux.org/packages/extra/x86_64/jre21-openjdk-headless/),
[initdb](https://www.postgresql.org/docs/18/app-initdb.html),
[дампы PostgreSQL](https://www.postgresql.org/docs/18/backup-dump.html),
[systemd](https://www.freedesktop.org/software/systemd/man/latest/systemd.exec.html).
