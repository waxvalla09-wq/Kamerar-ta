import type { ComponentType, SVGProps } from "react";
import { CameraIcon, CommandIcon, DocsIcon, GuideIcon, LabIcon, LiveIcon, MerakIcon, PartsIcon, SimIcon, SoftwareIcon, SystemIcon } from "./icons";

export interface NavItem {
  path: string;
  label: string;
  title: string;
  icon: ComponentType<SVGProps<SVGSVGElement>>;
}

export const NAV: NavItem[] = [
  { path: "/", label: "Komuta", title: "Komuta merkezi", icon: CommandIcon },
  { path: "/laboratuvar", label: "Rover", title: "Rover laboratuvarı", icon: LabIcon },
  { path: "/kamera", label: "Kamera", title: "Kamera merkezi", icon: CameraIcon },
  { path: "/simulasyon", label: "Simülasyon", title: "Simülasyon ve dijital ikiz", icon: SimIcon },
  { path: "/merak5", label: "MERAK-5", title: "MERAK-5 karar motoru", icon: MerakIcon },
  { path: "/malzeme", label: "Malzeme", title: "Malzeme ve satın alma", icon: PartsIcon },
  { path: "/uretim", label: "Üretim", title: "Üretim ve montaj kılavuzu", icon: GuideIcon },
  { path: "/yazilim", label: "Yazılım", title: "Yazılım merkezi", icon: SoftwareIcon },
  { path: "/canli", label: "Canlı", title: "Canlı operasyon", icon: LiveIcon },
  { path: "/belgeler", label: "Belgeler", title: "Belge ve rapor merkezi", icon: DocsIcon },
  { path: "/sistem", label: "Sistem", title: "Sistem ve güvenlik", icon: SystemIcon },
];

/** Menüde ayrı düğmesi olmayan alt sayfalar */
const SUB: Record<string, string> = { "/uretim/parcalar": "Baskı parçaları" };

export const titleOf = (pathname: string) => SUB[pathname] ?? NAV.find((n) => (n.path === "/" ? pathname === "/" : pathname.startsWith(n.path)))?.title;
