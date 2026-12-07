// Cloud mode: read the signed-in user's vault straight from InsForge. RLS limits every query
// to their own rows (SELECT only), assets come from signed URLs, and InsForge Realtime (the
// per-user `vault:<user id>` channel fed by database triggers) replaces SSE.
// Layout: migrations/*.sql and src/reporecall/storage/cloud.py.

import type { InsForgeClient } from "@insforge/sdk";
import {
  ApiError,
  SPACES,
  type Doc,
  type FolderNode,
  type Space,
  type SpaceNode,
  type Tree,
  type VaultEvent,
} from "../api";
import { parseDocument, renderCrossQuestions, type RevisionRow } from "../lib/parsing";
import { baseName, saveText } from "../lib/download";
import { objectCoords } from "../lib/vault";
import type { DataSource, LiveStatus } from "./source";

const BUCKET = "vault-assets";
const PAGE = 1000; // PostgREST's default max-rows
const SIGNED_URL_TTL_S = 3600;
const SIGNED_URL_REUSE_MS = 45 * 60 * 1000;
const CROSS_QUESTIONS = "04_cross_questions.md";
const MANIFEST = "manifest.json";
const FOLDER_COLUMNS =
  "id,space,name,repo_url,last_commit_sha,branch:manifest_json->>branch," +
  "manifest_updated_at:manifest_json->>updated_at,manifest_version:manifest_json->>schema_version";

interface FolderRow {
  id: string;
  space: Space;
  name: string;
  repo_url: string | null;
  last_commit_sha: string | null;
  branch: string | null;
  manifest_updated_at: string | null;
  manifest_version: string | null;
}

type Page = PromiseLike<{ data: unknown; error: { message: string } | null }>;

/** Fetch every row of a query, a page at a time. Rows are typed by the caller's columns. */
async function selectAll<T>(page: (from: number, to: number) => Page): Promise<T[]> {
  const rows: T[] = [];
  for (let from = 0; ; from += PAGE) {
    const { data, error } = await page(from, from + PAGE - 1);
    if (error) throw new ApiError(500, error.message);
    const batch = (data ?? []) as T[];
    rows.push(...batch);
    if (batch.length < PAGE) return rows;
  }
}

/** What the `notify_vault_change` trigger publishes: coordinates only, never content. */
interface VaultMessage {
  table?: string;
  space?: string;
  folder?: string;
  filename?: string | null;
}

