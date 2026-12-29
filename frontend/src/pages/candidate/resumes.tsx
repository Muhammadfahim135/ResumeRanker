import { PageHeader, Panel } from "@/components/common"
import { Uploader } from "@/components/uploader"
import { ResumeTable } from "@/pages/recruiter/resumes"

export default function MyResumesPage() {
  return (
    <>
      <PageHeader title="My resumes" description="The newest one is used for your profile, analysis and suggestions." />
      <Panel className="mb-6"><Uploader single reviewPath="/my/resumes" /></Panel>
      <ResumeTable reviewPath="/my/resumes" />
    </>
  )
}
