# Сайт, где посетители скачивают тайлы

Страница `docs/index.html`: сетка тайлов, клик открывает тайл в повторе (ползунок меняет масштаб)
и кнопки PNG / SVG / EPS для скачивания. Сервер не нужен: сайт бесплатно раздаёт GitHub Pages.
Прежняя страница программы теперь `docs/app.html`.

Включить один раз: на GitHub репозиторий → **Settings → Pages** → **Deploy from a branch**,
ветка **main**, папка **/docs** → **Save**. Адрес: https://elenaku.github.io/PatternComposer/

Добавить тайлы (файлы с одним именем, например pattern_001.png + pattern_001.svg, станут одной карточкой):

    cd d:\PatternComposer
    git pull origin main
    python publish_tiles.py "D:\PatternComposer\composed_patterns" --push

Можно перечислить отдельные файлы вместо папки. `--push` сам делает commit и push, сайт
обновится через 1–2 минуты. Убрать тайл: удалите его файлы из `docs\tiles` и запустите
`python publish_tiles.py --push`. Файл больше 95 MB GitHub не примет, скрипт его пропустит.
Репозиторий публичный, поэтому всё в `docs\tiles` видно всем.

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