export function createCloudSource(client: InsForgeClient, userId: string): DataSource {
  const db = client.database;
  const signed = new Map<string, { url: string; at: number }>();

  async function folderRow(space: Space, folder: string): Promise<FolderRow> {
    const { data, error } = await db
      .from("folders")
      .select(FOLDER_COLUMNS)
      .eq("space", space)
      .eq("name", folder)
      .maybeSingle();
    if (error) throw new ApiError(500, error.message);
    if (!data) throw new ApiError(404, `No such vault folder: ${space}/${folder}`);
    return data as unknown as FolderRow;
  }

  /** This user's bucket keys (attachments, diagrams). Storage RLS scopes the listing too. */
  async function listObjects(): Promise<string[]> {
    const keys: string[] = [];
    const bucket = client.storage.from(BUCKET);
    for (let offset = 0; ; offset += PAGE) {
      const { data, error } = await bucket.list({ prefix: `${userId}/`, limit: PAGE, offset });
      if (error || !data) return keys; // the tree still works without bucket files
      // The SDK types this as { objects }; the REST API itself answers { data }.
      const loose = data as unknown as { objects?: { key: string }[]; data?: { key: string }[] };
      const batch = loose.objects ?? loose.data ?? [];
      keys.push(...batch.map((o) => o.key));
      if (batch.length < PAGE) return keys;
    }
  }

  async function fetchTree(): Promise<Tree> {
    const [folderRows, docRows, noteRows, objectKeys] = await Promise.all([
      selectAll<FolderRow>((a, b) =>
        db.from("folders").select(FOLDER_COLUMNS).order("id").range(a, b),
      ),
      selectAll<{ folder_id: string; filename: string }>((a, b) =>
        db.from("documents").select("folder_id,filename").order("id").range(a, b),
      ),
      selectAll<{ folder_id: string }>((a, b) =>
        db.from("revision_notes").select("folder_id").order("id").range(a, b),
      ),
      listObjects(),
    ]);

    const files = new Map<string, Set<string>>();
    const spaceOf = new Map<string, Space>();
    for (const f of folderRows) {
      spaceOf.set(f.id, f.space);
      files.set(f.id, new Set(f.manifest_version !== null && f.space === "projects" ? [MANIFEST] : []));
    }
    for (const d of docRows) files.get(d.folder_id)?.add(d.filename);
    const folderId = new Map(folderRows.map((f) => [`${f.space}/${f.name}`, f.id]));
    for (const key of objectKeys) {
      const at = objectCoords(key, userId);
      if (at) files.get(folderId.get(`${at.space}/${at.folder}`) ?? "")?.add(at.path);
    }
    for (const n of noteRows) {
      const space = spaceOf.get(n.folder_id);
      if (space && space !== "notes") files.get(n.folder_id)?.add(CROSS_QUESTIONS);
    }

    const spaces: SpaceNode[] = SPACES.map((space) => {
      const rows = folderRows.filter((f) => f.space === space);
      if (space === "notes") {
        const names = rows.flatMap((f) => [...(files.get(f.id) ?? [])]).filter((n) => !n.includes("/"));
        return { space, flat: true, folders: [], files: names.sort().reverse() };
      }
      const nodes: FolderNode[] = rows
        .map((f) => ({
          name: f.name,
          files: [...(files.get(f.id) ?? [])].sort(),
          meta:
            space === "projects"
              ? {
                  repo_url: f.repo_url,
                  branch: f.branch,
                  last_commit_sha: f.last_commit_sha,
                  updated_at: f.manifest_updated_at,
                }
              : null,
        }))
        .sort((a, b) => (a.name < b.name ? -1 : a.name > b.name ? 1 : 0));
      return { space, flat: false, folders: nodes, files: [] };
    });
    return { spaces };
  }

  async function readContent(space: Space, folder: string, path: string): Promise<string> {
    const row = await folderRow(space, folder);
    if (space === "projects" && path === MANIFEST) {
      const { data, error } = await db.from("folders").select("manifest_json").eq("id", row.id).single();
      if (error || !data?.manifest_json) throw new ApiError(404, `No manifest for ${folder}`);
      return JSON.stringify(data.manifest_json, null, 2) + "\n";
    }
    if (path === CROSS_QUESTIONS && space !== "notes") {
      const rows = await selectAll<RevisionRow>((a, b) =>
        db
          .from("revision_notes")
          .select("created_at,step_ref,question,answer")
          .eq("folder_id", row.id)
          .order("created_at")
          .range(a, b),
      );
      if (rows.length) return renderCrossQuestions(folder, rows);
    }
    const { data, error } = await db
      .from("documents")
      .select("content_md")
      .eq("folder_id", row.id)
      .eq("filename", path)
      .maybeSingle<{ content_md: string }>();
    if (error) throw new ApiError(500, error.message);
    if (!data) throw new ApiError(404, `No such vault file: ${space}/${folder ? folder + "/" : ""}${path}`);
    return data.content_md;
  }

  return {
    mode: "cloud",
    codeSnippets: false,
    fetchTree,

    async fetchDoc(space, folder, path): Promise<Doc> {
      const content = await readContent(space, folder, path);
      return { space, folder, path, content, ...parseDocument(path, content) };
    },

    fetchCode() {
      return Promise.reject(new ApiError(501, "Inline source isn't available in the cloud; use the GitHub link."));
    },

    localLaunch: () => Promise.resolve(null),

    async download(space, folder, path) {
      try {
        // Text documents (HTML included) are table rows: save them as an opaque Blob.
        saveText(await readContent(space, folder, path), baseName(path));
        return;
      } catch (e) {
        if (!(e instanceof ApiError && e.status === 404)) throw e;
      }
      // Bucket files: the signed URL lives on the CDN's origin, not the viewer's.
      const url = await this.assetUrl(space, folder, path);
      window.open(url, "_blank", "noopener,noreferrer");
    },

    async assetUrl(space, folder, path) {
      const key = `${userId}/${space}/${folder || "_"}/${path}`;
      const hit = signed.get(key);
      if (hit && Date.now() - hit.at < SIGNED_URL_REUSE_MS) return hit.url;
      const { data, error } = await client.storage.from(BUCKET).createSignedUrl(key, SIGNED_URL_TTL_S);
      if (error || !data) throw new ApiError(404, error?.message ?? "Asset not found");
      signed.set(key, { url: data.signedUrl, at: Date.now() });
      return data.signedUrl;
    },

    subscribe(onEvent: (event: VaultEvent) => void, onStatus: (status: LiveStatus) => void) {
      const rt = client.realtime;
      const channel = `vault:${userId}`;
      const handle = (op: string) => (message: VaultMessage) => {
        const timestamp = new Date().toISOString();
        const space = SPACES.find((s) => s === message.space);
        let filename = message.filename ?? undefined;
        if (message.table === "folders" && op === "update" && space === "projects") filename = MANIFEST;
        if (!space || message.folder === undefined || !filename || op === "delete") {
          onEvent({ event: "tree_changed", timestamp });
        } else {
          onEvent({ event: "file_updated", space, folder: message.folder, filename, timestamp });
        }
      };
      const handlers = ["insert", "update", "delete"].map((op) => [op, handle(op)] as const);
      const live = () => onStatus("live");
      const offline = () => onStatus("offline");
      for (const [op, fn] of handlers) rt.on<VaultMessage>(op, fn);
      rt.on("connect", live);
      rt.on("disconnect", offline);
      rt.on("connect_error", offline);
      onStatus("connecting");
      void rt.subscribe(channel).then((res) => onStatus(res.ok ? "live" : "offline"));
      return () => {
        for (const [op, fn] of handlers) rt.off<VaultMessage>(op, fn);
        rt.off("connect", live);
        rt.off("disconnect", offline);
        rt.off("connect_error", offline);
        rt.unsubscribe(channel);
      };
    },
  };
}
