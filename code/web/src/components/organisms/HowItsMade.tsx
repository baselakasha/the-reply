import { useEffect, useRef, useState, type MouseEvent } from "react";
import { track } from "../../lib/analytics";
import { DOC, type Block } from "../../lib/doc";
import { DocText } from "../molecules/DocText";
import { GitHubLink } from "../molecules/GitHubLink";
import { ArchitectureDiagram } from "./ArchitectureDiagram";
import styles from "./HowItsMade.module.css";

const { title, sections } = DOC;

function DocBlock({ block }: { block: Block }) {
  switch (block.kind) {
    case "diagram":
      return <ArchitectureDiagram />;
    case "heading":
      return <h3><DocText text={block.text} /></h3>;
    case "list":
      return <ul>{block.items.map((item) => <li key={item}><DocText text={item} /></li>)}</ul>;
    default:
      return <p><DocText text={block.text} /></p>;
  }
}

/** The project's documentation, as a broadsheet that slides up from the bottom of the screen. */
export default function HowItsMade({ onClose }: { onClose: () => void }) {
  const dialog = useRef<HTMLDialogElement>(null);
  const scroller = useRef<HTMLDivElement>(null);
  const [current, setCurrent] = useState(sections[0].id);

  useEffect(() => {
    track("Page", "Opened How I made this");
    dialog.current!.showModal();
    dialog.current!.querySelector("button")!.focus(); // the close button, not the GitHub link before it
    const before = document.body.style.overflow;
    document.body.style.overflow = "hidden"; // only the sheet scrolls while it is open
    return () => { document.body.style.overflow = before; };
  }, []);

  // On a phone the contents are a row: keep the current entry in it. (scrollIntoView would stop the text's own scroll.)
  const contents = useRef<HTMLElement>(null);
  useEffect(() => {
    const nav = contents.current!;
    const link = nav.querySelector<HTMLElement>("[aria-current]")!;
    nav.scrollLeft = link.offsetLeft - (nav.clientWidth - link.offsetWidth) / 2;
  }, [current]);

  // The current section is the last one whose top has passed the upper part of the sheet.
  const follow = () => {
    const box = scroller.current!;
    const line = box.getBoundingClientRect().top + box.clientHeight / 4;
    const passed = sections.filter((s) => document.getElementById(`made-${s.id}`)!.getBoundingClientRect().top <= line);
    const atEnd = box.scrollTop + box.clientHeight >= box.scrollHeight - 2;
    const now = atEnd && box.scrollTop > 0 ? sections[sections.length - 1] : passed[passed.length - 1] ?? sections[0];
    setCurrent(now.id);
  };

  // Scroll the sheet itself: changing the address would get in the way of the Back button between stories.
  const go = (e: MouseEvent, id: string) => {
    e.preventDefault();
    setCurrent(id);
    document.getElementById(`made-${id}`)!.scrollIntoView?.({ behavior: "smooth", block: "start" });
  };

  return (
    <dialog
      ref={dialog}
      className={styles.sheet}
      aria-labelledby="made-title"
      onCancel={(e) => { e.preventDefault(); onClose(); }}
      onClick={(e) => { if (e.target === e.currentTarget) onClose(); }}
    >
      <div className={styles.inside}>
        <header className={styles.top}>
          <div>
            <h1 id="made-title" className={styles.title}>{title}</h1>
            <GitHubLink />
          </div>
          <button type="button" className={styles.close} onClick={onClose} aria-label="Close">×</button>
        </header>
        <div className={styles.columns}>
          <nav ref={contents} className={styles.contents} aria-label="Contents">
            <ol>
              {sections.map((s) => (
                <li key={s.id}>
                  <a href={`#made-${s.id}`} aria-current={current === s.id ? "true" : undefined} onClick={(e) => go(e, s.id)}>{s.title}</a>
                </li>
              ))}
            </ol>
          </nav>

          <div ref={scroller} className={styles.text} onScroll={follow} tabIndex={-1}>
            {sections.map((section) => (
              <section key={section.id} id={`made-${section.id}`} className={styles.section}>
                <h2 className={styles.heading}>{section.title}</h2>
                {section.blocks.map((block, i) => <DocBlock key={i} block={block} />)}
              </section>
            ))}
          </div>
        </div>
      </div>
    </dialog>
  );
}
