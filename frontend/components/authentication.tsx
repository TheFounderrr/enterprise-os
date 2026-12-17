"use client";

import Link from "next/link";
import { useEffect, useRef, useState, type FormEvent, type ReactNode } from "react";
import {
  ArrowLeft, ArrowRight, ChartNoAxesColumnIncreasing, CircleAlert, CircleCheck, Clock3,
  CloudOff, Eye, EyeOff, Layers, Link2Off, LockKeyhole, Mail, Users,
} from "lucide-react";
import { api, ApiError } from "./data";
import { Button, FormField, IconButton, Input, Skeleton } from "./foundation";
import { demoMailNotice, useHostedDemo } from "./hosted-demo";
import { ThemeSwitch } from "./theme";
import "./authentication.css";

const screens = {
  login: ["Вход в аккаунт", "Продолжайте работу в Enterprise OS.", "Войти"],
  recover: ["Восстановление пароля", "Введите адрес электронной почты, указанный в вашем аккаунте.", "Отправить ссылку"],
  invite: ["Активация учётной записи", "Создайте пароль, чтобы принять приглашение в команду.", "Активировать"],
  reset: ["Новый пароль", "Придумайте новый пароль для входа в Enterprise OS.", "Сохранить пароль"],
} as const;

type Mode = keyof typeof screens;
type Feedback = { kind: "error" | "success"; text: string };
export type IdentityLink = { mode: "invite" | "reset"; token: string };

function AuthLayout({ children, mode = "login", loading }: {
  children: ReactNode; mode?: Mode; loading?: boolean;
}) {
  return <main className="login" data-mode={mode} data-loading={loading || undefined}>
    <div className="auth-brand"><span className="brand-mark" aria-hidden="true"/>Enterprise OS</div>
    <div className="auth-scene">
      <div className="auth-story">
        <span lang="en">Enterprise Platform</span>
        <p lang="en">One platform.<br/>Your entire <em>enterprise.</em></p>
        {mode === "login" ? <>
          <p>Управляйте людьми, проектами и процессами в едином рабочем пространстве.</p>
          <ul>
            <li><Users/>Команды и сотрудники</li>
            <li><Layers/>Проекты и задачи</li>
            <li><ChartNoAxesColumnIncreasing/>Аналитика и отчёты</li>
          </ul>
        </> : <p>{mode === "invite" ? "Присоединяйтесь к своей команде в Enterprise OS." :
          "Восстановите доступ к своему аккаунту и продолжайте работу."}</p>}
      </div>
    </div>
    <div className="auth-pane">
      {!loading && <ThemeSwitch className="auth-theme"/>}
      <div className="auth-content">{children}</div>
      {!loading && <Link prefetch={false} className="auth-home" href="/"><ArrowLeft size={16} aria-hidden/>На главную</Link>}
    </div>
  </main>;
}

export function AuthStatus({ retry }: { retry?: () => void }) {
  return <AuthLayout loading={!retry}>
    {retry ? <div className="auth-stack">
      <CloudOff className="auth-symbol" aria-hidden/>
      <h1>Сервер недоступен</h1>
      <p role="alert">Не удалось подключиться к рабочему пространству. Проверьте соединение и попробуйте ещё раз.</p>
      <Button size="lg" onClick={retry}>Повторить</Button>
    </div> : <div className="auth-stack" role="status">
      <h1>Проверяем сессию…</h1>
      <Skeleton/><Skeleton/><Skeleton/>
    </div>}
  </AuthLayout>;
}

function failure(status: number, mode: Mode) {
  if (status === 429) return "Слишком много попыток. Попробуйте позже.";
  if (status === 401 && mode === "login") return "Неверный email или пароль.";
  if (status === 403) return "Не удалось подтвердить запрос. Попробуйте ещё раз.";
  if (status === 422) return "Проверьте данные в форме.";
  if (mode === "recover") return "Сейчас не удалось отправить запрос. Попробуйте позже.";
  return "Не удалось связаться с сервером. Проверьте соединение и попробуйте ещё раз.";
}

