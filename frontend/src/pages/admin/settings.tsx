import { useQuery } from "@tanstack/react-query"
import { useState } from "react"
import { Loaded, PageHeader, Panel } from "@/components/common"
import { Field } from "@/components/fields"
import { Button } from "@/components/ui/button"
import { Input } from "@/components/ui/input"
import { Switch } from "@/components/ui/switch"
import { totalWeight, WeightsEditor } from "@/components/weights-editor"
import { api } from "@/lib/api"
import { useAction } from "@/lib/queries"
import type { Weights } from "@/lib/types"

interface PlatformSettings { registration_open: boolean; default_weights: Weights; max_upload_mb: number }

export default function AdminSettingsPage() {
  const query = useQuery({ queryKey: ["platform-settings"], queryFn: ({ signal }) => api.get<PlatformSettings>("/admin/settings", undefined, signal), staleTime: Infinity })
  return (
    <>
      <PageHeader title="Platform settings" />
      <Loaded query={query}>{(s) => <Form key={JSON.stringify(s)} initial={s} />}</Loaded>
    </>
  )
}

function Form({ initial }: { initial: PlatformSettings }) {
  const [s, setS] = useState(initial)
  const save = useAction(() => api.put("/admin/settings", s), { success: "Settings saved" })
  const valid = totalWeight(s.default_weights) > 0 && s.max_upload_mb >= 1 && s.max_upload_mb <= 50
  return (
    <div className="max-w-2xl space-y-6">
      <Panel title="Access and uploads">
        <div className="space-y-5">
          <label className="flex items-center justify-between gap-6 text-sm"><span><span className="font-medium">Open registration</span><span className="block text-muted-foreground">When off, only administrators can create accounts.</span></span><Switch checked={s.registration_open} onCheckedChange={(registration_open) => setS({ ...s, registration_open })} /></label>
          <Field label="Largest file, in MB" hint="Between 1 and 50." className="max-w-40">{(p) => <Input type="number" min={1} max={50} value={s.max_upload_mb || ""} onChange={(e) => setS({ ...s, max_upload_mb: Number(e.target.value) })} {...p} />}</Field>
        </div>
      </Panel>
      <Panel title="Default matching weights" description="For recruiters who have not set their own. Existing scores are marked as out of date and change only when a screening is run again.">
        <WeightsEditor value={s.default_weights} onChange={(default_weights) => setS({ ...s, default_weights })} />
      </Panel>
      <Button disabled={!valid || save.isPending || JSON.stringify(s) === JSON.stringify(initial)} onClick={() => save.mutate()}>Save settings</Button>
    </div>
  )
}
