import React, { useState } from "react";
import { Coffee, ExternalLink, Github } from "lucide-react";
import { AIM_THEME_LIST, AimThemeKey } from "../theme/themes";
import {
  BUTTON_STEP,
  DEFAULT_STEP,
  useMatrixGlobalTick,
  useMatrixPulseDispatch,
  useScrambleText,
} from "../theme/scramble";

export const ScrambleText: React.FC<{
  text: string;
  triggerKey?: number;
  scrambleOnMount?: boolean;
  stepIncrement?: number;
  className?: string;
  onClick?: () => void;
}> = ({
  text,
  triggerKey = 0,
  scrambleOnMount = false,
  stepIncrement = DEFAULT_STEP,
  className,
  onClick,
}) => {
  const [tapNonce, setTapNonce] = useState(0);
  const rendered = useScrambleText(text, triggerKey + tapNonce, {
    scrambleOnMount,
    stepIncrement,
  });
  return (
    <span
      className={className}
      onClick={() => {
        setTapNonce((n) => n + 1);
        onClick?.();
      }}
    >
      {rendered}
    </span>
  );
};

export const GlobalScrambleText: React.FC<{
  text: string;
  scrambleOnMount?: boolean;
  stepIncrement?: number;
  className?: string;
}> = ({ text, scrambleOnMount = false, stepIncrement = DEFAULT_STEP, className }) => {
  const globalTick = useMatrixGlobalTick();
  return (
    <ScrambleText
      text={text}
      triggerKey={globalTick}
      scrambleOnMount={scrambleOnMount}
      stepIncrement={stepIncrement}
      className={className}
    />
  );
};

export const MatrixButton: React.FC<{
  label: string;
  onClick: () => void;
  variant?: "primary" | "outline" | "amber" | "ghost";
  icon?: React.ReactNode;
  disabled?: boolean;
  title?: string;
  className?: string;
  type?: "button" | "submit";
  "data-testid"?: string;
}> = ({
  label,
  onClick,
  variant = "primary",
  icon,
  disabled = false,
  title,
  className = "",
  type = "button",
  "data-testid": dataTestId,
}) => {
  const pulseMatrix = useMatrixPulseDispatch();
  const [nonce, setNonce] = useState(0);
  const rendered = useScrambleText(label, nonce, {
    scrambleOnMount: false,
    stepIncrement: BUTTON_STEP,
  });

  return (
    <button
      type={type}
      disabled={disabled}
      title={title}
      data-testid={dataTestId}
      className={`aim-btn aim-btn-${variant} ${className}`}
      onClick={() => {
        setNonce((n) => n + 1);
        pulseMatrix();
        onClick();
      }}
    >
      {icon && <span className="aim-btn-icon">{icon}</span>}
      <span>{rendered}</span>
    </button>
  );
};

export const MatrixChip: React.FC<{
  label: string;
  selected?: boolean;
  onClick: () => void;
  title?: string;
}> = ({ label, selected = false, onClick, title }) => {
  const pulseMatrix = useMatrixPulseDispatch();
  const [nonce, setNonce] = useState(0);
  const rendered = useScrambleText(label, nonce, {
    scrambleOnMount: false,
    stepIncrement: BUTTON_STEP,
  });

  return (
    <button
      type="button"
      title={title}
      className={`aim-chip ${selected ? "aim-chip-active" : ""}`}
      onClick={() => {
        setNonce((n) => n + 1);
        pulseMatrix();
        onClick();
      }}
    >
      {rendered}
    </button>
  );
};

export const SovereignHeroCard: React.FC<{ compact?: boolean }> = ({ compact = false }) => {
  const globalTick = useMatrixGlobalTick();
  return (
    <div className={`aim-hero-card ${compact ? "aim-hero-compact" : ""}`}>
      <div className="aim-mono-pill">
        <span className="aim-status-dot aim-pulse" />
        <span>APACHE-2.0 · LOCAL-FIRST · ZERO PAYWALLS</span>
      </div>
      <h2 className="aim-hero-heading">
        <span>Own your stack.</span>
        <ScrambleText
          text="Don't rent a seat."
          triggerKey={globalTick}
          scrambleOnMount={true}
          className="aim-hero-gradient"
        />
      </h2>
      <p className="aim-hero-subtitle">
        100% plain UTF-8 Markdown vaults on your disk. Native Calendar Daily Notes, CodeMirror 6 live
        preview, backlinks, knowledge graph, and LanceDB hybrid search — zero proprietary lock-in.
      </p>
    </div>
  );
};

export const ThemeSwatchGrid: React.FC<{
  activeTheme: AimThemeKey;
  onSelectTheme: (key: AimThemeKey) => void;
}> = ({ activeTheme, onSelectTheme }) => {
  const pulseMatrix = useMatrixPulseDispatch();
  return (
    <div className="aim-swatch-grid" role="radiogroup" aria-label="A.I.M. UI Themes">
      {AIM_THEME_LIST.map((t) => {
        const selected = t.key === activeTheme;
        return (
          <button
            key={t.key}
            type="button"
            role="radio"
            aria-checked={selected}
            className={`aim-swatch-card ${selected ? "aim-swatch-selected" : ""}`}
            onClick={() => {
              pulseMatrix();
              onSelectTheme(t.key);
            }}
          >
            <div className="aim-swatch-dots">
              <span className="aim-dot" style={{ background: t.swatchBg }} />
              <span className="aim-dot" style={{ background: t.swatchAccent }} />
              <span className="aim-dot aim-dot-sm" style={{ background: t.swatchSecondary }} />
              {selected && <span className="aim-swatch-badge">ACTIVE</span>}
            </div>
            <div className="aim-swatch-title">{t.label}</div>
            <div className="aim-swatch-sub">{t.subtitle}</div>
          </button>
        );
      })}
    </div>
  );
};

export const CoffeeSupportCard: React.FC = () => {
  const pulseMatrix = useMatrixPulseDispatch();
  return (
    <div className="aim-coffee-card">
      <div className="aim-coffee-header">A.I.M. MD v0.4.0 · SOVEREIGN ECOSYSTEM</div>
      <p className="aim-coffee-desc">
        100% free, open-source, zero telemetry, and zero subscription paywalls forever. Fuel
        independent sovereign software development:
      </p>
      <a
        href="https://buymeacoffee.com/brianv1981"
        target="_blank"
        rel="noopener noreferrer"
        className="aim-bmc-btn"
        onClick={() => pulseMatrix()}
      >
        <Coffee size={15} />
        <span>BUY ME A COFFEE</span>
      </a>
      <div className="aim-coffee-links">
        <a
          href="https://github.com/BrianV1981/aim-md"
          target="_blank"
          rel="noopener noreferrer"
          className="aim-link-pill"
          onClick={() => pulseMatrix()}
        >
          <Github size={13} />
          <span>[ GITHUB ]</span>
        </a>
        <a
          href="https://github.com/BrianV1981"
          target="_blank"
          rel="noopener noreferrer"
          className="aim-link-pill"
          onClick={() => pulseMatrix()}
        >
          <ExternalLink size={13} />
          <span>[ ECOSYSTEM ]</span>
        </a>
      </div>
    </div>
  );
};
