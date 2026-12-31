import { useId } from "react";

export function Range({
  label,
  value,
  shown,
  limits,
  step,
  onChange,
}: {
  label: string;
  value: number;
  shown: string;
  limits: { min: number; max: number };
  step: number;
  onChange: (value: number) => void;
}) {
  const id = useId();
  return (
    <div className="setting">
      <label htmlFor={id}>
        {label} <span className="meta">{shown}</span>
      </label>
      <input
        id={id}
        type="range"
        {...limits}
        step={step}
        value={value}
        aria-valuetext={shown}
        onChange={(event) => onChange(event.target.valueAsNumber)}
      />
    </div>
  );
}
