/** İşçideki Python: çekirdek, paketler ve sunucunun dosyaları. */
import type { PyodideInterface } from "pyodide";
import type { PyBuffer } from "pyodide/ffi";
import { Files } from "./files";
import type { FileList, Need, Role } from "./protocol";

const SITE = "/lib/python3.14/site-packages";
const BASE = ["python_stdlib.zip", "pyodide.asm.wasm"];
/** Görevin gerektirdiği paketler. `site`: FastAPI ve öteki saf Python paketleri */
const PACKAGES: Record<Role, string[]> = {
  sunucu: ["numpy", "scipy", "pydantic_core", "site"],
  yardimci: ["numpy", "scipy", "pydantic_core", "site"],
  is: ["numpy", "scipy"],
  surec: ["numpy", "scipy", "pydantic_core", "site"],
};
const MORE: Partial<Record<Need, string[]>> = { goruntu: ["opencv-python"], pdf: ["pillow", "pdf"], geometri: [] };

const UNPACK = `
def unpack(file):
    import calendar, os, sys, zipfile
    with zipfile.ZipFile(file) as z:
        z.extractall("/")
        for i in z.infolist():  # dosyaların değişme anı korunur
            os.utime("/" + i.filename, (t := calendar.timegm(i.date_time), t))
    os.remove(file)
    if "/proje/backend" not in sys.path:
        sys.path.insert(0, "/proje/backend")
unpack`;

/** Python'dan gelen baytların kopyası */
export function bytesOf(p: PyBuffer): Uint8Array<ArrayBuffer> {
  const b = p.getBuffer("u8");
  const out = new Uint8Array(b.data as Uint8Array);
  b.release();
  return out;
}

export class Python {
  private constructor(
    readonly py: PyodideInterface,
    private readonly list: FileList,
    private readonly files: Files,
    readonly have: Set<Need>,
  ) {}

  static async start(role: Role, list: FileList, report: (done: number, total: number) => void, needs: Need[] = []): Promise<Python> {
    const files = new Files(list, report);
    const full = needs.includes("scipy");
    const packages = { ...list.packages, ...(full ? list.full : {}) };
    const names = PACKAGES[role];
    const fileOf = (n: string) => packages[n]?.file ?? `${n}.zip`;
    files.begin([...BASE, ...names.map(fileOf), ...needs.flatMap((n) => MORE[n] ?? []).map(fileOf)]);

    const dir = new URL(list.dir, self.location.origin).href;
    const { loadPyodide } = (await import(/* @vite-ignore */ `${dir}pyodide.mjs`)) as typeof import("pyodide");
    const py = await loadPyodide({
      indexURL: dir,
      packageBaseUrl: dir,
      stdLibURL: `${dir}python_stdlib.zip`,
      lockFileContents: {
        info: { arch: "wasm32", platform: "emscripten_5_0_3", abi_version: "2026_0", version: list.python, python: "3.14.2" },
        packages: Object.fromEntries(
          Object.entries(packages).map(([name, p]) => [
            name.replace("_", "-"), // yükleyici adları böyle arar
            { name, version: p.version, file_name: p.file, install_dir: "site", sha256: p.sha256, package_type: "package", imports: [], depends: [], unvendored_tests: false },
          ]),
        ),
      },
      env: { HOME: "/tmp" },
      stdout: (t) => console.debug(t),
      stderr: (t) => console.debug(t),
    } as Parameters<typeof loadPyodide>[0]);
    const self_ = new Python(py, list, files, new Set(full ? ["scipy"] : []));
    await self_.install(names);
    return self_;
  }

  /** Python kurtarılamayacak bir hatayla durursa (örneğin bellek yetmezse) çağrılır. */
  fatal(hear: (e: unknown) => void) {
    (this.py as unknown as { _api: { on_fatal?: (e: unknown) => void } })._api.on_fatal = hear;
  }

  /** Adı paket listesinde olmayanlar saf Python arşividir. */
  private async install(names: string[]) {
    const wheels = names.filter((n) => n in this.list.packages).map((n) => n.replace("_", "-"));
    const failed: string[] = [];
    if (wheels.length) await this.py.loadPackage(wheels, { messageCallback() {}, errorCallback: (t) => failed.push(t) });
    if (failed.length) throw new Error(failed.join("\n"));
    for (const n of names.filter((n) => !(n in this.list.packages))) {
      this.py.unpackArchive(await this.files.get(`${n}.zip`), "zip", { extractDir: SITE });
      this.files.drop(`${n}.zip`);
    }
  }

  /** Arşivi kök klasöre açar (sunucunun kodu, belge resimleri). */
  unpack(zip: Uint8Array) {
    this.py.FS.writeFile("/arsiv.zip", zip);
    this.py.runPython(UNPACK)("/arsiv.zip");
  }

  /** Eksik paketleri yükler. `ek` arşivini isteyen verir. */
  async need(needs: Need[], extra: Uint8Array | null) {
    const missing = needs.filter((n) => !this.have.has(n));
    const names = missing.flatMap((n) => MORE[n] ?? []);
    this.files.begin(names.map((n) => this.list.packages[n]?.file ?? `${n}.zip`));
    await this.install(names);
    if (missing.includes("ek") && extra) this.unpack(extra);
    if (missing.includes("geometri")) await this.geometry();
    for (const n of missing) this.have.add(n);
  }

  /** Baskı parçalarının geometri çekirdeği. Python tarafı `igdir.web.solids` */
  private async geometry() {
    const make = (await import(/* @vite-ignore */ new URL(`${this.list.dir}manifold.mjs`, self.location.origin).href)).default as (o: object) => Promise<{ setup(): void }>;
    const kernel = await make({ locateFile: () => `${this.list.dir}manifold.wasm` });
    kernel.setup();
    (globalThis as Record<string, unknown>).igdirManifold = kernel;
  }
}
