"use client";

import { ArrowDown, ArrowUp, ArrowUpDown } from "lucide-react";
import { useRef, type ReactNode } from "react";
import { Checkbox } from "./forms";
import { EmptyState, ErrorState, LoadingState } from "./feedback";
import { Pagination, type PaginationProps } from "./navigation";

export type Column<Row, Key extends string = string> = {
  key: Key;
  heading: string;
  cell: (row: Row) => ReactNode;
  sortable?: boolean;
  numeric?: boolean;
};
export type Sort<Key extends string> = { key: Key; direction: "ascending" | "descending" };

export type DataTableProps<Row, Key extends string = string> = {
  label: string;
  columns: readonly Column<Row, Key>[];
  rows: readonly Row[];
  rowKey: (row: Row) => string | number;
  actions?: (row: Row) => ReactNode;
  selection?: {
    isSelected: (row: Row) => boolean;
    label: (row: Row) => string;
    onChange: (row: Row, selected: boolean) => void;
    disabled?: (row: Row) => boolean;
  };
  sort?: Sort<Key>;
  onSort?: (next: Sort<Key>) => void;
  pagination?: PaginationProps;
  loading?: boolean;
  empty?: ReactNode;
  error?: string;
  onRetry?: () => void;
};

// The caller supplies exactly one authorized page, in server order.
export function DataTable<Row, Key extends string = string>({
  label, rows, columns, rowKey, actions, selection, sort, onSort, pagination, loading, empty, error, onRetry,
}: DataTableProps<Row, Key>) {
  const region = useRef<HTMLDivElement>(null);
  const span = columns.length + Number(!!selection) + Number(!!actions);
  function retry() {
    region.current?.focus();
    onRetry?.();
  }
  let state: ReactNode = null;
  if (loading) state = <LoadingState/>;
  else if (error) state = <ErrorState onRetry={onRetry && retry}>{error}</ErrorState>;
  else if (!rows.length) state = <EmptyState>{empty}</EmptyState>;
  return <div className="eos-data">
    <div ref={region} className="eos-scroll" role="region" aria-label={label} tabIndex={0}>
      <table aria-label={label} aria-busy={loading || undefined}>
        <thead>
          <tr>
            {selection && <th scope="col">Выбор</th>}
            {columns.map(column => {
              const direction = sort?.key === column.key ? sort.direction : undefined;
              const Icon = !direction ? ArrowUpDown : direction === "ascending" ? ArrowUp : ArrowDown;
              return <th key={column.key} scope="col" aria-sort={direction} data-number={column.numeric}
                data-sortable={column.sortable && onSort ? true : undefined}>
                {column.sortable && onSort ?
                  <button type="button" disabled={loading} onClick={() => onSort({
                    key: column.key, direction: direction === "ascending" ? "descending" : "ascending",
                  })}>{column.heading}<Icon size={14} aria-hidden/></button> : column.heading}
              </th>;
            })}
            {actions && <th scope="col">Действия</th>}
          </tr>
        </thead>
        <tbody>
          {state ? <tr><td colSpan={span}>{state}</td></tr> : rows.map(row => {
            const checked = selection?.isSelected(row);
            return <tr key={rowKey(row)} className="eos-record" data-selected={checked}>
              {selection && <td className="eos-select-cell"><Checkbox label={<span className="eos-sr">{selection.label(row)}</span>} checked={checked}
                disabled={selection.disabled?.(row)}
                onChange={event => selection.onChange(row, event.currentTarget.checked)}/></td>}
              {columns.map((column, index) => <td key={column.key} data-number={column.numeric}
                className={index === 0 ? "eos-primary-cell" : "eos-detail-cell"}>
                {index > 0 && <span className="eos-cell-label" aria-hidden>{column.heading}</span>}
                <div className="eos-cell-value">{column.cell(row)}</div>
              </td>)}
              {actions && <td className="eos-action-cell">{actions(row)}</td>}
            </tr>;
          })}
        </tbody>
      </table>
    </div>
    {pagination && <Pagination {...pagination} busy={loading || !!error || pagination.busy}/>}
  </div>;
}
