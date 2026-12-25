import { afterEach, beforeEach, describe, expect, test, vi } from "vitest";
import { api, ApiError, stream } from "@/lib/api";
import { useSession } from "@/stores/session";

const answer = vi.fn<typeof fetch>();
beforeEach(() => vi.stubGlobal("fetch", answer));
afterEach(() => {
  vi.unstubAllGlobals();
  answer.mockReset();
});
const json = (status: number, body: unknown) => new Response(JSON.stringify(body), { status });
const failure = async (p: Promise<unknown>) => {
  const e = await p.then(() => null, (e: unknown) => e);
  expect(e).toBeInstanceOf(ApiError);
  return e as ApiError;
};

describe("istekler", () => {
  test("her istek CSRF başlığını taşır", async () => {
    answer.mockResolvedValue(json(200, { ok: true }));
    await api.post("/api/x", { a: 1 });
    const [, init] = answer.mock.calls[0];
    expect(init).toMatchObject({ method: "POST", body: '{"a":1}', credentials: "same-origin", headers: { "X-Requested-With": "igdir", "Content-Type": "application/json" } });
  });
  test("sunucunun iletisi ve ek bilgisi hataya taşınır", async () => {
    answer.mockResolvedValue(json(429, { detail: { code: "locked", message: "30 saniye bekleyin.", retry_after: 30 } }));
    expect(await failure(api.post("/api/auth/login"))).toMatchObject({ status: 429, code: "locked", message: "30 saniye bekleyin.", info: { retry_after: 30 } });
  });
  test("doğrulama hatasında İngilizce ayrıntı gösterilmez", async () => {
    answer.mockResolvedValue(json(422, { detail: [{ msg: "Input should be a valid number" }] }));
    expect((await failure(api.put("/api/x"))).message).toBe("Girilen değerlerden biri geçersiz.");
  });
  test("JSON olmayan hata ve kapalı sunucu", async () => {
    answer.mockResolvedValue(new Response("<h1>Bad gateway</h1>", { status: 502 }));
    expect((await failure(api.get("/api/x"))).message).toBe("Sunucu hatası (502).");
    answer.mockRejectedValue(new TypeError("fetch failed"));
    expect(await failure(api.get("/api/x"))).toMatchObject({ status: 0, code: "offline" });
  });
  test("oturum düşünce giriş ekranına dönülür, yanlış parolada dönülmez", async () => {
    useSession.setState({ status: "active", expired: false });
    answer.mockResolvedValue(json(401, { detail: { code: "wrong_password", message: "Parola hatalı." } }));
    await failure(api.post("/api/auth/login"));
    expect(useSession.getState().status).toBe("active");
    answer.mockResolvedValue(json(401, { detail: { code: "no_session", message: "Oturum yok." } }));
    await failure(api.get("/api/x"));
    expect(useSession.getState()).toMatchObject({ status: "anonymous", expired: true });
  });
});

test("akış, satır ve harf ortasından bölünse de eksiksiz okunur", async () => {
  const bytes = new TextEncoder().encode('{"t":"print","text":"ölçüm ığüş"}\n{"t":"plot","value":1}\n{"t":"end"}');
  for (const size of [1, 3, 7, 1000]) {
    const body = new ReadableStream({
      start(c) {
        for (let i = 0; i < bytes.length; i += size) c.enqueue(bytes.slice(i, i + size));
        c.close();
      },
    });
    answer.mockResolvedValueOnce(new Response(body));
    const rows: unknown[] = [];
    await stream("/api/scripts/run", {}, (r) => rows.push(...r));
    expect(rows, `${size} baytlık parçalar`).toEqual([{ t: "print", text: "ölçüm ığüş" }, { t: "plot", value: 1 }, { t: "end" }]);
  }
});
