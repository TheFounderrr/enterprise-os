# Enterprise OS · Компоненты

Публичные экспорты находятся в [index.ts](index.ts). Импортируйте компоненты в клиентский экран.
Корневой layout уже подключает токены, стили базовых компонентов и `shared.css`.
Если экран использует дополнительные элементы, подключите `controls.css` в его layout или точке входа.
Стили не требуют отдельных сборок для тем. Пример композиции доступен в [локальной витрине](../../review/preview.tsx).

```tsx
"use client";

import "@/components/library/controls.css";
import { FormField, Select, Textarea } from "@/components/library";

export function RequestFields() {
  return <>
    <FormField label="Тип" hint="Укажите основание">
      <Select name="kind"><option value="ANNUAL">Ежегодный отпуск</option></Select>
    </FormField>
    <FormField label="Комментарий"><Textarea name="comment" maxLength={240}/></FormField>
  </>;
}
```

## Как выбирать компоненты

| Область | Экспорты |
|---|---|
| Основа | Button, IconButton, Input, FormField, Card, Badge, Skeleton |
| Формы | Textarea, Select, Checkbox, RadioGroup, Switch, SearchInput, DatePicker, DateRangePicker |
| Окна и подсказки | Dialog, ConfirmationDialog, Drawer, DropdownMenu, Popover, Tooltip |
| Навигация | Tabs, Breadcrumbs, Pagination |
| Данные | DataTable, Avatar, StatusBadge, MetricCard |
| Обратная связь | Toast, Alert, EmptyState, ErrorState, LoadingState |
| Компоновка | PageHeader, SectionHeader, FilterBar |

- Передавайте один контрол в FormField. Используйте видимую подпись или доступное имя для поиска и фильтров.
  У RadioGroup должно быть уникальное имя в пределах формы. Для DateRangePicker задайте разные startName и endName при нескольких периодах.
  Значения дат остаются строками YYYY-MM-DD. Сервер проверяет календарные и бизнес-ограничения.
- Монтируйте Dialog, Drawer и ConfirmationDialog условно. В onDismiss снимайте компонент.
  Нативный showModal управляет фокусом и инертностью фона. При подтверждении начальный фокус получает отмена.
  Обычное подтверждение использует primary. Передавайте destructive только для необратимых действий.
  Когда вызывающий элемент исчезает или становится недоступен, экран должен выбрать следующую точку фокуса.
- DropdownMenu предназначен для плоского списка команд с различными подписями.
  Popover содержит произвольную интерактивную панель. Tooltip содержит только пояснение к кнопке помощи.
  При отсутствии Popover API компоненты используют позиционированный слой, который закрывается по Escape.
  В этом режиме учитывайте обрезку содержимого и порядок наложения родительских контейнеров.
- В Tabs используйте стабильные уникальные id и хотя бы одну доступную вкладку.
  Неактивные панели размонтируются. Поднимайте состояние формы выше Tabs, если его нужно сохранить.
- Toast держите смонтированным и меняйте содержимое. Передайте null, чтобы скрыть сообщение.
  Кнопка закрытия даёт пользователю время прочитать текст. Для ошибки внутри формы используйте FormField или Alert.
- Дублирующий имя аватар помечайте decorative. Всегда передавайте текст статуса в StatusBadge.

## Таблица и серверные данные

```tsx
import { DataTable, type Column } from "@/components/library";

type Person = { id: number; name: string };
const columns: Column<Person>[] = [
  { key: "name", heading: "Сотрудник", cell: row => row.name },
];

function DirectoryPage({ page, after, setAfter }: {
  page: { items: Person[]; next_cursor: number | null };
  after?: number;
  setAfter: (cursor?: number) => void;
}) {
  return <DataTable label="Справочник" columns={columns} rows={page.items} rowKey={row => row.id}
    pagination={{
      label: "Страницы справочника",
      onFirst: after ? () => setAfter() : undefined,
      onNext: page.next_cursor ? () => setAfter(page.next_cursor ?? undefined) : undefined,
    }}/>;
}
```

DataTable выводит переданные строки в полученном порядке. Сетевые запросы, фильтры, курсоры, права и состояние выбора принадлежат экрану.
Включайте sortable и onSort только при наличии серверного контракта сортировки. При смене фильтра или порядка сбрасывайте курсор и выделение.
Не показывайте старые данные во время смены контекста. Передайте loading или безопасный текст error.
В actions передавайте только разрешённые действия конкретной строки. Выделение через selection не выполняет массовых операций.

## Проверки

[Инструкции по локальной сборке и тестированию](../../review/README.md).


В контейнере шириной до 44 rem строка таблицы показывает основное поле, выбор и действия сверху.
Остальные значения расположены ниже с подписями колонок. Размещайте идентификатор записи в первой колонке.
Для длинного списка действий используйте DropdownMenu. Данные строк и элементы управления не дублируются.
