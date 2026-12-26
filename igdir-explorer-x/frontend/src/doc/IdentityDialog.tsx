import { Plus, X } from "lucide-react";
import { type FormEvent, useState } from "react";
import { Button, Field, IconButton } from "@/ui/controls";
import { Dialog } from "@/ui/surface";
import { type Identity, useIdentity } from "./data";

const FIELDS = [
  { key: "team", label: "Takım adı", max: 120 },
  { key: "school", label: "Okul ya da kurum", max: 160 },
  { key: "advisor", label: "Danışman", max: 120 },
  { key: "event", label: "Yarışma ya da etkinlik", max: 160 },
] as const;

/** Belge kapaklarında görünen takım bilgileri */
export function IdentityDialog({ open, value, onClose }: { open: boolean; value: Identity; onClose: () => void }) {
  return (
    <Dialog open={open} onClose={onClose} title="Kapak bilgileri" width={560}>
      <Form value={value} onClose={onClose} />
    </Dialog>
  );
}

function Form({ value, onClose }: { value: Identity; onClose: () => void }) {
  const [q, setQ] = useState(value);
  const [save, busy] = useIdentity();
  const member = (i: number, part: Partial<Identity["members"][number]>) => setQ({ ...q, members: q.members.map((m, j) => (j === i ? { ...m, ...part } : m)) });
  const submit = async (e: FormEvent) => {
    e.preventDefault();
    if (await save({ ...q, members: q.members.filter((m) => m.name.trim()) })) onClose();
  };
  return (
    <form onSubmit={(e) => void submit(e)} className="space-y-4">
      <p>Belgelerin kapağında ve ön tasarım raporunda görünür. Bilgiler yalnız {__WEB__ ? "bu tarayıcıda" : "bu sunucuda"} saklanır.</p>
      <div className="grid gap-3 sm:grid-cols-2">
        {FIELDS.map((f) => (
          <Field key={f.key} label={f.label} maxLength={f.max} value={q[f.key]} onChange={(e) => setQ({ ...q, [f.key]: e.target.value })} />
        ))}
      </div>
      <fieldset>
        <legend className="mb-1.5 text-[13px] font-semibold text-ink">Ekip</legend>
        <div className="space-y-2">
          {q.members.map((m, i) => (
            <div key={i} className="flex items-center gap-2">
              <Field aria-label={`${i + 1}. üyenin adı`} label={<span className="sr-only">Ad</span>} placeholder="Ad soyad" maxLength={80} value={m.name} onChange={(e) => member(i, { name: e.target.value })} className="min-w-0 flex-1" />
              <Field aria-label={`${i + 1}. üyenin görevi`} label={<span className="sr-only">Görev</span>} placeholder="Görevi" maxLength={80} value={m.role} onChange={(e) => member(i, { role: e.target.value })} className="min-w-0 flex-1" />
              <IconButton label={`${m.name || `${i + 1}. üye`}, çıkar`} onClick={() => setQ({ ...q, members: q.members.filter((_, j) => j !== i) })}>
                <X className="size-4" />
              </IconButton>
            </div>
          ))}
          {q.members.length < 30 && (
            <Button size="sm" variant="quiet" icon={<Plus className="size-4" />} onClick={() => setQ({ ...q, members: [...q.members, { name: "", role: "" }] })}>
              Üye ekle
            </Button>
          )}
        </div>
      </fieldset>
      <div className="flex justify-end gap-2 border-t border-line pt-4">
        <Button variant="quiet" onClick={onClose}>
          Vazgeç
        </Button>
        <Button type="submit" variant="primary" busy={busy}>
          Kaydet
        </Button>
      </div>
    </form>
  );
}
