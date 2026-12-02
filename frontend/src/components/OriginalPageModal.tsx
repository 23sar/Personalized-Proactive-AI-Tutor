import { useEffect, useId, useRef } from "react";

interface OriginalPageModalProps {
  open: boolean;
  title: string;
  pageNumber: number | null;
  sourceUrl: string | null;
  content: string;
  onClose: () => void;
}

export function OriginalPageModal({
  open,
  title,
  pageNumber,
  sourceUrl,
  content,
  onClose,
}: OriginalPageModalProps) {
  const dialogRef = useRef<HTMLDialogElement>(null);
  const titleId = useId();

  useEffect(() => {
    const dlg = dialogRef.current;
    if (!dlg) return;

    if (open && !dlg.open) {
      dlg.showModal();
    } else if (!open && dlg.open) {
      dlg.close();
    }
  }, [open]);

  useEffect(() => {
    const dlg = dialogRef.current;
    if (!dlg) return;

    const handleClose = () => {
      dlg.returnValue = "";
      onClose();
    };
    dlg.addEventListener("close", handleClose);

    // Fallback for browsers without native dialog closedby support
    let pressedOutside = false;
    const isOutside = (e: PointerEvent) => {
      const r = dlg.getBoundingClientRect();
      return (
        e.clientX < r.left ||
        e.clientX > r.right ||
        e.clientY < r.top ||
        e.clientY > r.bottom
      );
    };

    const onPointerDown = (e: PointerEvent) => {
      if (!("closedBy" in HTMLDialogElement.prototype)) {
        pressedOutside = isOutside(e);
      }
    };
    const onPointerUp = (e: PointerEvent) => {
      if (!("closedBy" in HTMLDialogElement.prototype) && pressedOutside && isOutside(e)) {
        dlg.close();
      }
    };

    dlg.addEventListener("pointerdown", onPointerDown);
    dlg.addEventListener("pointerup", onPointerUp);
    return () => {
      dlg.removeEventListener("close", handleClose);
      dlg.removeEventListener("pointerdown", onPointerDown);
      dlg.removeEventListener("pointerup", onPointerUp);
    };
  }, [onClose]);

  return (
    <dialog
      ref={dialogRef}
      {...({ closedby: "any" } as Record<string, string>)}
      aria-labelledby={titleId}
    >
      <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: 12 }}>
        <h1 id={titleId} style={{ margin: 0, fontSize: "1.1rem" }}>
          {title} {pageNumber ? `— Page ${pageNumber}` : ""}
        </h1>
        <form method="dialog">
          <button type="submit" className="btn" autoFocus>
            Close
          </button>
        </form>
      </div>

      {sourceUrl && (
        <p style={{ marginTop: 8, fontSize: "0.85rem", color: "var(--text-muted)" }}>
          Approved Source:{" "}
          <a href={sourceUrl} target="_blank" rel="noreferrer">
            {sourceUrl}
          </a>
        </p>
      )}

      <div
        style={{
          marginTop: 14,
          padding: 14,
          borderRadius: 10,
          background: "var(--bg-muted)",
          maxHeight: "58vh",
          overflowY: "auto",
          whiteSpace: "pre-wrap",
          fontSize: "0.94rem",
        }}
      >
        {content || "No text available for this source."}
      </div>
    </dialog>
  );
}
