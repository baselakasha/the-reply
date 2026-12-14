import { Switch } from "../atoms/Switch";

/** Gentle edition: keeps grim stories (death, violence, abuse) out of the picks. */
export function GentleSwitch({ checked, onChange }: { checked: boolean; onChange: () => void }) {
  return <Switch label="Gentle edition" checked={checked} onChange={onChange} />;
}
