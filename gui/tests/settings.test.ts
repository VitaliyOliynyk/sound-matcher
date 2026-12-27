/** Zapamiętywanie ustawień: kolejność zapisów i praca mimo błędów dysku. */
import { expect, test } from "vitest";
import type { Store } from "../src/core/backend";
import { DEFAULTS } from "../src/core/options";
import { Settings } from "../src/core/settings";

/** Magazyn, w którym każdy zapis czeka na `finish`. */
function slowStore() {
  const writes: { dir: string; finish: (error?: Error) => void }[] = [];
  const store: Store = {
    load: async () => null,
    save: (value) => new Promise((resolve, reject) => writes.push({
      dir: (value as { lastDir: string }).lastDir,
      finish: (error) => (error ? reject(error) : resolve()),
    })),
  };
  return { store, writes, dirs: () => writes.map((w) => w.dir) };
}
const turn = () => new Promise((resolve) => setTimeout(resolve));

test("na dysku zostaje najnowszy stan, a zapisy nie wyprzedzają się", async () => {
  const { store, writes, dirs } = slowStore();
  const settings = new Settings(store);
  for (const dir of ["/f", "/fi", "/film"]) settings.lastDir = dir;
  expect(dirs()).toEqual(["/f"]);                       // następny zapis czeka na koniec pierwszego
  writes[0]!.finish();
  await turn();
  expect(dirs()).toEqual(["/f", "/film"]);
  writes[1]!.finish();
  await turn();
  expect(dirs()).toEqual(["/f", "/film"]);
});

test("błąd zapisu nie blokuje następnych", async () => {
  const { store, writes, dirs } = slowStore();
  const settings = new Settings(store);
  settings.options = { ...DEFAULTS, codec: "ac3" };
  writes[0]!.finish(new Error("brak miejsca"));
  await turn();
  settings.lastDir = "/nowy";
  expect(dirs()).toEqual(["", "/nowy"]);
});
