import { lazy, Suspense, useEffect, useState } from "react";
import { SITE_NAME } from "../config";
import { ErrorPanel } from "../components/molecules/ErrorPanel";
import { GitHubLink } from "../components/molecules/GitHubLink";
import { PeekTab } from "../components/molecules/PeekTab";
import { CommentSection } from "../components/organisms/CommentSection";
import { FallbackView } from "../components/organisms/FallbackView";
import { LongformView } from "../components/organisms/LongformView";
import { Masthead } from "../components/organisms/Masthead";
import { SideRail } from "../components/organisms/SideRail";
import { StoryView } from "../components/organisms/StoryView";
import { WakeSkeleton } from "../components/organisms/WakeSkeleton";
import { NewspaperPage } from "../components/templates/NewspaperPage";
import { useConfig } from "../hooks/useConfig";
import { useEdition } from "../hooks/useEdition";
import { useGentle } from "../hooks/useGentle";
import { skeletonBars } from "../lib/skeleton";
import styles from "./HomePage.module.css";

const LONGFORM_WORDS = 700;
// Loaded when first opened, so the documentation does not slow down the front page.
const HowItsMade = lazy(() => import("../components/organisms/HowItsMade"));

export function HomePage() {
  const config = useConfig();
  const { gentle: chosen, toggle } = useGentle();
  // Gentle-only servers always get light stories; the switch only appears when the server allows a choice.
  const gentleOnly = config?.gentleOnly ?? true;
  const gentle = gentleOnly || chosen;
  const showSwitch = config !== null && !config.gentleOnly;
  const { comment, setComment, phase, send, openArticle, again } = useEdition(gentle);
  const [showAbout, setShowAbout] = useState(() => localStorage.getItem("reply.about") !== "closed");

  // thereply.news/?about links straight to "How I made this", and the address shows it while the page is open.
  const [showMade, setShowMadeState] = useState(() => new URLSearchParams(window.location.search).has("about"));
  const setShowMade = (open: boolean) => {
    window.history.replaceState(null, "", open ? "?about" : window.location.pathname);
    setShowMadeState(open);
  };

  const closeAbout = () => {
    localStorage.setItem("reply.about", "closed");
    setShowAbout(false);
  };

  const typing = phase.kind === "idle" && comment.length > 0;
  const status =
    phase.kind === "loading" ? "Choosing a story…" : phase.kind === "idle" ? (typing ? "Setting type…" : "Page 1 · reserved for you") : "Edition No. 1 of 1";
  const article = phase.kind === "loaded" ? phase.article : null;

  useEffect(() => {
    document.title = article ? `${article.title} · ${SITE_NAME}` : SITE_NAME;
  }, [article]);

  const bars = skeletonBars(comment.length, phase.kind === "loading");
  const longform = article !== null && article.wordCount >= LONGFORM_WORDS;
  const waiting = phase.kind === "idle" || phase.kind === "loading";

  return (
    <NewspaperPage
      masthead={<Masthead gentle={gentle} onGentle={showSwitch ? toggle : undefined} status={status} showAbout={showAbout} onCloseAbout={closeAbout} />}
      footer={
        <>
          <button type="button" className={styles.about} aria-haspopup="dialog" onClick={() => setShowMade(true)}>About this paper</button>
          <GitHubLink />
        </>
      }
    >
      {phase.kind === "nomatch" ? (
        <FallbackView fallback={phase.fallback} onRead={openArticle} onAgain={again} />
      ) : phase.kind === "error" ? (
        <ErrorPanel message={phase.message} onRetry={again} />
      ) : longform ? (
        <LongformView article={article} onOpen={openArticle} onAgain={again} />
      ) : (
        <div className={styles.layout}>
          <div className={styles.main}>
            {waiting && <WakeSkeleton bars={bars} loading={phase.kind === "loading"} />}
            {article && <StoryView article={article} />}
          </div>
          {article && <SideRail article={article} onOpen={openArticle} />}
        </div>
      )}
      {phase.kind !== "nomatch" && phase.kind !== "error" && (
        <CommentSection phase={phase} comment={comment} onComment={setComment} onSend={send} onAgain={again} />
      )}
      <PeekTab onOpen={() => setShowMade(true)} />
      {showMade && (
        <Suspense fallback={null}>
          <HowItsMade onClose={() => setShowMade(false)} />
        </Suspense>
      )}
    </NewspaperPage>
  );
}
