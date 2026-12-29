import { Download, Loader2 } from "lucide-react"
import { useState } from "react"
import { toast } from "sonner"
import { Button } from "@/components/ui/button"
import { DropdownMenu, DropdownMenuCheckboxItem, DropdownMenuContent, DropdownMenuItem, DropdownMenuSeparator, DropdownMenuTrigger } from "@/components/ui/dropdown-menu"
import { download, errorMessage } from "@/lib/api"

export const FORMATS = [
  { value: "pdf", label: "PDF document" },
  { value: "xlsx", label: "Excel workbook" },
  { value: "csv", label: "CSV file" },
]

export function useDownload() {
  const [busy, setBusy] = useState(false)
  const start = async (path: string, query?: Parameters<typeof download>[1]) => {
    setBusy(true)
    try {
      await download(path, query)
    } catch (error) {
      toast.error(errorMessage(error))
    } finally {
      setBusy(false)
    }
  }
  return { busy, start }
}

export function DownloadMenu({ path, query, label = "Export", disabled, contacts }: {
  path: string
  query?: Parameters<typeof download>[1]
  label?: string
  disabled?: boolean
  /** The report can hold contact details. They are left out unless someone asks for them. */
  contacts?: boolean
}) {
  const { busy, start } = useDownload()
  const [include, setInclude] = useState(false)
  return (
    <DropdownMenu>
      <DropdownMenuTrigger asChild>
        <Button variant="outline" disabled={busy || disabled}>
          {busy ? <Loader2 className="animate-spin" /> : <Download />}
          {label}
        </Button>
      </DropdownMenuTrigger>
      <DropdownMenuContent align="end">
        {contacts && (
          <>
            <DropdownMenuCheckboxItem checked={include} onCheckedChange={setInclude} onSelect={(e) => e.preventDefault()}>
              Include contact details
            </DropdownMenuCheckboxItem>
            <DropdownMenuSeparator />
          </>
        )}
        {FORMATS.map((f) => (
          <DropdownMenuItem key={f.value} onSelect={() => void start(path, { ...query, ...(include && { contacts: true }), format: f.value })}>
            {f.label}
          </DropdownMenuItem>
        ))}
      </DropdownMenuContent>
    </DropdownMenu>
  )
}
