// Reads content/howIMadeThisPaper.md. Only the few pieces of Markdown listed at the top of that file are understood.
import source from "../content/howIMadeThisPaper.md?raw";

export type Block =
  | { kind: "diagram" }
  | { kind: "heading" | "paragraph"; text: string }
  | { kind: "list"; items: string[] };

export interface DocSection { id: string; title: string; blocks: Block[] }

export function parseDoc(markdown: string): { title: string; sections: DocSection[] } {
  let title = "";
  const sections: DocSection[] = [];
  // Blocks are separated by empty lines; headings and [diagram] also stand on their own without one.
  const text = markdown
    .replace(/<!--[\s\S]*?-->/g, "")
    .replace(/\r\n/g, "\n")
    .replace(/^(#{1,3} .*|\[diagram\])[ \t]*$/gm, "\n$1\n");

  for (const chunk of text.split(/\n\s*\n/).map((c) => c.trim()).filter(Boolean)) {
    const blocks = sections[sections.length - 1]?.blocks;
    if (chunk.startsWith("# ")) title = chunk.slice(2).trim();
    else if (chunk.startsWith("## ")) {
      const heading = chunk.slice(3).trim();
      const slug = heading.toLowerCase().replace(/[^a-z0-9]+/g, "-").replace(/^-|-$/g, "");
      sections.push({ id: `${sections.length + 1}-${slug}`, title: heading, blocks: [] });
    } else if (!blocks) continue; // text before the first section has nowhere to go
    else if (chunk === "[diagram]") blocks.push({ kind: "diagram" });
    else if (chunk.startsWith("### ")) blocks.push({ kind: "heading", text: chunk.slice(4).trim() });
    else if (chunk.startsWith("- ")) blocks.push({ kind: "list", items: chunk.slice(2).split(/\n- /).map((i) => i.replace(/\n\s*/g, " ")) });
    else blocks.push({ kind: "paragraph", text: chunk.replace(/\n/g, " ") });
  }
  return { title, sections };
}

export const DOC = parseDoc(source);
