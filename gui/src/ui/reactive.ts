/** Most między `Observable` a Svelte: odczyt przez zwróconą funkcję odświeża widok po każdej zmianie obiektu. */
import { createSubscriber } from "svelte/reactivity";
import type { Observable } from "../core/observable";

export function reactive<T extends Observable>(source: T): () => T {
  const track = createSubscriber((update) => source.subscribe(update));
  return () => {
    track();
    return source;
  };
}
