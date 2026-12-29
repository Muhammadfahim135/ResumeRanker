import { PenLine } from "lucide-react"
import { useState } from "react"
import { Link } from "react-router"
import { EmptyState, Loaded, PageHeader, Panel } from "@/components/common"
import { ImprovementRunner } from "@/components/improvement-runner"
import { Button } from "@/components/ui/button"
import { useMyProfile } from "./overview"
import { type Target, TargetJob, targetBody } from "./target-job"

export default function MyImprovePage() {
  const [target, setTarget] = useState<Target>({ title: "", text: "" })
  return (
    <>
      <PageHeader title="Resume improvement" description="Clearer wording for what you have really done. Nothing is made up, and you decide what to keep." />
      <Loaded query={useMyProfile()}>
        {(p) => p.resume_id ? <ImprovementRunner resumeId={p.resume_id} body={targetBody(target)} controls={<TargetJob value={target} onChange={setTarget} />} />
          : <Panel><EmptyState icon={PenLine} title="Upload a resume first" action={<Button asChild size="sm"><Link to="/my/resumes">Upload</Link></Button>} /></Panel>}
      </Loaded>
    </>
  )
}
