export interface ArticleImage {
  url: string;
  caption: string | null;
  credit: string | null;
  licenseNote: string | null;
}

export interface RailItem {
  id: number;
  source: string;
  title: string;
  publishedAt: string | null;
}

export interface Article {
  id: number;
  source: string;
  url: string;
  title: string;
  author: string | null;
  publishedAt: string | null;
  categories: string[];
  bodyHtml: string;
  wordCount: number;
  license: string;
  repostNote: string | null;
  images: ArticleImage[];
  /** Articles nearest in meaning to this one (empty if it has no embedding). */
  rail: { nearby: RailItem[] };
}
