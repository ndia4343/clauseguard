"use client";

import React from "react";

interface SafeRedlineViewProps {
  redlineText?: string;
  className?: string;
}

/**
 * XSS-Safe Two-Tier Legal Redline Component.
 * Parses proposed contract amendment text (STRIKE / INSERT or <del> / <ins> syntax)
 * and renders pure React elements with automatic text escaping to prevent XSS.
 */
export function SafeRedlineView({ redlineText, className = "" }: SafeRedlineViewProps) {
  if (!redlineText || !redlineText.trim()) {
    return null;
  }

  const raw = redlineText.trim();

  // Pattern 1: Explicit STRIKE: ... INSERT: ... format
  if (raw.includes("STRIKE:") || raw.includes("INSERT:")) {
    const strikeMatch = raw.match(/STRIKE:\s*['"]?([\s\S]*?)['"]?(?=\s*INSERT:|\s*$)/i);
    const insertMatch = raw.match(/INSERT:\s*['"]?([\s\S]*?)['"]?(?=\s*STRIKE:|\s*$)/i);

    const strikeText = strikeMatch ? strikeMatch[1].trim() : "";
    const insertText = insertMatch ? insertMatch[1].trim() : "";

    return (
      <div className={`leading-normal space-x-1.5 ${className}`}>
        {strikeText && (
          <del className="bg-[#FDF2F2] text-[#C83E3B] line-through px-1.5 py-0.5 rounded font-medium inline-block text-xs">
            {strikeText}
          </del>
        )}
        {insertText && (
          <ins className="bg-[#F1F8F5] text-[#2E7D5B] no-underline font-medium px-1.5 py-0.5 rounded inline-block text-xs">
            {insertText}
          </ins>
        )}
      </div>
    );
  }

  // Pattern 2: HTML-style <del>...</del> and <ins>...</ins> tags
  if (/<del>|<ins>/i.test(raw)) {
    const tokens = raw.split(/(<del>[\s\S]*?<\/del>|<ins>[\s\S]*?<\/ins>)/gi);
    return (
      <div className={`leading-normal ${className}`}>
        {tokens.map((token, idx) => {
          if (/^<del>/i.test(token) && /<\/del>$/i.test(token)) {
            const inner = token.replace(/^<del>/i, "").replace(/<\/del>$/i, "");
            return (
              <del
                key={idx}
                className="bg-[#FDF2F2] text-[#C83E3B] line-through px-1.5 py-0.5 rounded font-medium mx-0.5 text-xs"
              >
                {inner}
              </del>
            );
          }
          if (/^<ins>/i.test(token) && /<\/ins>$/i.test(token)) {
            const inner = token.replace(/^<ins>/i, "").replace(/<\/ins>$/i, "");
            return (
              <ins
                key={idx}
                className="bg-[#F1F8F5] text-[#2E7D5B] no-underline font-medium px-1.5 py-0.5 rounded mx-0.5 text-xs"
              >
                {inner}
              </ins>
            );
          }
          return <span key={idx}>{token}</span>;
        })}
      </div>
    );
  }

  // Fallback: standard amendment text
  return <div className={`leading-normal text-xs text-stone-800 ${className}`}>{raw}</div>;
}
