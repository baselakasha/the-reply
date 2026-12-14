import type { InputHTMLAttributes } from "react";
import styles from "./TextInput.module.css";

export function TextInput(props: InputHTMLAttributes<HTMLInputElement>) {
  return <input type="text" className={styles.input} {...props} />;
}
