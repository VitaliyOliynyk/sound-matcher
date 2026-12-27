/**
 * Upuszczanie plików. System podaje ścieżki i punkt na ekranie, a nie element strony, więc zdarzenie jest tu
 * kierowane do elementu pod wskaźnikiem i idzie w górę, aż któryś odbiorca je przyjmie.
 */
import type { Attachment } from "svelte/attachments";
import type { DropTarget } from "../core/backend";

/** Zwraca true, gdy pliki zostały przyjęte. */
export type DropHandler = (paths: readonly string[]) => boolean | Promise<boolean>;

const handlers = new WeakMap<Element, DropHandler>();

export function filedrop(handler: DropHandler): Attachment {
  return (node) => {
    handlers.set(node, handler);
    return () => void handlers.delete(node);
  };
}

export async function dispatchDrop({ x, y, paths }: DropTarget): Promise<void> {
  for (let node = document.elementFromPoint(x, y); node; node = node.parentElement) {
    if (await handlers.get(node)?.(paths)) return;
    if (node instanceof HTMLDialogElement) return;      // otwarte okno pary zasłania listę
  }
}
