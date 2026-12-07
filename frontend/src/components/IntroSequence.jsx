import { useEffect, useRef, useState } from "react";

let introDecision;

function shouldShowIntro() {
  if (introDecision !== undefined) return introDecision;
  if (window.matchMedia("(prefers-reduced-motion: reduce)").matches) {
    introDecision = false;
    return introDecision;
  }
  try {
    if (window.sessionStorage.getItem("introSeen") === "1") {
      introDecision = false;
      return introDecision;
    }
    window.sessionStorage.setItem("introSeen", "1");
    introDecision = true;
    return introDecision;
  } catch {
    introDecision = true;
    return introDecision;
  }
}

export default function IntroSequence() {
  const [visible, setVisible] = useState(shouldShowIntro);
  const [closing, setClosing] = useState(false);
  const [showSkip, setShowSkip] = useState(false);
  const videoRef = useRef(null);
  const timersRef = useRef([]);
  const closingRef = useRef(false);

  const fadeDismiss = () => {
    if (closingRef.current) return;
    closingRef.current = true;
    setClosing(true);
    timersRef.current.push(window.setTimeout(() => setVisible(false), 600));
  };

  useEffect(() => {
    if (!visible) return undefined;

    const previousOverflow = document.body.style.overflow;
    document.body.style.overflow = "hidden";
    const skipImmediately = () => {
      closingRef.current = true;
      setVisible(false);
    };
    const video = videoRef.current;
    const failToStart = window.setTimeout(() => {
      if (video?.paused) skipImmediately();
    }, 1500);
    const autoDismiss = window.setTimeout(fadeDismiss, 5000);
    const revealSkip = window.setTimeout(() => setShowSkip(true), 800);
    timersRef.current.push(failToStart, autoDismiss, revealSkip);

    if (video && !video.paused && video.readyState >= HTMLMediaElement.HAVE_CURRENT_DATA) {
      window.clearTimeout(failToStart);
    }

    return () => {
      document.body.style.overflow = previousOverflow;
      timersRef.current.forEach(window.clearTimeout);
      timersRef.current = [];
    };
  }, [visible]);

  if (!visible) return null;

  return (
    <div
      className={`intro-overlay${closing ? " is-closing" : ""}`}
      role="presentation"
      onClick={() => setVisible(false)}
    >
      <video
        ref={videoRef}
        className="intro-video"
        src="/video/intro.mp4"
        autoPlay
        muted
        playsInline
        preload="auto"
        onEnded={fadeDismiss}
        onError={(event) => {
          setVisible(false);
        }}
        onPlaying={() => {
          const timer = timersRef.current[0];
          if (timer) window.clearTimeout(timer);
        }}
      />
      <div className="intro-gradient" />
      <div className="intro-copy">
        <div className="intro-wordmark">Drug Design</div>
        <div className="intro-tagline">Virtual screening and optimization of drug candidates against protein targets.</div>
      </div>
      <button
        type="button"
        className={`intro-skip${showSkip ? " is-visible" : ""}`}
        onClick={(event) => {
          event.stopPropagation();
          closingRef.current = true;
          setVisible(false);
        }}
      >
        Skip
      </button>
    </div>
  );
}
