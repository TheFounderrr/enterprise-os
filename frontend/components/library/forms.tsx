"use client";

import { useId, useRef, useEffect, type ComponentPropsWithRef, type ReactNode } from "react";
import { Search } from "lucide-react";
import { FormField, Input } from "../foundation";

export function Textarea({ className = "", ...props }: ComponentPropsWithRef<"textarea">) {
  return <textarea rows={4} {...props} className={`eos-input eos-textarea ${className}`} />;
}

export function Select({ className = "", ...props }: ComponentPropsWithRef<"select">) {
  return <select {...props} className={`eos-input eos-select ${className}`} />;
}

type InputProps = Omit<ComponentPropsWithRef<"input">, "type">;
type ChoiceProps = Omit<InputProps, "role"> & { label: NonNullable<ReactNode> };

function Choice({ label, className = "", toggle, ...props }: ChoiceProps & { toggle?: boolean }) {
  return <label className="eos-choice">
    <input {...props} type="checkbox" role={toggle ? "switch" : undefined}
      className={`${toggle ? "eos-switch" : "eos-check"} ${className}`} />
    {label}
  </label>;
}

export function Checkbox(props: ChoiceProps) {
  return <Choice {...props} />;
}

export function Switch(props: ChoiceProps) {
  return <Choice {...props} toggle />;
}

export function RadioGroup({ label, name, options, value, onChange, disabled, required, error }: {
  label: string;
  name: string;
  options: readonly { value: string; label: string; disabled?: boolean }[];
  value: string;
  onChange: (value: string) => void;
  disabled?: boolean;
  required?: boolean;
  error?: string;
}) {
  const id = useId();
  return <fieldset className="eos-group" disabled={disabled} aria-describedby={error ? id : undefined}>
    <legend>{label}</legend>
    <div className="eos-actions">
      {options.map(item => <label key={item.value} className="eos-choice">
        <input className="eos-check" type="radio" name={name} value={item.value} disabled={item.disabled}
          required={required} checked={value === item.value} onChange={() => onChange(item.value)} />
        {item.label}
      </label>)}
    </div>
    {error && <small id={id} role="alert">{error}</small>}
  </fieldset>;
}

export function SearchInput(props: InputProps) {
  return <div className="eos-search">
    <Search size={16} aria-hidden />
    <Input {...props} type="search" />
  </div>;
}

type DateProps = Omit<InputProps, "min" | "max" | "value" | "defaultValue"> & {
  min?: string; max?: string; value?: string; defaultValue?: string;
};

export function DatePicker(props: DateProps) {
  return <Input {...props} type="date" />;
}

export type DateRange = { start: string; end: string };

export function DateRangePicker({ label, value, onChange, disabled, min, max, required, error,
  startName = "start", endName = "end" }: {
  label: string;
  value: DateRange;
  onChange: (range: DateRange) => void;
  disabled?: boolean;
  required?: boolean;
  min?: string;
  max?: string;
  startName?: string;
  endName?: string;
  error?: string;
}) {
  // Calendar dates stay in the browser's YYYY-MM-DD format without timezone conversions.
  const end = useRef<HTMLInputElement>(null);
  const invalid = value.start && value.end && value.start > value.end;
  const message = error || (invalid ? "Окончание раньше начала" : undefined);
  useEffect(() => {
    end.current?.setCustomValidity(message ?? "");
  }, [message]);
  return <fieldset className="eos-group" disabled={disabled}>
    <legend>{label}</legend>
    <div className="eos-range">
      <FormField label="Начало">
        <DatePicker name={startName} required={required} value={value.start} min={min} max={max}
          onChange={event => onChange({ ...value, start: event.currentTarget.value })} />
      </FormField>
      <FormField label="Окончание" error={message}>
        <DatePicker ref={end} name={endName} required={required} value={value.end} max={max}
          min={value.start && (!min || value.start > min) ? value.start : min}
          onChange={event => onChange({ ...value, end: event.currentTarget.value })} />
      </FormField>
    </div>
  </fieldset>;
}
