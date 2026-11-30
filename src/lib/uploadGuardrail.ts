/**
 * Upload Guardrail & Text Extraction Validator
 * 
 * Enforces security & architectural guardrails for contract uploads:
 * 1. Blocks binary PDF/DOCX files from browser readAsText() corruption with a clear message.
 * 2. Safely reads UTF-8 text from .txt and .csv files.
 * 3. Handles Pay Application schedule files without silently submitting stale data.
 */

import { SOVLineItem } from "./types";

export const PDF_DOCX_BLOCKED_MESSAGE =
  "PDF/DOCX text extraction is not available yet. Upload a TXT file or paste your contract text.";

export interface FileValidationResult {
  allowed: boolean;
  isPdfOrDocx: boolean;
  errorMessage?: string;
  fileExtension: string;
}

/**
 * Validates file extension and MIME type before any reading occurs.
 * Strictly prevents readAsText() execution on binary files.
 */
export function validateUploadFile(file: File): FileValidationResult {
  const name = file.name.toLowerCase();
  const ext = name.includes(".") ? `.${name.split(".").pop()}` : "";

  if (ext === ".pdf" || file.type === "application/pdf") {
    return {
      allowed: false,
      isPdfOrDocx: true,
      errorMessage: PDF_DOCX_BLOCKED_MESSAGE,
      fileExtension: ".pdf",
    };
  }

  if (
    ext === ".docx" ||
    ext === ".doc" ||
    file.type === "application/vnd.openxmlformats-officedocument.wordprocessingml.document" ||
    file.type === "application/msword"
  ) {
    return {
      allowed: false,
      isPdfOrDocx: true,
      errorMessage: PDF_DOCX_BLOCKED_MESSAGE,
      fileExtension: ext || ".docx",
    };
  }

  if (ext === ".txt" || ext === ".csv" || file.type.startsWith("text/")) {
    return {
      allowed: true,
      isPdfOrDocx: false,
      fileExtension: ext || ".txt",
    };
  }

  // Other unsupported formats (images, binaries)
  return {
    allowed: false,
    isPdfOrDocx: false,
    errorMessage: `File type '${ext || "unknown"}' is not supported. Please upload a TXT contract file.`,
    fileExtension: ext,
  };
}

/**
 * Safely reads a plain-text file without binary corruption.
 */
export function readTextFileAsync(file: File): Promise<string> {
  return new Promise((resolve, reject) => {
    const reader = new FileReader();
    reader.onload = (e) => {
      const text = (e.target?.result as string) || "";
      if (text.includes("\x00")) {
        reject(new Error("Invalid file content: binary null characters detected."));
      } else {
        resolve(text);
      }
    };
    reader.onerror = () => reject(new Error("Failed to read text file."));
    reader.readAsText(file, "UTF-8");
  });
}

/**
 * Parses potential CSV or delimited Schedule of Values line items from text.
 * Returns parsed items if valid format is detected, or null.
 */
export function parseSOVFromDelimitedText(rawText: string): SOVLineItem[] | null {
  const lines = rawText
    .split(/\r?\n/)
    .map((l) => l.trim())
    .filter((l) => l.length > 0 && !l.startsWith("#"));

  if (lines.length < 2) return null;

  const items: SOVLineItem[] = [];

  // Detect delimiter: comma, tab, or semicolon
  const firstLine = lines[0];
  const delim = firstLine.includes("\t") ? "\t" : firstLine.includes(";") ? ";" : ",";

  // Check if first line is header
  const startIndex =
    firstLine.toLowerCase().includes("item") ||
    firstLine.toLowerCase().includes("description") ||
    firstLine.toLowerCase().includes("scheduled")
      ? 1
      : 0;

  for (let i = startIndex; i < lines.length; i++) {
    const parts = lines[i].split(delim).map((p) => p.trim().replace(/^["']|["']$/g, ""));
    if (parts.length >= 4) {
      const itemNumber = parts[0] || `Line-${i + 1}`;
      const description = parts[1] || `Item ${itemNumber}`;
      const scheduledValue = parseFloat(parts[2].replace(/[^0-9.-]/g, "")) || 0;
      const prevBilled = parseFloat(parts[3].replace(/[^0-9.-]/g, "")) || 0;
      const currentBilled = parts[4] ? parseFloat(parts[4].replace(/[^0-9.-]/g, "")) || 0 : 0;
      const materials = parts[5] ? parseFloat(parts[5].replace(/[^0-9.-]/g, "")) || 0 : 0;

      if (scheduledValue > 0 || currentBilled > 0 || prevBilled > 0) {
        const totalBilled = prevBilled + currentBilled;
        const billedPct = scheduledValue > 0 ? (totalBilled / scheduledValue) * 100 : 0;
        const overbilled = totalBilled > scheduledValue ? totalBilled - scheduledValue : 0;

        items.push({
          item_number: itemNumber,
          description: description,
          scheduled_value: scheduledValue,
          previous_billed: prevBilled,
          current_billed: currentBilled,
          materials_stored: materials,
          total_billed_to_date: totalBilled,
          billed_pct: billedPct,
          overbilled_amount: overbilled,
          variance_status: overbilled > 0 ? "CRITICAL_OVERBILLING" : "COMPLIANT",
          variance_notes:
            overbilled > 0
              ? `Line item exceeds scheduled cap by $${overbilled.toLocaleString()}`
              : undefined,
        });
      }
    }
  }

  return items.length > 0 ? items : null;
}
