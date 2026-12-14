import styles from "./Switch.module.css";

interface Props {
  checked: boolean;
  onChange: () => void;
  label: string;
}

export function Switch({ checked, onChange, label }: Props) {
  return (
    <button type="button" role="switch" aria-checked={checked} onClick={onChange} className={styles.switch}>
      <span>{label}</span>
      <span className={`${styles.track} ${checked ? styles.on : ""}`}>
        <span className={styles.knob} />
      </span>
      <span className={styles.state}>{checked ? "On" : "Off"}</span>
    </button>
  );
}
