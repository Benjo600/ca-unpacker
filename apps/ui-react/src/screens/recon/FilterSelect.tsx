/**
 * The one adapter between the screen and whatever renders a select.
 *
 * Today that is a plain native `<select>`: it is keyboard- and
 * screen-reader-complete for free, it needs no popover, no focus trap and no
 * dependency, and it survives `file://`. When the app adopts Base UI's Select
 * (shadcn/ui), this file is the only thing that changes — the screen passes
 * `value`, `options`, `onChange` and a label, which is the same contract a
 * richer listbox takes.
 *
 * The applied state is deliberately visible in three places, because the legacy
 * filter bar's defect was that a CA could not tell what was applied:
 *   1. the field's label gains an accent mark and the control an accent edge;
 *   2. the chosen value is the control's own text;
 *   3. the screen repeats every applied filter as a removable chip.
 */

export interface SelectOption {
  value: string;
  label: string;
  /** Shown but not selectable, e.g. a period with no documents. */
  disabled?: boolean;
}

export interface FilterSelectProps {
  id: string;
  /** Visible, associated `<label>` text. Also the control's accessible name. */
  label: string;
  value: string;
  options: readonly SelectOption[];
  onChange: (value: string) => void;
  disabled?: boolean;
  /** Extra line under the control; used for "no documents in this period". */
  note?: string;
}

export function FilterSelect({
  id,
  label,
  value,
  options,
  onChange,
  disabled = false,
  note,
}: FilterSelectProps) {
  const applied = value !== "";
  const noteId = note ? `${id}-note` : undefined;

  return (
    <div className="cu-field" data-applied={applied || undefined} data-disabled={disabled || undefined}>
      <label className="cu-field__label" htmlFor={id}>
        <span className="cu-field__mark" aria-hidden="true" />
        {label}
      </label>
      <select
        id={id}
        className="cu-select"
        value={value}
        disabled={disabled}
        aria-describedby={noteId}
        onChange={(event) => onChange(event.target.value)}
      >
        {options.map((option) => (
          <option key={option.value} value={option.value} disabled={option.disabled}>
            {option.label}
          </option>
        ))}
      </select>
      {note && (
        <p className="cu-field__note" id={noteId}>
          {note}
        </p>
      )}
    </div>
  );
}
