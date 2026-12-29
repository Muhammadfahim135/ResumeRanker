import { z } from "zod"

// Without this, zod tries `new Function` when the first schema is made, which the
// content security policy blocks and reports. Must be imported before any schema.
z.config({ jitless: true })
