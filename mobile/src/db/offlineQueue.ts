import * as SQLite from "expo-sqlite";

export interface QueuedMutation {
  mutation_id: string;
  operation: "vehicle.create" | "vehicle.update" | "customer.create";
  entity_id: string | null;
  base_version: number | null;
  payload_json: string;
  status: "pending" | "conflict" | "error";
  server_version: number | null;
  server_snapshot_json: string | null;
  message: string | null;
  created_at: string;
}

let dbPromise: Promise<SQLite.SQLiteDatabase> | null = null;

async function getDb(): Promise<SQLite.SQLiteDatabase> {
  if (!dbPromise) {
    dbPromise = SQLite.openDatabaseAsync("iyngaran_offline.db").then(async (db) => {
      await db.execAsync(`
        CREATE TABLE IF NOT EXISTS offline_mutations (
          mutation_id TEXT PRIMARY KEY NOT NULL,
          operation TEXT NOT NULL,
          entity_id TEXT,
          base_version INTEGER,
          payload_json TEXT NOT NULL,
          status TEXT NOT NULL DEFAULT 'pending',
          server_version INTEGER,
          server_snapshot_json TEXT,
          message TEXT,
          created_at TEXT NOT NULL
        );
      `);
      return db;
    });
  }
  return dbPromise;
}

export async function enqueueMutation(params: {
  operation: QueuedMutation["operation"];
  entity_id?: string | null;
  base_version?: number | null;
  payload: Record<string, unknown>;
}): Promise<string> {
  const db = await getDb();
  const id = `mut_${Date.now()}_${Math.random().toString(36).slice(2, 8)}`;
  await db.runAsync(
    `INSERT INTO offline_mutations (mutation_id, operation, entity_id, base_version, payload_json, status, created_at)
     VALUES (?, ?, ?, ?, ?, 'pending', ?)`,
    [
      id,
      params.operation,
      params.entity_id ?? null,
      params.base_version ?? null,
      JSON.stringify(params.payload),
      new Date().toISOString(),
    ]
  );
  return id;
}

export async function listQueuedMutations(status?: QueuedMutation["status"]): Promise<QueuedMutation[]> {
  const db = await getDb();
  if (status) {
    return db.getAllAsync<QueuedMutation>(
      "SELECT * FROM offline_mutations WHERE status = ? ORDER BY created_at ASC",
      [status]
    );
  }
  return db.getAllAsync<QueuedMutation>("SELECT * FROM offline_mutations ORDER BY created_at ASC");
}

export async function markMutationConflict(
  mutationId: string,
  serverVersion: number | null,
  serverSnapshot: Record<string, unknown> | null,
  message: string
): Promise<void> {
  const db = await getDb();
  await db.runAsync(
    `UPDATE offline_mutations
     SET status = 'conflict', server_version = ?, server_snapshot_json = ?, message = ?
     WHERE mutation_id = ?`,
    [serverVersion, serverSnapshot ? JSON.stringify(serverSnapshot) : null, message, mutationId]
  );
}

export async function deleteMutation(mutationId: string): Promise<void> {
  const db = await getDb();
  await db.runAsync("DELETE FROM offline_mutations WHERE mutation_id = ?", [mutationId]);
}

export async function rebaseConflictToServerVersion(
  mutationId: string,
  newBaseVersion: number
): Promise<void> {
  const db = await getDb();
  await db.runAsync(
    `UPDATE offline_mutations
     SET status = 'pending', base_version = ?, message = NULL
     WHERE mutation_id = ?`,
    [newBaseVersion, mutationId]
  );
}
