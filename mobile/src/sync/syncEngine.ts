import { mobileApi } from "../api/client";
import {
  deleteMutation,
  listQueuedMutations,
  markMutationConflict,
} from "../db/offlineQueue";

interface SyncResultItem {
  mutation_id: string;
  status: "applied" | "conflict" | "error";
  server_version?: number | null;
  server_snapshot?: Record<string, unknown> | null;
  message?: string | null;
}

export async function flushOfflineQueue(): Promise<{
  applied: number;
  conflicts: number;
  errors: number;
}> {
  const pending = await listQueuedMutations("pending");
  if (pending.length === 0) {
    return { applied: 0, conflicts: 0, errors: 0 };
  }

  const results = await mobileApi<SyncResultItem[]>("/sync/batch", {
    method: "POST",
    requireTenant: true,
    body: JSON.stringify({
      mutations: pending.map((m) => ({
        mutation_id: m.mutation_id,
        operation: m.operation,
        entity_id: m.entity_id,
        base_version: m.base_version,
        payload: JSON.parse(m.payload_json),
      })),
    }),
  });

  let applied = 0;
  let conflicts = 0;
  let errors = 0;

  for (const r of results) {
    if (r.status === "applied") {
      await deleteMutation(r.mutation_id);
      applied += 1;
    } else if (r.status === "conflict") {
      await markMutationConflict(
        r.mutation_id,
        r.server_version ?? null,
        r.server_snapshot ?? null,
        r.message ?? "Server record is newer"
      );
      conflicts += 1;
    } else {
      errors += 1;
    }
  }
  return { applied, conflicts, errors };
}
