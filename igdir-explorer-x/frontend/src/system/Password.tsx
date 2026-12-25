import { Check, Circle, Eye, EyeOff } from "lucide-react";
import { useQueryClient } from "@tanstack/react-query";
import { type FormEvent, useState } from "react";
import { api } from "@/lib/api";
import { cx } from "@/lib/format";
import { Button, Field } from "@/ui/controls";
import { Note, useAction } from "@/ui/surface";

const MIN = 10;

export function PasswordForm({ locked }: { locked: boolean }) {
  const client = useQueryClient();
  const [q, setQ] = useState({ current: "", next: "", again: "" });
  const [show, setShow] = useState(false);
  const [save, busy] = useAction(async () => {
    await api.post("/api/auth/password", { current: q.current, new: q.next });
    setQ({ current: "", next: "", again: "" });
    await client.invalidateQueries({ queryKey: ["system"] });
  }, "Parola değiştirildi, öteki oturumlar kapatıldı.");
  if (locked)
    return (
      <Note title="Parola dosyadan yönetiliyor" className="max-w-[720px]">
        Sunucunun bilgisayarında <code className="font-mono text-[12.5px] text-ice">python -m igdir.cli hash-password</code> komutuyla yeni bir özet üretin ve <code className="font-mono text-[12.5px] text-ice">IGDIR_ADMIN_PASSWORD_HASH</code> değerini değiştirin.
      </Note>
    );
  const long = q.next.length >= MIN;
  const fresh = q.next !== "" && q.next !== q.current;
  const same = q.next !== "" && q.next === q.again;
  const submit = (e: FormEvent) => {
    e.preventDefault();
    if (long && fresh && same) void save();
  };
  const type = show ? "text" : "password";
  return (
    <form onSubmit={submit} className="max-w-[860px]">
      {/* Parola yöneticisi kaydı bu adla tutar */}
      <input type="text" name="username" autoComplete="username" value="operatör" readOnly hidden />
      <div className="grid gap-3 md:grid-cols-3">
        <Field label="Şimdiki parola" type={type} autoComplete="current-password" maxLength={256} value={q.current} onChange={(e) => setQ({ ...q, current: e.target.value })} />
        <Field label="Yeni parola" type={type} autoComplete="new-password" maxLength={256} value={q.next} onChange={(e) => setQ({ ...q, next: e.target.value })} />
        <Field label="Yeni parola, tekrar" type={type} autoComplete="new-password" maxLength={256} value={q.again} onChange={(e) => setQ({ ...q, again: e.target.value })} />
      </div>
      <div className="mt-3 flex flex-wrap items-center gap-x-6 gap-y-3">
        <ul className="flex flex-wrap gap-x-5 gap-y-1 text-[12.5px] leading-5">
          <Rule ok={long}>En az {MIN} karakter</Rule>
          <Rule ok={fresh}>Eskisinden farklı</Rule>
          <Rule ok={same}>İki yazım aynı</Rule>
        </ul>
        <div className="ml-auto flex items-center gap-2 max-md:ml-0">
          <Button variant="quiet" icon={show ? <EyeOff className="size-4" /> : <Eye className="size-4" />} onClick={() => setShow(!show)}>
            {show ? "Gizle" : "Göster"}
          </Button>
          <Button type="submit" variant="primary" busy={busy} disabled={!q.current || !long || !fresh || !same}>
            Parolayı değiştir
          </Button>
        </div>
      </div>
    </form>
  );
}

const Rule = ({ ok, children }: { ok: boolean; children: React.ReactNode }) => (
  <li className={cx("flex items-center gap-1.5 transition-colors", ok ? "text-good" : "text-faint")}>
    {ok ? <Check className="size-3.5" strokeWidth={2.6} /> : <Circle className="size-3" />}
    {children}
  </li>
);
