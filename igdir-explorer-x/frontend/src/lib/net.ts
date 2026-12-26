/**
 * Sunucuya giden yol. Asıl sürümde ağdır. Web sürümünde sunucu sayfanın içindeki işçidedir, `web/boot.ts` bunların yerine geçer.
 */
export interface Socket {
  readonly readyState: number;
  onopen: (() => void) | null;
  onmessage: ((e: { data: string }) => void) | null;
  onclose: ((e: { code: number }) => void) | null;
  send(text: string): void;
  close(): void;
}

export const OPEN = 1;

export const net = {
  request: (path: string, init: RequestInit): Promise<Response> => fetch(path, init),
  socket: (path: string): Socket => new WebSocket(`${location.protocol === "https:" ? "wss" : "ws"}://${location.host}${path}`) as unknown as Socket,
};
