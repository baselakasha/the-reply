/** A line of text with **bold** and [links](https://...). */
export function DocText({ text }: { text: string }) {
  const pieces = text.split(/(\*\*[^*]+\*\*|\[[^\]]+\]\(https?:\/\/[^)\s]+\))/);
  return (
    <>
      {pieces.map((piece, i) => {
        if (i % 2 === 0) return piece;
        if (piece.startsWith("**")) return <strong key={i}>{piece.slice(2, -2)}</strong>;
        const [, words, url] = piece.match(/\[(.+)\]\((.+)\)/)!;
        return <a key={i} href={url} target="_blank" rel="noreferrer">{words}</a>;
      })}
    </>
  );
}
