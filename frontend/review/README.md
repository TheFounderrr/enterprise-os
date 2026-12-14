# Enterprise OS · Visual Foundation

В корне репозитория выполните `node frontend/review/build.mjs` с установленными зависимостями frontend.
Откройте `frontend/.local/foundation.html` в браузере. Кнопка в шапке переключает палитры.
Для запуска со светлой темой добавьте к адресу файла `#light`.

Витрина использует статическую разметку компонентов из `components/foundation.tsx` и стили из
`app/foundation/`. Она работает без сервера, сети и авторизации. Формы и кнопки действий показывают
состояния компонентов. Они не отправляют данные. После изменения компонентов соберите файл заново.
Утверждённый знак [Register](../public/register.svg) используется в форме входа, навигации и favicon.
Два других варианта из `marks/` доступны только в локальной витрине.

## Шрифт

Geist Sans Variable 100–900 из пакета `geist@1.10.0`, файл `dist/fonts/geist-sans/Geist-Variable.woff2`.
SHA-256 оригинала — `67bf41ef6cef0fc7d3e1e5abe1e04e1e1d4ba0792ae2da13658b72c1b6b7c2ef`.
Лицензия SIL OFL 1.1 находится в [Geist-LICENSE.txt](../public/Geist-LICENSE.txt) и включена в витрину.
