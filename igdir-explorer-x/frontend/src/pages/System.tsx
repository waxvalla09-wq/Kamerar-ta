import { Download } from "lucide-react";
import { type ReactNode, useEffect } from "react";
import { useSearchParams } from "react-router";
import { Code, Rich } from "@/doc/Text";
import { api } from "@/lib/api";
import { download } from "@/lib/download";
import { cx, fmt } from "@/lib/format";
import { glName, glSoft } from "@/lib/gl";
import { Audit } from "@/system/Audit";
import { type Finding, useSecurity, useSystem } from "@/system/data";
import { PasswordForm } from "@/system/Password";
import { RoverAddress } from "@/system/Rover";
import { Sessions } from "@/system/Sessions";
import { Button } from "@/ui/controls";
import { Row, Trend } from "@/ui/readouts";
import { LevelIcon, LoadError, Loading, Page, useAction } from "@/ui/surface";

const long = (s: number) => {
  const [d, h, m] = [Math.floor(s / 86400), Math.floor((s % 86400) / 3600), Math.floor((s % 3600) / 60)];
  return d ? `${d} gün ${h} saat` : h ? `${h} saat ${m} dk` : m ? `${m} dk` : `${Math.floor(s)} sn`;
};

export default function SystemPage() {
  const security = useSecurity();
  const [params] = useSearchParams();
  const part = params.get("bolum");
  useEffect(() => {
    // Öteki sayfalar doğrudan bir bölüme bağlanır: /sistem?bolum=rover
    if (part && security.data) document.getElementById(part)?.scrollIntoView({ block: "start" });
  }, [part, security.data !== undefined]); // eslint-disable-line react-hooks/exhaustive-deps
  if (security.error)
    return (
      <Page title="Sistem ve güvenlik">
        <LoadError error={security.error} retry={() => void security.refetch()} />
      </Page>
    );
  if (!security.data) return <Loading className="h-full">Sunucu denetleniyor</Loading>;
  const { checks, options, password_locked } = security.data;
  const open = checks.filter((c) => c.level === "warning" || c.level === "critical").length;
  return (
    <Page title="Sistem ve güvenlik" lead={open ? `Güvenlik denetiminde ${open} konu düzeltilmeyi bekliyor.` : "Güvenlik denetiminde düzeltilmesi gereken bir konu yok."}>
      <div className="space-y-14">
        <Section id="guvenlik" title="Güvenlik denetimi" text="Çalışan sunucudan okunur.">
          <Findings list={checks} />
        </Section>
        <Section id="parola" title="Parola" text="Değişince bu oturum dışındakiler kapanır, açık hareket izni düşer.">
          <PasswordForm locked={password_locked} />
        </Section>
        <Section id="oturumlar" title="Açık oturumlar" text="Tanımadığınız biri varsa oturumunu kapatın ve parolayı değiştirin.">
          <Sessions />
        </Section>
        <Section id="rover" title="Rover bağlantısı" text="Rover bilgisayarındaki ROS 2 köprüsü (rosbridge).">
          <RoverAddress />
        </Section>
        <Section id="sunucu" title="Sunucu" text="Bu platformu çalıştıran bilgisayar. Rover'ın bilgisayarı değildir.">
          <Server />
        </Section>
        <Section id="yedek" title="Yedek" text="Parola, oturumlar ve denetim kaydı yedeğe girmez.">
          <Backup />
        </Section>
        <Section id="kayit" title="Denetim kaydı" text="Girişler, kip değişiklikleri, hareket izni ve acil durdurmalar.">
          <Audit />
        </Section>
        <Section id="ayarlar" title="Ayar dosyası" text="Güvenliği etkiledikleri için buradan değiştirilmez.">
          <p className="max-w-[78ch] text-[13px] leading-5 text-soft">
            <Rich>{"Sunucunun bilgisayarında `igdir-explorer-x/.env` dosyasını düzenleyin, sonra sunucuyu yeniden başlatın."}</Rich>
          </p>
          <div className="mt-3 overflow-x-auto">
            <table className="table min-w-[640px]">
              <thead>
                <tr>
                  <th className="w-[290px]">Ayar</th>
                  <th className="w-[210px]">Şimdiki değer</th>
                  <th>Ne işe yarar</th>
                </tr>
              </thead>
              <tbody>
                {options.map((o) => (
                  <tr key={o.name}>
                    <td className="font-mono text-[12.5px] text-ice">{o.name}</td>
                    <td className="num text-ink [overflow-wrap:anywhere]">{o.value}</td>
                    <td className="text-soft">{o.text}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </Section>
      </div>
    </Page>
  );
}

function Section({ id, title, text, children }: { id: string; title: string; text: string; children: ReactNode }) {
  return (
    <section id={id} aria-label={title} className="grid scroll-mt-6 gap-x-12 gap-y-4 border-t border-line pt-6 lg:grid-cols-[232px_minmax(0,1fr)]">
      <header className="self-start lg:sticky lg:top-6">
        <h2 className="text-[16px] font-semibold leading-6 text-ink">{title}</h2>
        <p className="mt-1 max-w-[60ch] text-[13px] leading-5 text-soft">{text}</p>
      </header>
      <div className="min-w-0">{children}</div>
    </section>
  );
}

/** Yapılacak bir şey olanlar açıklamasıyla, sorunsuz olanlar altta iki sütunda */
function Findings({ list }: { list: Finding[] }) {
  const todo = list.filter((c) => c.level !== "success");
  const good = list.filter((c) => c.level === "success");
  return (
    <>
      <ul>
        {todo.map((c) => (
          <Item key={c.id} c={c} className="border-b border-line py-3.5 first:pt-0" />
        ))}
      </ul>
      <ul className={cx("grid gap-x-10 gap-y-4 md:grid-cols-2", todo.length > 0 && "mt-5")}>
        {good.map((c) => (
          <Item key={c.id} c={c} />
        ))}
      </ul>
    </>
  );
}

const Item = ({ c, className }: { c: Finding; className?: string }) => (
  <li className={cx("flex gap-3", className)}>
    <LevelIcon level={c.level} className="mt-[3px]" />
    <div className="min-w-0">
      <p className="text-[14px] font-medium leading-[22px] text-ink">
        <Rich>{c.title}</Rich>
      </p>
      <p className="max-w-[80ch] text-[13px] leading-5 text-soft">
        <Rich>{c.text}</Rich>
      </p>
      {c.fix && (
        <p className="mt-1 max-w-[80ch] text-[13px] leading-5 text-ink">
          <Rich>{c.fix}</Rich>
        </p>
      )}
    </div>
  </li>
);

function Server() {
  const q = useSystem();
  if (q.error) return <LoadError error={q.error} retry={() => void q.refetch()} />;
  if (!q.data) return <Loading className="p-4" />;
  const s = q.data;
  const soft = glSoft();
  const line = (k: "cpu" | "ram" | "loop") => s.trail.map((p) => ({ t: p.t, v: p[k] }));
  return (
    <>
      <div className="grid gap-x-10 gap-y-6 md:grid-cols-3">
        <Trend title="İşlemci" points={line("cpu")} unit="%" digits={0} ceil={100} />
        <Trend title="Bellek" points={line("ram")} unit="%" digits={0} ceil={100} color="var(--color-s3)" />
        <Trend title="Telemetri döngüsünün yükü" points={line("loop")} unit="%" digits={0} ceil={100} color="var(--color-s2)" />
      </div>
      <p className="mt-2 text-[12.5px] leading-[18px] text-faint">Döngü saniyede 20 kez çalışır. Yük %100'e yaklaşırsa simülasyon gecikir: zaman hızını düşürün.</p>
      <div className="mt-5 grid gap-x-10 md:grid-cols-2">
        <div className="min-w-0">
          <Row label="Çalışma süresi">{long(s.uptime_s)}</Row>
          <Row label="Açık ekran">{s.clients}</Row>
          <Row label="Platform sürümü">{s.version}</Row>
          <Row label="Python">{s.python}</Row>
          <Row label="İşletim sistemi">{s.os}</Row>
        </div>
        <div className="min-w-0 max-md:border-t max-md:border-line/70">
          <Row label="İşlemci çekirdeği">{s.cpu_count}</Row>
          <Row label="Sunucunun kullandığı bellek">
            {fmt(s.process_mb)} MB / {fmt(s.ram_total_gb, 1)} GB
          </Row>
          <Row label="Boş disk">
            {fmt(s.disk_free_gb, 1)} / {fmt(s.disk_total_gb, 1)} GB
          </Row>
          <Row label="Veri klasörü">
            <span title={s.data_dir}>{s.data_dir}</span>
          </Row>
          <Row label="Bu tarayıcıda 3B çizim">
            <span className={cx(soft && "text-amber")} title={glName()}>
              {!glName() ? "WebGL yok" : soft ? "yazılımla, yavaş" : "ekran kartıyla"}
            </span>
          </Row>
        </div>
      </div>
      {soft && <p className="mt-2 max-w-[78ch] text-[12.5px] leading-[18px] text-faint">3B sahneler işlemciyle çiziliyor. Tarayıcı ayarlarından donanım hızlandırmayı açınca akıcılaşır.</p>}
    </>
  );
}

function Backup() {
  const s = useSystem().data;
  const [save, busy] = useAction(async () => download(await api.blob("/api/system/backup"), `igdir-explorer-x-yedek-${new Date().toLocaleDateString("sv")}.db`));
  return (
    <div className="max-w-[720px] text-[13px] leading-5 text-soft">
      <p>
        {s ? `${s.records.missions} görev kaydı, ${s.records.scripts} betik, malzeme seçimleri, montaj notları ve kapak bilgileri tek dosyada iner (${fmt(s.db_mb, 1)} MB).` : "Görev kayıtları, betikler, malzeme seçimleri, montaj notları ve kapak bilgileri tek dosyada iner."}
      </p>
      <Button className="mt-3" busy={busy} icon={<Download className="size-4" />} onClick={() => void save()}>
        Yedeği indir
      </Button>
      <p className="mb-2 mt-5">Geri yüklemek için sunucunun bilgisayarında çalıştırın. Önceki veri ayrı bir dosyada saklanır.</p>
      <Code>{"cd igdir-explorer-x/backend\nuv run python -m igdir.cli restore yedek.db"}</Code>
    </div>
  );
}