export function Authentication({ expired, identity, clearToken, done }: {
  expired: boolean; identity?: IdentityLink; clearToken: () => void; done: () => void;
}) {
  const hostedDemo = useHostedDemo();
  const [mode, setMode] = useState<Mode>(identity?.mode ?? "login");
  const [invalid, setInvalid] = useState(false);
  const [visible, setVisible] = useState(false);
  const [pending, setPending] = useState(false);
  const [notice, setNotice] = useState<Feedback>();
  const [emailError, setEmailError] = useState("");
  const [passwordError, setPasswordError] = useState("");
  const [dismissed, setDismissed] = useState(false);
  const heading = useRef<HTMLHeadingElement>(null);
  const focusAfterChange = useRef(false);
  const newPassword = mode === "invite" || mode === "reset";
  const sent = mode === "recover" && notice?.kind === "success";
  const [title, description, submitLabel] = screens[mode];

  useEffect(() => {
    if (focusAfterChange.current) heading.current?.focus();
    focusAfterChange.current = false;
  }, [mode, invalid, sent]);

  function change(next: Mode, success?: string) {
    focusAfterChange.current = true;
    if (newPassword) clearToken();
    setMode(next);
    setInvalid(false);
    setVisible(false);
    setEmailError("");
    setPasswordError("");
    setDismissed(true);
    setNotice(success ? { kind: "success", text: success } : undefined);
  }

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (pending) return;
    const form = event.currentTarget;
    const address = form.querySelector<HTMLInputElement>('input[name="email"]');
    const secret = form.querySelector<HTMLInputElement>('input[name="password"]');
    const email = address?.value.trim();
    const password = secret?.value ?? "";
    setNotice(undefined);
    setDismissed(true);
    const badEmail = address && (!email || !address.validity.valid);
    const length = Array.from(password).length;
    const badPassword = secret && (!password || (newPassword && (length < 12 || length > 128)));
    setEmailError(badEmail ? "Введите корректный email." : "");
    setPasswordError(badPassword ? (newPassword ? "Введите от 12 до 128 символов." : "Введите пароль.") : "");
    if (badEmail || badPassword) {
      (badEmail ? address : secret)?.focus();
      return;
    }

    setPending(true);
    setVisible(false);
    try {
      if (mode === "login") {
        await api("/auth/login", "POST", { email, password });
        done();
      } else if (mode === "recover") {
        await api("/auth/recover", "POST", { email });
        change("recover", "Если аккаунт с этим адресом существует, вы получите ссылку для сброса пароля. Проверьте также папку «Спам».");
      } else {
        const invite = mode === "invite";
        await api(invite ? "/auth/invitations/accept" : "/auth/reset", "POST", { token: identity?.token, password });
        change("login", invite ? "Учётная запись активирована. Теперь можно войти." : "Пароль изменён. Войдите с новым паролем.");
      }
    } catch (error) {
      const status = error instanceof ApiError ? error.status : 0;
      if (newPassword && (status === 400 || status === 422)) {
        focusAfterChange.current = true;
        clearToken();
        setInvalid(true);
      } else {
        setNotice({ kind: "error", text: failure(status, mode) });
      }
    } finally {
      setPending(false);
    }
  }

  return <AuthLayout mode={mode}>
    <div className="auth-stack" key={invalid ? "invalid" : sent ? "sent" : mode}>
      {mode !== "login" && <Button variant="link" className="auth-back" disabled={pending} onClick={() => change("login")}>
        <ArrowLeft size={16} aria-hidden/>Назад ко входу
      </Button>}
      {invalid ? <>
        <Link2Off className="auth-symbol" aria-hidden/>
        <h1 ref={heading} tabIndex={-1}>{mode === "invite" ? "Приглашение недействительно" : "Ссылка недействительна"}</h1>
        <p role="alert">Возможно, срок действия ссылки истёк или она уже использована.
          {mode === "invite" && " Попросите администратора прислать новое приглашение."}</p>
        {mode === "reset" && <Button size="lg" onClick={() => change("recover")}>Запросить новую ссылку</Button>}
      </> : <>
        {mode === "invite" && <Users className="auth-symbol" aria-hidden/>}
        {sent && <Mail className="auth-symbol" aria-hidden/>}
        <div>
          <h1 ref={heading} tabIndex={-1}>{sent ? "Проверьте почту" : title}</h1>
          {!sent && <p>{description}</p>}
        </div>
        {expired && !dismissed && mode === "login" && <p className="auth-note" role="status"><Clock3/>Сессия завершена. Войдите снова.</p>}
        {notice && <p className="auth-note" data-kind={notice.kind} role={notice.kind === "error" ? "alert" : "status"}>
          {notice.kind === "error" ? <CircleAlert/> : <CircleCheck/>}{notice.text}
        </p>}
        {!sent && <form onSubmit={submit} noValidate method="post">
          {!newPassword && <div className="auth-field">
            <Mail aria-hidden/>
            <FormField label="Email" error={emailError}>
              <Input type="email" name="email" autoComplete={mode === "login" ? "username" : "email"}
                placeholder="Email" required readOnly={pending} onChange={() => setEmailError("")}/>
            </FormField>
          </div>}
          {mode !== "recover" && <div className="auth-field">
            <LockKeyhole aria-hidden/>
            <FormField label={newPassword ? "Новый пароль" : "Пароль"} error={passwordError}
              hint={newPassword ? "От 12 до 128 символов" : undefined}>
              <Input name="password" type={visible ? "text" : "password"} placeholder={newPassword ? "Новый пароль" : "Пароль"}
                autoComplete={newPassword ? "new-password" : "current-password"} required readOnly={pending}
                onChange={() => setPasswordError("")}/>
            </FormField>
            <IconButton variant="ghost" label={visible ? "Скрыть пароль" : "Показать пароль"}
              disabled={pending} onClick={() => setVisible(v => !v)}>{visible ? <EyeOff size={19}/> : <Eye size={19}/>}</IconButton>
          </div>}
          {mode === "login" && <Button className="auth-forgot" variant="link" disabled={pending} onClick={() => change("recover")}>Забыли пароль?</Button>}
          <Button type="submit" size="lg" loading={pending}>{pending ? "Подождите…" : submitLabel}
            {!pending && mode === "login" && <ArrowRight size={18} aria-hidden/>}
          </Button>
        </form>}
        {mode === "recover" && hostedDemo && <p className="auth-note">{demoMailNotice}</p>}
        {mode === "login" && <p className="auth-help">Нет аккаунта? Обратитесь к администратору.</p>}
      </>}
    </div>
  </AuthLayout>;
}
