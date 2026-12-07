# Аудит реализации функциональных требований

Дата: 7 декабря 2026 года. Проверены все 12 исходных FR и 13 игровых GAME-FR.
Текущие статусы хранятся только в [реестре прогресса](PROGRESS.md).
Ниже — датированный снимок оснований аудита, не параллельный трекер;
после каждой новой функции его не переписывают.
Изменение требований на игровые не превращает существующие карты в партии.

## Объём и подтверждения

- Прочитаны backend-контроллеры, DTO, сервисы, миграции V1–V4, клиентский
  realStore, интерфейс карты и относящиеся к ним тесты.
- Backend: `932805496c6a3f2b0fc431dea500a97f4d72f563`;
  [Verify 47678737124](https://github.com/PeregrinAl/teza-backend/actions/runs/47678737124)
  имеет status=completed, conclusion=success. Отчёт KNOW-03 фиксирует
  по 44 теста на PostgreSQL16/18.
- Web: `9b2022ea4467eedc1b1c01c39c862caaa373397b`;
  [Verify 47891520447](https://github.com/PeregrinAl/teza-web/actions/runs/47891520447)
  имеет status=completed, conclusion=success; зафиксированы 18 unit/14 e2e.
- HEAD backend `25d8d5b` и web `228a35a` отличаются от этих версий только
  AGENTS.md. Прикладной код совпадает с последними зафиксированными
  версиями деплоя. Доставка и реальные HTTPS/Novita-прогоны описаны
  в KNOW-02/03 и операционных заметках; это не новая проверка живого VPS.
- Статусы CI повторно сверены через GitHub API. Новые тестовые прогоны,
  обращения к платным моделям и изменения сервера в этом аудите не выполнялись.
  Тесты с Mockito/HTTP fixtures подтверждают кодовые сценарии, не смысловое
  качество любых будущих ответов LLM.

Итог по исходным FR: 2 реализованы полностью, 7 частично, 3 не реализованы.
Все 13 GAME-FR как игровые сценарии не реализованы. Это число строк,
а не процент готовности продукта.

## Исходные требования

### FR-01

**Частично.** [QuestionController][questions] создаёт, читает и изменяет
свои вопросы; [KnowledgeService.catalog/create][knowledge] и [realStore][adapter]
дают публичный поиск по названию и личные карты. [QuestionApiTest][question-tests]
и `emptyPublicMapAndLiteralSearchAndValidation` в [KnowledgeApiTest][knowledge-tests]
покрывают эти части. Тем и подвопросов в DTO/схеме/операциях нет.
Термин CRUD для вопросов неточен: удаления вопроса в контроллере тоже нет.

### FR-02

**Реализовано.** [KnowledgeService][knowledge] сохраняет личные карты
и ручные доводы; [AiJobService][jobs] добавляет AI-генерацию и извлечение
из подготовленного текста. [KnowledgeApp][ui] содержит все три способа ввода.
`generatedAndExtractedGraphsAppendAtomicallyWithProvenanceAndPrivateJobAccess`
в [AiIntegrationTest][ai-tests] подтверждает смешанные manual/ai/social
и extraction_method=ai. [KNOW-03](specs/007-novita-ai.md) фиксирует реальный
прогон Novita и сохранение результата. Это покрытие наполнения карты,
не судейства и не гарантии фактической истинности любого ответа.

### FR-03

**Частично.** [AiJobService][jobs] имеет bounded executor, очередь,
сохраняемые статусы и приватное чтение заданий; [KnowledgeApp][ui] запускает
и опрашивает их, включая восстановление статуса после reload.
Ручные данные сохраняются при ошибке. Но `applyProposal` проверяет исходную
версию карты; готовое предложение при параллельной правке не сохраняется
для последующего применения. Тест
`invalidResponseFailureAndConcurrentEditPreserveManualGraph` в [AiIntegrationTest][ai-tests]
явно ожидает failed в этом случае. Успешный CI не означает, что этот пробел
устранён. После перезапуска незавершённые задания также получают failed,
без автоматического платного повтора.

### FR-04

**Частично.** [ArgumentView/ArgumentChange][dtos] и [V3][v3] содержат
conclusion, premises, conditions, origin. [V4][v4] добавляет extraction_method
и метаданные задания. Отдельной сущности канонического Claim, её типа,
нормализованного контекста и точного диапазона исходного текста нет.
QuestionType относится к вопросу и не заменяет типизацию утверждений.
Базовые поля/происхождение покрыты [KnowledgeApiTest][knowledge-tests]
и [AiIntegrationTest][ai-tests].

### FR-05

**Частично.** [KnowledgeService][knowledge] реализует CRUD доводов
и направленные supports/rebuts/undercuts; [KnowledgeApiTest][knowledge-tests]
проверяет CRUD, версии, запрет межкартных связей и каскадное удаление.
Посылки — одна текстовая строка; нет отдельных посылок, поля основания
перехода и адресуемой атаки на конкретную посылку. В отношениях from_id/to_id
ссылаются на довод целиком, что видно в [DTO][dtos] и [V3][v3].

### FR-06

**Частично.** [ArgumentGraph][graph] рисует стрелки, поддерживает масштаб,
панорамирование, перенос, клавиатуру и сворачивание оснований отдельной
карточки. [KnowledgeService.graph][knowledge] агрегирует public-вклады;
[UI][ui] показывает похожие доводы и переходы к вопросам.
[Graph unit][graph-tests], [браузерные сценарии][web-tests] и
`aggregatesOnlyPublicContributionsOfDifferentOwners` подтверждают эти части.
Сворачивание всей ветви отсутствует: collapsed скрывает premises одного
узла. Ранее указанное отсутствие «общих канонических узлов» не следует
использовать как основание именно для FR-06: несколько отношений к одному
существующему узлу допустимы; отдельный канонический Claim относится к FR-04.

### FR-07

**Не реализовано.** В полном наборе контроллеров, [API-контракте][openapi]
и миграциях нет библиографического источника, ввода DOI/URL и связи
доказательства с тезисом. В [UI][ui] есть сообщение об отсутствии источников.
SourceDocument из CASE-01 — рабочий текст, не реализация этого требования.

### FR-08

**Не реализовано.** [Proposal][ai-dtos] возвращает только доводы и отношения;
в миграциях и API нет сущности аннотации, цели логической ошибки и её
статусов. В интерфейсе такой операции нет. Origin=ai или social —
происхождение довода, не аннотация ошибки. Автоматизированной приёмки
этой функции нет.

### FR-09

**Частично.** [SimilarityService][similarity] считает cosine по cached
embeddings, создаёт публичные similar_to между отдельными объектами,
возвращает model/score/type и исключает private, изменённые, удалённые
и несовместимые векторы. Это проверяет
`cachedPublicSimilarityExcludesPrivateChangedDeletedAndOtherModels`
в [AiIntegrationTest][ai-tests], реальный прогон описан в KNOW-03.
При этом [V4][v4]/[Similar DTO][ai-dtos] не фиксируют отдельную версию
методики сравнения: алгоритм и порог 0.8 заданы кодом. Model ID уже есть;
утверждать, что отсутствует любая информация о модели, было бы неверно.
Свободного запроса по тексту нет, но этот факт не подменяет критерий
прослеживаемости метода/версии в самом FR-09.

### FR-10

**Частично.** Реализованы private по умолчанию, переключение public/private,
проверка владельца, исключение закрытых вкладов и исходных текстов из
публичной проекции, фильтрация/инвалидация похожести. Это подтверждают
[KnowledgeApiTest][knowledge-tests], [AiIntegrationTest][ai-tests],
[SecurityConfiguration][security] и реальные проверки KNOW-02/03.
Но полный текст FR-10 также запрещает публикацию идентифицирующих сведений.
В [NovitaClient][novita] обезличивание задано промптом, в UI — подтверждением
подготовки материала. Серверная validate проверяет структуру/размеры,
а не семантическую обезличенность публикуемых формулировок. Ручной текст
тоже не проходит такую проверку. Поэтому прежнее «Реализовано» для всего
FR-10 понижено; реализованные границы доступа этим не опровергаются.

### FR-11

**Не реализовано.** В [API-контракте][openapi], контроллерах и [realStore][adapter]
нет пользовательского экспорта графа JSON/Markdown/SVG/PNG; кнопки экспорта
в приложении отсутствуют. OpenAPI-export в тесте безопасности экспортирует
описание API, не пользовательскую карту. Дамп БД тоже не покрывает FR-11.

### FR-12

**Реализовано в заявленной границе одной учётной записи.**
[SecurityConfiguration][security] разрешает anonymous GET публичной базы,
требует EDITOR для изменений и сохраняет CSRF. [KnowledgeService][knowledge]
проверяет владельца каждой команды. [SecurityIntegrationTest][security-tests]
проверяет сессию/CSRF/logout; [KnowledgeApiTest][knowledge-tests] — чужие
чтения/правки и публичную агрегацию. Рабочий вход/публичный просмотр
зафиксированы при доставке. Саморегистрация не реализована, но прежний
FR-12 прямо не требует её для первого запуска. Это не готовность PvP.

## Игровые требования

Общее основание отсутствия: [20 API paths и 24 DTO][openapi], все backend-
контроллеры и миграции V1–V4 описывают вопросы, карты, доводы, AI jobs,
похожесть и сессии. Нет модели/операций партии, хода, раунда или судейского
решения. [KnowledgeStore/realStore][adapter] и [основной UI][ui] тоже не
содержат игрового сценария. Score в Similar означает cosine-похожесть,
а не игровые очки. Ниже каждый GAME-FR оценён целиком, не по наличию
похожей заготовки.

### GAME-FR-01

**Не реализовано.** CreateMap создаёт карту вопроса, не партию со сторонами
и неизменяемым игровым тезисом. Данных партии нет.

### GAME-FR-02

**Не реализовано.** Нет выбора режима, m/n, игрового профиля судьи
и условий завершения. Формула гонки и часть правил ещё обсуждаются.

### GAME-FR-03

**Не реализовано.** Polling AI jobs существует для обработки карты;
он не задаёт очередь ходов, раунды и синхронизацию партии.

### GAME-FR-04

**Не реализовано.** [AiProvider][ai-provider] предлагает граф и embeddings;
судейского вызова, оценки логических ошибок и арбитражного решения нет.
Реальный AI-генератор не является готовым AI-судьёй.

### GAME-FR-05

**Не реализовано.** Нет гонки до m, счётчика n, активного аргумента,
смены игровых ролей, определения и сохранения победителя.

### GAME-FR-06

**Не реализовано.** Нет игровых оценок и правил их раскрытия.
Видимость public/private карты не заменяет видимость анализа партии.

### GAME-FR-07

**Не реализовано.** Нет профиля/персоны судьи или выбора его критериев.
Выбор серверной модели через окружение не является выбором судьи игроком.

### GAME-FR-08

**Не реализовано.** Сохраняется карта; не сохраняются последовательность
игровых ходов, решения, история счёта и отдельные переоценки партии.

### GAME-FR-09

**Не реализовано.** Нет экспорта партии; отсутствует и базовый FR-11.
Экспорт исходного API-контракта из CI к этой функции не относится.

### GAME-FR-10

**Не реализовано.** Нет приглашений друга, комнат/партий, общей очереди
и правил доставки/повтора сетевого хода. Проверки доступа разных владельцев
к картам не являются multiplayer-тестом.

### GAME-FR-11

**Не реализовано.** Редактор позволяет менять доводы и связи, но это
не игровые действия над активным аргументом и не игровая сцена.

### GAME-FR-12

**Не реализовано.** Приватность карты есть, сущности партии и политики
публикации её протокола нет. Согласие участников на публикацию ещё уточняется.

### GAME-FR-13

**Не реализовано как игровой сценарий.** [AiProvider][ai-provider],
[NovitaClient][novita] и [application.yml][config] дают серверные LLM_*
и один реальный Novita-адаптер для карт. Другие значения LLM_PROVIDER
не становятся автоматически поддержанными провайдерами. Нет раздельных
игровых ролей, выбора модели игроком, пользовательского BYOK и игрового
контроля стоимости. Существующая серверная конфигурация указана как основа,
но не выдаётся за выполненный GAME-FR-13.

## Ссылки на проверенный код

[questions]: https://github.com/PeregrinAl/teza-backend/blob/932805496c6a3f2b0fc431dea500a97f4d72f563/src/main/java/org/teza/backend/cases/QuestionController.java
[knowledge]: https://github.com/PeregrinAl/teza-backend/blob/932805496c6a3f2b0fc431dea500a97f4d72f563/src/main/java/org/teza/backend/knowledge/KnowledgeService.java
[dtos]: https://github.com/PeregrinAl/teza-backend/blob/932805496c6a3f2b0fc431dea500a97f4d72f563/src/main/java/org/teza/backend/knowledge/KnowledgeDtos.java
[jobs]: https://github.com/PeregrinAl/teza-backend/blob/932805496c6a3f2b0fc431dea500a97f4d72f563/src/main/java/org/teza/backend/knowledge/AiJobService.java
[similarity]: https://github.com/PeregrinAl/teza-backend/blob/932805496c6a3f2b0fc431dea500a97f4d72f563/src/main/java/org/teza/backend/knowledge/SimilarityService.java
[novita]: https://github.com/PeregrinAl/teza-backend/blob/932805496c6a3f2b0fc431dea500a97f4d72f563/src/main/java/org/teza/backend/knowledge/NovitaClient.java
[ai-dtos]: https://github.com/PeregrinAl/teza-backend/blob/932805496c6a3f2b0fc431dea500a97f4d72f563/src/main/java/org/teza/backend/knowledge/AiDtos.java
[ai-provider]: https://github.com/PeregrinAl/teza-backend/blob/932805496c6a3f2b0fc431dea500a97f4d72f563/src/main/java/org/teza/backend/knowledge/AiProvider.java
[config]: https://github.com/PeregrinAl/teza-backend/blob/932805496c6a3f2b0fc431dea500a97f4d72f563/src/main/resources/application.yml
[v3]: https://github.com/PeregrinAl/teza-backend/blob/932805496c6a3f2b0fc431dea500a97f4d72f563/src/main/resources/db/migration/V3__personal_knowledge_maps.sql
[v4]: https://github.com/PeregrinAl/teza-backend/blob/932805496c6a3f2b0fc431dea500a97f4d72f563/src/main/resources/db/migration/V4__novita_jobs_and_similarity.sql
[security]: https://github.com/PeregrinAl/teza-backend/blob/932805496c6a3f2b0fc431dea500a97f4d72f563/src/main/java/org/teza/backend/identity/SecurityConfiguration.java
[question-tests]: https://github.com/PeregrinAl/teza-backend/blob/932805496c6a3f2b0fc431dea500a97f4d72f563/src/test/java/org/teza/backend/cases/QuestionApiTest.java
[knowledge-tests]: https://github.com/PeregrinAl/teza-backend/blob/932805496c6a3f2b0fc431dea500a97f4d72f563/src/test/java/org/teza/backend/knowledge/KnowledgeApiTest.java
[ai-tests]: https://github.com/PeregrinAl/teza-backend/blob/932805496c6a3f2b0fc431dea500a97f4d72f563/src/test/java/org/teza/backend/knowledge/AiIntegrationTest.java
[security-tests]: https://github.com/PeregrinAl/teza-backend/blob/932805496c6a3f2b0fc431dea500a97f4d72f563/src/test/java/org/teza/backend/identity/SecurityIntegrationTest.java
[adapter]: https://github.com/PeregrinAl/teza-web/blob/9b2022ea4467eedc1b1c01c39c862caaa373397b/src/knowledgeApi.ts
[ui]: https://github.com/PeregrinAl/teza-web/blob/9b2022ea4467eedc1b1c01c39c862caaa373397b/src/KnowledgeApp.tsx
[graph]: https://github.com/PeregrinAl/teza-web/blob/9b2022ea4467eedc1b1c01c39c862caaa373397b/src/ArgumentGraph.tsx
[graph-tests]: https://github.com/PeregrinAl/teza-web/blob/9b2022ea4467eedc1b1c01c39c862caaa373397b/src/ArgumentGraph.test.tsx
[web-tests]: https://github.com/PeregrinAl/teza-web/blob/9b2022ea4467eedc1b1c01c39c862caaa373397b/tests/knowledge.spec.ts
[openapi]: https://github.com/PeregrinAl/teza-web/blob/9b2022ea4467eedc1b1c01c39c862caaa373397b/api/openapi.json
