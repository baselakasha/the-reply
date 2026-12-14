import type { ButtonHTMLAttributes } from "react";
import styles from "./Chip.module.css";

export function Chip({ type = "button", ...rest }: ButtonHTMLAttributes<HTMLButtonElement>) {
  return <button type={type} className={styles.chip} {...rest} />;
}
