import { useEffect, useRef } from "react";
import { NavLink } from "react-router-dom";

function MagneticLink({ to, href, children, className = "" }) {
  const ref = useRef(null);

  const move = (event) => {
    const element = ref.current;
    if (!element) return;
    const rect = element.getBoundingClientRect();
    const x = event.clientX - rect.left - rect.width / 2;
    const y = event.clientY - rect.top - rect.height / 2;
    element.style.transform = `translate(${x * 0.16}px, ${y * 0.16}px)`;
  };

  const reset = () => {
    if (ref.current) ref.current.style.transform = "translate(0, 0)";
  };

  const props = {
    ref,
    className: `cinematic-pill ${className}`,
    onMouseMove: move,
    onMouseLeave: reset,
  };

  if (href) {
    return <a {...props} href={href}>{children}</a>;
  }
  return <NavLink {...props} to={to}>{children}</NavLink>;
}

const MarqueeItem = () => (
  <div className="cinematic-marquee-item">
    <span>Drugâ€“Target Intelligence</span><b>âœ¦</b>
    <span>ChEMBL Data</span><b>âœ¦</b>
    <span>Deep Learning</span><b>âœ¦</b>
    <span>Molecular Screening</span><b>âœ¦</b>
  </div>
);

export default function CinematicFooter() {
  const footerRef = useRef(null);

  useEffect(() => {
    const footer = footerRef.current;
    if (!footer) return;
    const observer = new IntersectionObserver(
      ([entry]) => {
        footer.classList.toggle("is-visible", entry.isIntersecting);
      },
      { threshold: 0.2 },
    );
    observer.observe(footer);
    return () => observer.disconnect();
  }, []);

  return (
    <footer ref={footerRef} className="cinematic-footer-wrapper">
      <div className="cinematic-footer-aurora" />
      <div className="cinematic-footer-grid" />

      <div className="cinematic-footer-marquee">
        <div className="cinematic-marquee-track">
          <MarqueeItem />
          <MarqueeItem />
        </div>
      </div>

      <div className="cinematic-footer-content">
        <div className="cinematic-footer-eyebrow">DTI Research Workspace</div>
        <h2>Move from molecular data to discovery insight.</h2>
        <div className="cinematic-footer-actions">
          <MagneticLink to="/predict" className="cinematic-primary-pill">
            <span className="cinematic-action-icon">AI</span>
            Start Screening
          </MagneticLink>
          <MagneticLink to="/proteins" className="cinematic-primary-pill">
            <span className="cinematic-action-icon">3D</span>
            Explore Targets
          </MagneticLink>
        </div>
        <div className="cinematic-footer-links">
          <MagneticLink to="/compounds">Compounds</MagneticLink>
          <MagneticLink to="/activities">Bioactivity</MagneticLink>
          <MagneticLink href="https://www.ebi.ac.uk/chembl/" className="external">ChEMBL Source</MagneticLink>
        </div>
      </div>

      <div className="cinematic-footer-word">Drug Design</div>

      <div className="cinematic-footer-bottom">
        <span>Â© 2026 Drug Design Using Machine Learning</span>
        <button type="button" onClick={() => window.scrollTo({ top: 0, behavior: "smooth" })}>
          Back to top â†‘
        </button>
      </div>
    </footer>
  );
}
