import { useId, useLayoutEffect, useRef, useState } from "react";
import { useRouter } from "next/navigation";
import { CornerDownLeft, Search } from "lucide-react";
import { Input } from "../foundation";
import { Dialog } from "../library/overlays";
import type { Destination } from "./navigation";

export function NavigationSearch({ items, close }: { items: Destination[]; close: () => void }) {
  const router = useRouter();
  const list = useId();
  const input = useRef<HTMLInputElement>(null);
  const [query, setQuery] = useState("");
  const [index, setIndex] = useState(0);
  const needle = query.trim().toLocaleLowerCase("ru");
  const matches = items.filter(item => item.label.toLocaleLowerCase("ru").includes(needle));
  const active = matches[index] ? list + "-" + index : undefined;

  useLayoutEffect(() => { input.current?.focus(); }, []);
  useLayoutEffect(() => {
    if (active) document.getElementById(active)?.scrollIntoView({ block: "nearest" });
  }, [active, query]);

  function go(item: Destination) {
    close();
    router.push(item.href);
  }

  return <Dialog className="shell-palette" title="Переход к разделу" onDismiss={close}>
    <div className="shell-query">
      <Search size={18} aria-hidden/>
      <Input ref={input} role="combobox" aria-label="Поиск разделов" placeholder="Найти раздел…"
        autoComplete="off" aria-autocomplete="list" aria-controls={list} aria-expanded="true"
        aria-activedescendant={active} value={query}
        onChange={event => { setQuery(event.target.value); setIndex(0); }}
        onKeyDown={event => {
          if (event.nativeEvent.isComposing || !matches.length) return;
          switch (event.key) {
            case "ArrowDown": setIndex((index + 1) % matches.length); break;
            case "ArrowUp": setIndex((index + matches.length - 1) % matches.length); break;
            case "Enter": go(matches[index]); break;
            default: return;
          }
          event.preventDefault();
        }}/>
    </div>
    <div role="listbox" id={list} aria-label="Доступные разделы">
      {matches.map(({ icon: Icon, href, label, group }, i) =>
        <div role="option" key={href} id={list + "-" + i} aria-selected={index === i}
          onMouseDown={event => event.preventDefault()} onClick={() => go(matches[i])}>
          <Icon size={17} aria-hidden/>{label}<small>{group}</small>
          {i === index && <CornerDownLeft size={15} aria-hidden/>}
        </div>)}
    </div>
    {!matches.length && <div role="status">Раздел не найден. Проверьте название.</div>}
    <footer><span><kbd>↑</kbd> <kbd>↓</kbd> Выбор</span><span><kbd>Enter</kbd> Перейти</span><span><kbd>Esc</kbd> Закрыть</span></footer>
  </Dialog>;
}
