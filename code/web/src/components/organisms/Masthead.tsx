import { SITE_NAME } from "../../config";
import { AboutNote } from "../molecules/AboutNote";
import { Dateline } from "../molecules/Dateline";
import { GentleSwitch } from "../molecules/GentleSwitch";
import styles from "./Masthead.module.css";

interface Props {
  gentle: boolean;
  /** Omit to hide the switch (server is gentle-only). */
  onGentle?: () => void;
  status: string;
  showAbout: boolean;
  onCloseAbout: () => void;
}

export function Masthead({ gentle, onGentle, status, showAbout, onCloseAbout }: Props) {
  return (
    <header className={styles.masthead}>
      {onGentle && <div className={styles.switch}><GentleSwitch checked={gentle} onChange={onGentle} /></div>}
      <div className={styles.name}>{SITE_NAME}</div>
      <Dateline status={status} />
      {showAbout && <AboutNote onClose={onCloseAbout} />}
    </header>
  );
}
