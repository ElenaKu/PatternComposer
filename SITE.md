# Seamly (seamly.cc): простой PatternComposer на Cloudflare

Поиск и ИИ: в web/ лежат robots.txt (пускает поисковики и ИИ-ботов), sitemap.xml, llms.txt, about.html
(описание и FAQ), og.png (картинка для ссылок), favicon.svg; в index.html мета-теги и JSON-LD.
При изменении страниц обновляйте lastmod в sitemap.xml.

Счётчик: https://seamly.cc/api/stats — открытия страницы и скачивания PNG/SVG по дням (анонимно,
только числа, хранятся в Workers KV `STATS`). Код в `worker/index.js`, настройки в `wrangler.jsonc`.
Чтобы страница была только для вас, добавьте в Worker → Settings → Variables and Secrets секрет
`STATS_KEY`, тогда адрес будет https://seamly.cc/api/stats?key=<ваш секрет>.

`web/index.html` — простая версия программы в одной странице. Посетитель загружает свои PNG или SVG
мотивы в слои (до 4 слоёв, в каждом до 2 мотивов, ⇄ меняет их местами; у слоя своя раскладка, размер и повторы), выбирает одну из 13 раскладок (Grid, Half drop, Brick, Mirror,
Diagonal, Columns, Diamond, Scatter, Toss,
Turn, Two-way, Stripes, Panels; кнопка Shape добавляет геометрические фигуры и полосы), меняет размер, число повторов и фон и скачивает бесшовный тайл: PNG 2000/4000/6000 px
или SVG (SVG-мотивы остаются векторными). Всё считается в браузере посетителя, сервер не нужен,
мотивы никуда не загружаются. Поэтому сайт бесплатно раздаёт Cloudflare Pages.

Дизайн сделан по мокапу Елены (22 декабря): цветы и четыре картинки на стартовом экране лежат в `web/art/`
(вырезаны из мокапа и увеличены). Нажатие на картинку загружает её мотивы как пример. Раскладки Turn, Two-way,
Stripes и Panels открываются кнопкой More. Есть Undo и Redo (Ctrl+Z, Ctrl+Y). Скачивание в кнопке Download.

Удаление фона: ровный фон у PNG/JPG убирается сам, для любого другого (картинки из ChatGPT, Gemini, фото)
есть кнопка **Remove background**. Модель IS-Net работает в браузере посетителя (`web/cutout/v1/`, около 60 МБ,
скачивается один раз при первом нажатии). Модель разрезана на две части, потому что Cloudflare принимает файлы
до 25 МиБ. Файл `web/_headers` включает несколько ядер процессора; из-за него страницы не могут
загружать файлы с чужих сайтов. При смене модели положите её в новую папку (`v2`): старая хранится в кэше год.

Выложить на Cloudflare (один раз, около 5 минут):

1. Зайдите на https://dash.cloudflare.com (или зарегистрируйтесь, это бесплатно).
2. Слева **Workers & Pages** → **Create application** → вкладка **Pages** →
   **Import an existing Git repository** (Connect to Git).
3. Подключите GitHub и выберите репозиторий **ElenaKu/PatternComposer**.
4. Настройки сборки:
   - Production branch: **main**
   - Framework preset: **None**
   - Build command: оставить пустым
   - Build output directory: **web**
5. **Save and Deploy**. Через минуту сайт откроется по адресу `https://<имя проекта>.pages.dev`.
   Свой домен можно добавить во вкладке **Custom domains**.

Дальше Cloudflare сам обновляет сайт после каждого изменения в main.

Проверить у себя: откройте `web\index.html` двойным щелчком в браузере.

# PatternComposer 2 как сайт

На сайте каждый посетитель загружает свои мотивы (SVG или PNG) кнопкой «+ Upload motifs»
или перетаскивает файлы на страницу. Всё, что он сохраняет, приходит к нему как
скачанный файл, а папки приходят ZIP-архивом. У каждого посетителя свои мотивы и
результаты. Они удаляются через 3 часа после его последнего действия.

Запуск у себя для проверки:

    python PatternComposer2.py --site

Потом откройте http://127.0.0.1:7860/

## Выложить на Hugging Face Spaces (бесплатно, около 15 минут)

1. Зарегистрируйтесь на https://huggingface.co (Sign Up) и подтвердите почту.
2. Откройте https://huggingface.co/new-space и заполните форму:
   - Space name: например `pattern-composer`;
   - License: любая, можно оставить пустой;
   - Select the Space SDK: **Docker**, шаблон **Blank**;
   - Space hardware: **CPU basic, Free** (2 CPU, 16 GB);
   - видимость **Public** (сайт для всех) или **Private** (только для вас).

   Нажмите **Create Space**.
3. В Space откройте вкладку **Files**, затем **Add file → Upload files**. Перетащите из
   `d:\PatternComposer` (сначала выполните `git pull origin main`):
   - `site\Dockerfile`
   - `site\requirements.txt`
   - `PatternComposer2.py`
   - папку `pc2` целиком (это сама программа)

   Всё должно лежать рядом в корне Space, `pc2` папкой. Файл README.md, который Hugging Face создал
   сам, не трогайте. Нажмите **Commit changes to main**.
4. Hugging Face соберёт сайт за 5–10 минут: над Files идёт статус *Building*. Когда он
   сменится на *Running*, сайт готов. Адрес сайта:
   `https://<ваше имя>-pattern-composer.hf.space`. Ссылку можно найти и через
   меню **⋮ → Embed this Space**.
5. Чтобы обновить сайт после изменений в программе, снова загрузите `PatternComposer2.py`
   и папку `pc2` через **Add file → Upload files**. Сайт пересоберётся сам.

Что нужно знать:

- Бесплатный Space засыпает, если на сайт никто не заходил 48 часов. Первый посетитель
  после этого ждёт около минуты, пока сайт проснётся.
- Compose считается по очереди, один посетитель за другим. Dense занимает 10–15 секунд,
  поэтому, когда на сайте сразу несколько человек, остальные ждут своей очереди.
  Посетителей одновременно не больше 20.
- Входа по паролю пока нет. Если сайт должен быть только для вас, выберите Private
  на шаге 2.
- Если сборка упала (статус *Build error*), пришлите текст из вкладки **Logs**.

## Страница на GitHub

В папке `docs` лежит страница проекта, а в `.devcontainer` настройка для GitHub Codespaces.

Включить страницу (один раз): на GitHub откройте репозиторий → **Settings → Pages**, в
**Source** выберите **Deploy from a branch**, ветку **main** и папку **/docs**, нажмите **Save**.
Через минуту страница откроется по адресу https://elenaku.github.io/PatternComposer/

Кнопка «Open the app in GitHub Codespaces» на этой странице запускает программу в
бесплатном Codespace самого посетителя (нужен аккаунт GitHub). Сама страница GitHub Pages
программу не запускает: GitHub Pages умеет показывать только готовые страницы, без Python.
