import type { ArticleImage } from "../../api/types";
import type { PhotoKind } from "../../hooks/usePhotoKind";
import { LetterPlate } from "../molecules/LetterPlate";
import { PhotoFigure } from "../molecules/PhotoFigure";
import { PhotoMosaic } from "../molecules/PhotoMosaic";
import { Polaroid } from "../molecules/Polaroid";
import styles from "./PhotoLayout.module.css";

interface Props {
  kind: PhotoKind;
  images: ArticleImage[];
  title: string;
  topic: string | null;
}

/** One photo treatment per story, chosen from the photo's size (see usePhotoKind). */
export function PhotoLayout({ kind, images, title, topic }: Props) {
  switch (kind) {
    case "pending":
      return <div className={styles.pending} aria-hidden="true" />;
    case "none":
      return <LetterPlate title={title} topic={topic} />;
    case "small":
      return <Polaroid image={images[0]} />;
    case "several":
      return <PhotoMosaic images={images} />;
    default:
      return <PhotoFigure image={images[0]} lead />;
  }
}
