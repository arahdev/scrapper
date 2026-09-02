import { useEffect, useId, useRef } from "react";

const OVERLAY_HISTORY_KEY = "__si_overlay_stack__";

let pendingOverlayReplacement: { closedOverlayId: string; timer: number | null } | null = null;

function readOverlayStack() {
  const state = window.history.state;
  if (!state || typeof state !== "object") {
    return [] as string[];
  }

  const stack = (state as Record<string, unknown>)[OVERLAY_HISTORY_KEY];
  return Array.isArray(stack) ? stack.filter((item): item is string => typeof item === "string") : [];
}

function pushOverlayState(overlayId: string) {
  const state = window.history.state;
  const baseState = state && typeof state === "object" ? (state as Record<string, unknown>) : {};
  const activeStack = readOverlayStack();

  if (pendingOverlayReplacement) {
    const closedOverlayId = pendingOverlayReplacement.closedOverlayId;
    if (pendingOverlayReplacement.timer !== null) {
      window.clearTimeout(pendingOverlayReplacement.timer);
    }

    const retainedStack =
      activeStack[activeStack.length - 1] === closedOverlayId
        ? activeStack.slice(0, -1)
        : activeStack.filter((item) => item !== closedOverlayId);
    pendingOverlayReplacement = null;
    window.history.replaceState({ ...baseState, [OVERLAY_HISTORY_KEY]: [...retainedStack, overlayId] }, "", window.location.href);
    return;
  }

  window.history.pushState({ ...baseState, [OVERLAY_HISTORY_KEY]: [...activeStack, overlayId] }, "", window.location.href);
}

export function useCloseOnBack(open: boolean, onClose: () => void) {
  const overlayId = useId();
  const openRef = useRef(open);
  const onCloseRef = useRef(onClose);
  const activeRef = useRef(false);

  openRef.current = open;
  onCloseRef.current = onClose;

  useEffect(() => {
    if (!open) {
      return;
    }

    pushOverlayState(overlayId);
    activeRef.current = true;

    const handlePopState = () => {
      if (!activeRef.current || !openRef.current) {
        return;
      }

      if (readOverlayStack().includes(overlayId)) {
        return;
      }

      activeRef.current = false;
      window.setTimeout(() => onCloseRef.current(), 0);
    };

    window.addEventListener("popstate", handlePopState);
    return () => {
      window.removeEventListener("popstate", handlePopState);
      if (!activeRef.current) {
        return;
      }

      activeRef.current = false;
      const timer = window.setTimeout(() => {
        if (pendingOverlayReplacement?.closedOverlayId === overlayId) {
          pendingOverlayReplacement = null;
        }

        const activeStack = readOverlayStack();
        if (activeStack[activeStack.length - 1] === overlayId) {
          window.history.back();
        }
      }, 0);
      pendingOverlayReplacement = { closedOverlayId: overlayId, timer };
    };
  }, [open, overlayId]);
}
