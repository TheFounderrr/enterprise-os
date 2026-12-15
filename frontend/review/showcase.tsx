import { useEffect, useRef, useState } from "react";
import { ArrowUpRight, Check, CircleAlert, Copy, Plus, Search } from "lucide-react";
import { Badge, Button, Card, FormField, IconButton, Input, Skeleton } from "../components/foundation";

const colors = [
  ["background","Фон"], ["surface","Панель"], ["border-control","Контур"],
  ["foreground","Текст"], ["brand","Бренд"], ["primary","Действие"],
  ["success","Успех"], ["warning","Внимание"], ["error","Ошибка"], ["info","Сведения"],
];

function Palette() {
  const ref = useRef<HTMLDivElement>(null);
  const [values, setValues] = useState<string[]>([]);
  useEffect(() => {
    function update() {
      setValues(Array.from(ref.current!.querySelectorAll("i"), swatch => {
        const rgb = getComputedStyle(swatch).backgroundColor.match(/\d+/g) ?? [];
        return "#" + rgb.slice(0, 3).map(x => Number(x).toString(16).padStart(2, "0")).join("").toUpperCase();
      }));
    }
    update();
    const observer = new MutationObserver(update);
    observer.observe(document.documentElement, {attributeFilter: ["data-theme"]});
    return () => observer.disconnect();
  }, []);
  return <div className="colors" ref={ref}>
    {colors.map(([key, name], index) => <div key={key}>
      <i style={{background: `var(--${key})`}}/><b>{name}</b><small>{values[index]}</small>
    </div>)}
  </div>;
}

export function Foundation() {
  return <section id="foundation">
      <h2>Визуальная система</h2>
      <p>Цвет, типографика и состояния компонентов · v0.6.1</p>
      <Palette/>
      <div className="grid">
        <Card>
          <h2>Типографика</h2>
          <div className="type"><span>Обзор команды</span><small>28 / 36</small></div>
          <div className="type"><span>Жұмыс кестесі</span><small>20 / 28</small></div>
          <div className="type"><span>Ә Ғ Қ Ң Ө Ұ Ү Һ І · Ё ё №</span><small>16 / 24</small></div>
          <div className="type"><span>Согласование отпусков</span><small>14 / 20</small></div>
        </Card>
        <Card>
          <h2>Действия</h2>
          <div className="row"><Button><Plus size={16}/>Создать</Button><Button variant="secondary">Сохранить</Button>
            <Button variant="outline">Отмена</Button><IconButton label="Копировать"><Copy size={16}/></IconButton></div>
          <div className="row"><Button variant="destructive">Удалить</Button><Button variant="ghost">Назад</Button>
            <Button variant="link">Открыть <ArrowUpRight size={14}/></Button><IconButton label="Поиск"><Search size={16}/></IconButton></div>
          <div className="row"><Button loading>Сохранение</Button><Button disabled>Недоступно</Button></div>
        </Card>
        <Card>
          <h2>Поля ввода</h2>
          <FormField label="Подразделение" hint="Укажите полное название">
            <Input defaultValue="Проектная группа" required/>
          </FormField>
          <FormField label="Рабочая почта" error="Укажите адрес с доменом">
            <Input type="email" defaultValue="office@"/>
          </FormField>
        </Card>
        <Card>
          <h2>Статусы</h2>
          <div className="row">
            <Badge tone="success"><Check size={13}/>Одобрено</Badge><Badge tone="warning">На проверке</Badge>
            <Badge tone="error"><CircleAlert size={13}/>Просрочено</Badge>
            <Badge tone="info">В работе</Badge><Badge tone="accent">Отпуск</Badge><Badge>Черновик</Badge>
          </div>
          <h2>Загрузка</h2>
          <div className="row"><Skeleton shape="avatar"/><div className="lines"><Skeleton label="Загрузка профиля"/><Skeleton/></div></div>
        </Card>
      </div>
    </section>;
}
