import React from "react";

interface ClauseGuardLogoProps {
  size?: "sm" | "md" | "lg";
  showSubtitle?: boolean;
  className?: string;
  variant?: "dark" | "light";
}

export const ClauseGuardLogo: React.FC<ClauseGuardLogoProps> = ({
  size = "md",
  showSubtitle = true,
  className = "",
  variant = "dark",
}) => {
  const iconDimensions = {
    sm: "w-7 h-7",
    md: "w-8 h-8",
    lg: "w-10 h-10",
  }[size];

  const titleSize = {
    sm: "text-base",
    md: "text-lg",
    lg: "text-xl",
  }[size];

  const subtitleSize = {
    sm: "text-[8px] tracking-[0.2em]",
    md: "text-[9px] tracking-[0.22em]",
    lg: "text-[10px] tracking-[0.25em]",
  }[size];

  const isDark = variant === "dark";
  const goldColor = isDark ? "#DFB13B" : "#C69320";
  const bracketColor = isDark ? "#F7F5F2" : "#1E2022";

  return (
    <div className={`flex items-center gap-2 select-none ${className}`}>
      {/* Pure Geometric Architectural Emblem: Charcoal Rounded Square + Dual L-Brackets + Center Gold Keystone Diamond */}
      <div className={`relative ${iconDimensions} flex-shrink-0`}>
        <svg
          viewBox="0 0 48 48"
          fill="none"
          xmlns="http://www.w3.org/2000/svg"
          className="w-full h-full shadow-sm rounded-lg"
        >
          {/* Architectural Charcoal Rounded Square Base with subtle Gold Border */}
          <rect
            x="2"
            y="2"
            width="44"
            height="44"
            rx="10"
            fill="#1E2022"
            stroke={goldColor}
            strokeWidth="1.2"
          />

          {/* Top-Left Architectural L-Bracket */}
          <path
            d="M 12 22 L 12 12 L 22 12"
            stroke={bracketColor}
            strokeWidth="2.5"
            strokeLinecap="round"
            strokeLinejoin="round"
          />

          {/* Bottom-Right Architectural L-Bracket */}
          <path
            d="M 36 26 L 36 36 L 26 36"
            stroke={bracketColor}
            strokeWidth="2.5"
            strokeLinecap="round"
            strokeLinejoin="round"
          />

          {/* Precision Architectural Center Diamond Keystone in Brushed / Brass Gold */}
          <polygon
            points="24,15 32,24 24,33 16,24"
            fill={goldColor}
          />

          {/* Center Piercing Dot */}
          <circle
            cx="24"
            cy="24"
            r="1.75"
            fill="#1E2022"
          />
        </svg>
      </div>

      {/* Brand Typography */}
      <div className="flex flex-col justify-center leading-none">
        <div className={`font-sans font-bold tracking-tight ${titleSize} flex items-center`}>
          <span className={isDark ? "text-[#F7F5F2]" : "text-[#1E2022]"}>Contract</span>
          <span className={isDark ? "text-[#DFB13B] ml-0.5" : "text-[#C69320] ml-0.5"}>Ops</span>
        </div>
        {showSubtitle && (
          <span
            className={`font-mono font-medium uppercase mt-0.5 ${subtitleSize} ${
              isDark ? "text-[#A09D98]" : "text-stone-500"
            }`}
          >
            Commercial & Fit-Out Control
          </span>
        )}
      </div>
    </div>
  );
};
