import { REPO_URL } from "../../config";
import github from "../../assets/logos/github.svg";
import { LogoMark } from "../atoms/LogoMark";
import styles from "./GitHubLink.module.css";

export function GitHubLink() {
  return (
    <a className={styles.link} href={REPO_URL} target="_blank" rel="noreferrer">
      <LogoMark logo={{ src: github, ink: "currentColor" }} />
      View the code on GitHub
    </a>
  );
}
