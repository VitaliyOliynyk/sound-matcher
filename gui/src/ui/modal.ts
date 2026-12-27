/** Otwiera <dialog> nad oknem; Esc woła `oncancel`, a o zniknięciu decyduje właściciel. */
import type { Attachment } from "svelte/attachments";

export function modal(oncancel: () => void): Attachment<HTMLDialogElement> {
  return (node) => {
    const cancel = (event: Event) => {
      event.preventDefault();
      oncancel();
    };
    node.addEventListener("cancel", cancel);
    node.showModal();
    return () => {
      node.removeEventListener("cancel", cancel);
      node.close();
    };
  };
}
