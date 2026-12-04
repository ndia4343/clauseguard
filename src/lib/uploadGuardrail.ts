/**
 * Upload Guardrail & Text Extraction Validator
 * 
 * Enforces security & architectural guardrails for contract uploads:
 * 1. Validates supported formats (.pdf, .docx, .txt, .csv) and rejects legacy .doc or unsafe binaries.
 * 2. Uploads binary PDF/DOCX to server vault (POST /api/tenant/documents) for hardened server-side text extraction.
 * 3. Safely reads UTF-8 text from local .txt and .csv files.
 * 4. Handles Pay Application schedule files without silently submitting stale data.
 */

import { SOVLineItem } from "./types";

export interface FileValidationResult {
  allowed: boolean;
  isPdfOrDocx: boolean;
  errorMessage?: string;
  fileExtension: string;
}

export interface DocumentExtractionResult {
  success: boolean;
  text?: string;
  docId?: string;
  filename?: string;
  sha256?: string;
  error?: string;
}

/**
 * Validates file extension and MIME type before reading occurs.
 * Allows .pdf and .docx to be sent to backend extraction vault.
 * Strictly prevents readAsText() execution on binary files.
 */
export function validateUploadFile(file: File): FileValidationResult {
  const name = file.name.toLowerCase();
  const ext = name.includes(".") ? `.${name.split(".").pop()}` : "";

  if (ext === ".pdf" || file.type === "application/pdf") {
    return {
      allowed: true,
      isPdfOrDocx: true,
      fileExtension: ".pdf",
    };
  }

  if (
    ext === ".docx" ||
    file.type === "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
  ) {
    return {
      allowed: true,
      isPdfOrDocx: true,
      fileExtension: ".docx",
    };
  }

  if (ext === ".doc" || file.type === "application/msword") {
    return {
      allowed: false,
      isPdfOrDocx: true,
      errorMessage: "Legacy binary .doc format is not supported. Please save as .docx or .pdf before uploading.",
      fileExtension: ".doc",
    };
  }

  if (ext === ".txt" || ext === ".csv" || file.type.startsWith("text/")) {
    return {
      allowed: true,
      isPdfOrDocx: false,
      fileExtension: ext || ".txt",
    };
  }

  // Other unsupported formats (executables, archives, images)
  return {
    allowed: false,
    isPdfOrDocx: false,
    errorMessage: `File type '${ext || "unknown"}' is not supported. Please upload a PDF, DOCX, or TXT contract file.`,
    fileExtension: ext,
  };
}

/**
 * Uploads a binary contract document (.pdf, .docx) to the server-side vault (POST /api/tenant/documents),
 * performing magic-byte validation, XXE scanning, archive safety checks, and server-side text extraction.
 */
export async function uploadAndExtractDocument(
  file: File,
  docType: string = "subcontract_tender"
): Promise<DocumentExtractionResult> {
  const formData = new FormData();
  formData.append("file", file);
  formData.append("doc_type", docType);

  try {
    const res = await fetch("/api/tenant/documents", {
      method: "POST",
      body: formData,
      credentials: "include",
    });

    const data = await res.json().catch(() => null);

    if (!res.ok) {
      const errDetail =
        (data && typeof data.detail === "string" && data.detail) ||
        (data && typeof data.error === "string" && data.error) ||
        `Server extraction failed with status ${res.status}`;
      return { success: false, error: errDetail };
    }

    return {
      success: true,
      text: data.extracted_text || "",
      docId: data.doc_id,
      filename: data.filename,
      sha256: data.sha256,
    };
  } catch (err: any) {
    return {
      success: false,
      error: err.message || "Network error while uploading document to extraction vault.",
    };
  }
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
              ? `Line item exceeds scheduled cap by ${overbilled.toLocaleString("en-US", {
                  minimumFractionDigits: 2,
                  maximumFractionDigits: 2,
                })}`
              : undefined,
        });
      }
    }
  }

  return items.length > 0 ? items : null;
}
