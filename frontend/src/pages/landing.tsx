import { motion } from "framer-motion"
import { ArrowRight, Check } from "lucide-react"
import { Link } from "react-router"
import { useTitle } from "@/components/common"
import { Button } from "@/components/ui/button"
import { Logo } from "@/layout/logo"
import { homeFor, useAuth } from "@/lib/auth"

/** A worked example with the default weights: the contributions really add up to the total. */
const EXAMPLE = [
  { label: "Keywords", score: 72, weight: 15, why: "Shares “python”, “api”, “postgresql” with the job" },
  { label: "Meaning", score: 80, weight: 25, why: "“Built the billing service” fits “Design backend services”" },
  { label: "Skills", score: 84, weight: 35, why: "5 of 6 required skills found. Not found: Kafka" },
  { label: "Experience", score: 100, weight: 15, why: "6 years in related roles, 4 asked for" },
  { label: "Education", score: 100, weight: 10, why: "Bachelor's degree in Computer Science" },
]
const TOTAL = EXAMPLE.reduce((sum, e) => sum + (e.score * e.weight) / 100, 0)

const STEPS = [
  { title: "Describe the job", text: "List the skills, experience and tasks that matter. A first draft can be written from a title and a few skills." },
  { title: "Add resumes", text: "Drop in PDF, Word and text files, scans included. Check what was read beside the original, and correct it if needed." },
  { title: "Read the reasons", text: "Candidates are ordered by match. Open anyone to see which passages, skills and roles led to the score." },
  { title: "Decide", text: "Compare a few people, prepare interview questions and move them through your stages. Nothing moves by itself." },
]
const PRINCIPLES = [
  ["Personal details stay out", "Names, contact details, photos, age, gender, religion and nationality are removed before anything is scored."],
  ["The same input, the same score", "A score depends on the resume, the job and your weights. Other candidates never change it."],
  ["People decide", "No one is rejected or moved automatically. Uncertain results are marked for a manual check."],
  ["Facts and suggestions are kept apart", "You can always tell what the resume says from what the software calculated or wrote."],
]

export default function LandingPage() {
  useTitle("Resume screening you can explain")
  const { user } = useAuth()
  const primary = user ? { to: homeFor(user.role), label: "Open ResumeRanker" } : { to: "/register", label: "Create an account" }
  return (
    <div className="min-h-dvh">
      <header className="mx-auto flex h-16 max-w-6xl items-center justify-between px-5">
        <Logo />
        <nav className="flex items-center gap-1 sm:gap-2" aria-label="Account">
          {!user && <Button asChild variant="ghost"><Link to="/login">Sign in</Link></Button>}
          <Button asChild><Link to={primary.to}>{user ? "Open" : "Get started"}</Link></Button>
        </nav>
      </header>
      <main>
        <section className="mx-auto grid max-w-6xl items-center gap-12 px-5 pt-12 pb-20 lg:grid-cols-[1fr_1.05fr] lg:pt-20 lg:pb-28">
          <div>
            <h1 className="text-4xl leading-[1.08] tracking-[-0.03em] sm:text-5xl lg:text-[3.5rem]">See why a resume fits the job</h1>
            <p className="mt-5 max-w-lg text-lg leading-relaxed text-muted-foreground">ResumeRanker reads resumes, compares them with your job description and shows the reasons behind every score, so you can check the result instead of trusting it.</p>
            <div className="mt-8 flex flex-wrap gap-3">
              <Button asChild size="lg"><Link to={primary.to}>{primary.label} <ArrowRight /></Link></Button>
              {!user && <Button asChild size="lg" variant="outline"><Link to="/register?role=candidate">I want to improve my resume</Link></Button>}
            </div>
          </div>
          <motion.figure initial={{ opacity: 0, y: 12 }} animate={{ opacity: 1, y: 0 }} transition={{ duration: 0.5, ease: "easeOut" }} className="rounded-2xl border bg-card p-6 shadow-lg">
            <figcaption className="flex items-start justify-between gap-4">
              <span><span className="block font-semibold">Backend Developer</span><span className="text-sm text-muted-foreground">Example candidate, default weights</span></span>
              <span className="text-right"><span className="block text-3xl font-semibold tracking-tight tabular-nums">{TOTAL.toFixed(1)}</span><span className="text-[13px] text-muted-foreground">of 100</span></span>
            </figcaption>
            <ul className="mt-5 space-y-4 border-t pt-5">
              {EXAMPLE.map((e, i) => (
                <li key={e.label} className="text-sm">
                  <div className="flex justify-between"><span className="font-medium">{e.label}</span><span className="text-muted-foreground tabular-nums">{e.score} × {e.weight}%</span></div>
                  <div className="my-1.5 h-1.5 overflow-hidden rounded-full bg-secondary"><motion.div className="h-full rounded-full bg-primary" initial={{ width: 0 }} animate={{ width: `${e.score}%` }} transition={{ delay: 0.25 + i * 0.07, duration: 0.6, ease: "easeOut" }} /></div>
                  <p className="text-[13px] text-muted-foreground">{e.why}</p>
                </li>
              ))}
            </ul>
          </motion.figure>
        </section>
        <section className="border-y bg-surface">
          <div className="mx-auto max-w-6xl px-5 py-20">
            <h2 className="max-w-xl text-3xl">From a pile of files to a shortlist you can defend</h2>
            <ol className="mt-10 grid gap-x-10 gap-y-8 sm:grid-cols-2 lg:grid-cols-4">
              {STEPS.map((s, i) => <li key={s.title} className="border-t-2 border-primary pt-4"><p className="text-sm text-muted-foreground">Step {i + 1}</p><h3 className="mt-1 text-lg">{s.title}</h3><p className="mt-2 text-[15px] leading-relaxed text-muted-foreground">{s.text}</p></li>)}
            </ol>
          </div>
        </section>
        <section className="mx-auto grid max-w-6xl gap-12 px-5 py-20 lg:grid-cols-[1fr_1.4fr]">
          <div><h2 className="text-3xl">What it will not do</h2><p className="mt-4 max-w-sm leading-relaxed text-muted-foreground">A match score says how closely a document fits a description. It does not say how good someone is at their work, so the software leaves that judgement to you.</p></div>
          <dl className="grid gap-x-10 gap-y-8 sm:grid-cols-2">{PRINCIPLES.map(([title, text]) => <div key={title}><dt className="flex items-center gap-2 font-medium"><Check className="size-4 text-primary" aria-hidden />{title}</dt><dd className="mt-1.5 text-[15px] leading-relaxed text-muted-foreground">{text}</dd></div>)}</dl>
        </section>
        <section className="mx-auto max-w-6xl px-5 pb-20">
          <div className="flex flex-wrap items-center justify-between gap-6 rounded-2xl bg-primary px-8 py-10 text-primary-foreground">
            <div><h2 className="text-2xl">Looking for a job yourself?</h2><p className="mt-1.5 max-w-lg text-primary-foreground/85">Upload your resume to see what software reads from it, and get clearer wording for what you have really done.</p></div>
            <Button asChild size="lg" variant="secondary"><Link to={user ? homeFor(user.role) : "/register?role=candidate"}>{user ? "Open ResumeRanker" : "Check my resume"}</Link></Button>
          </div>
        </section>
      </main>
      <footer className="border-t"><div className="mx-auto flex max-w-6xl flex-wrap items-center justify-between gap-4 px-5 py-6 text-sm text-muted-foreground"><Logo className="text-foreground" /><span>Scores support decisions. They do not make them.</span></div></footer>
    </div>
  )
}
