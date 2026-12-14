import { useMemo } from "react";
import type { Article } from "../../api/types";
import { usePhotoKind } from "../../hooks/usePhotoKind";
import { prepareBody } from "../../lib/body";
import { archiveAge } from "../../lib/format";
import { whyNote } from "../../lib/notes";
import { ArchiveStamp } from "../atoms/ArchiveStamp";
import { Button } from "../atoms/Button";
import { Heading } from "../atoms/Heading";
import { ArticleMeta } from "../molecules/ArticleMeta";
import { Attribution } from "../molecules/Attribution";
import { RailLink } from "../molecules/RailLink";
import { SectionNav } from "../molecules/SectionNav";
import { WhyNote } from "../molecules/WhyNote";
import { ArticleBody } from "./ArticleBody";
import { PhotoLayout } from "./PhotoLayout";
import styles from "./LongformView.module.css";

interface Props {
  article: Article;
  note: string;
  onOpen: (id: number) => void;
  onAgain: () => void;
}

/** A long read: photo beside the headline, a sticky "In this story" nav, one reading column. */
export function LongformView({ article, note, onOpen, onAgain }: Props) {
  const body = useMemo(() => prepareBody(article.bodyHtml), [article.bodyHtml]);
  const kind = usePhotoKind(article.images);
  const age = archiveAge(article.publishedAt);
  const { otherSide, mightWonder } = article.rail;
  return (
    <div className={`${styles.long} rise`}>
      <div className={styles.head}>
        <div className={styles.photo}>
          <PhotoLayout kind={kind} images={article.images} title={article.title} topic={article.categories[0] ?? null} />
          {article.publishedAt && age && <ArchiveStamp iso={article.publishedAt} tier={age.tier} years={age.years} />}
        </div>
        <div className={styles.titles}>
          <WhyNote>{whyNote(note, article.id)}</WhyNote>
          <ArticleMeta source={article.source} author={article.author} wordCount={article.wordCount} showReadTime />
          <div className={styles.headline}><Heading level={1} size="headline">{article.title}</Heading></div>
          <div className={styles.byline}>{article.author ? `Words by ${article.author}` : "Unsigned"}</div>
        </div>
      </div>

      <div className={styles.reading}>
        {body.headings.length >= 2 && <div className={styles.nav}><SectionNav headings={body.headings} /></div>}
        <div className={styles.text}>
          <ArticleBody body={body} />
          <Attribution source={article.source} url={article.url} license={article.license} repostNote={article.repostNote} />
          <div><Button onClick={onAgain}>Write a new note</Button></div>
        </div>
      </div>

      {(otherSide || mightWonder) && (
        <div className={styles.more}>
          {otherSide && <RailLink label="The other side" item={otherSide} onOpen={onOpen} />}
          {mightWonder && <RailLink label="You might also wonder" item={mightWonder} onOpen={onOpen} />}
        </div>
      )}
    </div>
  );
}
