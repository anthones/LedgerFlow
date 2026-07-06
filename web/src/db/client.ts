import { drizzle } from "drizzle-orm/postgres-js";
import postgres from "postgres";

import { env } from "@/lib/env";
import * as schema from "./schema";

// Reuse a single postgres client across hot reloads in development.
const globalForDb = globalThis as unknown as {
  __ledgerflowClient?: ReturnType<typeof postgres>;
};

const client = globalForDb.__ledgerflowClient ?? postgres(env.DATABASE_URL, { max: 5 });

if (process.env.NODE_ENV !== "production") {
  globalForDb.__ledgerflowClient = client;
}

export const db = drizzle(client, { schema });
