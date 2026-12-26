/** Tarayıcı kimliğinden okunur ad. Sıra önemli: Edge ve Opera, Chrome adını da taşır */
export function browserName(agent: string): string {
  const browser = ([["Edg", "Edge"], ["OPR/", "Opera"], ["Firefox/", "Firefox"], ["Chrome/", "Chrome"], ["CriOS/", "Chrome"], ["Safari/", "Safari"]] as const).find(([k]) => agent.includes(k))?.[1];
  const system = ([["Android", "Android"], ["iPhone", "iPhone"], ["iPad", "iPad"], ["Windows", "Windows"], ["Mac OS X", "macOS"], ["CrOS", "ChromeOS"], ["Linux", "Linux"]] as const).find(([k]) => agent.includes(k))?.[1];
  return [browser, system].filter(Boolean).join(", ") || agent.split(" ")[0].slice(0, 40) || "Bilinmeyen istemci";
}
