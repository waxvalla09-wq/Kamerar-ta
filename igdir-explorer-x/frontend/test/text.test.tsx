import { existsSync } from "node:fs";
import { resolve } from "node:path";
import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, test } from "vitest";
import { Rich, units } from "@/doc/Text";
import { COMMAND_TEXT, LINKS, listenerOf, NODES } from "@/live/graph";

const html = (s: string) => renderToStaticMarkup(<Rich>{s}</Rich>);

describe("metin", () => {
  test("kod, kalın ve bağlantı", () => {
    const h = html("`.env` dosyası **önemli**, [kaynak](https://ornek.org/a)");
    expect(h).toContain(">.env</code> dosyası <strong");
    expect(h).toContain('href="https://ornek.org/a"');
  });
  test("metinden etiket ya da betik bağlantısı çıkmaz", () => {
    expect(html("<img src=x onerror=alert(1)>")).not.toContain("<img");
    expect(html("[tıkla](javascript:alert(1))")).not.toContain("<a");
  });
  test("birim satır sonunda sayıdan ayrılmaz", () => {
    expect(units("12 V ve 5 Ah, 3 adım")).toBe("12\u00a0V ve 5\u00a0Ah, 3 adım");
  });
});

describe("ROS 2 şeması", () => {
  const root = resolve(import.meta.dirname, "../..");
  test("her bağlantı var olan düğümler arasındadır", () => {
    const ids = new Set(NODES.map((n) => n.id));
    for (const l of LINKS) expect([ids.has(l.from), ids.has(l.to)], `${l.from} → ${l.to}`).toEqual([true, true]);
  });
  test("düğümlerin gösterdiği kaynak dosyalar durur", () => {
    for (const n of NODES) if (n.file) expect(existsSync(resolve(root, n.file)), n.file).toBe(true);
  });
  test("açıklanan her komutu dinleyen bir düğüm vardır", () => {
    for (const topic of Object.keys(COMMAND_TEXT)) expect(listenerOf(topic), topic).not.toBe("—");
  });
});
