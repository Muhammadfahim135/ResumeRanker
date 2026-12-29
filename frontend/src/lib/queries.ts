import { keepPreviousData, QueryClient, useMutation, useQuery, useQueryClient } from "@tanstack/react-query"
import { toast } from "sonner"
import { api, ApiError, errorMessage } from "./api"
import type { CandidateDetail, CandidateRow, Job, Page, Stage } from "./types"

export const createQueryClient = () =>
  new QueryClient({
    defaultOptions: {
      queries: {
        staleTime: 15_000,
        retry: (count, error) => count < 2 && !(error instanceof ApiError && error.status >= 400 && error.status < 500),
      },
    },
  })

export const useJobs = (filters: { q?: string; status?: string; department?: string; page?: number; page_size?: number } = {}) =>
  useQuery({
    queryKey: ["jobs", filters],
    queryFn: ({ signal }) => api.get<Page<Job>>("/jobs", filters, signal),
    placeholderData: keepPreviousData,
  })
/** Every job, for pickers. */
export const useJobOptions = () => {
  const query = useJobs({ page_size: 100 })
  return { ...query, options: (query.data?.items ?? []).map((j) => ({ value: j.id, label: j.title })) }
}
export const useJob = (id: string | undefined) =>
  useQuery({ queryKey: ["jobs", "detail", id], queryFn: ({ signal }) => api.get<Job>(`/jobs/${id}`, undefined, signal), enabled: !!id })

export const useCandidateOptions = () => {
  const query = useQuery({
    queryKey: ["candidates", "options"],
    queryFn: ({ signal }) => api.get<Page<CandidateRow>>("/candidates", { page_size: 100, sort: "name" }, signal),
  })
  return { ...query, options: (query.data?.items ?? []).map((c) => ({ value: c.id, label: c.name })) }
}
export const useCandidate = (id: string | undefined) =>
  useQuery({
    queryKey: ["candidates", "detail", id],
    queryFn: ({ signal }) => api.get<CandidateDetail>(`/candidates/${id}`, undefined, signal),
    enabled: !!id,
  })

/**
 * A mutation that reports its result and refreshes everything it could have changed. Scores, counts
 * and activity depend on each other, so refreshing all visible data is the safe default.
 */
export function useAction<TInput = void, TOutput = unknown>(
  run: (input: TInput) => Promise<TOutput>,
  options: { success?: string | ((output: TOutput, input: TInput) => string | undefined); onDone?: (output: TOutput, input: TInput) => void; quiet?: boolean } = {},
) {
  const client = useQueryClient()
  return useMutation({
    mutationFn: run,
    onSuccess: (output, input) => {
      void client.invalidateQueries()
      const text = typeof options.success === "function" ? options.success(output, input) : options.success
      if (text) toast.success(text)
      options.onDone?.(output, input)
    },
    onError: (error) => {
      if (!options.quiet) toast.error(errorMessage(error))
    },
  })
}

export const useStageChange = () =>
  useAction(
    ({ candidateId, jobId, status, note }: { candidateId: string; jobId: string; status: Stage; note?: string }) =>
      api.put(`/candidates/${candidateId}/applications/${jobId}`, { status, ...(note && { note }) }),
    { success: "Stage updated" },
  )
