import { QueryClient, QueryObserver } from "@tanstack/react-query";
import { describe, expect, test, vi } from "vitest";
import { change } from "@/lib/change";

const later = <T>(value: T, ms: number) => new Promise<T>((ok) => setTimeout(() => ok(value), ms));

describe("change", () => {
  test("istekleri sırayla gönderir, ekrana yalnız sonuncusunu yazar", async () => {
    const client = new QueryClient();
    const seen: unknown[] = [];
    const sent: string[] = [];
    client.getQueryCache().subscribe((e) => e.type === "updated" && e.action.type === "success" && seen.push(client.getQueryData(["a"])));
    const send = (v: string, ms: number) => () => (sent.push(v), later(v, ms));
    // İlk isteğin yanıtı ikincininkinden uzun sürer
    const first = change(client, ["a"], send("eski", 30));
    const second = change(client, ["a"], send("yeni", 1));
    await later(null, 5);
    expect(sent).toEqual(["eski"]);
    await Promise.all([first, second]);
    expect(sent).toEqual(["eski", "yeni"]);
    expect(seen).toEqual(["yeni"]);
  });

  test("değişiklikten önce başlayan okuma sonucu geri almaz", async () => {
    const client = new QueryClient();
    const stop = new QueryObserver(client, { queryKey: ["b"], queryFn: () => later("eski", 25), initialData: "ilk", staleTime: 0 }).subscribe(() => {});
    await change(client, ["b"], () => later("yeni", 5));
    await later(null, 40);
    expect(client.getQueryData(["b"])).toBe("yeni");
    stop();
  });

  test("başarısız istek hatayı iletir, sıradakini engellemez ve durumu sunucudan yeniletir", async () => {
    const client = new QueryClient();
    const read = vi.fn(() => Promise.resolve("sunucudaki"));
    const stop = new QueryObserver(client, { queryKey: ["c"], queryFn: read, initialData: "ilk", staleTime: Infinity }).subscribe(() => {});
    const fail = () => Promise.reject(new Error("olmaz"));
    await expect(change(client, ["c"], fail)).rejects.toThrow("olmaz");
    await vi.waitFor(() => expect(client.getQueryData(["c"])).toBe("sunucudaki"));
    const [bad, good] = await Promise.allSettled([change(client, ["c"], fail), change(client, ["c"], () => later("sonraki", 1))]);
    expect([bad.status, good.status]).toEqual(["rejected", "fulfilled"]);
    expect(client.getQueryData(["c"])).toBe("sonraki");
    expect(read).toHaveBeenCalledTimes(1);
    stop();
  });
});
