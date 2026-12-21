import { useMemo } from "react";
import type { Article } from "../../api/types";
import { usePhotoKind } from "../../hooks/usePhotoKind";
import { prepareBody } from "../../lib/body";
import { archiveAge, shortAuthor } from "../../lib/format";
import { ArchiveStamp } from "../atoms/ArchiveStamp";
import { Heading } from "../atoms/Heading";
import { ArticleMeta } from "../molecules/ArticleMeta";
import { Attribution } from "../molecules/Attribution";
import { Byline } from "../molecules/Byline";
import { PhotoFigure } from "../molecules/PhotoFigure";
import { ArticleBody } from "./ArticleBody";
import { PhotoLayout } from "./PhotoLayout";
import styles from "./StoryView.module.css";

/** A short wire story: headline, one photo treatment, two justified columns. The stamp sits above the page, over the side rail. */
export function StoryView({ article }: { article: Article }) {
  const body = useMemo(() => prepareBody(article.bodyHtml), [article.bodyHtml]);
  const kind = usePhotoKind(article.images);
  const tall = kind === "tall";
  const age = archiveAge(article.publishedAt);
  return (
    <div className={`${styles.story} rise`}>
      <div className={styles.metaRow}>
        <ArticleMeta source={article.source} author={article.author} wordCount={article.wordCount} />
        {/* Beside the side rail on wide screens; here, with the source line, once the rail drops below the story. */}
        {article.publishedAt && age && (
          <div className={styles.narrowStamp}><ArchiveStamp iso={article.publishedAt} tier={age.tier} years={age.years} /></div>
        )}
      </div>
      <div className={tall ? styles.headRow : undefined}>
        {tall && <div className={styles.tall}><PhotoFigure image={article.images[0]} /></div>}
        <div className={styles.headline}><Heading level={1} size="headline">{article.title}</Heading></div>
      </div>
      {!tall && (
        <PhotoLayout kind={kind} images={article.images} title={article.title} topic={article.categories[0] ?? null} />
      )}
      <ArticleBody body={body} columns={article.wordCount > 250} />
      {article.author && shortAuthor(article.author) !== article.author && <Byline author={article.author} />}
      <Attribution source={article.source} url={article.url} license={article.license} repostNote={article.repostNote} />
    </div>
  );
}
