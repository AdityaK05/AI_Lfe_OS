"use client";

import type { ModelInfo } from "@/lib/api";

interface ModelSelectorProps {
  models: ModelInfo[] | undefined;
  value: string;
  onSelect: (model: string) => void;
  disabled?: boolean;
}

export default function ModelSelector({ models, value, onSelect, disabled }: ModelSelectorProps) {
  const providers = [...new Set(models?.map((model) => model.provider))];

  return (
    <select
      aria-label="Model"
      className="field w-full max-w-full text-ellipsis"
      value={value}
      onChange={(event) => onSelect(event.target.value)}
      disabled={disabled || !models?.length}
    >
      {!models?.some((model) => model.id === value) && <option value={value}>{value}</option>}
      {providers.map((provider) => (
        <optgroup key={provider} label={provider}>
          {models
            ?.filter((model) => model.provider === provider)
            .map((model) => (
              <option key={model.id} value={model.id} disabled={!model.available}>
                {model.model_id}
                {model.available ? "" : " (unavailable)"}
              </option>
            ))}
        </optgroup>
      ))}
    </select>
  );
}
