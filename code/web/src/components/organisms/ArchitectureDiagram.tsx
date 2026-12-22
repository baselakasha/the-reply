import { useEffect, useRef, useState } from "react";
import { AREA_NAMES, MAP_TEXT, PARTS, type PartId } from "../../content/howIMadeThisPaper";
import { AREAS, PART_LOGOS } from "../../lib/logos";
import { curve, LINKS, TALL, WIDE, type Layout } from "../../lib/systemMap";
import { LogoMark } from "../atoms/LogoMark";
import styles from "./ArchitectureDiagram.module.css";

const NARROW_PX = 720; // below this the wide map's names no longer fit their boxes

/** A map of the system. Point at a part to see what it talks to; click it to see why it is there. */
export function ArchitectureDiagram() {
  const [selected, setSelected] = useState<PartId | null>(null);
  const [pointed, setPointed] = useState<PartId | null>(null);
  const [layout, setLayout] = useState<Layout>(WIDE);
  const frame = useRef<HTMLDivElement>(null);
  const detail = useRef<HTMLDivElement>(null);
  const part = selected ? PARTS[selected] : null;

  useEffect(() => {
    if (!window.ResizeObserver) return;
    const watch = new ResizeObserver(([entry]) => setLayout(entry.contentRect.width < NARROW_PX ? TALL : WIDE));
    watch.observe(frame.current!);
    return () => watch.disconnect();
  }, []);

  const pick = (id: PartId) => {
    setSelected(id);
    // After the panel has its new text, bring it into view if it is below the fold.
    requestAnimationFrame(() => detail.current?.scrollIntoView?.({ block: "nearest", behavior: "smooth" }));
  };

  const linkState = (a: PartId, b: PartId) => {
    if (!pointed) return "";
    return a === pointed || b === pointed ? styles.near : styles.faint;
  };
  const lit = (id: PartId) =>
    !pointed || id === pointed || LINKS.some(([a, b]) => (a === pointed && b === id) || (b === pointed && a === id));

  const pct = (value: number, of: number) => `${(value / of) * 100}%`;

  return (
    <div className={styles.diagram}>
      <div ref={frame}>
        <div className={styles.map} style={{ aspectRatio: `${layout.width} / ${layout.height}` }}>
          <svg viewBox={`0 0 ${layout.width} ${layout.height}`} className={styles.wires} aria-hidden="true">
            {layout.zones.map((z) => (
              <rect key={z.id} x={z.x} y={z.y} width={z.w} height={z.h} className={styles.zone} style={{ color: AREAS[z.id].frame }} />
            ))}
            {LINKS.map(([a, b]) => <path key={a + b} d={curve(layout, [a, b])} className={`${styles.wire} ${linkState(a, b)}`} />)}
          </svg>

          {layout.zones.map((z) => (
            <div
              key={z.id}
              className={styles.zoneBar}
              style={{
                left: pct(z.x, layout.width), top: pct(z.y, layout.height), width: pct(z.w, layout.width), height: pct(26, layout.height),
                background: AREAS[z.id].bar, color: AREAS[z.id].text,
              }}
            >
              <LogoMark logo={AREAS[z.id].logo} />
              {AREA_NAMES[z.id]}
            </div>
          ))}

          {(Object.keys(PARTS) as PartId[]).map((id) => {
            const [x, y] = layout.at[id];
            return (
              <button
                key={id}
                type="button"
                className={styles.node}
                style={{
                  left: pct(x - layout.node.w / 2, layout.width), top: pct(y - layout.node.h / 2, layout.height),
                  width: pct(layout.node.w, layout.width), height: pct(layout.node.h, layout.height),
                }}
                data-lit={lit(id) || undefined}
                // the note opens towards the middle of the map, so that it stays on the sheet
                data-side={x > layout.width / 2 ? "left" : "right"}
                data-low={y < 130 || undefined}
                aria-pressed={selected === id}
                aria-description={PARTS[id].what}
                onClick={() => pick(id)}
                onMouseEnter={() => setPointed(id)}
                onMouseLeave={() => setPointed(null)}
                onFocus={() => setPointed(id)}
                onBlur={() => setPointed(null)}
              >
                <LogoMark logo={PART_LOGOS[id]} />
                <span>{PARTS[id].name}</span>
                <span className={styles.tip} aria-hidden="true">{PARTS[id].what}</span>
              </button>
            );
          })}
        </div>
      </div>

      {!part && <p className={styles.hint}>{MAP_TEXT.hint}</p>}

      <div ref={detail} className={styles.detail}>
        {part && (
          <>
            <h3 className={styles.name}><LogoMark logo={PART_LOGOS[selected!]} /> {part.name}</h3>
            <p className={styles.what}>{part.what}</p>
            <dl className={styles.facts}>
              <dt>{MAP_TEXT.does}</dt><dd>{part.does}</dd>
              <dt>{MAP_TEXT.why}</dt><dd>{part.why}</dd>
              <dt>{MAP_TEXT.tradeoff}</dt><dd>{part.tradeoff}</dd>
            </dl>
          </>
        )}
      </div>
    </div>
  );
}
