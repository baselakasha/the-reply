import type { Logo } from "../../lib/logos";
import styles from "./LogoMark.module.css";

/** A decorative logo, sized by the font around it. The name of the thing is always written beside it. */
export function LogoMark({ logo }: { logo: Logo }) {
  if (!logo.ink) return <img src={logo.src} alt="" className={styles.mark} />;
  const mask = `url("${logo.src}") center / contain no-repeat`;
  return (
    <span className={`${styles.mark} ${logo.tile ? styles.tile : ""}`} style={{ background: logo.tile }} aria-hidden="true">
      <span style={{ background: logo.ink, mask, WebkitMask: mask }} />
    </span>
  );
}
