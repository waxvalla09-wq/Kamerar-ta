import { useState } from "react";
import { Link } from "react-router";
import { Code } from "@/doc/Text";
import { useTelemetry } from "@/stores/telemetry";
import { Segmented } from "@/ui/controls";

const WAYS = {
  rover: { label: "Gerçek rover", text: "Rover'daki bilgisayarda çalıştırın. Hizmet kuruluysa rover açılınca kendiliğinden başlar.", code: "ros2 launch igdir_bringup rover.launch.py" },
  sanal: { label: "Kart olmadan", text: "ROS 2 kurulu herhangi bir bilgisayarda. Kartların yazılımı bilgisayarda çalışır, motor ve sensörler sanaldır.", code: "ros2 launch igdir_bringup rover.launch.py kaynak:=sanal" },
  gazebo: { label: "Gazebo", text: "ROS 2 ve Gazebo kurulu bilgisayarda. Rover'ın bütün yazılımı simülasyondaki rover'ı sürer.", code: "ros2 launch igdir_bringup sim.launch.py" },
  sahte: { label: "ROS 2 olmadan", text: __WEB__ ? "Projenin kurulu olduğu bilgisayarda, siteyi de o bilgisayarda açarak. Aynı mesajları gönderen küçük bir program rover'ın yerine geçer." : "Bu bilgisayarda, platformun klasöründe. Aynı mesajları gönderen küçük bir program rover'ın yerine geçer. Ekranı tanımak ve denemek içindir.", code: "cd igdir-explorer-x\npython3 yonet.py sahte-rover" },
} as const;
type Way = keyof typeof WAYS;

/** Canlı kipte rover'a ulaşılamıyorsa haritanın ortasında ne yapılacağını anlatır */
export function NoLink() {
  const link = useTelemetry((s) => s.link);
  const [way, setWay] = useState<Way>("rover");
  return (
    <div className="absolute inset-0 z-20 grid place-items-center overflow-y-auto bg-void/70 p-4">
      <div className="w-full max-w-[580px] rounded-[8px] border border-line-strong bg-plate px-5 py-4 text-[13px] leading-5 text-soft shadow-[0_24px_60px_rgb(0_0_0/0.5)]">
        <h2 className="text-[16px] font-semibold text-ink">Rover bekleniyor</h2>
        <p className="mt-1">
          Aranan adres <code className="font-mono text-[12.5px] text-ice">{link?.url ?? "bilinmiyor"}</code>. Platform bağlanana kadar kendiliğinden yeniden dener.
        </p>
        {__WEB__ && <p className="mt-1.5">Web sürümü yalnız wss:// ile başlayan bir adrese ya da bu cihazdaki (127.0.0.1) köprüye bağlanabilir. Rover'ı izler ve durdurur, hareket komutu göndermez.</p>}
        {link?.error && <p className="mt-1.5 break-words text-[12.5px] leading-[18px] text-alert">{link.error}</p>}
        <ol className="mt-3 space-y-3">
          <li>
            <p className="mb-2 font-medium text-ink">1. Rover yazılımını başlatın</p>
            <Segmented label="Nerede çalışacak" value={way} onChange={setWay} options={(Object.keys(WAYS) as Way[]).map((w) => ({ value: w, label: WAYS[w].label }))} />
            <p className="my-2">{WAYS[way].text}</p>
            <Code>{WAYS[way].code}</Code>
          </li>
          <li>
            <p className="font-medium text-ink">2. Adresi denetleyin</p>
            <p className="mt-1">
              Rover başka bir bilgisayardaysa adresini{" "}
              <Link to="/sistem?bolum=rover" className="text-cyan hover:underline">
                Sistem sayfasına
              </Link>{" "}
              yazın. Bağlantıyı kaydetmeden önce orada deneyebilirsiniz.
            </p>
          </li>
        </ol>
        <p className="mt-3">
          Kurulum adımları{" "}
          <Link to="/uretim?adim=yazilim" className="text-cyan hover:underline">
            üretim kılavuzunda
          </Link>
          .
        </p>
      </div>
    </div>
  );
}
